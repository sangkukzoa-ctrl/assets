"""Shared-core scale adaptation study, not a production replacement.
Tesseract single pass txt+TSV, same preprocessing, fixed gate and protected
non-Hangul characters. Public synthetic data in CI. Local command never uploads.
"""
import argparse,csv,io,json,os,subprocess,tempfile,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import cv2,numpy as np
from PIL import Image,ImageDraw,ImageFont
import visual_domain_profile_v1 as d
import jamo_baselines_v1 as b
ROOT=Path("scale-lab")
SEED=2026120402
OLD_SHA="a3829a1f461b85601a9a946413b7bbdc0f36bcc12cdeb895114ba1c2510d33e7"
def dump(p,o):d.dump(p,o)
def compact(s):return "".join(s.split())
def hangul(c):return len(c)==1 and 0xac00<=ord(c)<=0xd7a3
def scale_for(p):
    if not p.get("valid"):return 3.
    return float(np.clip(36/max(1,p["height"]),1.5,4.5))
def read(g,scale):
    h,w=g.shape
    rw,rh=max(1,round(w*scale)),max(1,round(h*scale))
    sx,sy=rw/w,rh/h
    im=Image.fromarray(g).resize((rw,rh),Image.Resampling.LANCZOS)
    canvas=Image.new("L",(rw+40,rh+40),255);canvas.paste(im,(20,20))
    with tempfile.TemporaryDirectory() as td:
        p=Path(td);canvas.save(p/"in.png")
        env=os.environ.copy();env["OMP_THREAD_LIMIT"]="1"
        t=time.perf_counter()
        r=subprocess.run(["tesseract",str(p/"in.png"),str(p/"out"),"-l","kor+eng","--psm","7","txt","tsv"],capture_output=True,env=env,timeout=30)
        if r.returncode:raise RuntimeError(r.stderr.decode("utf-8","replace")[:240])
        txt=d.norm((p/"out.txt").read_text(encoding="utf-8-sig"))
        words=[]
        for row in csv.DictReader(io.StringIO((p/"out.tsv").read_text(encoding="utf-8-sig")),delimiter="\t",quoting=csv.QUOTE_NONE):
            if row.get("level")!="5" or not row.get("text","").strip():continue
            try:
                x,y,ww,hh=[int(row[k]) for k in ("left","top","width","height")]
                cf=float(row["conf"])
            except (ValueError,KeyError,TypeError):continue
            if cf<0 or ww<=0 or hh<=0:continue
            words.append({"text":row["text"],"conf":cf,"box":[max(0,(x-20)/sx),max(0,(y-20)/sy),min(w,(x+ww-20)/sx),min(h,(y+hh-20)/sy)]})
        valid=bool(words) and compact(txt)=="".join(compact(q["text"]) for q in words)
        cover=np.zeros((h,w),np.uint8)
        for q in words:
            x0,y0,x1,y1=q["box"]
            l,t0,r0,b0=int(np.floor(x0)),int(np.floor(y0)),int(np.ceil(x1)),int(np.ceil(y1))
            cover[max(0,t0):min(h,b0),max(0,l):min(w,r0)]=1
        ink=g<=160
        coverage=float(np.sum(ink&(cover>0))/max(1,ink.sum()))
        n=sum(len(compact(q["text"])) for q in words)
        conf=sum(q["conf"]*len(compact(q["text"])) for q in words)/max(1,n)
        return {"text":txt,"words":words,"valid":valid,"coverage":coverage,"confidence":conf,"scale":scale,"seconds":time.perf_counter()-t}
def protected(a,c):
    aa,cc=compact(a),compact(c)
    if len(aa)!=len(cc):return False
    return all((hangul(x) and hangul(y)) or x==y for x,y in zip(aa,cc))
def select(base,alt):
    # Fixed conservative rules. Non-Hangul identity and exact whitespace pattern.
    if not base["valid"] or not alt["valid"]:return base["text"],"mapping"
    if base["text"]==alt["text"]:return base["text"],"identical"
    if not protected(base["text"],alt["text"]):return base["text"],"protected"
    if len(base["text"])!=len(alt["text"]) or any(x.isspace()!=y.isspace() for x,y in zip(base["text"],alt["text"])):return base["text"],"spacing"
    if alt["confidence"]<88 or alt["confidence"]-base["confidence"]<12:return base["text"],"confidence"
    if alt["coverage"]<.85 or alt["coverage"]<base["coverage"]-.025:return base["text"],"coverage"
    return alt["text"],"accepted"
def selftest():
    assert scale_for({"valid":False})==3.
    assert scale_for({"valid":True,"height":8})==4.5
    assert scale_for({"valid":True,"height":24})==1.5
    assert protected("가 7!","나 7!")
    assert not protected("가 7!","나 8!")
    assert not protected("가","가나")
    a=dict(text="가 나!",valid=True,confidence=70,coverage=.90)
    c=dict(text="다 나!",valid=True,confidence=92,coverage=.89)
    assert select(a,c)==("다 나!","accepted")
    assert select(a,dict(c,coverage=.7))[1]=="coverage"
    assert select(a,dict(c,confidence=80))[1]=="confidence"
    assert select(a,dict(c,text="다나 !"))[1]=="spacing"
    assert select(a,dict(c,valid=False))[1]=="mapping"
    print("SCALE 11 assertions PASS",flush=True)
def freeze():
    ROOT.mkdir(exist_ok=False);(ROOT/"images").mkdir()
    rng=np.random.default_rng(SEED)
    fonts=("NanumMyeongjo.ttf","UnBatang.ttf","NotoSansCJK-Bold.ttc")
    # Twelve distinct strings; no corpus expansion by repeating only two lines.
    texts=("준비가 끝났으면 출발해요","오른쪽 길로 돌아가면 돼요","남은 재료는 창고에 있어요","다음 구역에서 다시 만나요",
           "[08:32] <은빛달> MP 65%","[12:18] <가을숲> X: 7.2","[15:04] <푸른별> Lv ??","[17:56] <별무리> B-14!",
           "새벽하늘","별빛바다","푸른바람","겨울나무")
    rows=[]
    for fn in fonts:
        p=sorted(Path("/usr/share/fonts").rglob(fn))[0];idx=1 if fn.endswith(".ttc") else 0
        for size in (10,13,17):
            f=ImageFont.truetype(str(p),size,index=idx)
            for i,text in enumerate(texts):
                # Balanced deterministic styles, paired across sizes/fonts.
                for style in ("flat","complex"):
                    w=max(40,int(np.ceil(f.getlength(text)))+28);h=48
                    yy,xx=np.indices((h,w),dtype=np.float32)
                    a=np.full((h,w),25.,np.float32)
                    if style=="complex":
                        a+=85*np.exp(-((xx-rng.uniform(.2*w,.8*w))/rng.uniform(12,40))**2)
                        a+=32*(np.sin(xx*.17+yy*.19+rng.uniform(0,6.28))+1)
                    a+=rng.normal(0,2 if style=="flat" else 5,(h,w))
                    im=Image.fromarray(np.clip(a,0,220).astype(np.uint8));draw=ImageDraw.Draw(im)
                    l,t,r,bot=draw.textbbox((0,0),text,font=f)
                    draw.text((14,(h-(bot-t))//2-t),text,font=f,fill=240,stroke_width=int(style=="complex"),stroke_fill=12)
                    if style=="complex" and i%2==0:
                        buf=io.BytesIO();im.save(buf,format="JPEG",quality=65);buf.seek(0);im=Image.open(buf).convert("L")
                    name=f"{len(rows):03d}.png";ip=ROOT/"images"/name;im.save(ip)
                    rows.append({"filename":name,"sha256":d.sha(ip),"text":text,"font":fn,"font_sha256":d.sha(p),"font_index":idx,"size":size,"style":style,"kind":"body" if i<4 else "mixed" if i<8 else "name"})
    assert len(rows)==216
    dump(ROOT/"manifest.json",{"seed":SEED,"records":rows,"note":"New synthetic renderings and strings; previously used font families. Frozen before OCR."})
    print("SCALE FROZEN",d.sha(ROOT/"manifest.json"),flush=True)
def evaluate():
    old=Path("old");frozen=Path("scale.sha").read_text().split()[0]
    assert d.sha(ROOT/"manifest.json")==frozen and d.sha(old/"manifest.json")==OLD_SHA
    results={}
    for name,p,expected in (("prior",old,72),("fresh",ROOT,216)):
        rs=json.loads((p/"manifest.json").read_text(encoding="utf-8"))["records"];assert len(rs)==expected
        def work(r):
            ip=p/"images"/r["filename"];assert d.sha(ip)==r["sha256"]
            a=np.array(Image.open(ip).convert("L"));prof=d.profile(a);g=b.prepare(a,"opening")
            baseline=read(g,3.);scale=scale_for(prof)
            # Exact reuse when the new scale equals the baseline.
            alt=baseline if abs(scale-3.)<1e-9 else read(g,scale)
            chosen,reason=select(baseline,alt)
            truth=d.norm(r["text"])
            return {**r,"profile":prof,"base":baseline,"adaptive":alt,"chosen":chosen,"reason":reason,"calls":1 if alt is baseline else 2,"errors":{k:d.edit(truth,t) for k,t in (("base",baseline["text"]),("adaptive",alt["text"]),("chosen",chosen))}}
        with ThreadPoolExecutor(max_workers=4) as pool:out=list(pool.map(work,rs))
        def agg(rr):
            counts={}
            for r in rr:counts[r["reason"]]=counts.get(r["reason"],0)+1
            result={"lines":len(rr),"chars":sum(len(d.norm(r["text"])) for r in rr),"calls":sum(r["calls"] for r in rr),"reasons":counts,"base_valid":sum(r["base"]["valid"] for r in rr),"adaptive_valid":sum(r["adaptive"]["valid"] for r in rr)}
            for k in ("base","adaptive","chosen"):
                result[k]={"errors":sum(r["errors"][k] for r in rr),"exact":sum(r["errors"][k]==0 for r in rr),"improved":sum(r["errors"][k]<r["errors"]["base"] for r in rr),"worse":sum(r["errors"][k]>r["errors"]["base"] for r in rr)}
            return result
        groups={"all":out}
        for field in ("size","style","kind","background"):
            for v in sorted({r[field] for r in out if field in r},key=str):
                groups[field+":"+str(v)]=[r for r in out if r.get(field)==v]
        results[name]={"summary":{k:agg(v) for k,v in groups.items()},"rows":out}
        dump(ROOT/"report.json",{"manifests":{"prior":OLD_SHA,"fresh":frozen},"tesseract":subprocess.check_output(["tesseract","--version"]).decode("utf-8"),"results":results})
        print("SCALE AUDIT",name,json.dumps(results[name]["summary"],ensure_ascii=False),flush=True)
def local(src,dest):
    a=np.array(Image.open(src).convert("L"));p=d.profile(a);g=b.prepare(a,"opening")
    base=read(g,3.);s=scale_for(p);alt=base if s==3. else read(g,s)
    chosen,reason=select(base,alt)
    path=Path(dest)
    with path.open("x",encoding="utf-8") as f:json.dump({"local_only":True,"source_sha256":d.sha(Path(src)),"profile":p,"base":base,"adaptive":alt,"chosen":chosen,"reason":reason},f,ensure_ascii=False,indent=2)
if __name__=="__main__":
    cv2.setNumThreads(1);selftest()
    p=argparse.ArgumentParser();p.add_argument("action",choices=["freeze","evaluate","local"]);p.add_argument("--input");p.add_argument("--output");args=p.parse_args()
    if args.action=="local":
        if not args.input or not args.output:p.error("input and output required")
        local(args.input,args.output)
    else:{"freeze":freeze,"evaluate":evaluate}[args.action]()
