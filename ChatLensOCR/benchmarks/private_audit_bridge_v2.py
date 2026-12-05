"""Strict local audit bridge. No private data in source or CI.
CSV coordinates are explicit half-open original-image rectangles. Never infer
coordinates, labels or alignment from filenames or old OCR text. References
and baseline readings remain separate from the recognition manifest.
"""
import argparse,csv,hashlib,json,re,unicodedata
from pathlib import Path
from collections import Counter
import numpy as np
from PIL import Image
import offline_row_audit_v1 as a
import visual_domain_profile_v1 as d

GEOM=("id","file","sha256","x0","y0","x1","y1","group")
REF=("id","reference")
BASE=("id","sha256","x0","y0","x1","y1","group","baseline")
RESERVED={"config","report","ledger","manifest","geometry","reference","comparison"}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def csvread(path,fields):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        r=csv.DictReader(f);need(r.fieldnames==list(fields),"CSV header mismatch: "+str(path))
        rows=list(r)
    need(bool(rows),"empty CSV")
    need(all(set(row)==set(fields) and all(isinstance(v,str) for v in row.values()) for row in rows),"malformed CSV")
    return rows
def bounds(r):
    vals=[]
    for key in ("x0","y0","x1","y1"):
        need(re.fullmatch(r"[0-9]+",r[key]) is not None,"noninteger coordinate")
        vals.append(int(r[key]))
    return vals
def convert(geometry,reference,root,dest,baseline=None):
    rows=csvread(geometry,GEOM);rr=csvread(reference,REF)
    ids=set();records=[]
    for r in rows:
        i=r["id"];need(i.lower() not in RESERVED and i.lower() not in ids,"reserved or duplicate id")
        ids.add(i.lower());need(bool(r["group"].strip()),"empty group")
        records.append({"id":i,"file":r["file"],"sha256":r["sha256"],"box":bounds(r),"group":r["group"]})
    refs={r["id"]:r["reference"] for r in rr}
    need(len(refs)==len(rr) and set(refs)=={r["id"] for r in records},"reference IDs mismatch")
    # Never normalize, trim, or silently modify source reference text.
    data={"records":records};ref={"references":refs}
    prior=None
    if baseline:
        br=csvread(baseline,BASE);by={r["id"]:r for r in br}
        need(len(by)==len(br) and set(by)==set(refs),"baseline IDs mismatch")
        prior={}
        for r in records:
            q=by[r["id"]]
            need(q["sha256"]==r["sha256"] and bounds(q)==r["box"] and q["group"]==r["group"],"baseline geometry mismatch: "+r["id"])
            prior[r["id"]]={"source_sha256":q["sha256"],"box":bounds(q),"group":q["group"],"text":q["baseline"]}
    # Validate before publishing files; temporary dir is local.
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/"geometry.json";a.atomic(p,data);a.manifest(p,root)
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    a.atomic(dest/"geometry.json",data);a.atomic(dest/"reference.json",ref)
    if prior is not None:a.atomic(dest/"baseline.json",{"records":prior})
    print("BRIDGE",json.dumps({"rows":len(records),"geometry_sha256":a.digest(dest/"geometry.json"),"reference_sha256":a.digest(dest/"reference.json"),"baseline_present":prior is not None}),flush=True)
def verify(manifest,root,out,ledger=None):
    out=Path(out);cp=out/"config.json";config=a.load(cp);ch=a.digest(cp)
    need(config["manifest_sha256"]==a.digest(manifest),"manifest mismatch")
    need(tuple(config["methods"])==a.METHODS,"method mismatch")
    rows=a.manifest(manifest,root);records=[]
    for r,p,box in rows:
        f=out/(r["id"]+".json");q=a.load(f)
        need(q["id"]==r["id"] and q["source_sha256"]==r["sha256"] and q["box"]==box and q["group"]==r.get("group","unknown") and q["config_sha256"]==ch,"row identity mismatch: "+r["id"])
        need(set(q["methods"])==set(a.METHODS),"missing method")
        for m in q["methods"].values():
            need(isinstance(m["text"],str) and re.fullmatch("[a-f0-9]{64}",m["pixels_sha256"]) is not None and isinstance(m["seconds"],(int,float)) and np.isfinite(m["seconds"]) and m["seconds"]>=0,"invalid OCR record")
        # Deduplicated exact pixel inputs must produce the same text.
        texts={}
        for m in q["methods"].values():
            h=m["pixels_sha256"];need(h not in texts or texts[h]==m["text"],"inconsistent duplicate result")
            texts[h]=m["text"]
        need(q["actual_calls"]==len(texts),"call count mismatch")
        records.append({"id":r["id"],"sha256":a.digest(f)})
    seal={"schema":1,"config_sha256":ch,"manifest_sha256":a.digest(manifest),"records":records}
    if ledger:
        p=Path(ledger)
        if p.exists():need(a.load(p)==seal,"sealed audit modified")
        else:a.atomic(p,seal)
    print("VERIFY",json.dumps({"rows":len(records),"config_sha256":ch,"sealed":bool(ledger)}),flush=True)
    return seal
def literals(s):
    # Preserve ASCII/Unicode digits, Latin, Japanese, symbols and combining
    # marks. Only modern precomposed Hangul and whitespace are excluded.
    # NFC is evaluation normalization, not a modification to original data.
    return "".join(c for c in unicodedata.normalize("NFC",s) if not c.isspace() and not "\uac00"<=c<="\ud7a3")
def compare(manifest,root,out,reference,baseline,ledger,dest):
    verify(manifest,root,out,ledger)
    rs=a.load(manifest)["records"];refs=a.load(reference)["references"];prior=a.load(baseline)["records"]
    ids={r["id"] for r in rs};need(set(refs)==set(prior)==ids,"comparison IDs mismatch")
    result=[]
    for r in rs:
        i=r["id"];q=a.load(Path(out)/(i+".json"));p=prior[i]
        need(p["source_sha256"]==r["sha256"] and p["box"]==q["box"] and p["group"]==q["group"],"prior mismatch: "+i)
        truth=d.norm(refs[i]);old=d.norm(p["text"])
        texts={"prior":old,**{k:d.norm(v["text"]) for k,v in q["methods"].items()}}
        er={k:d.edit(truth,t) for k,t in texts.items()}
        result.append({"id":i,"group":q["group"],"source_sha256":r["sha256"],"box":q["box"],"truth":truth,"texts":texts,"errors":er,"literal_exact":{k:literals(t)==literals(truth) for k,t in texts.items()},"literal_changed_vs_prior":{k:literals(t)!=literals(old) for k,t in texts.items()}})
    def agg(rr):
        z={"rows":len(rr),"chars":sum(len(r["truth"]) for r in rr)}
        for k in ("prior",*a.METHODS):
            z[k]={"errors":sum(r["errors"][k] for r in rr),"exact":sum(r["errors"][k]==0 for r in rr),"improved_vs_prior":sum(r["errors"][k]<r["errors"]["prior"] for r in rr),"worse_vs_prior":sum(r["errors"][k]>r["errors"]["prior"] for r in rr),"literal_exact":sum(r["literal_exact"][k] for r in rr),"literal_changed_vs_prior":sum(r["literal_changed_vs_prior"][k] for r in rr)}
        return z
    groups={"all":result}
    for key in sorted({r["group"] for r in result}):groups["group:"+key]=[r for r in result if r["group"]==key]
    summary={k:agg(v) for k,v in groups.items()}
    dest=Path(dest);need(not dest.exists(),"comparison output exists")
    a.atomic(dest,{"schema":1,"ledger_sha256":a.digest(ledger),"reference_sha256":a.digest(reference),"baseline_sha256":a.digest(baseline),"summary":summary,"rows":result,"note":"Prior results may come from different OCR engines. Same source and rectangle required; not proof of same runtime."})
    print("BRIDGE COMPARE",json.dumps(summary,ensure_ascii=False),flush=True)
def writecsv(path,keys,rows):
    with Path(path).open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
def fixture(source,audit,dest):
    # Public fixture only. Convert previous verified full-row output into
    # explicit coordinates. Use the real saved opening reading as prior.
    source=Path(source);audit=Path(audit);dest=Path(dest);dest.mkdir(exist_ok=False)
    rs=a.load(source/"manifest.json")["records"];need(len(rs)==72,"fixture size")
    geom=[];refs=[];baseline=[]
    for i,r in enumerate(rs):
        ident=f"row{i:03d}";q=a.load(audit/(ident+".json"))
        with Image.open(source/"images"/r["filename"]) as im:w,h=im.size
        need(q["source_sha256"]==r["sha256"] and q["box"]==[0,0,w,h],"fixture identity")
        row={"id":ident,"file":r["filename"],"sha256":r["sha256"],"x0":0,"y0":0,"x1":w,"y1":h,"group":r["style"]}
        geom.append(row);refs.append({"id":ident,"reference":r["text"]})
        baseline.append({**{k:row[k] for k in BASE if k!="baseline"},"baseline":q["methods"]["opening"]["text"]})
    writecsv(dest/"geometry.csv",GEOM,geom);writecsv(dest/"reference.csv",REF,refs);writecsv(dest/"baseline.csv",BASE,baseline)
    # Preserve original recognition manifest for checking previous results.
    # Converter output contains explicit boxes; earlier manifest had implicit boxes.
    # Exact input hashes differ, so old outputs may not be reused for this manifest.
    convert(dest/"geometry.csv",dest/"reference.csv",source/"images",dest/"converted",dest/"baseline.csv")
    need(literals("한글 Lv ?? 42 日本語")== "Lv??42日本語","literal test")
    need(literals("값 １２㍑")=="１２㍑","unicode literal test")
    for key,value in (("x1","99999"),("sha256","0"*64),("id","config"),("file","../manifest.json")):
        bad=[dict(geom[0],**{key:value}),*geom[1:]]
        writecsv(dest/"bad.csv",GEOM,bad)
        try:convert(dest/"bad.csv",dest/"reference.csv",source/"images",dest/"bad-out")
        except ValueError:pass
        else:raise AssertionError("invalid input accepted: "+key)
    (dest/"bad.csv").unlink()
    print("BRIDGE fixture 6 checks PASS",flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="action",required=True)
    f=sub.add_parser("fixture")
    for k in ("source","audit","dest"):f.add_argument("--"+k,required=True)
    c=sub.add_parser("convert")
    for k in ("geometry","reference","root","dest"):c.add_argument("--"+k,required=True)
    c.add_argument("--baseline")
    v=sub.add_parser("verify")
    for k in ("manifest","root","out","ledger"):v.add_argument("--"+k,required=True)
    q=sub.add_parser("compare")
    for k in ("manifest","root","out","reference","baseline","ledger","dest"):q.add_argument("--"+k,required=True)
    ns=vars(p.parse_args());action=ns.pop("action");{"fixture":fixture,"convert":convert,"verify":verify,"compare":compare}[action](**ns)
