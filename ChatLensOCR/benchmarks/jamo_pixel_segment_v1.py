"""Independent pixel segmentation of Korean single-line images.
No text, known character count, renderer boxes or OCR coordinates used in detector.
All-Hangul transcription diagnostic only; mixed lines geometry audit, never replacement.
"""
import sys,json,math
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np,cv2,onnxruntime as ort
from PIL import Image
import jamo_cnn_v1 as j
import jamo_line_bridge_v1 as line
import jamo_baselines_v1 as b
ROOT=Path("pixel-lab")
NEW=ROOT/"fresh"
MODEL=Path("v3/jamo_cnn_v3.onnx")
MODEL_SHA="9573c07c3370f889e8a735f6fb81743f6bf6c36f33278f5e2c1b32795993a69d"
OLD_SHA="4fb1c2a454e84554ee19589e4f14c6015254ced7a87e412e823f94031ace0631"
def dump(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding="utf-8")
def read_manifest(p,sha):
    assert j.sha(p/"manifest.json")==sha
    rs=json.loads((p/"manifest.json").read_text(encoding="utf-8"))["records"]
    assert len(rs)==72 and all(j.sha(p/"images"/r["filename"])==r["sha256"] for r in rs)
    return rs
def freeze():
    assert j.sha(MODEL)==MODEL_SHA
    ROOT.mkdir(exist_ok=False)
    line.ROOT=NEW;line.MODEL=MODEL;line.MODEL_SHA=MODEL_SHA
    line.SEED=j.SEED+701
    line.FONTS=(("NanumMyeongjo.ttf",0),("UnBatang.ttf",0),("NotoSansCJK-Bold.ttc",1))
    line.TEXTS=(("hangul","지금부터 차례대로 들어오시면 됩니다"),("hangul","동굴 안쪽에서 푸른 돌을 발견했어요"),("mixed","[07:21] <가을비> C-9 좌표 Y: 8.6 이동!"),("mixed","[08:54] <새벽별> GP 35% 남음. Lv ??"))
    line.freeze()
    print("PIXEL FROZEN",j.sha(NEW/"manifest.json"),flush=True)

def detect(a):
    """Return ordered boxes + gap evidence, or abstain. Fixed morphology and DP.
    The only input is the grayscale image. No classifier confidence in segmentation.
    """
    a=np.asarray(a)
    if a.ndim!=2 or a.dtype!=np.uint8 or not (10<=a.shape[0]<=96 and 12<=a.shape[1]<=2048):
        return [],{"reason":"unsupported_shape"}
    h,w=a.shape
    op=255-b.prepare(a,"opening")
    st=255-b.prepare(a,"stroke")
    signal=np.minimum(op,st).astype(np.float32)
    peak=float(np.quantile(signal,.985))
    if peak<55:return [],{"reason":"low_contrast","peak":peak}
    threshold=max(42.,peak*.30)
    mask=signal>=threshold
    # Dominant compact line band, not fixed vertical location.
    counts=mask.sum(1)
    active=counts>=max(2,int(np.max(counts)*.16))
    runs=[];start=None
    for y,v in enumerate(np.r_[active,False]):
        if v and start is None:start=y
        if not v and start is not None:runs.append((start,y));start=None
    if not runs:return [],{"reason":"no_row"}
    merged=[]
    for l,r in runs:
        if merged and l-merged[-1][1]<=2:merged[-1]=(merged[-1][0],r)
        else:merged.append((l,r))
    t,bot=max(merged,key=lambda q:int(counts[q[0]:q[1]].sum()))
    H=bot-t
    if not 6<=H<=26:return [],{"reason":"row_height","height":H}
    if counts[t:bot].sum()<.65*max(1,counts.sum()):
        return [],{"reason":"ambiguous_row","height":H}
    ink=mask[t:bot].sum(0).astype(np.float32)
    on=np.flatnonzero(ink>=1)
    if not len(on):return [],{"reason":"no_columns"}
    L=max(0,int(on[0])-1);R=min(w,int(on[-1])+2)
    # Hangul advance is usually similar to its ink height.
    # DP chooses boundaries from pixels, with explicit blank gaps.
    nominal=max(7.,H*1.08)
    minw=max(5,int(round(nominal*.63)));maxw=min(26,int(round(nominal*1.50)))
    prefix=np.r_[0.,np.cumsum(ink)]
    D=np.full(R+1,np.inf);D[L]=0.;back={}
    for x in range(L,R):
        if not np.isfinite(D[x]):continue
        # Only near-empty columns can be skipped; permit spaces without guessing text.
        if ink[x]<=1:
            cost=D[x]+.025+.18*float(ink[x])
            if cost<D[x+1]:D[x+1]=cost;back[x+1]=(x,"gap")
        for k in range(minw,maxw+1):
            z=x+k
            if z>R:break
            total=float(prefix[z]-prefix[x]);active_cols=int(np.count_nonzero(ink[x:z]))
            if total<max(5,H*.65) or active_cols<max(3,int(k*.40)):continue
            # Avoid splitting a stroke: penalize ink immediately across the cut.
            cut=float(min(ink[z-1],ink[z]))/H if z<R else 0.
            left=float(min(ink[x-1],ink[x]))/H if x>L else 0.
            size_cost=1.8*((k-nominal)/nominal)**2
            cost=D[x]+.20+size_cost+1.5*cut+.35*left
            if cost<D[z]:D[z]=cost;back[z]=(x,"glyph")
    if not np.isfinite(D[R]):return [],{"reason":"no_path","height":H}
    boxes=[];z=R
    while z>L:
        x,kind=back[z]
        if kind=="glyph":
            ys,xs=np.nonzero(mask[t:bot,x:z])
            if len(xs):
                # Keep DP horizontal extent but trim to actual vertical ink.
                y0=t+int(ys.min());y1=t+int(ys.max())+1
                if y1-y0>=5:boxes.append([int(x),y0,int(z),y1])
        z=x
    boxes.reverse()
    if not boxes:return [],{"reason":"empty_path"}
    return boxes,{"reason":"ok","height":H,"nominal":nominal,"threshold":threshold,"cost":float(D[R]),"band":[t,bot],"xrange":[L,R]}
def overlap(a,b):
    x0,y0,x1,y1=a;u0,v0,u1,v1=b
    iw=max(0,min(x1,u1)-max(x0,u0));ih=max(0,min(y1,v1)-max(y0,v0))
    inter=iw*ih;union=(x1-x0)*(y1-y0)+(u1-u0)*(v1-v0)-inter
    return inter/max(1,union)
def match(boxes,truth):
    # For scoring only: one-to-one match with IoU and center distance.
    candidates=[]
    for i,a in enumerate(boxes):
        for k,q in enumerate(truth):
            b=q["box"];iou=overlap(a,b)
            if iou>=.35 and abs((a[0]+a[2]-b[0]-b[2])/2)<=max(2.,.33*(b[2]-b[0])):
                candidates.append((iou,i,k))
    seen=set();seen2=set();out=[]
    for iou,i,k in sorted(candidates,reverse=True):
        if i in seen or k in seen2:continue
        seen.add(i);seen2.add(k);out.append({"prediction":i,"truth":k,"iou":iou})
    return sorted(out,key=lambda r:r["prediction"])
def selftest():
    assert detect(np.full((48,100),24,np.uint8))[0]==[]
    assert detect(np.zeros((48,100,3),np.uint8))[0]==[]
    assert overlap([1,1,9,9],[1,1,9,9])==1
    assert overlap([0,0,2,2],[3,3,5,5])==0
    assert len(match([[0,0,10,10],[0,0,10,10]],[{"box":[0,0,10,10]}]))==1
    a=np.full((48,100),25,np.uint8)
    for x in (10,24,38,60,74):
        a[16:28,x:x+3]=240;a[16:19,x:x+11]=240;a[25:28,x:x+11]=240;a[16:28,x+8:x+11]=240
    boxes,meta=detect(a)
    assert len(boxes)==5,(boxes,meta)
    assert all(boxes[i][2]<=boxes[i+1][0] for i in range(len(boxes)-1))
    print("PIXEL 7 assertions PASS",flush=True)
def evaluate():
    assert j.sha(MODEL)==MODEL_SHA
    old=Path("old-line");fresh=Path("v4-line")
    oldrows=read_manifest(old,OLD_SHA)
    # V4 corpus created independently and frozen in a separate run before this experiment.
    fsha=j.sha(fresh/"manifest.json");freshrows=read_manifest(fresh,fsha)
    novelsha=Path("pixel.sha").read_text().split()[0];newrows=read_manifest(NEW,novelsha)
    oldreport=json.loads(Path("old-eval/line-lab/report.json").read_text(encoding="utf-8"))
    assert oldreport["manifest_sha256"]==OLD_SHA
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    sess=ort.InferenceSession(str(MODEL),sess_options=opts,providers=["CPUExecutionProvider"])
    result={}
    for name,p,rs,prior in (("old",old,oldrows,oldreport["rows"]),("v4_frozen",fresh,freshrows,None),("novel",NEW,newrows,None)):
        out=[]
        for i,r in enumerate(rs):
            a=np.array(Image.open(p/"images"/r["filename"]).convert("L"))
            boxes,meta=detect(a)
            crops=[];validboxes=[]
            for q in boxes:
                c=line.crop(a,q)
                if c is not None:crops.append(c);validboxes.append(q)
            pred=line.predict(sess,crops)
            # Generate research-only Hangul line output (no mixed-symbol support).
            s="";last=None
            for q,(c,conf) in zip(validboxes,pred):
                if last is not None and q[0]-last[2]>=max(3,meta.get("nominal",10)*.35):s+=" "
                s+=c;last=q
            if prior is not None:
                q=prior[i];assert r["sha256"]==q["sha256"] and r["text"]==q["text"];methods=q["methods"]
            else:methods={k:line.read(a,k) for k in ("opening","stroke")}
            native=[q["box"] for q in methods["stroke"]["boxes"]] if methods["stroke"]["valid"] else []
            # Score all character rectangles; pure-Hangul and mixed kept separate.
            truth=r["boxes"]
            matches=match(validboxes,truth);nmatch=match(native,truth)
            mhang=[q for q in matches if line.hangul(truth[q["truth"]]["text"])]
            native_hang=[q for q in nmatch if line.hangul(truth[q["truth"]]["text"])]
            out.append({**r,"detected":validboxes,"prediction":s,"predictions":[{"text":q[0],"confidence":q[1]} for q in pred],"meta":meta,"matches":matches,"native_matches":nmatch,"hangul_matched":len(mhang),"native_hangul_matched":len(native_hang),"hangul_exact":sum(pred[q["prediction"]][0]==truth[q["truth"]]["text"] for q in mhang),"native_count":len(native),"native_valid":methods["stroke"]["valid"],"stroke_text":methods["stroke"]["text"],"opening_text":methods["opening"]["text"],"pure_pixel_error":line.edit(line.compact(r["text"]),line.compact(s)) if r["kind"]=="hangul" else None,"pure_stroke_error":line.edit(line.compact(r["text"]),line.compact(methods["stroke"]["text"])) if r["kind"]=="hangul" else None})
        def agg(rs):
            d={"lines":len(rs),"truth_boxes":sum(len(r["boxes"]) for r in rs),"pixel_boxes":sum(len(r["detected"]) for r in rs),"pixel_matches":sum(len(r["matches"]) for r in rs),"native_boxes":sum(r["native_count"] for r in rs),"native_matches":sum(len(r["native_matches"]) for r in rs),"pixel_hangul_matches":sum(r["hangul_matched"] for r in rs),"native_hangul_matches":sum(r["native_hangul_matched"] for r in rs),"pixel_hangul_exact":sum(r["hangul_exact"] for r in rs),"abstain":sum(not r["detected"] for r in rs)}
            pure=[r for r in rs if r["kind"]=="hangul"]
            d["pure_chars"]=sum(len(line.compact(r["text"])) for r in pure)
            d["pure_pixel_error"]=sum(r["pure_pixel_error"] for r in pure)
            d["pure_stroke_error"]=sum(r["pure_stroke_error"] for r in pure)
            return d
        groups={"all":out}
        for field in ("kind","background"):
            for val in sorted({r[field] for r in out}):groups[val]=[r for r in out if r[field]==val]
        result[name]={"summary":{k:agg(v) for k,v in groups.items()},"rows":out}
        print("PIXEL AUDIT",name,json.dumps(result[name]["summary"],ensure_ascii=False),flush=True)
        dump(ROOT/"report.json",{"model_sha256":MODEL_SHA,"manifests":{"old":OLD_SHA,"v4_frozen":fsha,"novel":novelsha},"results":result})
if __name__=="__main__":
    cv2.setNumThreads(1);selftest()
    {"freeze":freeze,"evaluate":evaluate}[sys.argv[1]]()
