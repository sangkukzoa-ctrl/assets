"""Shared-core research: choose existing preprocessing by pixels, not OCR text.
Shallow deterministic cost tree fitted on previously evaluated PUBLIC synthetic
rows only. Separate frozen novel rows before fitting; no private screenshot,
GT-dependent inference, paid restriction, or production integration.
"""
import argparse,io,json,subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import cv2,numpy as np
from PIL import Image,ImageDraw,ImageFont
import visual_domain_profile_v1 as d
import domain_stroke_preserve_v2 as v
import jamo_baselines_v1 as b
ROOT=Path("router-lab")
SEED=2026120404
ACTIONS=("opening","v1","v2")
FEATURES=("height","aspect","peak","background_span","stroke_diameter_proxy","dark_neighbor_fraction","foreground_fraction","height_over_canvas","chroma","weak_fraction","strong_fraction","changed_fraction")
COHORTS=(("prior",Path("old"),"a3829a1f461b85601a9a946413b7bbdc0f36bcc12cdeb895114ba1c2510d33e7",72),("domain",Path("domain-old"),"d5ef2875f763fae4e92d3ffa9091d5c5f880a12fb1aec470c7eecc0d863b6d60",72),("fresh",Path("preserve-old"),"484f823c586112c4efe292d7fc8a71201858b12f28d91ed5b6bcd5f2f1de7cb0",162))
def views(a):
    g=d.luminance(a);one,enabled,p=d.gated(a);two,meta=v.restore(a)
    opening=b.prepare(g,"opening")
    data={"opening":opening,"v1":one,"v2":two}
    if not enabled:return data,None
    ink=255-one
    f=[p["height"],g.shape[1]/max(1,p["height"]),p["peak"],p["background_span"],p["stroke_diameter_proxy"],p["dark_neighbor_fraction"],p["foreground_fraction"],p["height_over_canvas"],p.get("foreground_chroma_median",0.),float(((ink>=28)&(ink<150)).mean()),float((ink>=150).mean()),float(np.count_nonzero(two!=one)/one.size)]
    assert len(f)==len(FEATURES) and np.isfinite(f).all()
    return data,np.array(f,dtype=np.float64)
def fit(x,y,depth=0):
    # y stores cost = edit count + 1 for any regression versus opening.
    # Complexity and minimum leaf constraints fixed before any new OCR.
    totals=y.sum(0)
    a=int(np.argmin(totals))
    best={"action":ACTIONS[a],"n":len(x),"cost":int(totals[a])}
    if depth>=2 or len(x)<48:return best
    for j in range(x.shape[1]):
        for q in np.unique(np.quantile(x[:,j],[.25,.40,.50,.60,.75])):
            left=x[:,j]<=q
            if left.sum()<24 or (~left).sum()<24:continue
            l=fit(x[left],y[left],depth+1);r=fit(x[~left],y[~left],depth+1)
            cost=l["cost"]+r["cost"]+4
            if cost<best["cost"]:
                best={"feature":j,"threshold":float(q),"left":l,"right":r,"n":len(x),"cost":int(cost)}
    return best
def choose(tree,f):
    if f is None:return "opening"
    while "action" not in tree:tree=tree["left"] if f[tree["feature"]]<=tree["threshold"] else tree["right"]
    return tree["action"]
def selftest():
    a=np.full((48,100),25,np.uint8)
    imgs,f=views(a);assert f is None
    assert all(np.array_equal(imgs["opening"],im) for im in imgs.values())
    x=np.zeros((64,len(FEATURES)));x[32:,0]=1
    y=np.array([[0,5,5]]*32+[[5,0,5]]*32)
    t=fit(x,y)
    assert choose(t,x[0])=="opening" and choose(t,x[-1])=="v1"
    assert choose(t,None)=="opening"
    assert fit(x[:23],y[:23])["action"]=="opening"
    assert fit(x,y)==t
    assert choose(json.loads(json.dumps(t)),x[-1])=="v1"
    print("ROUTER 7 assertions PASS",flush=True)
def freeze():
    ROOT.mkdir(exist_ok=False);(ROOT/"images").mkdir();(ROOT/"masks").mkdir()
    rng=np.random.default_rng(SEED)
    fonts=("NanumGothic.ttf","UnDotum.ttf","NotoSansCJK-Regular.ttc")
    texts=("먼저 도착하면 입구에서 기다려요","필요한 재료는 모두 준비했어요","다음 차례에 다시 확인해 주세요","[13:52] <흐린달> MP 38% 회복!","[22:07] <초승별> X: 8.4 Lv ??","눈꽃정원","아침물결","초록바다")
    rows=[]
    for fn in fonts:
        fp=sorted(Path("/usr/share/fonts").rglob(fn))[0];idx=1 if fn.endswith(".ttc") else 0
        for size in (11,15,19):
            f=ImageFont.truetype(str(fp),size,index=idx)
            for i,text in enumerate(texts):
                for style in ("flat","texture","colored_jpeg"):
                    h=48;w=max(40,int(np.ceil(f.getlength(text)))+32)
                    yy,xx=np.indices((h,w),dtype=np.float32)
                    bg=np.full((h,w,3),float(rng.uniform(20,39)),np.float32)
                    if style!="flat":
                        z=62*np.exp(-((xx-rng.uniform(.15*w,.85*w))/rng.uniform(12,42))**2)+38*(np.sin(xx*.19+yy*.24+rng.uniform(0,6.28))+1)
                        for c in range(3):bg[:,:,c]+=z*(1.+.23*(c-1))
                    bg+=rng.normal(0,2 if style=="flat" else 5,(h,w,1))
                    im=Image.fromarray(np.clip(bg,0,215).astype(np.uint8),"RGB");draw=ImageDraw.Draw(im)
                    l,t,r,bot=draw.textbbox((0,0),text,font=f);pos=(16,(h-(bot-t))//2-t)
                    color={"flat":(242,242,242),"texture":(191,185,175),"colored_jpeg":(232,203,144)}[style]
                    draw.text(pos,text,font=f,fill=color,stroke_width=int(style!="flat"),stroke_fill=(15,15,15))
                    mask=Image.new("L",(w,h),0);ImageDraw.Draw(mask).text(pos,text,font=f,fill=255)
                    if style=="colored_jpeg":
                        buf=io.BytesIO();im.save(buf,format="JPEG",quality=57);buf.seek(0);im=Image.open(buf).convert("RGB")
                    name=f"{len(rows):03d}.png";ip=ROOT/"images"/name;mp=ROOT/"masks"/name
                    im.save(ip);mask.save(mp)
                    rows.append({"filename":name,"sha256":d.sha(ip),"mask_sha256":d.sha(mp),"text":text,"font":fn,"font_sha256":d.sha(fp),"font_index":idx,"size":size,"style":style,"kind":"body" if i<3 else "mixed" if i<5 else "name"})
    assert len(rows)==216
    d.dump(ROOT/"manifest.json",{"seed":SEED,"records":rows,"note":"216 images, eight new strings and three previously known font files. Frozen before fitting or OCR; masks for scoring only."})
    print("ROUTER FROZEN",d.sha(ROOT/"manifest.json"),flush=True)
def train():
    frozen=Path("router.sha").read_text().split()[0];assert d.sha(ROOT/"manifest.json")==frozen
    fresh=json.loads((ROOT/"manifest.json").read_text(encoding="utf-8"))["records"]
    newtexts={r["text"] for r in fresh}
    rp=Path("preserve-eval/stroke-preserve-lab/report.json")
    if not rp.is_file():rp=Path("preserve-eval/report.json")
    report=json.loads(rp.read_text(encoding="utf-8"))["results"]
    rows=[]
    for cohort,p,expected,count in COHORTS:
        assert d.sha(p/"manifest.json")==expected
        rs=json.loads((p/"manifest.json").read_text(encoding="utf-8"))["records"]
        old=report[cohort];assert old["manifest_sha256"]==expected and len(rs)==len(old["rows"])==count
        for r,q in zip(rs,old["rows"]):
            assert r["filename"]==q["filename"] and r["sha256"]==q["sha256"] and r["text"]==q["text"] and r["text"] not in newtexts
            ip=p/"images"/r["filename"];assert d.sha(ip)==r["sha256"]
            a=np.array(Image.open(ip).convert("L" if cohort=="prior" else "RGB"))
            imgs,f=views(a)
            errors={k:d.edit(d.norm(r["text"]),q["texts"][k]) for k in ACTIONS}
            assert errors==q["errors"]
            if f is None:assert len(set(errors.values()))==1
            rows.append({"cohort":cohort,"file":r["filename"],"features":None if f is None else f.tolist(),"errors":errors})
    assert len(rows)==306
    def fitrows(rr):
        active=[r for r in rr if r["features"] is not None]
        x=np.array([r["features"] for r in active],dtype=float)
        y=np.array([[r["errors"][k]+int(r["errors"][k]>r["errors"]["opening"]) for k in ACTIONS] for r in active])
        return fit(x,y)
    def audit(rr,t):
        choices=[choose(t,None if r["features"] is None else np.array(r["features"])) for r in rr]
        return {"count":len(rr),"errors":{**{k:sum(r["errors"][k] for r in rr) for k in ACTIONS},"routed":sum(r["errors"][c] for r,c in zip(rr,choices))},"choices":{k:choices.count(k) for k in ACTIONS},"improved_vs_opening":sum(r["errors"][c]<r["errors"]["opening"] for r,c in zip(rr,choices)),"worse_vs_opening":sum(r["errors"][c]>r["errors"]["opening"] for r,c in zip(rr,choices))}
    cv={}
    for cohort,_,_,_ in COHORTS:
        cv[cohort]=audit([r for r in rows if r["cohort"]==cohort],fitrows([r for r in rows if r["cohort"]!=cohort]))
    tree=fitrows(rows)
    model={"schema":1,"features":list(FEATURES),"actions":list(ACTIONS),"tree":tree,"training_rows":len(rows),"active_training_rows":sum(r["features"] is not None for r in rows),"training_manifest_sha256":{n:h for n,_,h,_ in COHORTS},"training_report_sha256":d.sha(rp),"frozen_test_sha256":frozen,"training_audit":audit(rows,tree),"leave_one_cohort_out":cv,"note":"Development CV is diagnostic; independent fresh set not scored during fit."}
    d.dump(ROOT/"router.json",model)
    print("ROUTER TRAIN",json.dumps(model,ensure_ascii=False),flush=True)
def evaluate():
    model=json.loads((ROOT/"router.json").read_text(encoding="utf-8"));assert model["features"]==list(FEATURES)
    frozen=Path("router.sha").read_text().split()[0];assert d.sha(ROOT/"manifest.json")==model["frozen_test_sha256"]==frozen
    modelsha=Path("router-model.sha").read_text().split()[0];assert d.sha(ROOT/"router.json")==modelsha
    rs=json.loads((ROOT/"manifest.json").read_text(encoding="utf-8"))["records"]
    assert len(rs)==216
    def work(r):
        ip=ROOT/"images"/r["filename"];assert d.sha(ip)==r["sha256"]
        a=np.array(Image.open(ip).convert("RGB"));imgs,f=views(a)
        action=choose(model["tree"],f)
        # Choice is frozen BEFORE any OCR or truth scoring.
        texts={};cache={}
        for k,g in imgs.items():
            key=g.tobytes()
            if key not in cache:cache[key]=d.read(g)
            texts[k]=cache[key]
        texts["routed"]=texts[action]
        truth=d.norm(r["text"])
        mp=ROOT/"masks"/r["filename"];assert d.sha(mp)==r["mask_sha256"]
        m=np.array(Image.open(mp).convert("L"))
        return {**r,"action":action,"features":None if f is None else f.tolist(),"calls":len(cache),"texts":texts,"errors":{k:d.edit(truth,t) for k,t in texts.items()},"pixel_scores":{**{k:d.scoremask(g,m) for k,g in imgs.items()},"routed":d.scoremask(imgs[action],m)}}
    with ThreadPoolExecutor(max_workers=4) as pool:rr=list(pool.map(work,rs))
    def agg(rows):
        result={"lines":len(rows),"chars":sum(len(d.norm(r["text"])) for r in rows),"calls":sum(r["calls"] for r in rows),"choices":{k:sum(r["action"]==k for r in rows) for k in ACTIONS}}
        for k in (*ACTIONS,"routed"):
            tp=sum(r["pixel_scores"][k]["tp"] for r in rows);pr=sum(r["pixel_scores"][k]["pred"] for r in rows);gt=sum(r["pixel_scores"][k]["truth"] for r in rows)
            result[k]={"errors":sum(r["errors"][k] for r in rows),"exact":sum(r["errors"][k]==0 for r in rows),"improved_vs_opening":sum(r["errors"][k]<r["errors"]["opening"] for r in rows),"worse_vs_opening":sum(r["errors"][k]>r["errors"]["opening"] for r in rows),"precision":tp/max(1,pr),"recall":tp/max(1,gt)}
        return result
    groups={"all":rr}
    for field in ("kind","style","size","font"):
        for val in sorted({str(r[field]) for r in rr}):groups[field+":"+val]=[r for r in rr if str(r[field])==val]
    summary={k:agg(v) for k,v in groups.items()}
    d.dump(ROOT/"report.json",{"model_sha256":modelsha,"manifest_sha256":frozen,"summary":summary,"rows":rr,"tesseract":subprocess.check_output(["tesseract","--version"]).decode("utf-8")})
    print("ROUTER AUDIT",json.dumps(summary,ensure_ascii=False),flush=True)
def local(src,modelpath,dest):
    model=json.loads(Path(modelpath).read_text(encoding="utf-8"));assert model["features"]==list(FEATURES) and model["actions"]==list(ACTIONS)
    a=np.array(Image.open(src).convert("RGB"));imgs,f=views(a);action=choose(model["tree"],f)
    path=Path(dest);path.mkdir(exist_ok=False)
    Image.fromarray(imgs[action]).save(path/"selected.png")
    d.dump(path/"selection_PRIVATE.json",{"local_only":True,"source_sha256":d.sha(Path(src)),"model_sha256":d.sha(Path(modelpath)),"action":action,"features":None if f is None else f.tolist()})
if __name__=="__main__":
    cv2.setNumThreads(1);selftest()
    p=argparse.ArgumentParser();p.add_argument("action",choices=["freeze","train","evaluate","local"]);p.add_argument("--input");p.add_argument("--model");p.add_argument("--output");args=p.parse_args()
    if args.action=="local":
        if not all((args.input,args.model,args.output)):p.error("input, model and output required")
        local(args.input,args.model,args.output)
    else:{"freeze":freeze,"train":train,"evaluate":evaluate}[args.action]()
