"""Shared OCR core experiment: reconstruct weak stroke pixels near strong evidence.
V1 remains the baseline; no private data, text dictionary or label-driven gate.
Evaluate fresh frozen data and two earlier cohorts. Preserve original dimensions.
"""
import json,io,subprocess,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import cv2,numpy as np
from PIL import Image,ImageDraw,ImageFont
import visual_domain_profile_v1 as d
import jamo_baselines_v1 as b
ROOT=Path("stroke-preserve-lab")
OLD_SHA="a3829a1f461b85601a9a946413b7bbdc0f36bcc12cdeb895114ba1c2510d33e7"
DOMAIN_SHA="d5ef2875f763fae4e92d3ffa9091d5c5f880a12fb1aec470c7eecc0d863b6d60"
SEED=2026120403
def restore(a):
    g=d.luminance(a);v1,enabled,p=d.gated(a)
    if not enabled or "kernel" not in p:return v1,{"enabled":False,"changed":0}
    # Candidate ink is bounded by the original grayscale evidence.
    # Grow one pixel around strong strokes only, not entire connected regions.
    ink=255-v1
    seed=(ink>=150).astype(np.uint8)
    near=cv2.dilate(seed,np.ones((3,3),np.uint8)).astype(bool)
    residual=d.op(g,7).astype(np.float32)
    original=255-b.prepare(g,"opening")
    # A dark immediate neighbor supports a genuine outlined bright stroke.
    local_min=cv2.erode(g,np.ones((3,3),np.uint8)).astype(np.int16)
    contrast=g.astype(np.int16)-local_min
    support=near&(ink<150)&(residual>=28)&(contrast>=18)
    t,bot=p["band"];band=np.zeros(g.shape,bool);band[max(0,t-3):min(g.shape[0],bot+3)]=True
    support&=band
    # Do not manufacture pixels beyond the input-supported opening response.
    target=np.minimum(original.astype(np.float32)*.85,145).astype(np.uint8)
    out=ink.copy();out[support]=np.maximum(out[support],target[support])
    return 255-out,{"enabled":True,"changed":int(np.count_nonzero(out!=ink)),"supported":int(support.sum()),"profile":p}
def selftest():
    flat=np.full((48,100),25,np.uint8)
    assert np.array_equal(restore(flat)[0],d.gated(flat)[0])
    a=flat.copy();a[14:32,20:80]=180;a[17:29,23:77]=230
    out,meta=restore(a);assert out.shape==a.shape and out.dtype==np.uint8
    assert np.all(out<=d.gated(a)[0])
    # Synthetic forced gate tests the actual weak-stroke branch deterministically.
    old=d.gated
    try:
        g=np.full((48,100),25,np.uint8);g[18:30,30:33]=230;g[18:30,33]=90
        v1=np.full_like(g,255);v1[18:30,30:33]=40
        d.gated=lambda a:(v1,True,{"kernel":7,"band":[18,30]})
        q,m=restore(g)
        assert m["changed"]>0 and np.all(q[18:30,33]<255)
        assert np.array_equal(q[:15],v1[:15])
        assert np.all(q<=v1)
        assert np.all(q[18:30,34:]==255)
    finally:d.gated=old
    print("PRESERVE 7 assertions PASS",flush=True)
def freeze():
    ROOT.mkdir(exist_ok=False);(ROOT/"images").mkdir();(ROOT/"masks").mkdir()
    rng=np.random.default_rng(SEED)
    fonts=("NanumMyeongjo.ttf","UnBatang.ttf","NotoSansCJK-Bold.ttc")
    texts=("늦게 도착하면 먼저 시작하세요","장비를 바꾸고 다시 들어갈게요","[21:14] <노을빛> HP 72%","[06:30] <흰구름> Lv ??","은빛여울","바람노래")
    rows=[]
    for fn in fonts:
        fp=sorted(Path("/usr/share/fonts").rglob(fn))[0];idx=1 if fn.endswith(".ttc") else 0
        for size in (10,13,17):
            f=ImageFont.truetype(str(fp),size,index=idx)
            for i,text in enumerate(texts):
                for style in ("flat","lowcontrast","colored_jpeg"):
                    h=48;w=max(40,int(np.ceil(f.getlength(text)))+36)
                    yy,xx=np.indices((h,w),dtype=np.float32)
                    bg=np.full((h,w,3),28.,np.float32)
                    if style!="flat":
                        z=55*np.exp(-((xx-rng.uniform(.2*w,.8*w))/rng.uniform(15,45))**2)+32*(np.sin(xx*.15+yy*.23+rng.uniform(0,6.28))+1)
                        for c in range(3):bg[:,:,c]+=z*(1.+.25*(c-1))
                    bg+=rng.normal(0,2 if style=="flat" else 5,(h,w,1))
                    im=Image.fromarray(np.clip(bg,0,200).astype(np.uint8),"RGB");draw=ImageDraw.Draw(im)
                    l,t,r,bot=draw.textbbox((0,0),text,font=f);pos=(18,(h-(bot-t))//2-t)
                    color={"flat":(240,240,240),"lowcontrast":(185,180,165),"colored_jpeg":(235,206,140)}[style]
                    draw.text(pos,text,font=f,fill=color,stroke_width=int(style!="flat"),stroke_fill=(18,18,18))
                    mask=Image.new("L",(w,h),0);ImageDraw.Draw(mask).text(pos,text,font=f,fill=255)
                    if style=="colored_jpeg":
                        buf=io.BytesIO();im.save(buf,format="JPEG",quality=52);buf.seek(0);im=Image.open(buf).convert("RGB")
                    name=f"{len(rows):03d}.png";ip=ROOT/"images"/name;mp=ROOT/"masks"/name
                    im.save(ip);mask.save(mp)
                    rows.append({"filename":name,"sha256":d.sha(ip),"mask_sha256":d.sha(mp),"text":text,"font":fn,"font_sha256":d.sha(fp),"size":size,"style":style,"kind":"body" if i<2 else "mixed" if i<4 else "name"})
    assert len(rows)==162
    d.dump(ROOT/"manifest.json",{"seed":SEED,"records":rows,"note":"New strings/renderings; reused font families. Masks only for evaluation."})
    print("PRESERVE FROZEN",d.sha(ROOT/"manifest.json"),flush=True)
def evaluate():
    sha=Path("preserve.sha").read_text().split()[0]
    results={}
    for cohort,p,expected,count in (("prior",Path("old"),OLD_SHA,72),("domain",Path("domain-old"),DOMAIN_SHA,72),("fresh",ROOT,sha,162)):
        assert d.sha(p/"manifest.json")==expected
        rows=json.loads((p/"manifest.json").read_text(encoding="utf-8"))["records"];assert len(rows)==count
        def work(r):
            path=p/"images"/r["filename"];assert d.sha(path)==r["sha256"]
            a=np.array(Image.open(path).convert("L" if cohort=="prior" else "RGB"))
            g=d.luminance(a);v1,enabled,_=d.gated(a);v2,meta=restore(a)
            images={"opening":b.prepare(g,"opening"),"v1":v1,"v2":v2}
            cache={};texts={};calls=0
            for k,img in images.items():
                key=img.tobytes()
                if key not in cache:cache[key]=d.read(img);calls+=1
                texts[k]=cache[key]
            truth=d.norm(r["text"])
            out={**r,"enabled":enabled,"meta":meta,"calls":calls,"texts":texts,"errors":{k:d.edit(truth,v) for k,v in texts.items()}}
            if "mask_sha256" in r:
                mp=p/"masks"/r["filename"];assert d.sha(mp)==r["mask_sha256"]
                mask=np.array(Image.open(mp).convert("L"))
                out["pixel_scores"]={k:d.scoremask(img,mask) for k,img in images.items()}
            return out
        with ThreadPoolExecutor(max_workers=4) as pool:rr=list(pool.map(work,rows))
        def agg(rr):
            result={"lines":len(rr),"chars":sum(len(d.norm(r["text"])) for r in rr),"calls":sum(r["calls"] for r in rr),"enabled":sum(r["enabled"] for r in rr),"changed_images":sum(r["meta"]["changed"]>0 for r in rr),"changed_pixels":sum(r["meta"]["changed"] for r in rr)}
            for k in ("opening","v1","v2"):
                o={"errors":sum(r["errors"][k] for r in rr),"exact":sum(r["errors"][k]==0 for r in rr),"improved_vs_v1":sum(r["errors"][k]<r["errors"]["v1"] for r in rr),"worse_vs_v1":sum(r["errors"][k]>r["errors"]["v1"] for r in rr)}
                if cohort!="prior":
                    tp=sum(r["pixel_scores"][k]["tp"] for r in rr);pr=sum(r["pixel_scores"][k]["pred"] for r in rr);gt=sum(r["pixel_scores"][k]["truth"] for r in rr)
                    o["precision"]=tp/max(1,pr);o["recall"]=tp/max(1,gt)
                result[k]=o
            return result
        groups={"all":rr}
        for field in ("style","background","kind","size"):
            for v in sorted({str(r[field]) for r in rr if field in r}):groups[field+":"+v]=[r for r in rr if str(r.get(field))==v]
        results[cohort]={"manifest_sha256":expected,"summary":{k:agg(v) for k,v in groups.items()},"rows":rr}
        d.dump(ROOT/"report.json",{"results":results,"tesseract":subprocess.check_output(["tesseract","--version"]).decode("utf-8")})
        print("PRESERVE AUDIT",cohort,json.dumps(results[cohort]["summary"],ensure_ascii=False),flush=True)
if __name__=="__main__":
    import sys
    cv2.setNumThreads(1);selftest();{"freeze":freeze,"evaluate":evaluate}[sys.argv[1]]()
