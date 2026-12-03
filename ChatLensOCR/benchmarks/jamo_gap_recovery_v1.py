"""Shared/free-core research: independently detected missing Hangul glyph rescue.
No dictionary, model inference server, GT-driven selection or edition restrictions.
All evaluation is synthetic. Never run a paid/free feature gate.
"""
import os,sys,io,json,subprocess
from pathlib import Path
from collections import Counter
import numpy as np,cv2,onnxruntime as ort
from PIL import Image
import jamo_cnn_v1 as j
import jamo_line_bridge_v1 as line
import jamo_pixel_segment_v1 as pix
ROOT=Path("gap-lab")
FRESH=ROOT/"fresh"
V3=Path("v3/jamo_cnn_v3.onnx")
V4=Path("v4/jamo_cnn_v4.onnx")
V3SHA="9573c07c3370f889e8a735f6fb81743f6bf6c36f33278f5e2c1b32795993a69d"
V4SHA="e541d74f78e2d06e36194fde83119289b8b29bd06450e463bee800ed1cfef4b2"
MANIFESTS={"old":"4fb1c2a454e84554ee19589e4f14c6015254ced7a87e412e823f94031ace0631","v4":"f29d7f72d89ee16aea70423bdd73bec3a18644fe00c3515f672f6e59f62a30b1","pixel":"10aa3444288868b041e6b6f69f79e7693604886bbcd34789134c9927f9d11793"}
def dump(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding="utf-8")
def center(q):return (q[0]+q[2])/2
def near(a,b):
    return pix.overlap(a,b)>=.35 and abs(center(a)-center(b))<=max(2.,.25*(b[2]-b[0]))
def model_check():
    assert j.sha(V3)==V3SHA and j.sha(V4)==V4SHA
def freeze():
    model_check();ROOT.mkdir(exist_ok=False)
    line.ROOT=FRESH;line.MODEL=V4;line.MODEL_SHA=V4SHA;line.SEED=j.SEED+801
    line.FONTS=(("NanumBarunGothic.ttf",0),("UnGraphic.ttf",0),("NotoSerifCJK-Regular.ttc",1))
    line.TEXTS=(("hangul","물건을 정리하고 다음 장소에서 만나요"),("hangul","모두 도착하면 마지막 단계를 시작해요"),("mixed","[09:13] <바람결> A-12 좌표 Z: 9.5 확인!"),("mixed","[11:08] <초록빛> HP 85% 남음. Lv ??"))
    line.freeze()
    print("GAP FROZEN",j.sha(FRESH/"manifest.json"),flush=True)
def local_read(a,box,method):
    x0,y0,x1,y1=map(float,box)
    l=max(0,int(np.floor(x0))-1);r=min(a.shape[1],int(np.ceil(x1))+1)
    t=max(0,int(np.floor(y0))-1);b=min(a.shape[0],int(np.ceil(y1))+1)
    q=a[t:b,l:r]
    if not q.size:return ""
    g=line.prepare(q,method)
    h,w=g.shape
    im=Image.fromarray(g).resize((w*4,h*4),Image.Resampling.LANCZOS)
    canvas=Image.new("L",(im.width+40,im.height+40),255);canvas.paste(im,(20,20))
    buf=io.BytesIO();canvas.save(buf,format="PNG")
    env=os.environ.copy();env["OMP_THREAD_LIMIT"]="1"
    p=subprocess.run(["tesseract","stdin","stdout","-l","kor","--psm","10"],input=buf.getvalue(),capture_output=True,env=env,timeout=20)
    if p.returncode:raise RuntimeError(p.stderr.decode("utf-8","replace")[:200])
    return line.compact(p.stdout.decode("utf-8").strip())
def find_candidates(a,base,alt):
    """Only an interior single-character gap bounded by two stable anchors.
    Different views must have valid compact text-to-box mappings.
    Preserve all existing non-space characters; never replace or reorder.
    """
    counts=Counter()
    if not base["valid"] or not alt["valid"]:
        counts["invalid_mapping"]+=1;return [],counts
    b=base["boxes"];c=alt["boxes"]
    if len(b)<2 or len(c)<3:return [],counts
    pixels,meta=pix.detect(a)
    if not pixels:
        counts["no_pixel_path"]+=1;return [],counts
    anchors={}
    for k,q in enumerate(b):
        if not line.hangul(q["text"]):continue
        matches=[i for i,t in enumerate(c) if t["text"]==q["text"] and near(t["box"],q["box"])]
        if len(matches)==1:anchors[k]=matches[0]
    # Only unique, forward, adjacent anchors with exactly one extra alternate glyph.
    if len(set(anchors.values()))!=len(anchors):counts["ambiguous_anchors"]+=1;return [],counts
    if list(anchors.values())!=sorted(anchors.values()):counts["nonmonotonic"]+=1;return [],counts
    indices=[i for i,t in enumerate(base["text"]) if not t.isspace()]
    if len(indices)!=len(b):return [],counts
    out=[]
    for k in range(len(b)-1):
        if k not in anchors or k+1 not in anchors or anchors[k+1]!=anchors[k]+2:continue
        q=c[anchors[k]+1]
        if not line.hangul(q["text"]):continue
        # Reject a gap crossing whitespace or adjacent non-Hangul tokens.
        if indices[k+1]!=indices[k]+1:counts["whitespace_gap"]+=1;continue
        box=q["box"]
        if not center(b[k]["box"])<center(box)<center(b[k+1]["box"]):continue
        if any(pix.overlap(box,t["box"])>=.25 for t in b):counts["already_covered"]+=1;continue
        support=[p for p in pixels if near(p,box) and all(pix.overlap(p,t["box"])<.25 for t in b)]
        if len(support)!=1:counts["ambiguous_pixel_support"]+=1;continue
        counts["geometric_candidate"]+=1
        out.append({"insert_before":indices[k+1],"text":q["text"],"box":box,"pixel_box":support[0]})
    return out,counts
def verify_candidate(a,q,sessions):
    cells=[line.crop(a,q["box"],0),line.crop(a,q["box"],1),line.crop(a,q["pixel_box"],0)]
    if any(c is None for c in cells):return False,"crop_failure",0
    for name,s in sessions.items():
        p=line.predict(s,cells)
        if not all(c==q["text"] and conf>=.95 for c,conf in p):return False,"model_disagreement_"+name,0
    # An alternate whole-line OCR view and both local reads must agree with models.
    for method,n in (("opening",1),("stroke",2)):
        if local_read(a,q["box"],method)!=q["text"]:return False,"local_disagreement_"+method,n
    return True,"accepted",2
def rescue(a,base,alt,sessions):
    proposals,counters=find_candidates(a,base,alt);accepted=[];calls=0
    for q in proposals:
        ok,reason,n=verify_candidate(a,q,sessions);calls+=n;counters[reason]+=1
        if ok:accepted.append(q)
    out=list(base["text"])
    for q in sorted(accepted,key=lambda x:x["insert_before"],reverse=True):
        out.insert(q["insert_before"],q["text"])
    return "".join(out),accepted,dict(counters),calls
def selftest():
    assert near([10,10,20,20],[10,10,20,20])
    assert not near([0,0,10,10],[20,0,30,10])
    a=np.full((48,100),25,np.uint8)
    assert find_candidates(a,{"valid":False},{"valid":False})[0]==[]
    def box(c,x):return {"text":c,"box":[x,16,x+10,27]}
    base={"valid":True,"text":"가다","boxes":[box("가",10),box("다",38)]}
    alt={"valid":True,"text":"가나다","boxes":[box("가",10),box("나",24),box("다",38)]}
    old=pix.detect
    try:
        pix.detect=lambda a:([[10,16,20,27],[24,16,34,27],[38,16,48,27]],{})
        r,_=find_candidates(a,base,alt);assert len(r)==1 and r[0]["insert_before"]==1 and r[0]["text"]=="나"
        assert find_candidates(a,dict(base,text="가 다"),alt)[0]==[]
        assert find_candidates(a,base,dict(alt,text="가1다",boxes=[box("가",10),box("1",24),box("다",38)]))[0]==[]
        assert find_candidates(a,base,dict(alt,valid=False))[0]==[]
        pix.detect=lambda a:([[10,16,20,27],[38,16,48,27]],{})
        assert find_candidates(a,base,alt)[0]==[]
    finally:pix.detect=old
    print("GAP 8 assertions PASS",flush=True)
def evaluate():
    model_check();newsha=Path("gap.sha").read_text().split()[0]
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    sessions={"v3":ort.InferenceSession(str(V3),sess_options=opts,providers=["CPUExecutionProvider"]),"v4":ort.InferenceSession(str(V4),sess_options=opts,providers=["CPUExecutionProvider"])}
    out={}
    for name,p,sha in (("old",Path("old-line"),MANIFESTS["old"]),("v4",Path("v4-line"),MANIFESTS["v4"]),("pixel",Path("pixel-line"),MANIFESTS["pixel"]),("fresh",FRESH,newsha)):
        rs=pix.read_manifest(p,sha);results=[]
        for r in rs:
            a=np.array(Image.open(p/"images"/r["filename"]).convert("L"))
            base=line.read(a,"stroke");alt=line.read(a,"opening")
            chosen,accepted,counters,calls=rescue(a,base,alt,sessions)
            # Fault injection uses original OCR observation, not GT, for a separately
            # reported control; never feeds the ordinary output.
            fault=None
            if base["valid"]:
                k=next((k for k in range(1,len(base["boxes"])-1) if all(line.hangul(q["text"]) for q in base["boxes"][k-1:k+2]) and all(q["text"]==t["text"] and near(q["box"],t["box"]) for q,t in zip(base["boxes"],alt["boxes"])) and len(base["boxes"])==len(alt["boxes"]) and alt["valid"]),None)
                if k is not None:
                    indices=[i for i,c in enumerate(base["text"]) if not c.isspace()]
                    if indices[k+1]==indices[k]+1==indices[k-1]+2:
                        ii=indices[k];removed=base["text"][ii]
                        faultbase={"valid":True,"text":base["text"][:ii]+base["text"][ii+1:],"boxes":base["boxes"][:k]+base["boxes"][k+1:]}
                        restored,fa,fc,fn=rescue(a,faultbase,alt,sessions)
                        fault={"restored_exactly":restored==base["text"],"changed":restored!=faultbase["text"],"original":base["text"],"damaged":faultbase["text"],"restored":restored,"removed":removed,"counters":fc,"calls":fn}
            # Ground truth enters only for scoring after both outputs are fixed.
            truth=line.norm(r["text"])
            results.append({**r,"stroke":base["text"],"opening":alt["text"],"chosen":chosen,"accepted":accepted,"counters":counters,"local_calls":calls,"stroke_error":line.edit(truth,line.norm(base["text"])),"opening_error":line.edit(truth,line.norm(alt["text"])),"chosen_error":line.edit(truth,line.norm(chosen)),"fault_control":fault})
        def agg(rr):
            cs=Counter()
            for r in rr:cs.update(r["counters"])
            controls=[r["fault_control"] for r in rr if r["fault_control"] is not None]
            return {"lines":len(rr),"chars":sum(len(line.norm(r["text"])) for r in rr),"stroke_errors":sum(r["stroke_error"] for r in rr),"opening_errors":sum(r["opening_error"] for r in rr),"chosen_errors":sum(r["chosen_error"] for r in rr),"improved":sum(r["chosen_error"]<r["stroke_error"] for r in rr),"worse":sum(r["chosen_error"]>r["stroke_error"] for r in rr),"insertions":sum(len(r["accepted"]) for r in rr),"local_ocr_calls":sum(r["local_calls"] for r in rr),"reasons":dict(cs),"fault_controls":len(controls),"fault_exact_restore":sum(q["restored_exactly"] for q in controls),"fault_changed_incorrectly":sum(q["changed"] and not q["restored_exactly"] for q in controls),"fault_local_calls":sum(q["calls"] for q in controls)}
        groups={"all":results}
        for f in ("kind","background"):
            for v in sorted({r[f] for r in results}):groups[v]=[r for r in results if r[f]==v]
        out[name]={"manifest_sha256":sha,"summary":{k:agg(v) for k,v in groups.items()},"rows":results}
        dump(ROOT/"report.json",{"models":{"v3":V3SHA,"v4":V4SHA},"results":out})
        print("GAP AUDIT",name,json.dumps(out[name]["summary"],ensure_ascii=False),flush=True)
if __name__=="__main__":
    cv2.setNumThreads(1);selftest()
    {"freeze":freeze,"evaluate":evaluate}[sys.argv[1]]()
