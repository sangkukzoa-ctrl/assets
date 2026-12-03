"""Offline Hangul component classifier research; synthetic isolated glyphs only.
No private data, dictionary, language model or product integration.
The test manifest is generated and uploaded before training.
"""
import hashlib, json, os, random, subprocess, time, io
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

ROOT=Path("jamo-lab")
SEED=2026120309
N=11172
S=32
TRAIN=(("NanumGothic.ttf",0),("UnDotum.ttf",0),("NotoSansCJK-Regular.ttc",1))
TEST=(("NanumBarunGothic.ttf",0),("UnBatang.ttf",0),("NotoSerifCJK-Regular.ttc",1))
EPOCHS=10
PILOT_EPOCHS=10
RESUME_EPOCH=3
BATCH=256
FROZEN_MANIFEST='9d1690e0d8de6ef5b7aff6486a184d290f40530a11f8caec290a249e92b9d969'
def sha(p):
    h=hashlib.sha256()
    with open(p,"rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()
def dump(p,obj):Path(p).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
def encode(n):return (n//588,(n%588)//28,n%28)
def decode(a,b,c):return a*588+b*28+c
def glyph(n):return chr(0xac00+n)
@lru_cache(None)
def path_for(name):
    paths=sorted(Path("/usr/share/fonts").rglob(name))
    if not paths:raise FileNotFoundError(name)
    return paths[0]
@lru_cache(None)
def face(spec,size):return ImageFont.truetype(str(path_for(spec[0])),size,index=spec[1])
def face_info(spec):
    p=path_for(spec[0])
    f=TTFont(str(p),fontNumber=spec[1])
    cmap=f.getBestCmap()
    assert all(0xac00+i in cmap for i in range(N)),spec
    f.close()
    return dict(file=spec[0],index=spec[1],sha256=sha(p),face=list(face(spec,16).getname()))
def render(n,spec,rng,background,size):
    # Isolated glyph with fixed cell (not oracle segmentation from a chat).
    yy,xx=np.indices((S,S),dtype=np.float32)
    base=float(rng.integers(12,43))
    lum=np.full((S,S),base,np.float32)
    if background:
        lum+=float(rng.integers(30,95))*np.exp(-((xx-rng.integers(5,28))/float(rng.integers(4,12)))**2)
        lum+=float(rng.integers(12,42))*(np.sin(xx*.30+yy*.16+float(rng.uniform(0,6.28)))+1)
        lum+=rng.normal(0,5,(S,S))
    else:lum+=rng.normal(0,1.5,(S,S))
    im=Image.fromarray(np.clip(lum,0,210).astype(np.uint8),"L")
    d=ImageDraw.Draw(im)
    font=face(spec,size);t=glyph(n)
    l,top,r,b=d.textbbox((0,0),t,font=font)
    x=(S-(r-l))//2-l+int(rng.integers(-2,3))
    y=(S-(b-top))//2-top+int(rng.integers(-2,3))
    d.text((x,y),t,font=font,fill=int(rng.integers(210,256)),
           stroke_width=int(rng.integers(0,2)),stroke_fill=int(rng.integers(5,22)))
    if background and rng.random()<.35:
        buf=io.BytesIO();im.save(buf,format="JPEG",quality=int(rng.integers(55,91)))
        buf.seek(0);im=Image.open(buf).convert("L")
    return np.array(im)
def features(a):
    bg=cv2.morphologyEx(a,cv2.MORPH_OPEN,np.ones((7,7),np.uint8))
    delta=cv2.subtract(a,bg)
    return np.stack((a,delta))
class Model(nn.Module):
    def __init__(self):
        super().__init__()
        self.body=nn.Sequential(nn.Conv2d(2,16,3,padding=1),nn.BatchNorm2d(16),nn.ReLU(),nn.MaxPool2d(2),
            nn.Conv2d(16,32,3,padding=1),nn.BatchNorm2d(32),nn.ReLU(),nn.MaxPool2d(2),
            nn.Conv2d(32,48,3,padding=1),nn.BatchNorm2d(48),nn.ReLU(),nn.MaxPool2d(2),
            nn.Flatten(),nn.Linear(48*4*4,128),nn.ReLU())
        self.initial=nn.Linear(128,19);self.medial=nn.Linear(128,21);self.final=nn.Linear(128,28)
    def forward(self,x):
        x=self.body(x);return self.initial(x),self.medial(x),self.final(x)
def selftest():
    assert len({encode(i) for i in range(N)})==N
    assert all(decode(*encode(i))==i for i in range(N))
    assert encode(0)==(0,0,0) and encode(N-1)==(18,20,27)
    assert glyph(decode(7,8,16))=="봄"
    a=np.full((32,32),25,np.uint8);a[10:20,15:17]=230
    f=features(a)
    assert f.shape==(2,32,32) and f[1,15,15]>100
    m=Model().eval()
    with torch.no_grad():out=m(torch.zeros((2,2,S,S)))
    assert [tuple(x.shape) for x in out]==[(2,19),(2,21),(2,28)]
    assert sum(p.numel() for p in m.parameters())<150000
    print("8 component and model assertions passed",flush=True)
def generate():
    ROOT.mkdir(exist_ok=False);(ROOT/"test").mkdir()
    info={"train":[face_info(x) for x in TRAIN],"test":[face_info(x) for x in TEST]}
    assert not {x["sha256"] for x in info["train"]}&{x["sha256"] for x in info["test"]}
    rng=np.random.default_rng(SEED+1)
    # Half common/confusable and half uniformly sampled modern syllables.
    fixed=list(dict.fromkeys("봄봉뭄뮴값갑앉않읽익밝박삶삼닭닥괜갠괄갈곬골끝끗꽃꼿됐됬왜외웨위쾌퀘흙흑읊읍있잇없업됐덨쫓좆뒤뒷땀땅"))
    fixed=[ord(c)-0xac00 for c in fixed]
    while len(fixed)<48:
        n=int(rng.integers(N))
        if n not in fixed:fixed.append(n)
    fixed=fixed[:48]
    random_ids=[]
    while len(random_ids)<48:
        n=int(rng.integers(N))
        if n not in fixed and n not in random_ids:random_ids.append(n)
    rows=[]
    for group,ids in (("confusable",fixed),("uniform",random_ids)):
        for n in ids:
            for spec in TEST:
                for bg in (False,True):
                    size=int(rng.choice([12,14,16,18]))
                    a=render(n,spec,rng,bg,size)
                    p=ROOT/"test"/f"{len(rows):04d}.png";Image.fromarray(a).save(p)
                    rows.append(dict(filename=p.name,sha256=sha(p),n=n,text=glyph(n),group=group,font=spec[0],font_index=spec[1],background=bg,size=size))
    assert len(rows)==576
    dump(ROOT/"manifest.json",{"seed":SEED,"fonts":info,"records":rows,"epochs":EPOCHS,"batch":BATCH,"note":"Isolated synthetic syllables, all 11172 classes in training, disjoint test font files. Not blind real game or scene OCR."})
    print("FROZEN TEST",sha(ROOT/"manifest.json"),len(rows),flush=True)
def training_data():
    # Six distinct renderings per class; 67,032 examples. Two per train face.
    rng=np.random.default_rng(SEED)
    x=np.empty((N*6,2,S,S),np.uint8);y=np.empty((N*6,3),np.int64)
    at=0
    for n in range(N):
        for spec in TRAIN:
            for bg in (False,True):
                a=render(n,spec,rng,bg,int(rng.choice([12,14,16,18,20])))
                x[at]=features(a);y[at]=encode(n);at+=1
        if (n+1)%2000==0:print("Rendered train classes",n+1,flush=True)
    assert at==len(x)
    return x,y
def train():
    frozen=sha(ROOT/"manifest.json")
    mfest=json.loads((ROOT/"manifest.json").read_text(encoding="utf-8"))
    assert all(sha(ROOT/"test"/r["filename"])==r["sha256"] for r in mfest["records"])
    assert frozen==FROZEN_MANIFEST
    assert [face_info(x) for x in TRAIN]==mfest['fonts']['train'], 'Training font mismatch'
    torch.manual_seed(SEED)
    print('CPU configuration',torch.get_num_threads(),torch.get_num_interop_threads(),flush=True)
    start=time.perf_counter()
    print('Rendering training pixels',flush=True)
    x,y=training_data()
    print('Training data generated',x.shape,y.shape,flush=True)
    train_hash=hashlib.sha256(memoryview(x)).hexdigest()
    label_hash=hashlib.sha256(memoryview(y)).hexdigest()
    dump(ROOT/"training_provenance.json",{"manifest_sha256":frozen,"train_count":len(x),"train_pixel_sha256":train_hash,"train_label_sha256":label_hash,"torch":torch.__version__,"numpy":np.__version__,"opencv":cv2.__version__,"seed":SEED,"device":"cpu"})
    # Manual deterministic batching avoids DataLoader/thread interactions.
    # Fixed pilot of first three epochs on original ten-epoch LR schedule.
    xt=torch.from_numpy(x);yt=torch.from_numpy(y)
    generator=torch.Generator().manual_seed(SEED)
    print("Construct model",flush=True)
    m=Model().to(memory_format=torch.channels_last)
    print("Construct optimizer",flush=True)
    optim=torch.optim.AdamW(m.parameters(),lr=.002,weight_decay=.0001,foreach=False)
    scheduler=torch.optim.lr_scheduler.CosineAnnealingLR(optim,T_max=EPOCHS,eta_min=.00025)
    # Exact resume, not a new random start. Verify source state before loading.
    checkpoint=Path("pilot")/"epoch-03"
    meta=json.loads((checkpoint/"checkpoint.json").read_text(encoding="utf-8"))
    assert meta["epoch"]==RESUME_EPOCH and meta["schedule_epochs"]==EPOCHS
    assert meta["manifest_sha256"]==frozen and meta["train_pixel_sha256"]==train_hash and meta["train_label_sha256"]==label_hash
    assert sha(checkpoint/"resume.pt")==meta["resume_sha256"]
    assert sha(checkpoint/"weights.npz")==meta["weights_sha256"]
    state=torch.load(checkpoint/"resume.pt",map_location="cpu",weights_only=True)
    assert state["epoch"]==RESUME_EPOCH and state["manifest_sha256"]==frozen
    assert state["train_pixel_sha256"]==train_hash and state["train_label_sha256"]==label_hash
    with np.load(checkpoint/"weights.npz",allow_pickle=False) as z:
        assert set(z.files)==set(state["model"])
        assert all(np.array_equal(z[k],v.detach().cpu().numpy()) for k,v in state["model"].items())
    m.load_state_dict(state["model"]);optim.load_state_dict(state["optimizer"]);scheduler.load_state_dict(state["scheduler"])
    generator.set_state(state["generator"]);torch.set_rng_state(state["torch_rng"])
    assert scheduler.last_epoch==RESUME_EPOCH
    history=json.loads((Path("pilot")/"history.json").read_text(encoding="utf-8"))
    assert [e["epoch"] for e in history]==list(range(1,RESUME_EPOCH+1))
    print("Verified exact epoch-3 model, optimizer, scheduler, RNG and training data",flush=True)
    for epoch in range(RESUME_EPOCH,PILOT_EPOCHS):
        m.train();total=0;correct=0;parts=[0,0,0];epstart=time.perf_counter()
        order=torch.randperm(len(x),generator=generator)
        print("START EPOCH",epoch+1,flush=True)
        for step,ids in enumerate(order.split(BATCH),1):
            t=time.perf_counter()
            xb=xt[ids].float().div_(255.).contiguous(memory_format=torch.channels_last);yb=yt[ids]
            optim.zero_grad(set_to_none=True);out=m(xb)
            loss=sum(nn.functional.cross_entropy(z,yb[:,i]) for i,z in enumerate(out))
            loss.backward();optim.step()
            total+=float(loss.detach())*len(xb)
            pred=torch.stack([z.argmax(1) for z in out],1)
            correct+=int((pred==yb).all(1).sum())
            for i in range(3):parts[i]+=int((pred[:,i]==yb[:,i]).sum())
            if step==1 or step%32==0:
                print("BATCH",epoch+1,step,"seconds",round(time.perf_counter()-t,4),"epoch_elapsed",round(time.perf_counter()-epstart,2),flush=True)
        scheduler.step()
        entry=dict(epoch=epoch+1,loss=total/len(x),exact=correct/len(x),component=[p/len(x) for p in parts],seconds=time.perf_counter()-epstart)
        history.append(entry)
        # Save each completed epoch before doing any test inference.
        ep=ROOT/f"epoch-{epoch+1:02d}"
        ep.mkdir(exist_ok=False)
        np.savez_compressed(ep/"weights.npz",**{k:v.detach().cpu().numpy() for k,v in m.state_dict().items()})
        # Internal numeric training state. Future resume must verify artifact hash
        # and use torch.load(weights_only=True), never arbitrary pickle.
        torch.save({"epoch":epoch+1,"model":m.state_dict(),"optimizer":optim.state_dict(),"scheduler":scheduler.state_dict(),"generator":generator.get_state(),"torch_rng":torch.get_rng_state(),"train_pixel_sha256":train_hash,"train_label_sha256":label_hash,"manifest_sha256":frozen},ep/"resume.pt")
        dump(ep/"checkpoint.json",{"epoch":epoch+1,"weights_sha256":sha(ep/"weights.npz"),"resume_sha256":sha(ep/"resume.pt"),"manifest_sha256":frozen,"train_pixel_sha256":train_hash,"train_label_sha256":label_hash,"schedule_epochs":EPOCHS,"pilot_epochs":PILOT_EPOCHS})
        dump(ROOT/"history.json",history);print("EPOCH",json.dumps(entry),flush=True)
    m=m.to(memory_format=torch.contiguous_format).eval()
    # Portable numeric arrays, not a pickle. Export ONNX for existing app runtime.
    np.savez_compressed(ROOT/"weights.npz",**{k:v.detach().cpu().numpy() for k,v in m.state_dict().items()})
    torch.onnx.export(m,torch.zeros((1,2,S,S)),str(ROOT/"jamo_cnn.onnx"),input_names=["pixels"],output_names=["initial","medial","final"],dynamic_axes={"pixels":{0:"batch"},"initial":{0:"batch"},"medial":{0:"batch"},"final":{0:"batch"}},opset_version=17)
    assert sha(ROOT/"manifest.json")==frozen
    dump(ROOT/"training_complete.json",{"epochs":PILOT_EPOCHS,"resumed_from":RESUME_EPOCH,"schedule_epochs":EPOCHS,"seconds":time.perf_counter()-start,"parameters":sum(p.numel() for p in m.parameters()),"onnx_sha256":sha(ROOT/"jamo_cnn.onnx"),"onnx_bytes":(ROOT/"jamo_cnn.onnx").stat().st_size,"weights_sha256":sha(ROOT/"weights.npz")})
    print("TRAINED", (ROOT/"training_complete.json").read_text(),flush=True)
def tess_one(r):
    a=Image.open(ROOT/"test"/r["filename"]).convert("L")
    # Same isolated field, baseline uses standard polarity and scaling.
    a=Image.fromarray(255-np.array(a)).resize((128,128),Image.Resampling.LANCZOS)
    canvas=Image.new("L",(168,168),255);canvas.paste(a,(20,20))
    buf=io.BytesIO();canvas.save(buf,format="PNG")
    env=os.environ.copy();env["OMP_THREAD_LIMIT"]="1"
    p=subprocess.run(["tesseract","stdin","stdout","-l","kor","--psm","10"],input=buf.getvalue(),capture_output=True,env=env,timeout=25)
    if p.returncode:raise RuntimeError(p.stderr.decode("utf-8","replace")[:240])
    return p.stdout.decode("utf-8").strip()
def evaluate():
    import onnxruntime as ort
    manifest=ROOT/"manifest.json";frozen=sha(manifest)
    data=json.loads(manifest.read_text(encoding="utf-8"));rows=data["records"]
    provenance=json.loads((ROOT/"training_provenance.json").read_text())
    assert frozen==provenance["manifest_sha256"]
    assert all(sha(ROOT/"test"/r["filename"])==r["sha256"] for r in rows)
    x=np.stack([features(np.array(Image.open(ROOT/"test"/r["filename"]).convert("L"))) for r in rows]).astype(np.float32)/255.
    m=Model().eval()
    with np.load(ROOT/"weights.npz",allow_pickle=False) as z:m.load_state_dict({k:torch.from_numpy(z[k].copy()) for k in z.files})
    sess=ort.InferenceSession(str(ROOT/"jamo_cnn.onnx"),providers=["CPUExecutionProvider"])
    outputs=sess.run(None,{"pixels":x})
    with torch.no_grad():expected=[z.numpy() for z in m(torch.from_numpy(x[:32]))]
    diff=max(float(np.max(abs(a[:32]-b))) for a,b in zip(outputs,expected))
    assert diff<1e-4,diff
    probs=[]
    for a in outputs:
        z=np.exp(a-a.max(1,keepdims=True));probs.append(z/z.sum(1,keepdims=True))
    predictions=np.stack([p.argmax(1) for p in probs],axis=1)
    conf=np.stack([p.max(1) for p in probs],axis=1)
    with ThreadPoolExecutor(max_workers=min(4,os.cpu_count() or 1)) as pool:
        baseline=list(pool.map(tess_one,rows))
    results=[]
    for i,(r,tess) in enumerate(zip(rows,baseline)):
        # Frozen replacement threshold; research only, no semantic correction.
        n=decode(*map(int,predictions[i]));cnn=glyph(n)
        accept=min(conf[i])>=.98 and len(tess)==1 and 0xac00<=ord(tess)<=0xd7a3
        chosen=cnn if accept else tess
        results.append({**r,"cnn":cnn,"component_pred":predictions[i].tolist(),"confidence":conf[i].tolist(),"tesseract":tess,"guarded":chosen,"accepted":bool(accept),"component_correct":[int(a)==b for a,b in zip(predictions[i],encode(r["n"]))]})
    def aggregate(rs):
        n=len(rs);return {"count":n,"cnn_exact":sum(r["cnn"]==r["text"] for r in rs),"tesseract_exact":sum(r["tesseract"]==r["text"] for r in rs),"guarded_exact":sum(r["guarded"]==r["text"] for r in rs),"component_exact":[sum(r["component_correct"][i] for r in rs) for i in range(3)],"accepted":sum(r["accepted"] for r in rs),"changed":sum(r["guarded"]!=r["tesseract"] for r in rs),"improved":sum(r["guarded"]==r["text"] and r["tesseract"]!=r["text"] for r in rs),"worse":sum(r["guarded"]!=r["text"] and r["tesseract"]==r["text"] for r in rs)}
    tess_version=subprocess.check_output(["tesseract","--version"]).decode("utf-8","replace")
    tess_paths=list(Path("/usr/share/tesseract-ocr").glob("*/tessdata/kor.traineddata"))
    assert len(tess_paths)==1
    report={"manifest_sha256":frozen,"onnx_max_abs_difference":diff,"tesseract_version":tess_version,"tesseract_kor_sha256":sha(tess_paths[0]),"summary":{"all":aggregate(results),"flat":aggregate([r for r in results if not r["background"]]),"texture":aggregate([r for r in results if r["background"]]),"confusable":aggregate([r for r in results if r["group"]=="confusable"]),"uniform":aggregate([r for r in results if r["group"]=="uniform"])},"rows":results}
    dump(ROOT/"report.json",report);print("RESULTS",json.dumps(report["summary"],ensure_ascii=False),flush=True)
def smoke():
    # Full forward/backward/optimizer path, synthetic tensor only.
    torch.manual_seed(SEED)
    m=Model().to(memory_format=torch.channels_last)
    optim=torch.optim.AdamW(m.parameters(),lr=.002,foreach=False)
    x=torch.rand((BATCH,2,S,S)).contiguous(memory_format=torch.channels_last)
    y=torch.stack([torch.randint(k,(BATCH,)) for k in (19,21,28)],1)
    t=time.perf_counter()
    for i in range(4):
        optim.zero_grad(set_to_none=True)
        loss=sum(nn.functional.cross_entropy(z,y[:,j]) for j,z in enumerate(m(x)))
        loss.backward();optim.step()
        assert torch.isfinite(loss)
        print("SMOKE BATCH",i+1,"elapsed",round(time.perf_counter()-t,3),flush=True)
if __name__=="__main__":
    import sys
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    cv2.setNumThreads(1)
    selftest()
    {"generate":generate,"train":train,"evaluate":evaluate,"smoke":smoke}[sys.argv[1]]()
