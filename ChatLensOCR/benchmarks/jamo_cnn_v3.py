"""V3: same V2 architecture, doubled synthetic training set with small-glyph
and degradation augmentation. No private data; no product changes.
Comparisons isolate the combined data-volume/augmentation change, not either alone.
"""
import sys,os,json,time,hashlib
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import cv2,numpy as np,torch,onnxruntime as ort
from torch import nn
from PIL import Image
import jamo_cnn_v1 as v1
import jamo_cnn_v2 as v2
import jamo_baselines_v1 as baselines

ROOT=Path("v3-lab")
OLD=Path("old")
FRESH=Path("fresh")
STRESS=Path("stress-v2")
NOVEL=ROOT/"novel"
PREV=Path("v2")
PREV_REPORT=Path("v2-eval/report.json")
EPOCHS=10
BATCH=256
SEED=v1.SEED
MANIFESTS={"old":"9d1690e0d8de6ef5b7aff6486a184d290f40530a11f8caec290a249e92b9d969","fresh":"611b9598b6cd535d0251f0184f5f9e63fda16b5081ef8d7dd54fb894fdd44c40","stress":"c586f58d1952c4f6dff10ea8ed824ca6dc5ae82114ee996ebb52f7e79646406b"}
def dump(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding="utf-8")
def records(p):return json.loads((p/"manifest.json").read_text(encoding="utf-8"))["records"]
def verify():
    for name,p in (("old",OLD),("fresh",FRESH),("stress",STRESS)):
        assert v1.sha(p/"manifest.json")==MANIFESTS[name],name
        rs=records(p);assert len(rs)==576
        assert all(v1.sha(p/"test"/r["filename"])==r["sha256"] for r in rs)
    assert v1.sha(PREV/"jamo_cnn_v2.onnx")=="4ae84dc2c4cedd092ac0c9f7b31d7d259e245a0e58213f429f9859e6f5adedd9"
    original=json.loads((OLD/"manifest.json").read_text(encoding="utf-8"))
    assert [v1.face_info(s) for s in v1.TRAIN]==original["fonts"]["train"]

def degrade(a,rng,heavy):
    # Preserve 32x32 cell and polarity. No labels are used to alter pixels.
    if rng.random()<.8:
        a=cv2.GaussianBlur(a,(3,3),float(rng.uniform(.25,.8 if heavy else .55)))
    if rng.random()<.7:
        n=int(rng.choice([22,24,26,28,30] if heavy else [26,28,30]))
        a=cv2.resize(cv2.resize(a,(n,n),interpolation=cv2.INTER_AREA),(32,32),interpolation=cv2.INTER_LINEAR)
    if rng.random()<.45:
        ok,b=cv2.imencode(".jpg",a,[cv2.IMWRITE_JPEG_QUALITY,int(rng.integers(45,86))]);assert ok
        a=cv2.imdecode(b,cv2.IMREAD_GRAYSCALE)
    if rng.random()<.4:
        gain=float(rng.uniform(.75,1.15));offset=float(rng.uniform(-12,18))
        a=np.clip(a.astype(np.float32)*gain+offset,0,255).astype(np.uint8)
    return a

def freeze():
    verify();ROOT.mkdir(exist_ok=False);(NOVEL/"test").mkdir(parents=True)
    rng=np.random.default_rng(SEED+401)
    exclude={r["n"] for p in (OLD,FRESH,STRESS) for r in records(p)}
    chars="마막만맏말맘맙맛망매맥맨맬맴맵맷맹머먹먼멋멍메멕멘멜멤멥멧멩모목몬몯몰몸몹못몽무묵문묻물묾뭄뭅뭇뭉뭐뭔뭘뮐뮤미믹민믿밀밈밉밋밍바사박삭반산받삳발살밤삼밥삽밧삿방상배새백색밴샌밸샐뱀샘뱁샙뱃샛뱅생버서벅석번선벋섣벌설범섬법섭벗섯벙성베세벡섹벤센벨셀벰셈벱셉벳셋벵셍보소복속본손볼솔봅솝봇솟봉송부수북숙분순불술붐숨붓숫붕숭비시빅식빈신빌실빔심빕십빗싯빙싱"
    ids=[ord(c)-0xac00 for c in dict.fromkeys(chars) if ord(c)-0xac00 not in exclude]
    common=list(map(int,rng.choice(ids,48,replace=False)))
    uniform=list(map(int,rng.choice([i for i in range(v1.N) if i not in exclude and i not in common],48,replace=False)))
    fonts=(("NanumBarunGothic.ttf",0),("UnBatang.ttf",0),("NotoSerifCJK-Regular.ttc",1))
    rows=[]
    for group,ns in (("common",common),("uniform",uniform)):
        for n in ns:
            for spec in fonts:
                for heavy in (False,True):
                    size=int(rng.choice([10,11,12,13,14,16]))
                    a=v1.render(n,spec,rng,heavy,size)
                    a=degrade(a,rng,heavy)
                    p=NOVEL/"test"/f"{len(rows):04d}.png";Image.fromarray(a).save(p)
                    rows.append(dict(filename=p.name,sha256=v1.sha(p),n=n,text=v1.glyph(n),group=group,font=spec[0],font_index=spec[1],background=heavy,size=size))
    assert len(rows)==576 and not {r["n"] for r in rows}&exclude
    dump(NOVEL/"manifest.json",{"records":rows,"fonts":[v1.face_info(x) for x in fonts],"seed":SEED+401,"note":"New syllable selection and renderings; reused held-out font files; both conditions degraded, background flag identifies heavier condition."})
    print("V3 FROZEN",v1.sha(NOVEL/"manifest.json"),flush=True)

def train():
    verify()
    frozen=v1.sha(NOVEL/"manifest.json");assert frozen==Path("novel.sha").read_text().split()[0]
    assert all(v1.sha(NOVEL/"test"/r["filename"])==r["sha256"] for r in records(NOVEL))
    torch.manual_seed(SEED)
    x,y=v1.training_data()
    h=hashlib.sha256(memoryview(x)).hexdigest();hy=hashlib.sha256(memoryview(y)).hexdigest()
    prev=json.loads((PREV/"provenance.json").read_text(encoding="utf-8"))
    assert h==prev["train_pixel_sha256"] and hy==prev["train_label_sha256"]
    xa=np.empty_like(x);ya=np.empty_like(y)
    rng=np.random.default_rng(SEED+402);at=0
    for n in range(v1.N):
        for spec in v1.TRAIN:
            for heavy in (False,True):
                size=int(rng.choice([10,11,12,13,14,16,18]))
                a=v1.render(n,spec,rng,heavy,size)
                xa[at]=v1.features(degrade(a,rng,heavy));ya[at]=v1.encode(n);at+=1
        if (n+1)%2000==0:print("V3 RENDERED",n+1,flush=True)
    assert at==len(xa)
    provenance={"original_pixel_sha256":h,"original_label_sha256":hy,"augmented_pixel_sha256":hashlib.sha256(memoryview(xa)).hexdigest(),"augmented_label_sha256":hashlib.sha256(memoryview(ya)).hexdigest(),"novel_manifest_sha256":frozen,"training_examples":len(x)+len(xa),"epochs":EPOCHS,"architecture":"identical V2 SpatialModel","seed":SEED}
    dump(ROOT/"provenance.json",provenance)
    x=np.concatenate((x,xa));y=np.concatenate((y,ya));del xa,ya
    xt=torch.from_numpy(x);yt=torch.from_numpy(y)
    gen=torch.Generator().manual_seed(SEED)
    m=v2.SpatialModel().to(memory_format=torch.channels_last)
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
            if step==1 or step%128==0:print("V3 BATCH",ep,step,round(time.perf_counter()-start,2),flush=True)
        sch.step()
        entry={"epoch":ep,"exact":correct/len(x),"component":[p/len(x) for p in parts],"loss":total/len(x),"seconds":time.perf_counter()-start}
        history.append(entry)
        # Retain only the most recent full state, atomic replacement.
        tmp=ROOT/"resume.tmp";torch.save(dict(epoch=ep,model=m.state_dict(),optimizer=opt.state_dict(),scheduler=sch.state_dict(),generator=gen.get_state(),torch_rng=torch.get_rng_state(),provenance=provenance),tmp);tmp.replace(ROOT/"resume.pt")
        dump(ROOT/"checkpoint.json",{"epoch":ep,"resume_sha256":v1.sha(ROOT/"resume.pt"),"provenance":provenance})
        dump(ROOT/"history.json",history);print("V3 EPOCH",json.dumps(entry),flush=True)
    m=m.to(memory_format=torch.contiguous_format).eval()
    np.savez_compressed(ROOT/"weights.npz",**{k:v.detach().cpu().numpy() for k,v in m.state_dict().items()})
    torch.onnx.export(m,torch.zeros((1,2,32,32)),str(ROOT/"jamo_cnn_v3.onnx"),input_names=["pixels"],output_names=["initial","medial","final"],dynamic_axes={"pixels":{0:"batch"},"initial":{0:"batch"},"medial":{0:"batch"},"final":{0:"batch"}},opset_version=17)
    dump(ROOT/"training_complete.json",{"epochs":EPOCHS,"parameters":sum(p.numel() for p in m.parameters()),"onnx_sha256":v1.sha(ROOT/"jamo_cnn_v3.onnx"),"onnx_bytes":(ROOT/"jamo_cnn_v3.onnx").stat().st_size,"weights_sha256":v1.sha(ROOT/"weights.npz")})
    print("V3 TRAINED",(ROOT/"training_complete.json").read_text(),flush=True)

def evaluate():
    verify();assert v1.sha(NOVEL/"manifest.json")==Path("novel.sha").read_text().split()[0]
    prior=json.loads(PREV_REPORT.read_text(encoding="utf-8"))
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    new=ort.InferenceSession(str(ROOT/"jamo_cnn_v3.onnx"),sess_options=opts,providers=["CPUExecutionProvider"])
    old=ort.InferenceSession(str(PREV/"jamo_cnn_v2.onnx"),sess_options=opts,providers=["CPUExecutionProvider"])
    m=v2.SpatialModel().eval()
    with np.load(ROOT/"weights.npz",allow_pickle=False) as z:m.load_state_dict({k:torch.from_numpy(z[k].copy()) for k in z.files})
    output={}
    for name,p in (("old",OLD),("fresh",FRESH),("stress",STRESS),("novel",NOVEL)):
        rs=records(p);assert len(rs)==576 and all(v1.sha(p/"test"/r["filename"])==r["sha256"] for r in rs)
        x=np.stack([v1.features(np.array(Image.open(p/"test"/r["filename"]).convert("L"))) for r in rs]).astype(np.float32)/255.
        z=new.run(None,{"pixels":x})
        with torch.no_grad():expected=[a.numpy() for a in m(torch.from_numpy(x[:32]))]
        diff=max(float(np.max(abs(a[:32]-b))) for a,b in zip(z,expected));assert diff<1e-4,diff
        def pred(logits):
            ps=[]
            for a in logits:
                b=np.exp(a-a.max(1,keepdims=True));ps.append(b/b.sum(1,keepdims=True))
            return np.stack([a.argmax(1) for a in ps],1),np.stack([a.max(1) for a in ps],1)
        ids,conf=pred(z);pids,pc=pred(old.run(None,{"pixels":x}))
        if name=="novel":
            baselines.ROOT=p
            with ThreadPoolExecutor(max_workers=4) as pool:base=list(pool.map(baselines.analyze,rs))
            base=[{**r,"raw":r["methods"]["raw"]["text"],"opening":r["methods"]["opening"]["text"],"stroke":r["methods"]["stroke"]["text"]} for r in base]
        else:base=prior[name]["rows"]
        assert len(base)==len(rs)
        out=[]
        for i,(r,q) in enumerate(zip(rs,base)):
            assert r["filename"]==q["filename"] and r["sha256"]==q["sha256"] and r["text"]==q["text"]
            v2char=v1.glyph(v1.decode(*map(int,pids[i])));v3char=v1.glyph(v1.decode(*map(int,ids[i])))
            if name!="novel":assert v2char==q["v2"]
            stroke=q["stroke"]
            accept=min(conf[i])>=.98 and v3char==q["opening"] and len(stroke)==1 and 0xac00<=ord(stroke)<=0xd7a3
            out.append({**r,"v2":v2char,"v3":v3char,"raw":q["raw"],"opening":q["opening"],"stroke":stroke,"guarded":v3char if accept else stroke,"accepted":bool(accept),"confidence":conf[i].tolist(),"component_pred":ids[i].tolist(),"component_correct":[int(a)==b for a,b in zip(ids[i],v1.encode(r["n"]))]})
        def agg(rows):
            result={"count":len(rows)}
            for k in ("v2","v3","raw","opening","stroke","guarded"):result[k]=sum(r[k]==r["text"] for r in rows)
            result["component_correct"]=[sum(r["component_correct"][i] for r in rows) for i in range(3)]
            result["v3_vs_v2"]={"improve":sum(r["v3"]==r["text"] and r["v2"]!=r["text"] for r in rows),"worse":sum(r["v3"]!=r["text"] and r["v2"]==r["text"] for r in rows)}
            result["guarded_vs_stroke"]={"accepted":sum(r["accepted"] for r in rows),"improve":sum(r["guarded"]==r["text"] and r["stroke"]!=r["text"] for r in rows),"worse":sum(r["guarded"]!=r["text"] and r["stroke"]==r["text"] for r in rows)}
            return result
        groups={"all":out,"flat":[r for r in out if not r["background"]],"texture":[r for r in out if r["background"]]}
        for g in sorted({r["group"] for r in out}):groups[g]=[r for r in out if r["group"]==g]
        output[name]={"onnx_parity_max_abs":diff,"summary":{k:agg(v) for k,v in groups.items()},"rows":out}
        dump(ROOT/"report.json",output);print("V3 EVAL",name,json.dumps(output[name]["summary"],ensure_ascii=False),flush=True)
if __name__=="__main__":
    torch.set_num_threads(2);torch.set_num_interop_threads(1);cv2.setNumThreads(1)
    {"smoke":v2.smoke,"freeze":freeze,"train":train,"evaluate":evaluate}[sys.argv[1]]()
