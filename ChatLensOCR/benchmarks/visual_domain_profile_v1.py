"""Shared-core visual-domain study. Public synthetic images only in CI.
The 'profile-local' command processes cropped rows entirely offline, with no
GT, OCR text, upload, or model dependency. It outputs aggregate morphology
and normalized grayscale images, not a claim of independent real validation.
"""
import argparse, hashlib, io, json, os, subprocess, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import cv2
from PIL import Image, ImageDraw
import jamo_baselines_v1 as b

ROOT=Path("visual-domain-lab")
SEED=2026120401
OLD_SHA="a3829a1f461b85601a9a946413b7bbdc0f36bcc12cdeb895114ba1c2510d33e7"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding="utf-8")
def luminance(a):
    if a.ndim==2:return a.copy()
    if a.ndim==3 and a.shape[2]==3:return cv2.cvtColor(a,cv2.COLOR_RGB2GRAY)
    raise ValueError("expected grayscale or RGB")
def op(a,k):return cv2.subtract(a,cv2.morphologyEx(a,cv2.MORPH_OPEN,np.ones((k,k),np.uint8)))
def profile(a):
    g=luminance(a)
    if g.dtype!=np.uint8 or not 8<=g.shape[0]<=128 or not 8<=g.shape[1]<=4096:raise ValueError("expected cropped uint8 text row")
    r=op(g,7);peak=float(np.quantile(r,.985))
    mask=r>=max(32,peak*.32)
    counts=mask.sum(1);n=int(counts.sum())
    if not n:return {"valid":False,"reason":"no_residual","height":0,"peak":peak}
    c=np.cumsum(counts)
    t=int(np.searchsorted(c,n*.05));bot=int(np.searchsorted(c,n*.95))+1
    height=bot-t
    if not 5<=height<=48:return {"valid":False,"reason":"uncertain_height","height":height,"peak":peak}
    band=np.zeros_like(mask);band[t:bot]=True;fg=mask&band
    bg=cv2.morphologyEx(g,cv2.MORPH_OPEN,np.ones((7,7),np.uint8))
    background=bg[t:bot];span=float(np.quantile(background,.90)-np.quantile(background,.10))
    dt=cv2.distanceTransform(fg.astype(np.uint8),cv2.DIST_L2,3)
    # Approximate bright stroke diameter, not ground-truth glyph width.
    diameter=float(2*np.quantile(dt[fg],.75)) if fg.any() else 0.
    surround=cv2.dilate(fg.astype(np.uint8),np.ones((3,3),np.uint8)).astype(bool)&~fg
    dark_neighbor=float(np.mean(g[surround]<45)) if surround.any() else 0.
    ret={"valid":True,"height":height,"peak":peak,"band":[t,bot],"background_span":span,
         "stroke_diameter_proxy":diameter,"dark_neighbor_fraction":dark_neighbor,
         "foreground_fraction":float(fg.mean()),"edge_fraction":float(np.mean(fg[:,[0,-1]])),
         "height_over_canvas":height/g.shape[0],"shape":list(g.shape)}
    if a.ndim==3:
        rgb=a[fg].astype(float);ret["foreground_rgb_median"]=np.median(rgb,axis=0).tolist()
        ret["foreground_chroma_median"]=float(np.median(rgb.max(1)-rgb.min(1)))
    return ret
def normalized(a):
    g=luminance(a);p=profile(a)
    if not p["valid"]:return b.prepare(g,"opening"),p
    # Height-conditioned opening, fixed before evaluation. No label or OCR text.
    k=int(np.clip(2*round(p["height"]*.22)+1,5,13))
    res=op(g,k).astype(np.float32)
    t,bot=p["band"]
    peak=float(np.quantile(res[t:bot],.96))
    if peak<35:return b.prepare(g,"opening"),{**p,"fallback":"weak_residual"}
    # Keep intensity ordering and antialiasing. No hard binary threshold.
    gain=float(np.clip(200/max(peak,1),1.,3.))
    ink=np.clip((res-8)*gain,0,255)
    # Only down-weight margins; avoid removing ascenders or punctuation.
    weight=np.full(g.shape[0],.55,np.float32)
    weight[max(0,t-4):min(g.shape[0],bot+4)]=1.
    out=255-np.rint(ink*weight[:,None]).astype(np.uint8)
    return out,{**p,"kernel":k,"gain":gain}
def gated(a):
    g=luminance(a);n,p=normalized(a)
    # Gate prioritizes complex nonuniform backgrounds, not normal clean text.
    enabled=bool(p.get("valid") and p.get("background_span",0)>=40 and p["peak"]>=70 and .008<=p["foreground_fraction"]<=.40)
    return (n if enabled else b.prepare(g,"opening")),enabled,p
def edit(a,c):
    prev=list(range(len(c)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for k,y in enumerate(c,1):row.append(min(row[-1]+1,prev[k]+1,prev[k-1]+(x!=y)))
        prev=row
    return prev[-1]
def norm(s):return " ".join(s.split())
def read(g):
    h,w=g.shape
    im=Image.fromarray(g).resize((w*3,h*3),Image.Resampling.LANCZOS)
    canvas=Image.new("L",(im.width+40,im.height+40),255);canvas.paste(im,(20,20))
    buf=io.BytesIO();canvas.save(buf,format="PNG")
    env=os.environ.copy();env["OMP_THREAD_LIMIT"]="1"
    p=subprocess.run(["tesseract","stdin","stdout","-l","kor+eng","--psm","7"],input=buf.getvalue(),capture_output=True,env=env,timeout=30)
    if p.returncode:raise RuntimeError(p.stderr.decode("utf-8","replace")[:240])
    return norm(p.stdout.decode("utf-8").strip())
def selftest():
    a=np.full((48,100),27,np.uint8)
    assert not profile(a)["valid"] and np.all(normalized(a)[0]==255)
    a[17:29,15:18]=240;a[17:29,30:33]=240;a[17:29,45:48]=240
    p=profile(a);assert p["valid"] and 8<=p["height"]<=12,p
    out,_=normalized(a);assert out.shape==a.shape and out.dtype==np.uint8
    assert out[23,16]<out[0,0]
    assert not gated(a)[1]
    rgb=np.repeat(a[:,:,None],3,axis=2);assert np.array_equal(luminance(rgb),a)
    assert "foreground_rgb_median" in profile(rgb)
    assert edit("가나다","가다")==1
    print("DOMAIN 8 assertions PASS",flush=True)
def freeze():
    from PIL import ImageFont
    ROOT.mkdir(exist_ok=False);(ROOT/"images").mkdir();(ROOT/"masks").mkdir()
    rng=np.random.default_rng(SEED)
    fonts=("NanumBarunGothic.ttf","UnGraphic.ttf","NotoSerifCJK-Regular.ttc")
    texts=("이제 남은 물건을 정리해요","[16:04] <하늘결> GP 45% 확인!")
    rows=[]
    for fn in fonts:
        p=sorted(Path("/usr/share/fonts").rglob(fn))[0];idx=1 if fn.endswith(".ttc") else 0
        for size in (11,14,18):
            f=ImageFont.truetype(str(p),size,index=idx)
            for style in ("flat","outline","texture","colored_jpeg"):
                for text in texts:
                    w=int(np.ceil(f.getlength(text)))+36;h=48
                    yy,xx=np.indices((h,w),dtype=np.float32)
                    base=np.full((h,w,3),28.,np.float32)
                    if style in ("texture","colored_jpeg"):
                        ramp=70*np.exp(-((xx-rng.uniform(w*.2,w*.8))/rng.uniform(18,48))**2)
                        wave=35*(np.sin(xx*.16+yy*.21+rng.uniform(0,6.28))+1)
                        for c in range(3):base[:,:,c]+=(ramp+wave)*(1.+(c-1)*.22)
                    base+=rng.normal(0,2 if style=="flat" else 5,(h,w,1))
                    im=Image.fromarray(np.clip(base,0,220).astype(np.uint8),"RGB")
                    d=ImageDraw.Draw(im);l,t,r,bot=d.textbbox((0,0),text,font=f)
                    pos=(18,(h-(bot-t))//2-t)
                    fg=(245,245,245) if style!="colored_jpeg" else (235,208,142)
                    sw=0 if style=="flat" else 1
                    d.text(pos,text,font=f,fill=fg,stroke_width=sw,stroke_fill=(13,13,13))
                    mask=Image.new("L",(w,h),0);ImageDraw.Draw(mask).text(pos,text,font=f,fill=255)
                    if style=="colored_jpeg":
                        buf=io.BytesIO();im.save(buf,format="JPEG",quality=60);buf.seek(0);im=Image.open(buf).convert("RGB")
                    name=f"{len(rows):03d}.png";ip=ROOT/"images"/name;mp=ROOT/"masks"/name
                    im.save(ip);mask.save(mp)
                    rows.append({"filename":name,"sha256":sha(ip),"mask_sha256":sha(mp),"text":text,"font":fn,"font_sha256":sha(p),"font_index":idx,"size":size,"style":style})
    assert len(rows)==72
    dump(ROOT/"manifest.json",{"seed":SEED,"records":rows,"note":"New rendering conditions, not necessarily unseen font families. Ground-truth render mask used only for scoring."})
    print("DOMAIN FROZEN",sha(ROOT/"manifest.json"),flush=True)
def scoremask(g,mask):
    pred=g<=160;truth=mask>=128;tp=int((pred&truth).sum())
    return {"tp":tp,"pred":int(pred.sum()),"truth":int(truth.sum())}
def evaluate():
    frozen=Path("domain.sha").read_text().split()[0]
    assert sha(ROOT/"manifest.json")==frozen
    old=Path("old")
    assert sha(old/"manifest.json")==OLD_SHA
    rs=json.loads((old/"manifest.json").read_text(encoding="utf-8"))["records"]
    fresh=json.loads((ROOT/"manifest.json").read_text(encoding="utf-8"))["records"]
    assert len(rs)==len(fresh)==72
    out={}
    for cohort,p,rows in (("prior",old,rs),("fresh",ROOT,fresh)):
        def work(r):
            ip=p/"images"/r["filename"];assert sha(ip)==r["sha256"]
            a=np.array(Image.open(ip).convert("RGB" if cohort=="fresh" else "L"))
            g=luminance(a);n,prof=normalized(a);chosen,enabled,_=gated(a)
            images={"opening":b.prepare(g,"opening"),"stroke":b.prepare(g,"stroke"),"normalized":n}
            texts={k:read(v) for k,v in images.items()}
            texts["gated"]=texts["normalized"] if enabled else texts["opening"]
            errors={k:edit(norm(r["text"]),v) for k,v in texts.items()}
            result={**r,"profile":prof,"enabled":enabled,"texts":texts,"errors":errors}
            if cohort=="fresh":
                mp=p/"masks"/r["filename"];assert sha(mp)==r["mask_sha256"]
                m=np.array(Image.open(mp).convert("L"))
                result["pixel_scores"]={k:scoremask(v,m) for k,v in {**images,"gated":chosen}.items()}
            return result
        with ThreadPoolExecutor(max_workers=4) as pool:result=list(pool.map(work,rows))
        def agg(rr):
            o={"count":len(rr),"chars":sum(len(norm(r["text"])) for r in rr),"gated_count":sum(r["enabled"] for r in rr)}
            for k in ("opening","stroke","normalized","gated"):
                o[k]={"errors":sum(r["errors"][k] for r in rr),"exact":sum(r["errors"][k]==0 for r in rr),"improve":sum(r["errors"][k]<r["errors"]["opening"] for r in rr),"worse":sum(r["errors"][k]>r["errors"]["opening"] for r in rr)}
                if cohort=="fresh":
                    tp=sum(r["pixel_scores"][k]["tp"] for r in rr);pr=sum(r["pixel_scores"][k]["pred"] for r in rr);gt=sum(r["pixel_scores"][k]["truth"] for r in rr)
                    o[k]["mask_precision"]=tp/max(1,pr);o[k]["mask_recall"]=tp/max(1,gt)
            return o
        field="style" if cohort=="fresh" else "background"
        groups={"all":result}
        for k in sorted({r[field] for r in result}):groups[k]=[r for r in result if r[field]==k]
        out[cohort]={"summary":{k:agg(v) for k,v in groups.items()},"rows":result}
        dump(ROOT/"report.json",{"manifests":{"prior":OLD_SHA,"fresh":frozen},"tesseract":subprocess.check_output(["tesseract","--version"]).decode("utf-8"),"results":out})
        print("DOMAIN AUDIT",cohort,json.dumps(out[cohort]["summary"],ensure_ascii=False),flush=True)
def local(input_dir,output_dir):
    src=Path(input_dir).resolve();dest=Path(output_dir).resolve()
    if dest==src or src in dest.parents:raise ValueError("output must be outside input folder")
    dest.mkdir(parents=True,exist_ok=False);records=[]
    for p in sorted(src.iterdir()):
        if p.suffix.lower() not in (".png",".jpg",".jpeg",".bmp",".webp"):continue
        try:
            a=np.array(Image.open(p).convert("RGB"));n,prof=normalized(a)
            fn=f"{len(records):05d}.png";Image.fromarray(n).save(dest/fn)
            records.append({"source":p.name,"source_sha256":sha(p),"normalized":fn,"normalized_sha256":sha(dest/fn),"profile":prof})
        except (ValueError,OSError) as e:records.append({"source":p.name,"error":str(e)})
    dump(dest/"profiles_PRIVATE.json",{"local_only":True,"records":records})
    print("Local cropped row profiles:",len(records),flush=True)
if __name__=="__main__":
    cv2.setNumThreads(1);selftest()
    p=argparse.ArgumentParser();p.add_argument("action",choices=["freeze","evaluate","profile-local"]);p.add_argument("--input");p.add_argument("--output");args=p.parse_args()
    if args.action=="profile-local":
        if not args.input or not args.output:p.error("input and output required")
        local(args.input,args.output)
    else:{"freeze":freeze,"evaluate":evaluate}[args.action]()
