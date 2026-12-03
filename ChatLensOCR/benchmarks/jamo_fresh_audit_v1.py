"""New fixed independent font cohort and paired audit for resumed JamoCNN.
No private assets, no training from test labels, no threshold search.
"""
import hashlib,json,os,sys,time
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
import cv2
import onnxruntime as ort
import jamo_cnn_v1 as j
import jamo_baselines_v1 as b

FRESH=Path("jamo-fresh")
OLD=Path("jamo-lab")
FONTS=(("NanumMyeongjo.ttf",0),("UnGraphic.ttf",0),("NotoSansCJK-Bold.ttc",1))
def dump(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding="utf-8")
def fresh():
    FRESH.mkdir(exist_ok=False);(FRESH/"test").mkdir()
    old=json.loads((OLD/"manifest.json").read_text(encoding="utf-8"))
    assert j.sha(OLD/"manifest.json")==j.FROZEN_MANIFEST
    faces=[j.face_info(x) for x in FONTS]
    assert not {x["sha256"] for x in faces}&{x["sha256"] for k in ("train","test") for x in old["fonts"][k]}
    excluded={r["n"] for r in old["records"]}
    rng=np.random.default_rng(j.SEED+171)
    common=list(dict.fromkeys("가각간갇갈감갑갓강개객갠갤갬갭갯갱걔거걱건걷걸검겁것겅게겐겔겜격견결겸경계고곡곤곧곤곰공과관괄광괴굉교구국군굳굴굶굽궁권궐귀규균그극근글금급긋긍기긴길김깁깃깅까깍깐깔깜깝깡깨깬깸깽꺼껀껄껌껍껏껑꼬꼭꼰꼴꼼꼽꽁꾸꾼꿀꿈꿉꿍끄끈끌끔끕끼낀낄낌나낙난날남납낫낭내낸낼냄냥너넌널넘넙넛넝노녹논놀놈놉농누눌눈눔눕눙"))
    common=[ord(x)-0xac00 for x in common if ord(x)-0xac00 not in excluded]
    chosen=list(map(int,rng.choice(common,48,replace=False)))
    available=[x for x in range(j.N) if x not in excluded and x not in chosen]
    uniform=list(map(int,rng.choice(available,48,replace=False)))
    rows=[]
    for group,ids in (("common",chosen),("uniform",uniform)):
        for n in ids:
            for spec in FONTS:
                for texture in (False,True):
                    size=int(rng.choice([12,14,16,18]))
                    a=j.render(n,spec,rng,texture,size)
                    p=FRESH/"test"/f"{len(rows):04d}.png";Image.fromarray(a).save(p)
                    rows.append(dict(filename=p.name,sha256=j.sha(p),n=n,text=j.glyph(n),group=group,font=spec[0],font_index=spec[1],background=texture,size=size))
    assert len(rows)==576 and not {r["n"] for r in rows}&excluded
    dump(FRESH/"manifest.json",{"records":rows,"fonts":faces,"seed":j.SEED+171,"source_manifest_sha256":j.FROZEN_MANIFEST})
    print("FRESH FROZEN",j.sha(FRESH/"manifest.json"),flush=True)
def audit():
    old=json.loads((OLD/"report.json").read_text(encoding="utf-8"))
    pilot=json.loads((Path("pilot-eval")/"report.json").read_text(encoding="utf-8"))
    baseline=json.loads((Path("stronger")/"report.json").read_text(encoding="utf-8"))
    assert old["manifest_sha256"]==pilot["manifest_sha256"]==baseline["provenance"]["manifest_sha256"]==j.FROZEN_MANIFEST
    assert old["tesseract_kor_sha256"]==pilot["tesseract_kor_sha256"]==baseline["provenance"]["kor_sha256"]
    assert len(old["rows"])==len(pilot["rows"])==len(baseline["rows"])==576
    pairs=[]
    for r,p,q in zip(old["rows"],pilot["rows"],baseline["rows"]):
        assert r["filename"]==p["filename"]==q["filename"] and r["sha256"]==p["sha256"]==q["sha256"] and r["text"]==p["text"]==q["text"]
        assert r["tesseract"]==p["tesseract"]==q["methods"]["raw"]["text"]
        pairs.append({**r,"pilot":p["cnn"],"opening":q["methods"]["opening"]["text"],"stroke":q["methods"]["stroke"]["text"]})
    manifest=FRESH/"manifest.json";frozen=j.sha(manifest)
    assert frozen==Path("fresh-manifest.sha").read_text().split()[0]
    data=json.loads(manifest.read_text(encoding="utf-8"));rows=data["records"]
    assert len(rows)==576 and all(j.sha(FRESH/"test"/r["filename"])==r["sha256"] for r in rows)
    x=np.stack([j.features(np.array(Image.open(FRESH/"test"/r["filename"]).convert("L"))) for r in rows]).astype(np.float32)/255
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    sess=ort.InferenceSession(str(OLD/"jamo_cnn.onnx"),sess_options=opts,providers=["CPUExecutionProvider"])
    pilot_sess=ort.InferenceSession(str(Path("pilot")/"jamo_cnn.onnx"),sess_options=opts,providers=["CPUExecutionProvider"])
    def predict(session):
        probs=[]
        for a in session.run(None,{"pixels":x}):
            z=np.exp(a-a.max(1,keepdims=True));probs.append(z/z.sum(1,keepdims=True))
        ids=np.stack([p.argmax(1) for p in probs],1);conf=np.stack([p.max(1) for p in probs],1)
        return ids,conf
    ids,conf=predict(sess);pids,pconf=predict(pilot_sess)
    b.ROOT=FRESH;cv2.setNumThreads(1)
    with ThreadPoolExecutor(max_workers=4) as pool:base=list(pool.map(b.analyze,rows))
    freshrows=[]
    for i,r in enumerate(base):
        cnn=j.glyph(j.decode(*map(int,ids[i])));p=j.glyph(j.decode(*map(int,pids[i])))
        raw=r["methods"]["raw"]["text"]
        accept=min(conf[i])>=.98 and len(raw)==1 and 0xac00<=ord(raw)<=0xd7a3
        freshrows.append({**r,"cnn":cnn,"pilot":p,"tesseract":raw,"opening":r["methods"]["opening"]["text"],"stroke":r["methods"]["stroke"]["text"],"guarded":cnn if accept else raw,"accepted":bool(accept),"component_pred":ids[i].tolist(),"confidence":conf[i].tolist(),"component_correct":[int(a)==b for a,b in zip(ids[i],j.encode(r["n"]))]})
    def aggregate(rs):
        n=len(rs);out={"count":n}
        for k in ("pilot","cnn","tesseract","opening","stroke","guarded"):
            out[k]=sum(r[k]==r["text"] for r in rs)
        out["component_correct"]=[sum(r["component_correct"][i] for r in rs) for i in range(3)]
        out["cnn_vs_stroke"]={"improve":sum(r["cnn"]==r["text"] and r["stroke"]!=r["text"] for r in rs),"worse":sum(r["cnn"]!=r["text"] and r["stroke"]==r["text"] for r in rs)}
        out["guarded_vs_raw"]={"accepted":sum(r["accepted"] for r in rs),"improve":sum(r["guarded"]==r["text"] and r["tesseract"]!=r["text"] for r in rs),"worse":sum(r["guarded"]!=r["text"] and r["tesseract"]==r["text"] for r in rs)}
        out["confusion_top10"]=[]
        for i in range(3):
            cnt=Counter((j.encode(r["n"])[i],r["component_pred"][i]) for r in rs if not r["component_correct"][i])
            out["confusion_top10"].append([[a,b,c] for (a,b),c in cnt.most_common(10)])
        return out
    def groups(rs):
        sets={"all":rs,"flat":[r for r in rs if not r["background"]],"texture":[r for r in rs if r["background"]]}
        for g in sorted({r["group"] for r in rs}):sets[g]=[r for r in rs if r["group"]==g]
        return {k:aggregate(v) for k,v in sets.items()}
    report={"old_manifest":j.FROZEN_MANIFEST,"fresh_manifest":frozen,"model_sha256":j.sha(OLD/"jamo_cnn.onnx"),"pilot_sha256":j.sha(Path("pilot")/"jamo_cnn.onnx"),"summary":{"previous":groups(pairs),"fresh":groups(freshrows)},"old_rows":pairs,"fresh_rows":freshrows}
    assert j.sha(manifest)==frozen
    dump(FRESH/"paired-report.json",report)
    print("PAIRED",json.dumps(report["summary"],ensure_ascii=False),flush=True)
if __name__=="__main__":
    {"freeze":fresh,"audit":audit}[sys.argv[1]]()
