"""Shared core: isolate effect of cropping only empty margins before OCR.
No training, GT-guided crop or private data in CI. Uses exact existing frozen
cohorts. New color/outline cohort from visual_domain_profile_v1 is independent
of this study's fixed preprocessing and used only for scoring.
"""
import json,sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import cv2,numpy as np
from PIL import Image
import visual_domain_profile_v1 as d
import adaptive_row_scale_v1 as s
import jamo_baselines_v1 as b

ROOT=Path("margin-lab")
OLD_SHA="a3829a1f461b85601a9a946413b7bbdc0f36bcc12cdeb895114ba1c2510d33e7"
SCALE_SHA="cfb797f5b38e3d2d10aecbd3f473b6559d931abbe584f1bb5030077cc22a1fe0"
def crop_margin(g):
    """Only remove outer rows/columns with no residual >= 20.
    Keep 3px native margin. No learned text or number of glyphs.
    Abstain on blank, tiny foreground, or insufficient area reduction.
    """
    h,w=g.shape
    fg=g<=235
    ys,xs=np.nonzero(fg)
    if len(xs)<8:return g,(0,0,w,h),"sparse"
    l=max(0,int(xs.min())-3);r=min(w,int(xs.max())+4)
    t=max(0,int(ys.min())-3);bot=min(h,int(ys.max())+4)
    if r-l<8 or bot-t<8:return g,(0,0,w,h),"small"
    if (r-l)*(bot-t)>.80*w*h:return g,(0,0,w,h),"limited"
    assert int(fg.sum())==int(fg[t:bot,l:r].sum())
    return g[t:bot,l:r].copy(),(l,t,r,bot),"crop"

def restore_boxes(record,box,g):
    # Convert native cropped coordinates into original row coordinates.
    x,y,_,_=box
    words=[{**q,"box":[q["box"][0]+x,q["box"][1]+y,q["box"][2]+x,q["box"][3]+y]} for q in record["words"]]
    cover=np.zeros(g.shape,np.uint8)
    for q in words:
        a,c,e,f=q["box"]
        cover[max(0,int(np.floor(c))):min(g.shape[0],int(np.ceil(f))),max(0,int(np.floor(a))):min(g.shape[1],int(np.ceil(e)))]=1
    ink=g<=160
    return {**record,"words":words,"coverage":float((ink&(cover>0)).sum()/max(1,ink.sum()))}

def selftest():
    a=np.full((48,100),255,np.uint8)
    assert crop_margin(a)[2]=="sparse"
    a[18:29,20:80]=30
    g,q,r=crop_margin(a)
    assert r=="crop" and q==(17,15,83,32)
    assert np.array_equal(g,a[15:32,17:83])
    a[0,0]=235;a[-1,-1]=235
    assert crop_margin(a)[2]=="limited"
    a=np.full((48,100),255,np.uint8);a[18:29,20:80]=30
    rec={"words":[{"text":"가","box":[3,3,63,14]}],"coverage":1.}
    out=restore_boxes(rec,(17,15,83,32),a)
    assert out["words"][0]["box"]==[20,18,80,29] and out["coverage"]==1.
    assert rec["words"][0]["box"]==[3,3,63,14]
    print("MARGIN 6 assertions PASS",flush=True)

def evaluate():
    selftest();ROOT.mkdir(exist_ok=False)
    paths=[("prior",Path("old"),OLD_SHA,72),("scale",Path("scale-old"),SCALE_SHA,216)]
    # Domain corpus is frozen before its own OCR. If generation failed, don't
    # quietly substitute images or report a complete three-cohort study.
    if Path("domain.sha").is_file():
        paths.append(("domain",Path("visual-domain-lab"),Path("domain.sha").read_text().split()[0],72))
    result={}
    for name,p,expected,n in paths:
        assert d.sha(p/"manifest.json")==expected
        rows=json.loads((p/"manifest.json").read_text(encoding="utf-8"))["records"];assert len(rows)==n
        def work(r):
            path=p/"images"/r["filename"];assert d.sha(path)==r["sha256"]
            a=np.array(Image.open(path).convert("L"));g=b.prepare(a,"opening")
            prof=d.profile(a);crop,box,reason=crop_margin(g);scale=s.scale_for(prof)
            baseline=s.read(g,3.);calls=1
            if reason=="crop":
                fixed=restore_boxes(s.read(crop,3.),box,g);calls+=1
                adaptive=fixed if abs(scale-3.)<1e-9 else restore_boxes(s.read(crop,scale),box,g)
                calls+=int(adaptive is not fixed)
            else:
                fixed=baseline;adaptive=baseline
            chosen,choice=s.select(baseline,fixed)
            texts={"base":baseline["text"],"cropped":fixed["text"],"crop_scale":adaptive["text"],"guarded":chosen}
            truth=d.norm(r["text"])
            # Report retention of actual renderer foreground, if available;
            # masks are never accessed by crop or OCR.
            mask_retention=None
            if "mask_sha256" in r:
                mp=p/"masks"/r["filename"];assert d.sha(mp)==r["mask_sha256"]
                m=np.array(Image.open(mp).convert("L"))>=128
                l,t,rr,bb=box
                mask_retention=float(m[t:bb,l:rr].sum()/max(1,m.sum()))
            return {**r,"crop":list(box),"crop_reason":reason,"area_fraction":crop.size/g.size,"profile":prof,"calls":calls,"choice":choice,"mask_retention":mask_retention,"methods":{"base":baseline,"cropped":fixed,"crop_scale":adaptive},"texts":texts,"errors":{k:d.edit(truth,v) for k,v in texts.items()}}
        with ThreadPoolExecutor(max_workers=4) as pool:rr=list(pool.map(work,rows))
        def agg(rr):
            o={"lines":len(rr),"chars":sum(len(d.norm(r["text"])) for r in rr),"calls":sum(r["calls"] for r in rr),"cropped":sum(r["crop_reason"]=="crop" for r in rr),"mean_retained_area":sum(r["area_fraction"] for r in rr)/len(rr)}
            for k in ("base","cropped","crop_scale","guarded"):
                o[k]={"errors":sum(r["errors"][k] for r in rr),"exact":sum(r["errors"][k]==0 for r in rr),"improved":sum(r["errors"][k]<r["errors"]["base"] for r in rr),"worse":sum(r["errors"][k]>r["errors"]["base"] for r in rr)}
            mask=[r["mask_retention"] for r in rr if r["mask_retention"] is not None]
            if mask:o["mask_retention_min"]=min(mask);o["mask_retention_mean"]=sum(mask)/len(mask)
            return o
        groups={"all":rr}
        for field in ("style","background","kind","size"):
            for val in sorted({str(r[field]) for r in rr if field in r}):groups[field+":"+val]=[r for r in rr if str(r.get(field))==val]
        result[name]={"manifest_sha256":expected,"summary":{k:agg(v) for k,v in groups.items()},"rows":rr}
        d.dump(ROOT/"report.json",{"results":result,"domain_present":len(paths)==3})
        print("MARGIN AUDIT",name,json.dumps(result[name]["summary"],ensure_ascii=False),flush=True)
if __name__=="__main__":
    cv2.setNumThreads(1);evaluate()
