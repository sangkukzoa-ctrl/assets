"""Bridge from isolated Hangul classifier to actual line OCR.
Synthetic full lines; oracle glyph rectangles for diagnosis only.
Automatic correction uses Tesseract native text and makebox coordinates,
an independent OCR view and V2 glyph predictions. No GT in selection.
No private inputs or production code modifications.
"""
import os,sys,json,time,tempfile,subprocess,io
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import numpy as np,cv2,onnxruntime as ort
from PIL import Image,ImageDraw,ImageFont
import jamo_cnn_v1 as j
import jamo_baselines_v1 as b
ROOT=Path("line-lab")
MODEL=Path("v2/jamo_cnn_v2.onnx")
MODEL_SHA="4ae84dc2c4cedd092ac0c9f7b31d7d259e245a0e58213f429f9859e6f5adedd9"
FONTS=(("NanumBarunGothic.ttf",0),("UnBatang.ttf",0),("NotoSerifCJK-Regular.ttc",1))
TEXTS=(("hangul","준비가 끝나면 동쪽 입구에서 만나요"),("hangul","오늘 모은 은빛 조각을 창고에 넣었어요"),("mixed","[19:42] <달빛봄> A-17 좌표 X: 24.8 확인!"),("mixed","[20:03] <은하린> HP 45% 회복 완료. Lv ??"))
SEED=j.SEED+501
def dump(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding="utf-8")
def hangul(c):return len(c)==1 and 0xac00<=ord(c)<=0xd7a3
def compact(t):return "".join(t.split())
def norm(t):return " ".join(t.split())
def edit(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        cur=[i]
        for k,y in enumerate(b,1):cur.append(min(cur[-1]+1,prev[k]+1,prev[k-1]+(x!=y)))
        prev=cur
    return prev[-1]
def freeze():
    assert j.sha(MODEL)==MODEL_SHA
    ROOT.mkdir(exist_ok=False);(ROOT/"images").mkdir()
    rng=np.random.default_rng(SEED);rows=[]
    for spec in FONTS:
      for size in (12,16):
       for bg in ("flat","texture","jpeg"):
        for kind,text in TEXTS:
            font=j.face(spec,size);w=int(np.ceil(font.getlength(text)))+40;h=48
            yy,xx=np.indices((h,w),dtype=np.float32);lum=np.full((h,w),27.,np.float32)
            if bg!="flat":
                lum+=85*np.exp(-((xx-float(rng.uniform(w*.25,w*.75)))/45.)**2)
                lum+=38*(np.sin(xx*.15+yy*.22+float(rng.uniform(0,6.28)))+1)
            lum+=rng.normal(0,2 if bg=="flat" else 5,(h,w))
            im=Image.fromarray(np.clip(lum,0,210).astype(np.uint8));d=ImageDraw.Draw(im)
            l,t,r,bot=d.textbbox((0,0),text,font=font)
            x,y=20, (h-(bot-t))//2-t
            d.text((x,y),text,font=font,fill=243,stroke_width=1,stroke_fill=12)
            boxes=[]
            for i,c in enumerate(text):
                if c.isspace():continue
                off=float(font.getlength(text[:i]))
                q=d.textbbox((x+off,y),c,font=font,stroke_width=0)
                boxes.append({"i":i,"text":c,"box":[float(v) for v in q]})
            a=np.asarray(im)
            if bg=="jpeg":
                ok,data=cv2.imencode(".jpg",a,[cv2.IMWRITE_JPEG_QUALITY,60]);assert ok
                a=cv2.imdecode(data,cv2.IMREAD_GRAYSCALE)
            p=ROOT/"images"/f"{len(rows):03d}.png";Image.fromarray(a).save(p)
            rows.append({"filename":p.name,"sha256":j.sha(p),"text":text,"boxes":boxes,"font":spec[0],"font_index":spec[1],"size":size,"background":bg,"kind":kind})
    assert len(rows)==72
    dump(ROOT/"manifest.json",{"records":rows,"seed":SEED,"font_provenance":[j.face_info(s) for s in FONTS],"note":"Synthetic single full lines with naturally rendered text; renderer boxes used only for scoring and oracle diagnostic."})
    print("LINE FROZEN",j.sha(ROOT/"manifest.json"),flush=True)
def prepare(a,method):
    # Same two preprocessing ideas as isolated baselines, but whole line.
    return b.prepare(a,method)
def read(a,method):
    g=prepare(a,method);h,w=g.shape
    up=Image.fromarray(g).resize((w*3,h*3),Image.Resampling.LANCZOS)
    canvas=Image.new("L",(up.width+40,up.height+40),255);canvas.paste(up,(20,20))
    with tempfile.TemporaryDirectory() as td:
        p=Path(td);canvas.save(p/"in.png");target=p/"out"
        env=os.environ.copy();env["OMP_THREAD_LIMIT"]="1"
        r=subprocess.run(["tesseract",str(p/"in.png"),str(target),"-l","kor+eng","--psm","7","txt","makebox"],env=env,capture_output=True,timeout=30)
        if r.returncode:raise RuntimeError(r.stderr.decode("utf-8","replace")[:200])
        text=target.with_suffix(".txt").read_text(encoding="utf-8-sig").strip()
        raw=target.with_suffix(".box").read_text(encoding="utf-8-sig")
    boxes=[]
    for line in raw.splitlines():
        f=line.rsplit(" ",5)
        if len(f)!=6:continue
        c=f[0]
        try:x0,y0,x1,y1,page=map(int,f[1:])
        except ValueError:continue
        box=[(x0-20)/3,(canvas.height-y1-20)/3,(x1-20)/3,(canvas.height-y0-20)/3]
        if x1>x0 and y1>y0:boxes.append({"text":c,"box":box})
    valid=len(text.splitlines())<=1 and all(len(q["text"])==1 for q in boxes) and compact(text)=="".join(q["text"] for q in boxes)
    valid=valid and all(boxes[i]["box"][0]>=boxes[i-1]["box"][0]-1 for i in range(1,len(boxes)))
    return {"text":text,"boxes":boxes,"valid":valid}
def crop(a,box,jitter=0):
    # Native-size isolated rectangle. Never infer missing glyphs from labels.
    h,w=a.shape
    x0,y0,x1,y1=box
    if not (4<=x1-x0<=26 and 5<=y1-y0<=26):return None
    l=int(np.floor(x0))-1+jitter;r=int(np.ceil(x1))+1+jitter
    t=int(np.floor(y0))-1;b=int(np.ceil(y1))+1
    if l<0 or t<0 or r>w or b>h or r-l>32 or b-t>32:return None
    q=a[t:b,l:r]
    if q.size==0:return None
    edges=np.concatenate([q[0],q[-1],q[:,0],q[:,-1]])
    out=np.full((32,32),int(np.median(edges)),np.uint8)
    yy=(32-q.shape[0])//2;xx=(32-q.shape[1])//2
    out[yy:yy+q.shape[0],xx:xx+q.shape[1]]=q
    return out
def predict(session,cells):
    if not cells:return []
    x=np.stack([j.features(a) for a in cells]).astype(np.float32)/255.
    probs=[]
    for z in session.run(None,{"pixels":x}):
        p=np.exp(z-z.max(1,keepdims=True));probs.append(p/p.sum(1,keepdims=True))
    ids=np.stack([p.argmax(1) for p in probs],1)
    conf=np.stack([p.max(1) for p in probs],1)
    return [(j.glyph(j.decode(*map(int,n))),float(min(c))) for n,c in zip(ids,conf)]
def protected_alignment(base,alt):
    # Exact compact length and non-Hangul identity, not fuzzy alignment.
    a=compact(base);b=compact(alt)
    return len(a)==len(b) and all((hangul(x) and hangul(y)) or x==y for x,y in zip(a,b))
def select(base,alt,proposals):
    if not base["valid"] or not protected_alignment(base["text"],alt["text"]):return base["text"],[]
    out=list(base["text"]);indices=[i for i,c in enumerate(out) if not c.isspace()]
    other=compact(alt["text"]);changes=[]
    if len(indices)!=len(base["boxes"]):return base["text"],[]
    for k,(p,q) in proposals.items():
        c,conf=p;d,conf2=q
        i=indices[k]
        if hangul(out[i]) and c==d==other[k] and min(conf,conf2)>=.98 and c!=out[i]:
            changes.append({"index":i,"before":out[i],"after":c,"confidence":min(conf,conf2)})
            out[i]=c
    return "".join(out),changes
def geometry_match(a,b):
    x0,y0,x1,y1=a;u0,v0,u1,v1=b
    iw=max(0,min(x1,u1)-max(x0,u0));ih=max(0,min(y1,v1)-max(y0,v0))
    return iw*ih/max(1,min((x1-x0)*(y1-y0),(u1-u0)*(v1-v0)))
def evaluate():
    assert j.sha(MODEL)==MODEL_SHA
    frozen=j.sha(ROOT/"manifest.json");assert frozen==Path("line.sha").read_text().split()[0]
    rows=json.loads((ROOT/"manifest.json").read_text(encoding="utf-8"))["records"]
    assert len(rows)==72 and all(j.sha(ROOT/"images"/r["filename"])==r["sha256"] for r in rows)
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    sess=ort.InferenceSession(str(MODEL),sess_options=opts,providers=["CPUExecutionProvider"])
    results=[]
    for r in rows:
        a=np.array(Image.open(ROOT/"images"/r["filename"]).convert("L"))
        methods={k:read(a,k) for k in ("raw","opening","stroke")}
        base=methods["stroke"];alt=methods["opening"]
        proposals={};auto=[]
        if base["valid"]:
            for k,q in enumerate(base["boxes"]):
                if not hangul(q["text"]):continue
                cells=[crop(a,q["box"],0),crop(a,q["box"],1)]
                if any(c is None for c in cells):continue
                p= predict(sess,cells)
                proposals[k]=p
                auto.append({"k":k,"box":q["box"],"base":q["text"],"prediction":p[0][0],"confidence":p[0][1]})
        chosen,changes=select(base,alt,proposals)
        # Ground truth only enters after output is frozen.
        truth=[q for q in r["boxes"] if hangul(q["text"])]
        oracle=[]
        for q in truth:
            c=crop(a,q["box"])
            if c is None:continue
            p=predict(sess,[c])[0];oracle.append({"text":q["text"],"prediction":p[0],"confidence":p[1]})
        pairs=sorted([(geometry_match(u["box"],v["box"]),i,k) for i,u in enumerate(auto) for k,v in enumerate(truth) if geometry_match(u["box"],v["box"])>=.60],reverse=True)
        ui=set();vi=set();matched=[]
        for score,i,k in pairs:
            if i in ui or k in vi:continue
            ui.add(i);vi.add(k);matched.append({"truth":truth[k]["text"],"base":auto[i]["base"],"cnn":auto[i]["prediction"],"overlap":score})
        texts={k:v["text"] for k,v in methods.items()};texts["guarded"]=chosen
        err={k:edit(norm(r["text"]),norm(v)) for k,v in texts.items()}
        result={**r,"methods":methods,"chosen":chosen,"changes":changes,"errors":err,"truth_hangul":len(truth),"oracle":oracle,"automatic":auto,"matched":matched}
        results.append(result);print("LINE",r["filename"],r["background"],r["kind"],base["valid"],len(matched),err,flush=True)
        dump(ROOT/"partial.json",results)
    def agg(rs):
        out={"count":len(rs),"chars":sum(len(norm(r["text"])) for r in rs),"truth_hangul":sum(r["truth_hangul"] for r in rs),"valid_box_mapping":sum(r["methods"]["stroke"]["valid"] for r in rs),"oracle_count":sum(len(r["oracle"]) for r in rs),"oracle_exact":sum(q["text"]==q["prediction"] for r in rs for q in r["oracle"]),"matched_count":sum(len(r["matched"]) for r in rs),"matched_cnn_exact":sum(q["truth"]==q["cnn"] for r in rs for q in r["matched"]),"matched_baseline_exact":sum(q["truth"]==q["base"] for r in rs for q in r["matched"]),"changed_characters":sum(len(r["changes"]) for r in rs)}
        for k in ("raw","opening","stroke","guarded"):out[k]=sum(r["errors"][k] for r in rs)
        out["improved"]=sum(r["errors"]["guarded"]<r["errors"]["stroke"] for r in rs)
        out["worse"]=sum(r["errors"]["guarded"]>r["errors"]["stroke"] for r in rs)
        return out
    groups={"all":results}
    for k in ("background","kind"):
        for val in sorted({r[k] for r in results}):groups[val]=[r for r in results if r[k]==val]
    report={"manifest_sha256":frozen,"model_sha256":MODEL_SHA,"summary":{k:agg(rs) for k,rs in groups.items()},"rows":results}
    dump(ROOT/"report.json",report);print("LINE AUDIT",json.dumps(report["summary"],ensure_ascii=False),flush=True)
def selftest():
    assert protected_alignment("가 나!","다 라!")
    assert not protected_alignment("가 1","가 2")
    assert not protected_alignment("가 나","가나다")
    base={"valid":True,"text":"가 A","boxes":[{},{}]};alt={"text":"나 A"}
    assert select(base,alt,{0:[("나",.99),("나",.99)]})[0]=="나 A"
    assert select(base,alt,{0:[("나",.99),("다",.99)]})[0]=="가 A"
    assert select(base,alt,{0:[("나",.90),("나",.99)]})[0]=="가 A"
    assert select(dict(base,valid=False),alt,{0:[("나",.99),("나",.99)]})[0]=="가 A"
    assert crop(np.zeros((48,100),np.uint8),[10,10,22,25]).shape==(32,32)
    print("8 line bridge assertions PASS",flush=True)
if __name__=="__main__":
    cv2.setNumThreads(1);selftest()
    {"freeze":freeze,"evaluate":evaluate}[sys.argv[1]]()
