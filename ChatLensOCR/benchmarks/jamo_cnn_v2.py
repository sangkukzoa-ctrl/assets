"""V2 controlled spatial-resolution experiment. Same V1 training pixels,
seed, ten epochs and held-out corpora. Only network topology changes.
Third fixed rendering stress set is frozen before training.
No private assets and no production integration.
"""
import os,sys,json,time,hashlib
from pathlib import Path
from collections import Counter
import numpy as np
import cv2
from PIL import Image
import torch
from torch import nn
import onnxruntime as ort
import jamo_cnn_v1 as v1
import jamo_baselines_v1 as baselines
from concurrent.futures import ThreadPoolExecutor

ROOT=Path("spatial-lab")
EPOCHS=10
BATCH=256
SEED=v1.SEED
OLD=Path("old")
FRESH=Path("fresh")
V1=Path("v1")
STRESS=ROOT/"stress"
MANIFESTS={"old":"9d1690e0d8de6ef5b7aff6486a184d290f40530a11f8caec290a249e92b9d969","fresh":"611b9598b6cd535d0251f0184f5f9e63fda16b5081ef8d7dd54fb894fdd44c40"}
def dump(p,obj):Path(p).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
class SpatialModel(nn.Module):
    """Preserve 8x8 instead of 4x4 spatial map.
    Each head receives shared global features and its own spatial features.
    """
    def __init__(self):
        super().__init__()
        self.body=nn.Sequential(nn.Conv2d(2,16,3,padding=1),nn.BatchNorm2d(16),nn.ReLU(),nn.MaxPool2d(2),
            nn.Conv2d(16,32,3,padding=1),nn.BatchNorm2d(32),nn.ReLU(),nn.MaxPool2d(2),
            nn.Conv2d(32,48,3,padding=1),nn.BatchNorm2d(48),nn.ReLU())
        self.shared=nn.Sequential(nn.AvgPool2d(2),nn.Flatten(),nn.Linear(48*4*4,128),nn.ReLU())
        self.spatial=nn.Sequential(nn.Conv2d(48,16,1),nn.ReLU(),nn.Flatten())
        self.initial=nn.Linear(128+16*8*8,19)
        self.medial=nn.Sequential(nn.Linear(128+16*8*8,128),nn.ReLU(),nn.Linear(128,21))
        self.final=nn.Linear(128+16*8*8,28)
    def forward(self,x):
        z=self.body(x)
        y=torch.cat((self.shared(z),self.spatial(z)),1)
        return self.initial(y),self.medial(y),self.final(y)

def verify_inputs():
    for name,p in (("old",OLD),("fresh",FRESH)):
        assert v1.sha(p/"manifest.json")==MANIFESTS[name]
        rows=json.loads((p/"manifest.json").read_text(encoding="utf-8"))["records"]
        assert len(rows)==576 and all(v1.sha(p/"test"/r["filename"])==r["sha256"] for r in rows)
    assert v1.sha(V1/"jamo_cnn.onnx")=="7f2cde06442eb237cd1b02c1bf83b734aae78fb133715a4ccc12eb7609f7a8ab"
    original=json.loads((OLD/"manifest.json").read_text(encoding="utf-8"))
    assert [v1.face_info(s) for s in v1.TRAIN]==original["fonts"]["train"]

def freeze():
    verify_inputs()
    ROOT.mkdir(exist_ok=False);(STRESS/"test").mkdir(parents=True)
    rng=np.random.default_rng(SEED+301)
    excluded=set()
    for p in (OLD,FRESH):
        excluded.update(r["n"] for r in json.loads((p/"manifest.json").read_text(encoding="utf-8"))["records"])
    # New renderings and syllable selection, but reused held-out faces.
    # These are not claimed to be new unseen font families.
    fonts=(("NanumMyeongjo.ttf",0),("UnGraphic.ttf",0),("NotoSansCJK-Bold.ttc",1))
    words="다닥단닫달담답닷당대댁댄댈댐댑댓댕더덕던덛덜덤덥덧덩데덱덴델뎀뎁뎃뎅도독돈돋돌돔돕돗동되된될됨됩두둑둔둘둠둡둥뒤뒨뒬뒴뒵드득든듣들듦듬듭등디딕딘딛딜딤딥딩라락란랄람랍랏랑래랙랜랠램랩랫랭러럭런럴럼럽럿렁레렉렌렐렘렙렛렝로록론롤롬롭롯롱루룩룬룰룸룹룻룽리릭린릴림립릿링"
    candidates=[ord(c)-0xac00 for c in dict.fromkeys(words) if ord(c)-0xac00 not in excluded]
    common=list(map(int,rng.choice(candidates,48,replace=False)))
    uniform=list(map(int,rng.choice([n for n in range(v1.N) if n not in excluded and n not in common],48,replace=False)))
    rows=[]
    for group,ids in (("common",common),("uniform",uniform)):
        for n in ids:
            for spec in fonts:
                for bg in (False,True):
                    # Small glyphs and mild blur after rendering; immutable before learning.
                    size=int(rng.choice([10,12,14,16]))
                    a=v1.render(n,spec,rng,bg,size)
                    if bg:
                        a=cv2.GaussianBlur(a,(3,3),.55)
                        if rng.random()<.5:
                            a=cv2.resize(cv2.resize(a,(24,24),interpolation=cv2.INTER_AREA),(32,32),interpolation=cv2.INTER_LINEAR)
                    p=STRESS/"test"/f"{len(rows):04d}.png";Image.fromarray(a).save(p)
                    rows.append(dict(filename=p.name,sha256=v1.sha(p),n=n,text=v1.glyph(n),group=group,font=spec[0],font_index=spec[1],background=bg,size=size))
    assert len(rows)==576 and not {r["n"] for r in rows}&excluded
    dump(STRESS/"manifest.json",{"records":rows,"seed":SEED+301,"fonts":[v1.face_info(s) for s in fonts],"note":"New selected syllables and rendering degradation, previously used held-out font files."})
    print("STRESS FROZEN",v1.sha(STRESS/"manifest.json"),flush=True)
def save(m,opt,sch,gen,ep,history,provenance):
    d=ROOT/f"epoch-{ep:02d}";d.mkdir()
    np.savez_compressed(d/"weights.npz",**{k:v.detach().cpu().numpy() for k,v in m.state_dict().items()})
    torch.save(dict(epoch=ep,model=m.state_dict(),optimizer=opt.state_dict(),scheduler=sch.state_dict(),generator=gen.get_state(),torch_rng=torch.get_rng_state(),provenance=provenance),d/"resume.pt")
    dump(d/"checkpoint.json",{"epoch":ep,"weights_sha256":v1.sha(d/"weights.npz"),"resume_sha256":v1.sha(d/"resume.pt"),"provenance":provenance})
    dump(ROOT/"history.json",history)
def train():
    verify_inputs()
    stresssha=v1.sha(STRESS/"manifest.json")
    assert stresssha==Path("stress.sha").read_text().split()[0]
    torch.manual_seed(SEED)
    x,y=v1.training_data()
    provenance={"train_pixel_sha256":hashlib.sha256(memoryview(x)).hexdigest(),"train_label_sha256":hashlib.sha256(memoryview(y)).hexdigest(),"stress_manifest_sha256":stresssha,"old_fresh":MANIFESTS,"epochs":EPOCHS,"seed":SEED,"training_examples":len(x),"architecture":"V2 spatial 8x8, additional medial head"}
    prev=json.loads((V1/"training_provenance.json").read_text(encoding="utf-8"))
    for k in ("train_pixel_sha256","train_label_sha256"):assert provenance[k]==prev[k],k
    dump(ROOT/"provenance.json",provenance)
    xt=torch.from_numpy(x);yt=torch.from_numpy(y)
    gen=torch.Generator().manual_seed(SEED)
    m=SpatialModel().to(memory_format=torch.channels_last)
    opt=torch.optim.AdamW(m.parameters(),lr=.002,weight_decay=.0001,foreach=False)
    sch=torch.optim.lr_scheduler.CosineAnnealingLR(opt,T_max=EPOCHS,eta_min=.00025)
    history=[]
    for ep in range(1,EPOCHS+1):
        m.train();start=time.perf_counter();correct=0;parts=[0,0,0];total=0.
        for step,ids in enumerate(torch.randperm(len(x),generator=gen).split(BATCH),1):
            xb=xt[ids].float().div_(255.).contiguous(memory_format=torch.channels_last);yb=yt[ids]
            opt.zero_grad(set_to_none=True);out=m(xb)
            loss=sum(nn.functional.cross_entropy(z,yb[:,i]) for i,z in enumerate(out))
            loss.backward();opt.step()
            pred=torch.stack([z.argmax(1) for z in out],1)
            correct+=int((pred==yb).all(1).sum())
            for i in range(3):parts[i]+=int((pred[:,i]==yb[:,i]).sum())
            total+=float(loss.detach())*len(xb)
            if step==1 or step%64==0:print("V2 BATCH",ep,step,round(time.perf_counter()-start,2),flush=True)
        sch.step()
        entry={"epoch":ep,"exact":correct/len(x),"component":[p/len(x) for p in parts],"loss":total/len(x),"seconds":time.perf_counter()-start}
        history.append(entry);save(m,opt,sch,gen,ep,history,provenance)
        print("V2 EPOCH",json.dumps(entry),flush=True)
    m=m.to(memory_format=torch.contiguous_format).eval()
    torch.onnx.export(m,torch.zeros((1,2,32,32)),str(ROOT/"jamo_cnn_v2.onnx"),input_names=["pixels"],output_names=["initial","medial","final"],dynamic_axes={"pixels":{0:"batch"},"initial":{0:"batch"},"medial":{0:"batch"},"final":{0:"batch"}},opset_version=17)
    dump(ROOT/"training_complete.json",{"epochs":EPOCHS,"parameters":sum(p.numel() for p in m.parameters()),"onnx_sha256":v1.sha(ROOT/"jamo_cnn_v2.onnx"),"onnx_bytes":(ROOT/"jamo_cnn_v2.onnx").stat().st_size})
    print("V2 TRAINED",(ROOT/"training_complete.json").read_text(),flush=True)

def evaluate():
    verify_inputs()
    assert v1.sha(STRESS/"manifest.json")==Path("stress.sha").read_text().split()[0]
    report=json.loads(Path("v1-eval/jamo-fresh/paired-report.json").read_text(encoding="utf-8"))
    assert report["old_manifest"]==MANIFESTS["old"] and report["fresh_manifest"]==MANIFESTS["fresh"]
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    session=ort.InferenceSession(str(ROOT/"jamo_cnn_v2.onnx"),sess_options=opts,providers=["CPUExecutionProvider"])
    prev=ort.InferenceSession(str(V1/"jamo_cnn.onnx"),sess_options=opts,providers=["CPUExecutionProvider"])
    m=SpatialModel().eval()
    with np.load(ROOT/"epoch-10"/"weights.npz",allow_pickle=False) as z:m.load_state_dict({k:torch.from_numpy(z[k].copy()) for k in z.files})
    output={}
    for name,p,prior in (("old",OLD,report["old_rows"]),("fresh",FRESH,report["fresh_rows"]),("stress",STRESS,None)):
        manifest=json.loads((p/"manifest.json").read_text(encoding="utf-8"));rows=manifest["records"]
        assert len(rows)==576 and all(v1.sha(p/"test"/r["filename"])==r["sha256"] for r in rows)
        x=np.stack([v1.features(np.array(Image.open(p/"test"/r["filename"]).convert("L"))) for r in rows]).astype(np.float32)/255.
        z=session.run(None,{"pixels":x})
        with torch.no_grad():expected=[v.numpy() for v in m(torch.from_numpy(x[:32]))]
        diff=max(float(np.max(abs(a[:32]-b))) for a,b in zip(z,expected));assert diff<1e-4,diff
        def preds(logits):
            ps=[]
            for a in logits:
                b=np.exp(a-a.max(1,keepdims=True));ps.append(b/b.sum(1,keepdims=True))
            return np.stack([a.argmax(1) for a in ps],1),np.stack([a.max(1) for a in ps],1)
        ids,conf=preds(z);pids,pconf=preds(prev.run(None,{"pixels":x}))
        if prior is None:
            baselines.ROOT=p
            with ThreadPoolExecutor(max_workers=4) as pool:prior=list(pool.map(baselines.analyze,rows))
            prior=[{**r,"tesseract":r["methods"]["raw"]["text"],"opening":r["methods"]["opening"]["text"],"stroke":r["methods"]["stroke"]["text"]} for r in prior]
        result=[]
        for i,(r,q) in enumerate(zip(rows,prior)):
            assert r["filename"]==q["filename"] and r["sha256"]==q["sha256"] and r["text"]==q["text"]
            old=v1.glyph(v1.decode(*map(int,pids[i])));new=v1.glyph(v1.decode(*map(int,ids[i])))
            if name!="stress":assert old==q["cnn"]
            stroke=q["stroke"]
            # Conservative agreement with another OCR view; no GT substitution.
            accept=min(conf[i])>=.98 and new==q["opening"] and len(stroke)==1 and 0xac00<=ord(stroke)<=0xd7a3
            result.append({**r,"v1":old,"v2":new,"raw":q["tesseract"],"opening":q["opening"],"stroke":stroke,"guarded":new if accept else stroke,"accepted":bool(accept),"confidence":conf[i].tolist(),"component_pred":ids[i].tolist(),"component_correct":[int(a)==b for a,b in zip(ids[i],v1.encode(r["n"]))]})
        def aggregate(rs):
            out={"count":len(rs)}
            for k in ("v1","v2","raw","opening","stroke","guarded"):out[k]=sum(r[k]==r["text"] for r in rs)
            out["component_correct"]=[sum(r["component_correct"][i] for r in rs) for i in range(3)]
            out["v2_vs_v1"]={"improve":sum(r["v2"]==r["text"] and r["v1"]!=r["text"] for r in rs),"worse":sum(r["v2"]!=r["text"] and r["v1"]==r["text"] for r in rs)}
            out["guarded_vs_stroke"]={"accepted":sum(r["accepted"] for r in rs),"improve":sum(r["guarded"]==r["text"] and r["stroke"]!=r["text"] for r in rs),"worse":sum(r["guarded"]!=r["text"] and r["stroke"]==r["text"] for r in rs)}
            out["medial_confusions"]=[[a,b,c] for (a,b),c in Counter((v1.encode(r["n"])[1],r["component_pred"][1]) for r in rs if not r["component_correct"][1]).most_common(10)]
            return out
        groups={"all":result,"flat":[r for r in result if not r["background"]],"texture":[r for r in result if r["background"]]}
        for g in sorted({r["group"] for r in result}):groups[g]=[r for r in result if r["group"]==g]
        output[name]={"onnx_parity_max_abs":diff,"summary":{k:aggregate(v) for k,v in groups.items()},"rows":result}
        dump(ROOT/"report.json",output)
        print("V2 EVAL",name,json.dumps(output[name]["summary"],ensure_ascii=False),flush=True)

def smoke():
    m=SpatialModel().to(memory_format=torch.channels_last)
    x=torch.rand((BATCH,2,32,32)).contiguous(memory_format=torch.channels_last)
    y=torch.stack([torch.randint(k,(BATCH,)) for k in (19,21,28)],1)
    opt=torch.optim.AdamW(m.parameters(),lr=.002,foreach=False)
    assert sum(p.numel() for p in m.parameters())<400000
    for i in range(4):
        opt.zero_grad(set_to_none=True);out=m(x)
        assert [tuple(z.shape) for z in out]==[(BATCH,19),(BATCH,21),(BATCH,28)]
        loss=sum(nn.functional.cross_entropy(z,y[:,j]) for j,z in enumerate(out))
        loss.backward();opt.step();assert torch.isfinite(loss)
        print("V2 SMOKE",i+1,flush=True)
if __name__=="__main__":
    torch.set_num_threads(2);torch.set_num_interop_threads(1);cv2.setNumThreads(1)
    {"smoke":smoke,"freeze":freeze,"train":train,"evaluate":evaluate}[sys.argv[1]]()
