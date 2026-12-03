"""V4 domain adaptation: synthetic contextual crops plus isolated replay.
No private data or production changes. GT boxes used only for diagnostics.
"""
import sys,json,time,hashlib
from pathlib import Path
import cv2,numpy as np,torch,onnxruntime as ort
from torch import nn
from PIL import Image,ImageDraw
import jamo_cnn_v1 as j
import jamo_cnn_v2 as v2
import jamo_cnn_v3 as v3
import jamo_line_bridge_v1 as line
ROOT=Path("context-lab");FRESH=ROOT/"fresh";OLD=Path("old-line")
V3=Path("v3");V3_SHA="9573c07c3370f889e8a735f6fb81743f6bf6c36f33278f5e2c1b32795993a69d"
OLD_SHA="4fb1c2a454e84554ee19589e4f14c6015254ced7a87e412e823f94031ace0631"
EPOCHS=5;BATCH=256;SEED=j.SEED+601
def dump(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding="utf-8")
def verify(p,expected,folder="images"):
    assert j.sha(p/"manifest.json")==expected
    rs=json.loads((p/"manifest.json").read_text(encoding="utf-8"))["records"]
    assert all(j.sha(p/folder/r["filename"])==r["sha256"] for r in rs)
    return rs
def freeze():
    verify(OLD,OLD_SHA);assert j.sha(V3/"jamo_cnn_v3.onnx")==V3_SHA
    ROOT.mkdir(exist_ok=False)
    line.ROOT=FRESH;line.MODEL=V3/"jamo_cnn_v3.onnx";line.MODEL_SHA=V3_SHA
    line.SEED=SEED+1
    line.FONTS=(("NanumMyeongjo.ttf",0),("UnGraphic.ttf",0),("NotoSansCJK-Bold.ttc",1))
    line.TEXTS=(("hangul","북쪽 통로의 표식을 확인하고 돌아오세요"),("hangul","아직 남은 재료가 있으니 천천히 정리해요"),("mixed","[21:07] <별하늘> B-24 지도 X: 18.2 도착!"),("mixed","[22:15] <푸른섬> MP 70% 남음. Lv ??"))
    line.freeze()
    print("CONTEXT FROZEN",j.sha(FRESH/"manifest.json"),flush=True)
def contextual(n,spec,rng,heavy):
    size=int(rng.choice([12,14,16,18,20]));f=j.face(spec,size)
    def neighbor():
        if rng.random()<.18:return str(rng.choice(list("ABC123:<>!?")))
        return j.glyph(int(rng.integers(j.N)))
    left=neighbor()+(" " if rng.random()<.25 else "")
    right=(" " if rng.random()<.25 else "")+neighbor()
    text=left+j.glyph(n)+right
    h,w=48,116
    yy,xx=np.indices((h,w),dtype=np.float32)
    lum=np.full((h,w),float(rng.integers(15,44)),np.float32)
    if heavy:
        lum+=float(rng.integers(30,100))*np.exp(-((xx-rng.uniform(20,90))/rng.uniform(10,30))**2)
        lum+=float(rng.integers(15,42))*(np.sin(xx*.19+yy*.22+rng.uniform(0,6.28))+1)
    lum+=rng.normal(0,5 if heavy else 1.5,(h,w))
    im=Image.fromarray(np.clip(lum,0,210).astype(np.uint8));d=ImageDraw.Draw(im)
    x=25;y=10
    d.text((x,y),text,font=f,fill=int(rng.integers(215,256)),stroke_width=int(rng.integers(0,2)),stroke_fill=12)
    off=float(f.getlength(left));original=d.textbbox((x+off,y),j.glyph(n),font=f,stroke_width=0)
    q=list(original);q[0]+=int(rng.integers(-1,3));q[2]+=int(rng.integers(-2,2));q[1]+=int(rng.integers(-1,2));q[3]+=int(rng.integers(-1,2))
    a=np.array(im)
    if heavy and rng.random()<.6:
        ok,b=cv2.imencode(".jpg",a,[cv2.IMWRITE_JPEG_QUALITY,int(rng.integers(50,86))]);assert ok
        a=cv2.imdecode(b,cv2.IMREAD_GRAYSCALE)
    c=line.crop(a,q)
    if c is None:c=line.crop(a,original)
    assert c is not None,(n,spec,size,q)
    return c
def train():
    assert j.sha(V3/"jamo_cnn_v3.onnx")==V3_SHA
    assert j.sha(V3/"weights.npz")=="63ed7502067778028f38a2efb37c26ad11f33cf2bb7f1593e4be5fbd03998ed4"
    frozen=Path("fresh.sha").read_text().split()[0];verify(FRESH,frozen)
    oldprov=json.loads((V3/"provenance.json").read_text(encoding="utf-8"))
    torch.manual_seed(SEED);x,y=j.training_data()
    h=hashlib.sha256(memoryview(x)).hexdigest();hy=hashlib.sha256(memoryview(y)).hexdigest()
    assert h==oldprov["original_pixel_sha256"] and hy==oldprov["original_label_sha256"]
    xc=np.empty_like(x);yc=np.empty_like(y);rng=np.random.default_rng(SEED);at=0
    for n in range(j.N):
        for spec in j.TRAIN:
            for heavy in (False,True):
                xc[at]=j.features(contextual(n,spec,rng,heavy));yc[at]=j.encode(n);at+=1
        if (n+1)%2000==0:print("CONTEXT RENDER",n+1,flush=True)
    assert at==len(xc)
    prov={"seed":SEED,"initial_model_sha256":V3_SHA,"clean_pixel_sha256":h,"clean_label_sha256":hy,"context_pixel_sha256":hashlib.sha256(memoryview(xc)).hexdigest(),"context_label_sha256":hashlib.sha256(memoryview(yc)).hexdigest(),"fresh_manifest_sha256":frozen,"training_count":len(x)+len(xc),"epochs":EPOCHS,"note":"Fine-tune V3; original replay plus new context crops, not V3 degraded replay."}
    dump(ROOT/"provenance.json",prov)
    x=np.concatenate((x,xc));y=np.concatenate((y,yc));del xc,yc
    xt=torch.from_numpy(x);yt=torch.from_numpy(y);m=v2.SpatialModel()
    with np.load(V3/"weights.npz",allow_pickle=False) as z:m.load_state_dict({k:torch.from_numpy(z[k].copy()) for k in z.files})
    m=m.to(memory_format=torch.channels_last)
    opt=torch.optim.AdamW(m.parameters(),lr=.0005,weight_decay=.0001,foreach=False)
    sch=torch.optim.lr_scheduler.CosineAnnealingLR(opt,T_max=EPOCHS,eta_min=.0001)
    gen=torch.Generator().manual_seed(SEED);history=[]
    for ep in range(1,EPOCHS+1):
        m.train();t=time.perf_counter();total=correct=0;parts=[0,0,0]
        for step,ids in enumerate(torch.randperm(len(x),generator=gen).split(BATCH),1):
            xb=xt[ids].float().div_(255).contiguous(memory_format=torch.channels_last);yb=yt[ids]
            opt.zero_grad(set_to_none=True);o=m(xb)
            loss=sum(nn.functional.cross_entropy(a,yb[:,i]) for i,a in enumerate(o))
            loss.backward();opt.step();pred=torch.stack([a.argmax(1) for a in o],1)
            correct+=int((pred==yb).all(1).sum());total+=float(loss.detach())*len(xb)
            for i in range(3):parts[i]+=int((pred[:,i]==yb[:,i]).sum())
            if step==1 or step%128==0:print("CONTEXT BATCH",ep,step,round(time.perf_counter()-t,2),flush=True)
        sch.step();e=dict(epoch=ep,exact=correct/len(x),component=[p/len(x) for p in parts],loss=total/len(x),seconds=time.perf_counter()-t);history.append(e)
        tmp=ROOT/"resume.tmp";torch.save(dict(epoch=ep,model=m.state_dict(),optimizer=opt.state_dict(),scheduler=sch.state_dict(),generator=gen.get_state(),torch_rng=torch.get_rng_state(),provenance=prov),tmp);tmp.replace(ROOT/"resume.pt")
        dump(ROOT/"checkpoint.json",{"epoch":ep,"resume_sha256":j.sha(ROOT/"resume.pt"),"provenance":prov})
        dump(ROOT/"history.json",history);print("CONTEXT EPOCH",json.dumps(e),flush=True)
    m=m.to(memory_format=torch.contiguous_format).eval()
    np.savez_compressed(ROOT/"weights.npz",**{k:v.detach().cpu().numpy() for k,v in m.state_dict().items()})
    torch.onnx.export(m,torch.zeros((1,2,32,32)),str(ROOT/"jamo_cnn_v4.onnx"),input_names=["pixels"],output_names=["initial","medial","final"],dynamic_axes={"pixels":{0:"batch"},"initial":{0:"batch"},"medial":{0:"batch"},"final":{0:"batch"}},opset_version=17)
    dump(ROOT/"training_complete.json",{"epochs":EPOCHS,"onnx_sha256":j.sha(ROOT/"jamo_cnn_v4.onnx"),"onnx_bytes":(ROOT/"jamo_cnn_v4.onnx").stat().st_size,"weights_sha256":j.sha(ROOT/"weights.npz")})
    print("CONTEXT TRAINED",(ROOT/"training_complete.json").read_text(),flush=True)
def spatial_select(base,alt,proposals):
    if not base["valid"] or not alt["valid"] or not line.protected_alignment(base["text"],alt["text"]):return base["text"],[]
    if len(base["boxes"])!=len(alt["boxes"]):return base["text"],[]
    safe={}
    for k,p in proposals.items():
        a=base["boxes"][k]["box"];b=alt["boxes"][k]["box"]
        if line.geometry_match(a,b)>=.70 and abs((a[0]+a[2]-b[0]-b[2])/2)<=2:safe[k]=p
    return line.select(base,alt,safe)
def evaluate():
    freshsha=Path("fresh.sha").read_text().split()[0]
    original=verify(OLD,OLD_SHA);fresh=verify(FRESH,freshsha)
    old_report=json.loads(Path("old-eval/line-lab/report.json").read_text(encoding="utf-8"))
    assert old_report["manifest_sha256"]==OLD_SHA and old_report["model_sha256"]=="4ae84dc2c4cedd092ac0c9f7b31d7d259e245a0e58213f429f9859e6f5adedd9"
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    sessions={k:ort.InferenceSession(str(p),sess_options=opts,providers=["CPUExecutionProvider"]) for k,p in {"v3":V3/"jamo_cnn_v3.onnx","v4":ROOT/"jamo_cnn_v4.onnx"}.items()}
    m=v2.SpatialModel().eval()
    with np.load(ROOT/"weights.npz",allow_pickle=False) as z:m.load_state_dict({k:torch.from_numpy(z[k].copy()) for k in z.files})
    cells=[line.crop(np.array(Image.open(FRESH/"images"/r["filename"]).convert("L")),q["box"]) for r in fresh[:4] for q in r["boxes"] if line.hangul(q["text"])]
    cells=[c for c in cells if c is not None][:32];assert len(cells)>=4
    x=np.stack([j.features(c) for c in cells]).astype(np.float32)/255.
    with torch.no_grad():expected=[a.numpy() for a in m(torch.from_numpy(x))]
    diff=max(float(np.max(abs(a-b))) for a,b in zip(sessions["v4"].run(None,{"pixels":x}),expected));assert diff<1e-4,diff
    allout={}
    for name,p,rs,prior in (("old",OLD,original,old_report["rows"]),("fresh",FRESH,fresh,None)):
        out=[]
        for i,r in enumerate(rs):
            a=np.array(Image.open(p/"images"/r["filename"]).convert("L"))
            if prior is not None:
                q=prior[i];assert r["filename"]==q["filename"] and r["sha256"]==q["sha256"] and r["text"]==q["text"];methods=q["methods"]
            else:methods={k:line.read(a,k) for k in ("raw","opening","stroke")}
            base=methods["stroke"];alt=methods["opening"];ids=[];cells=[]
            if base["valid"]:
                for k,q in enumerate(base["boxes"]):
                    if not line.hangul(q["text"]):continue
                    c0=line.crop(a,q["box"],0);c1=line.crop(a,q["box"],1)
                    if c0 is None or c1 is None:continue
                    ids.append(k);cells.extend([c0,c1])
            pred={k:line.predict(s,cells) for k,s in sessions.items()}
            props={k:{n:v[2*i:2*i+2] for i,n in enumerate(ids)} for k,v in pred.items()}
            chosen={k:spatial_select(base,alt,v) for k,v in props.items()}
            truth=[q for q in r["boxes"] if line.hangul(q["text"])]
            tcells=[];ttext=[]
            for q in truth:
                c=line.crop(a,q["box"])
                if c is not None:tcells.append(c);ttext.append(q["text"])
            oracle={k:line.predict(s,tcells) for k,s in sessions.items()}
            pairs=sorted([(line.geometry_match(base["boxes"][k]["box"],v["box"]),ii,jj) for ii,k in enumerate(ids) for jj,v in enumerate(truth) if line.geometry_match(base["boxes"][k]["box"],v["box"])>=.60],reverse=True)
            seen=set();seen2=set();matched=[]
            for score,ii,jj in pairs:
                if ii in seen or jj in seen2:continue
                seen.add(ii);seen2.add(jj);k=ids[ii]
                matched.append({"truth":truth[jj]["text"],"base":base["boxes"][k]["text"],"v3":pred["v3"][2*ii][0],"v4":pred["v4"][2*ii][0],"overlap":score})
            texts={k:v["text"] for k,v in methods.items()};texts.update({k:v[0] for k,v in chosen.items()})
            errors={k:line.edit(line.norm(r["text"]),line.norm(t)) for k,t in texts.items()}
            out.append({**r,"errors":errors,"texts":texts,"truth_hangul":len(truth),"valid":base["valid"],"oracle_count":len(tcells),"oracle_exact":{k:sum(t==v[0] for t,v in zip(ttext,ps)) for k,ps in oracle.items()},"matched":matched,"changes":{k:v[1] for k,v in chosen.items()}})
        def agg(rs):
            d={"count":len(rs),"chars":sum(len(line.norm(r["text"])) for r in rs),"truth_hangul":sum(r["truth_hangul"] for r in rs),"valid_mapping":sum(r["valid"] for r in rs),"oracle_count":sum(r["oracle_count"] for r in rs),"matched_count":sum(len(r["matched"]) for r in rs)}
            d["oracle_exact"]={k:sum(r["oracle_exact"][k] for r in rs) for k in sessions}
            d["matched_exact"]={k:sum(q[k]==q["truth"] for r in rs for q in r["matched"]) for k in ("base","v3","v4")}
            d["errors"]={k:sum(r["errors"][k] for r in rs) for k in ("raw","opening","stroke","v3","v4")}
            d["changes"]={k:sum(len(r["changes"][k]) for r in rs) for k in sessions}
            d["improve_worse"]={k:[sum(r["errors"][k]<r["errors"]["stroke"] for r in rs),sum(r["errors"][k]>r["errors"]["stroke"] for r in rs)] for k in sessions}
            return d
        groups={"all":out}
        for field in ("background","kind"):
            for val in sorted({r[field] for r in out}):groups[val]=[r for r in out if r[field]==val]
        allout[name]={"summary":{k:agg(v) for k,v in groups.items()},"rows":out}
        print("CONTEXT LINE",name,json.dumps(allout[name]["summary"],ensure_ascii=False),flush=True)
    dump(ROOT/"line-report.json",{"old_manifest":OLD_SHA,"fresh_manifest":freshsha,"onnx_parity_max_abs":diff,"results":allout})
    prior=json.loads(Path("v3-eval/v3-lab/report.json").read_text(encoding="utf-8"));isolated={}
    for name,p,sha in (("old",Path("iso-old"),"9d1690e0d8de6ef5b7aff6486a184d290f40530a11f8caec290a249e92b9d969"),("fresh",Path("iso-fresh"),"611b9598b6cd535d0251f0184f5f9e63fda16b5081ef8d7dd54fb894fdd44c40"),("stress",Path("iso-stress"),"c586f58d1952c4f6dff10ea8ed824ca6dc5ae82114ee996ebb52f7e79646406b"),("novel",Path("iso-novel"),"ee553665af539498098ce2b9dbb2c6ae50e2c1eff70e2a41c92e919e533a2aab")):
        rs=verify(p,sha,"test");base=prior[name]["rows"];assert len(rs)==len(base)==576
        cells=[np.array(Image.open(p/"test"/r["filename"]).convert("L")) for r in rs]
        preds={k:line.predict(s,cells) for k,s in sessions.items()};checks=[]
        for i,(r,q) in enumerate(zip(rs,base)):
            assert r["sha256"]==q["sha256"] and r["text"]==q["text"] and preds["v3"][i][0]==q["v3"]
            checks.append({**r,"v3":preds["v3"][i][0],"v4":preds["v4"][i][0]})
        isolated[name]={"count":len(checks),"v3":sum(r["v3"]==r["text"] for r in checks),"v4":sum(r["v4"]==r["text"] for r in checks),"improved":sum(r["v4"]==r["text"] and r["v3"]!=r["text"] for r in checks),"worse":sum(r["v4"]!=r["text"] and r["v3"]==r["text"] for r in checks),"rows":checks}
        print("CONTEXT ISOLATED",name,json.dumps({k:v for k,v in isolated[name].items() if k!="rows"}),flush=True)
    dump(ROOT/"isolated-report.json",isolated)
def smoke():
    v2.smoke();line.selftest();rng=np.random.default_rng(SEED)
    for n in (0,1,11171,ord("봄")-0xac00):
        for spec in j.TRAIN:
            for heavy in (False,True):assert contextual(n,spec,rng,heavy).shape==(32,32)
    print("CONTEXT CROP SMOKE PASS",flush=True)
if __name__=="__main__":
    torch.set_num_threads(2);torch.set_num_interop_threads(1);cv2.setNumThreads(1)
    {"smoke":smoke,"freeze":freeze,"train":train,"evaluate":evaluate}[sys.argv[1]]()
