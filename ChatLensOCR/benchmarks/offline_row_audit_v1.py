"""Offline paired row audit for actual local screenshots. Research only.
Recognize reads a geometry/hash manifest without reference text. Score reads
separately supplied references only after all outputs are complete. No network
operations; explicit executable and tessdata; restartable, hash-bound outputs.
"""
import argparse,hashlib,io,json,math,os,re,subprocess,sys,time
from pathlib import Path
from collections import Counter
import cv2,numpy as np
from PIL import Image
import visual_domain_profile_v1 as d
import domain_stroke_preserve_v2 as v
import jamo_baselines_v1 as b

METHODS=("raw_inverted","opening","domain_v1","stroke_v2")
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def atomic(p,obj):
    p=Path(p);tmp=p.with_name(p.name+".tmp")
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
    os.replace(tmp,p)
def check(ok,msg):
    if not ok:raise ValueError(msg)
def manifest(path,root):
    rs=load(path)["records"];root=Path(root).resolve();check(bool(rs),"empty manifest")
    seen=set();out=[]
    for r in rs:
        # Reference labels cannot enter recognition through this schema.
        check(set(r)<= {"id","file","sha256","box","group"},"unexpected input field")
        i=r["id"];check(isinstance(i,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}",i) and i not in seen,"bad/duplicate id")
        seen.add(i)
        p=(root/r["file"]).resolve();check(p.is_relative_to(root) and p.is_file(),"source outside root or missing")
        check(re.fullmatch("[a-f0-9]{64}",r["sha256"]) is not None,"invalid sha")
        check(digest(p)==r["sha256"],"source SHA mismatch: "+i)
        with Image.open(p) as im:
            w,h=im.size
            box=r.get("box",[0,0,w,h]);check(len(box)==4 and all(type(x)==int for x in box),"invalid crop")
            x,y,z,t=box
            check(0<=x<z<=w and 0<=y<t<=h and 8<=z-x<=4096 and 8<=t-y<=128,"unsupported crop: "+i)
        out.append((r,p,box))
    return out
def fingerprint(exe,data,lang,scale,manifest_path):
    exe=Path(exe).resolve();data=Path(data).resolve()
    check(exe.is_file() and data.is_dir(),"explicit local engine required")
    langs=lang.split("+");check(all(re.fullmatch("[a-zA-Z0-9_]+",x) for x in langs),"invalid language")
    files={x:digest(data/(x+".traineddata")) for x in langs}
    check(math.isfinite(scale) and 1<=scale<=5,"invalid scale")
    version=subprocess.check_output([str(exe),"--version"],timeout=10,stderr=subprocess.STDOUT).decode("utf-8","replace")
    return {"schema":1,"manifest_sha256":digest(manifest_path),"executable_sha256":digest(exe),"traineddata":files,"version":version,"lang":lang,"scale":scale,"psm":7,"methods":list(METHODS),"source_sha256":{Path(f).name:digest(f) for f in (__file__,d.__file__,v.__file__,b.__file__)},"opencv":cv2.__version__,"numpy":np.__version__,"pillow":Image.__version__}
def read_image(g,exe,data,lang,scale):
    h,w=g.shape
    im=Image.fromarray(g).resize((round(w*scale),round(h*scale)),Image.Resampling.LANCZOS)
    canvas=Image.new("L",(im.width+40,im.height+40),255);canvas.paste(im,(20,20))
    buf=io.BytesIO();canvas.save(buf,format="PNG")
    env=os.environ.copy();env["OMP_THREAD_LIMIT"]="1";env["TESSDATA_PREFIX"]=str(Path(data).resolve())
    flags=getattr(subprocess,"CREATE_NO_WINDOW",0) if os.name=="nt" else 0
    start=time.perf_counter()
    p=subprocess.run([str(Path(exe).resolve()),"stdin","stdout","-l",lang,"--psm","7"],input=buf.getvalue(),capture_output=True,timeout=45,env=env,creationflags=flags)
    if p.returncode:raise RuntimeError("OCR exit "+str(p.returncode)+": "+p.stderr.decode("utf-8","replace")[:200])
    return {"text":p.stdout.decode("utf-8-sig").strip(),"seconds":time.perf_counter()-start}
def recognize(args):
    rows=manifest(args.manifest,args.root)
    config=fingerprint(args.exe,args.tessdata,args.lang,args.scale,args.manifest)
    out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    cp=out/"config.json"
    if cp.exists():check(load(cp)==config,"resume config mismatch; use a new directory")
    else:
        check(not any(out.iterdir()),"nonempty output without config");atomic(cp,config)
    configsha=digest(cp);calls=0;reused=0;completed=0
    for r,p,box in rows:
        dest=out/(r["id"]+".json")
        if dest.exists():
            q=load(dest)
            check(q["config_sha256"]==configsha and q["source_sha256"]==r["sha256"] and q["box"]==box and set(q["methods"])==set(METHODS),"invalid resumed row")
            reused+=1;continue
        if args.limit and completed>=args.limit:break
        check(digest(p)==r["sha256"],"source changed after validation")
        with Image.open(p) as im:a=np.array(im.convert("RGB").crop(box))
        t0=time.perf_counter();g=d.luminance(a);one,enabled,prof=d.gated(a);two,meta=v.restore(a)
        imgs={"raw_inverted":255-g,"opening":b.prepare(g,"opening"),"domain_v1":one,"stroke_v2":two}
        pre=time.perf_counter()-t0
        cache={};results={}
        for k,img in imgs.items():
            h=hashlib.sha256(img.tobytes()).hexdigest()
            if h not in cache:cache[h]=read_image(img,args.exe,args.tessdata,args.lang,args.scale);calls+=1
            results[k]={**cache[h],"pixels_sha256":h}
        atomic(dest,{"id":r["id"],"group":r.get("group","unknown"),"source_sha256":r["sha256"],"box":box,"config_sha256":configsha,"methods":results,"actual_calls":len(cache),"preprocess_seconds":pre,"profile":prof,"changed_pixels":meta["changed"],"enabled":enabled})
        completed+=1
    done=sum((out/(r["id"]+".json")).is_file() for r,_,_ in rows)
    print("RECOGNIZE",json.dumps({"rows":len(rows),"done":done,"new_rows":completed,"reused":reused,"new_ocr_calls":calls}),flush=True)
def score(args):
    out=Path(args.output);cp=out/"config.json";config=load(cp);configsha=digest(cp)
    check(config["manifest_sha256"]==digest(args.manifest),"manifest changed")
    refs=load(args.reference)["references"];rs=load(args.manifest)["records"]
    check(set(refs)=={r["id"] for r in rs},"references must exactly match manifest IDs")
    rr=[]
    for r in rs:
        q=load(out/(r["id"]+".json"))
        check(q["config_sha256"]==configsha and q["source_sha256"]==r["sha256"] and set(q["methods"])==set(METHODS),"invalid result")
        check(q["id"]==r["id"] and q["group"]==r.get("group","unknown"),"mismatched result")
        truth=d.norm(refs[r["id"]]);texts={k:d.norm(z["text"]) for k,z in q["methods"].items()}
        err={k:d.edit(truth,t) for k,t in texts.items()}
        literals=lambda x:re.findall(r"[A-Za-z0-9]+|[^\w\s]",x)
        rr.append({**q,"truth":truth,"errors":err,"literal_match":{k:literals(truth)==literals(t) for k,t in texts.items()}})
    def agg(rows):
        res={"rows":len(rows),"chars":sum(len(r["truth"]) for r in rows),"actual_calls":sum(r["actual_calls"] for r in rows)}
        for k in METHODS:
            res[k]={"errors":sum(r["errors"][k] for r in rows),"exact":sum(r["errors"][k]==0 for r in rows),"improved_vs_opening":sum(r["errors"][k]<r["errors"]["opening"] for r in rows),"worse_vs_opening":sum(r["errors"][k]>r["errors"]["opening"] for r in rows),"literal_match":sum(r["literal_match"][k] for r in rows),"median_ocr_seconds":float(np.median([r["methods"][k]["seconds"] for r in rows]))}
        return res
    groups={"all":rr}
    for key in sorted({r["group"] for r in rr}):groups["group:"+key]=[r for r in rr if r["group"]==key]
    summary={k:agg(rows) for k,rows in groups.items()}
    dest=Path(args.report);check(not dest.exists(),"report exists")
    atomic(dest,{"config_sha256":configsha,"reference_sha256":digest(args.reference),"summary":summary,"rows":rr,"note":"Paired offline row audit, not whole-screen or frozen EXE regression. Timings include OCR process start; not end-to-end speed."})
    print("OFFLINE AUDIT",json.dumps(summary,ensure_ascii=False),flush=True)
def fixture(src,dest):
    # Only public synthetic fixture. Reference text split from recognition inputs.
    p=Path(src);dest=Path(dest);dest.mkdir(exist_ok=False)
    rs=load(p/"manifest.json")["records"]
    check(len(rs)==72,"unexpected fixture size")
    records=[];refs={}
    for i,r in enumerate(rs):
        name=f"row{i:03d}";records.append({"id":name,"file":r["filename"],"sha256":r["sha256"],"group":r["style"]})
        refs[name]=r["text"]
    atomic(dest/"geometry.json",{"records":records});atomic(dest/"reference.json",{"references":refs})
    manifest(dest/"geometry.json",p/"images")
    # Prove reference fields are rejected and wrong hashes fail before OCR.
    for key,value in (("text","forbidden"),("sha256","0"*64),("file","../manifest.json")):
        bad=[dict(records[0],**{key:value})];atomic(dest/"bad.json",{"records":bad})
        try:manifest(dest/"bad.json",p/"images")
        except ValueError:pass
        else:raise AssertionError("invalid manifest accepted")
    (dest/"bad.json").unlink()
    print("FIXTURE schema/hash/path checks PASS",flush=True)
if __name__=="__main__":
    cv2.setNumThreads(1);p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="action",required=True)
    f=sub.add_parser("fixture");f.add_argument("--source",required=True);f.add_argument("--dest",required=True)
    r=sub.add_parser("recognize")
    for k in ("manifest","root","exe","tessdata","output"):r.add_argument("--"+k,required=True)
    r.add_argument("--lang",default="kor+eng");r.add_argument("--scale",type=float,default=3.);r.add_argument("--limit",type=int,default=0)
    s=sub.add_parser("score")
    for k in ("manifest","reference","output","report"):s.add_argument("--"+k,required=True)
    a=p.parse_args()
    if a.action=="fixture":fixture(a.source,a.dest)
    elif a.action=="recognize":recognize(a)
    else:score(a)
