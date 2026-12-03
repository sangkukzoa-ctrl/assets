"""Stronger isolated glyph baselines for the frozen JamoCNN v1 test.
No private images, no training, no GT-driven choice. All 3 methods are fixed.
Compare per-glyph results, not full-screen CER.
"""
import hashlib, io, json, os, subprocess, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
from PIL import Image

ROOT=Path("frozen")
OUT=Path("baseline-results")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding="utf-8")
def prepare(a,method):
    if method=="raw":return 255-a
    if method=="opening":
        bg=cv2.morphologyEx(a,cv2.MORPH_OPEN,np.ones((7,7),np.uint8))
        return 255-np.clip(cv2.subtract(a,bg).astype(np.float32)*1.4,0,255).astype(np.uint8)
    if method=="stroke":
        # Two-sided bright ridge support, across four axes and two scales.
        v=a.astype(np.int16)
        p=np.pad(v,2,mode="edge")
        h,w=v.shape
        ridge=np.zeros_like(v)
        for d in (1,2):
            for dy,dx in ((0,d),(d,0),(d,d),(d,-d)):
                left=p[2+dy:2+dy+h,2+dx:2+dx+w]
                right=p[2-dy:2-dy+h,2-dx:2-dx+w]
                ridge=np.maximum(ridge,np.minimum(v-left,v-right))
        support=cv2.dilate(np.clip(ridge,0,255).astype(np.uint8),np.ones((3,3),np.uint8))
        bg=cv2.morphologyEx(a,cv2.MORPH_OPEN,np.ones((7,7),np.uint8))
        delta=cv2.subtract(a,bg).astype(np.float32)
        strength=np.clip((support.astype(np.float32)-12)/38,0,1)
        return 255-np.clip(delta*(.2+.8*strength)*1.5,0,255).astype(np.uint8)
    raise ValueError(method)

def read(a,method):
    b=prepare(a,method)
    im=Image.fromarray(b).resize((128,128),Image.Resampling.LANCZOS)
    canvas=Image.new("L",(168,168),255);canvas.paste(im,(20,20))
    buf=io.BytesIO();canvas.save(buf,format="PNG")
    env=os.environ.copy();env["OMP_THREAD_LIMIT"]="1"
    t=time.perf_counter()
    p=subprocess.run(["tesseract","stdin","stdout","-l","kor","--psm","10"],input=buf.getvalue(),capture_output=True,env=env,timeout=25)
    if p.returncode:raise RuntimeError(p.stderr.decode("utf-8","replace")[:240])
    return {"text":p.stdout.decode("utf-8").strip(),"seconds":time.perf_counter()-t}

def analyze(r):
    a=np.array(Image.open(ROOT/"test"/r["filename"]).convert("L"))
    assert a.shape==(32,32)
    result={k:read(a,k) for k in ("raw","opening","stroke")}
    # Simple strict agreement fallback (no GT used).
    texts={k:v["text"] for k,v in result.items()}
    s=texts["opening"]
    agree=len(s)==1 and 0xac00<=ord(s)<=0xd7a3 and s==texts["stroke"]
    raw=texts["raw"]
    # Do not replace an existing nonempty OCR result: this is blank rescue only.
    chosen=s if not raw and agree else raw
    return {**r,"methods":result,"blank_rescue":chosen}

def summary(rs):
    n=len(rs)
    res={"count":n}
    base=[r["methods"]["raw"]["text"]==r["text"] for r in rs]
    for k in ("raw","opening","stroke","blank_rescue"):
        ts=[r["blank_rescue"] if k=="blank_rescue" else r["methods"][k]["text"] for r in rs]
        exact=[t==r["text"] for t,r in zip(ts,rs)]
        res[k]={"exact":sum(exact),"accuracy":sum(exact)/n,"blank":sum(not t for t in ts),"improved":sum(a and not b for a,b in zip(exact,base)),"worse":sum(b and not a for a,b in zip(exact,base))}
    res["oracle_any_of_three"]=sum(any(v["text"]==r["text"] for v in r["methods"].values()) for r in rs)
    return res

def selftest():
    a=np.full((32,32),30,np.uint8);a[8:24,14:17]=230
    for k in ("raw","opening","stroke"):
        b=prepare(a,k);assert b.shape==a.shape and b.dtype==np.uint8
        assert b[15,15]<b[0,0]
    assert np.all(prepare(np.full((32,32),30,np.uint8),"opening")==255)
    assert np.all(prepare(np.full((32,32),30,np.uint8),"stroke")==255)
    assert np.array_equal(prepare(a,"raw"),255-a)
    print("Baseline pixel checks PASS",flush=True)

def main():
    selftest();OUT.mkdir(exist_ok=False)
    manifest=ROOT/"manifest.json";frozen=sha(manifest)
    data=json.loads(manifest.read_text(encoding="utf-8"));records=data["records"]
    assert len(records)==576 and len({r["filename"] for r in records})==576
    assert all(sha(ROOT/"test"/r["filename"])==r["sha256"] for r in records)
    paths=list(Path("/usr/share/tesseract-ocr").glob("*/tessdata/kor.traineddata"));assert len(paths)==1
    provenance={"source_run":47101133579,"source_artifact":15714758313,"manifest_sha256":frozen,"tesseract_version":subprocess.check_output(["tesseract","--version"]).decode("utf-8","replace"),"kor_sha256":sha(paths[0]),"opencv":cv2.__version__,"numpy":np.__version__,"methods":["raw","opening","stroke"],"source_note":"Raw baseline replicates JamoCNN v1 isolated input inversion/resizing/PSM10; compare model hashes before claiming exact replay."}
    dump(OUT/"provenance.json",provenance)
    cv2.setNumThreads(1)
    rows=[]
    with ThreadPoolExecutor(max_workers=min(4,os.cpu_count() or 1)) as pool:
        for i,r in enumerate(pool.map(analyze,records),1):
            rows.append(r)
            if i%96==0:
                dump(OUT/"partial.json",rows);print("Processed",i,"of",len(records),flush=True)
    assert sha(manifest)==frozen
    subsets={"all":rows,"flat":[r for r in rows if not r["background"]],"texture":[r for r in rows if r["background"]],"confusable":[r for r in rows if r["group"]=="confusable"],"uniform":[r for r in rows if r["group"]=="uniform"]}
    for font in sorted({r["font"] for r in rows}):subsets["font:"+font]=[r for r in rows if r["font"]==font]
    report={"provenance":provenance,"summary":{k:summary(v) for k,v in subsets.items()},"rows":rows}
    dump(OUT/"report.json",report)
    print("BASELINES",json.dumps(report["summary"],ensure_ascii=False),flush=True)
if __name__=="__main__":main()
