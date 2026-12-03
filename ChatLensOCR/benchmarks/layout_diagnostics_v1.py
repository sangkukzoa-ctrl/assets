"""Public synthetic layout diagnostics. No private screenshots or transcripts.
Freeze all inputs before OCR. Compare native text, never repair from GT.
This is a standalone Windows Tesseract experiment, not frozen EXE accuracy.
"""
import csv, hashlib, io, json, math, os, random, re, subprocess, tempfile, time, unicodedata
from pathlib import Path
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

ROOT=Path("layout-lab")
SEED=2026120301
FONT_ROOT=Path(os.environ.get("WINDIR",r"C:\Windows"))/"Fonts"
FONTS=(("malgun.ttf",0),("gulim.ttc",0),("gulim.ttc",1))
LINES=(
"오늘은 기록을 정리하고 다음 구역으로 이동합니다.",
"지도 좌표 X: 24.8 Y: 16.2 확인했습니다.",
"회복 효과가 사라지면 다시 알려 주세요.",
"동쪽 입구에서 3명 대기 중입니다.",
"별빛 가루와 은빛 조각을 각각 12개 모았습니다.",
"다음 일정은 19:40, 준비 시간 5분입니다.",
"확인 완료! 장비 상태와 남은 시간을 봅니다.",
"이 구역에서는 자동 이동을 잠시 해제합니다.",
"새로운 안내가 도착했습니다.",
"친구 목록을 확인하고 잠시 기다려 주세요.",
"다음 단계는 A-17 표시를 확인하는 것입니다.",
"파란 표식 근처에서 출발하겠습니다.",
)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,v):Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding="utf-8")
def norm(s):return " ".join(unicodedata.normalize("NFC",s).split())
def compact(s):return "".join(unicodedata.normalize("NFC",s).split())
def distance(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        curr=[i]
        for j,y in enumerate(b,1):curr.append(min(prev[j]+1,curr[-1]+1,prev[j-1]+(x!=y)))
        prev=curr
    return prev[-1]

def generate():
    ROOT.mkdir(exist_ok=False);(ROOT/"images").mkdir()
    rng=random.Random(SEED);rows=[]
    for fontname,fontindex in FONTS:
      fontpath=FONT_ROOT/fontname
      assert fontpath.is_file(),fontpath
      for size in (14,18):
       for layout in ("regular","gap","banner"):
        for bgtype in ("flat","interference"):
            idx=len(rows);rr=random.Random(rng.randrange(2**32))
            w,h=840,288
            yy,xx=np.indices((h,w))
            v=np.full((h,w),27.0)
            if bgtype=="interference":
                v+=72*np.exp(-((xx-rr.randrange(220,480))/80)**2)
                v+=52*np.exp(-((yy-rr.randrange(65,205))/20)**2)
                v+=24*(np.sin(xx/19+yy/15)+1)
            v+=np.random.default_rng(rr.randrange(2**32)).normal(0,2,(h,w))
            a=np.clip(v,0,190).astype(np.uint8)
            im=Image.fromarray(np.stack([a,np.clip(a.astype(int)+4,0,255).astype(np.uint8),np.clip(a.astype(int)+8,0,255).astype(np.uint8)],axis=2))
            d=ImageDraw.Draw(im);font=ImageFont.truetype(str(fontpath),size,index=fontindex)
            lines=[];boxes=[];y=14
            for k in range(7):
                if layout=="gap" and k==3:y+=31
                if layout=="banner" and k==3:
                    t="새로운 안내가 도착했습니다."
                    x=250
                else:
                    t=f"[19:{(idx*7+k)%60:02d}] <연구{(idx+k)%9+1}> "+LINES[(idx+k*3)%len(LINES)]
                    x=12
                fill=((238,224,165),(210,239,247),(236,236,236))[k%3]
                box=d.textbbox((x,y),t,font=font,stroke_width=1)
                assert 0<=box[0]<box[2]<w and 0<=box[1]<box[3]<h
                d.text((x,y),t,font=font,fill=fill,stroke_width=1,stroke_fill=(13,15,20))
                boxes.append(list(box));lines.append(t)
                y+=size+13
            filename=f"layout_{idx+1:02d}.png";p=ROOT/"images"/filename
            im.save(p)
            rows.append({"filename":filename,"sha256":sha(p),"font":fontname,"font_index":fontindex,"font_face":list(font.getname()),"font_sha256":sha(fontpath),"size":size,"layout":layout,"background":bgtype,"text":"\n".join(lines),"rows":boxes})
    assert len(rows)==36
    dump(ROOT/"manifest.json",{"seed":SEED,"complete":True,"records":rows,"note":"Synthetic research, not real game captures. GT fixed before OCR."})
    print("Frozen 36 synthetic screenshots",sha(ROOT/"manifest.json"),flush=True)

def preprocess(im,contrast=False):
    a=np.asarray(im.convert("RGB"),dtype=np.float32)
    lum=a[:,:,0]*.2126+a[:,:,1]*.7152+a[:,:,2]*.0722
    if contrast:
        # New, explicitly specified diagnostic transform, not previous private module.
        bg=cv2.morphologyEx(lum.astype(np.uint8),cv2.MORPH_OPEN,np.ones((11,11),np.uint8)).astype(np.float32)
        delta=np.maximum(0,lum-bg)
        gray=np.clip(255-delta*1.75,0,255).astype(np.uint8)
    else:
        gray=np.clip(255-(lum-40)*1.3,0,255).astype(np.uint8)
    return gray

def bands(gray):
    """Estimate independent line bands from dark glyph-sized components.
    Reject implausible layouts instead of searching with ground truth.
    """
    h,w=gray.shape
    mask=(gray<110).astype(np.uint8)
    n,labels,stats,_=cv2.connectedComponentsWithStats(mask,8)
    keep=np.zeros(n,dtype=np.uint8)
    for i in range(1,n):
        x,y,bw,bh,area=stats[i]
        if 2<=bh<=32 and 1<=bw<=64 and 3<=area<=850:keep[i]=1
    fg=keep[labels]
    active=(fg.sum(1)>=max(4,int(w*.012))).astype(np.uint8)
    active=cv2.morphologyEx(active.reshape(-1,1),cv2.MORPH_CLOSE,np.ones((3,1),np.uint8)).ravel()
    runs=[];start=None
    for i,on in enumerate(list(active)+[0]):
        if on and start is None:start=i
        if not on and start is not None:
            if 5<=i-start<=34:runs.append((start,i))
            else:return []
            start=None
    if not 4<=len(runs)<=20:return []
    heights=[b-a for a,b in runs]
    if max(heights)>2.5*max(1,float(np.median(heights))):return []
    return runs

def read(gray,exe,data,psm):
    t=time.perf_counter()
    h,w=gray.shape;up=Image.fromarray(gray).resize((w*3,h*3),Image.Resampling.LANCZOS)
    im=Image.new("L",(up.width+40,up.height+40),255);im.paste(up,(20,20))
    with tempfile.TemporaryDirectory() as td:
        p=Path(td);im.save(p/"input.png");target=p/"out"
        env=os.environ.copy();env["TESSDATA_PREFIX"]=str(data)
        run=subprocess.run([str(exe),str(p/"input.png"),str(target),"-l","kor+eng","--psm",str(psm),"txt","tsv"],env=env,capture_output=True,timeout=45)
        if run.returncode:raise RuntimeError(run.stderr.decode("utf-8","replace")[:300])
        native=target.with_suffix(".txt").read_text(encoding="utf-8-sig").strip()
        tsv=target.with_suffix(".tsv").read_text(encoding="utf-8-sig")
    lines={}
    for line in tsv.splitlines()[1:]:
        f=line.split("\t",11)
        if len(f)!=12 or f[0]!="5" or not f[11].strip():continue
        try:
            conf=float(f[10]);x,y,bw,bh=map(int,f[6:10]);key=tuple(map(int,f[1:5]))
            if not math.isfinite(conf) or conf<0 or bw<=0 or bh<=0:continue
        except ValueError:continue
        box=[(x-20)/3,(y-20)/3,(x+bw-20)/3,(y+bh-20)/3]
        lines.setdefault(key,[]).append({"text":f[11].strip(),"box":box,"conf":conf})
    groups=[]
    for key,words in sorted(lines.items()):
        box=[min(x["box"][0] for x in words),min(x["box"][1] for x in words),max(x["box"][2] for x in words),max(x["box"][3] for x in words)]
        groups.append({"box":box,"tokens":"".join(x["text"] for x in words),"conf":sum(x["conf"] for x in words)/len(words)})
    native_lines=[x for x in native.splitlines() if x.strip()]
    mapping_ok=len(native_lines)==len(groups) and all(compact(t)==compact(g["tokens"]) for t,g in zip(native_lines,groups))
    return {"text":native,"lines":groups,"native_lines":native_lines,"mapping_ok":mapping_ok,"seconds":time.perf_counter()-t}

def geometry(result,rows):
    # Require each OCR group to correspond to exactly one band, with no
    # merged groups, duplicates or changes in native reading order.
    hits={};invalid=0;order=[]
    for j,g in enumerate(result["lines"]):
        x0,y0,x1,y1=g["box"]
        matches=[i for i,(a,b) in enumerate(rows) if min(y1,b)-max(y0,a)>=.45*min(y1-y0,b-a)]
        if len(matches)!=1:
            invalid+=1;continue
        i=matches[0];hits.setdefault(i,[]).append(j);order.append(i)
    unique={i:js[0] for i,js in hits.items() if len(js)==1}
    valid=invalid==0 and len(unique)==len(result["lines"]) and order==sorted(order)
    return {"coverage":len(unique)/max(1,len(rows)),"unique":unique,"valid":valid,"invalid":invalid,"duplicate":sum(len(js)>1 for js in hits.values())}

def select(base,candidate,rows):
    """Fixed conservative gate: layout deficit, confirmed recovery and
    preservation of confident, unambiguous native rows. No GT access.
    """
    if len(rows)<4 or not base["mapping_ok"] or not candidate["mapping_ok"]:return False,"ambiguous native mapping"
    b=geometry(base,rows);c=geometry(candidate,rows)
    if b["coverage"]>.75:return False,"baseline geometry already adequate"
    if not c["valid"] or c["coverage"]<.90 or c["coverage"]-b["coverage"]<.20:return False,"candidate layout not confirmed"
    for i,j in b["unique"].items():
        if base["lines"][j]["conf"]>=85:
            k=c["unique"].get(i)
            if k is None or compact(base["native_lines"][j])!=compact(candidate["native_lines"][k]):return False,"confident row changed"
    return True,"confirmed geometric recovery"

def selftest():
    rows=[(10,20),(40,50),(70,80),(100,110)]
    def result(indices,values=None,confidence=90):
        vals=values or ["문장"+str(i) for i in indices]
        return {"mapping_ok":True,"native_lines":vals,"lines":[{"box":[5,rows[i][0],90,rows[i][1]],"conf":confidence} for i in indices]}
    full=result([0,1,2,3]);short=result([0,2])
    assert select(short,full,rows)[0]
    assert not select(full,full,rows)[0]
    assert not select(short,result([0,1,2,3],["변경","문장1","문장2","문장3"]),rows)[0]
    assert not select(short,result([0,1,1,3]),rows)[0]
    assert not select(short,result([0,2,1,3]),rows)[0]
    broken=dict(short,mapping_ok=False)
    assert not select(broken,full,rows)[0]
    assert distance("가나다","가마")==2
    a=np.full((140,320),255,np.uint8)
    for y in (10,40,70,100):
        for x in (10,20,30,40,50,60):a[y:y+10,x:x+5]=0
    assert bands(a)==[(10,20),(40,50),(70,80),(100,110)]
    print("8 geometry and selection assertions passed",flush=True)

def evaluate(exe,data):
    manifest=ROOT/"manifest.json";frozen_sha=sha(manifest)
    rec=json.loads(manifest.read_text(encoding="utf-8"))["records"]
    assert len(rec)==36 and all(sha(ROOT/"images"/r["filename"])==r["sha256"] for r in rec)
    versions=subprocess.check_output([str(exe),"--version"]).decode("utf-8","replace")
    provenance={"manifest_sha256":frozen_sha,"tesseract_version":versions,"tesseract_sha256":sha(exe),"models":{x:sha(data/(x+".traineddata")) for x in ("kor","eng")},"opencv":cv2.__version__,"numpy":np.__version__}
    dump(ROOT/"provenance.json",provenance)
    results=[]
    for r in rec:
        im=Image.open(ROOT/"images"/r["filename"])
        raw=preprocess(im);contrast=preprocess(im,True)
        est=bands(contrast)
        methods={"base6":read(raw,exe,data,6),"contrast6":read(contrast,exe,data,6),"contrast11":read(contrast,exe,data,11)}
        base=methods["base6"];chosen="base6";reasons={}
        for k in ("contrast6","contrast11"):
            ok,reason=select(base,methods[k],est);reasons[k]=reason
            if ok and chosen=="base6":chosen=k
        # GT enters only after all read and selection decisions.
        gt=norm(r["text"])
        errors={k:distance(gt,norm(v["text"])) for k,v in methods.items()}
        errors["selected"]=errors[chosen]
        geos={k:geometry(v,est) for k,v in methods.items()}
        truth_rows=[(b[1],b[3]) for b in r["rows"]]
        pairs=sorted(((min(b,d)-max(a,c),i,j) for i,(a,b) in enumerate(est) for j,(c,d) in enumerate(truth_rows) if min(b,d)-max(a,c)>=.5*min(b-a,d-c)),reverse=True)
        used_a=set();used_b=set()
        for _,i,j in pairs:
            if i not in used_a and j not in used_b:used_a.add(i);used_b.add(j)
        row_matches=len(used_a)
        result={"filename":r["filename"],"background":r["background"],"layout":r["layout"],"chars":len(gt),"estimated_bands":est,"band_matches":row_matches,"gt_rows":len(truth_rows),"chosen":chosen,"reasons":reasons,"errors":errors,"geometry":geos,"methods":methods}
        results.append(result)
        print(r["filename"],r["layout"],r["background"],len(est),chosen,errors,flush=True)
        dump(ROOT/"partial-results.json",results)
    assert sha(manifest)==frozen_sha
    def aggregate(rows):
        chars=sum(r["chars"] for r in rows)
        out={"count":len(rows),"chars":chars}
        for k in ("base6","contrast6","contrast11","selected"):
            es=sum(r["errors"][k] for r in rows)
            ds=[r["errors"][k]-r["errors"]["base6"] for r in rows]
            out[k]={"errors":es,"cer":es/chars,"improved":sum(d<0 for d in ds),"equal":sum(d==0 for d in ds),"worse":sum(d>0 for d in ds)}
        out["selected_count"]=sum(r["chosen"]!="base6" for r in rows)
        out["estimated_bands"]=sum(len(r["estimated_bands"]) for r in rows)
        out["band_matches"]=sum(r["band_matches"] for r in rows)
        out["gt_rows"]=sum(r["gt_rows"] for r in rows)
        return out
    report={"provenance":provenance,"summary":{k:aggregate(v) for k,v in {"all":results,**{x:[r for r in results if r["background"]==x] for x in ("flat","interference")},**{x:[r for r in results if r["layout"]==x] for x in ("regular","gap","banner")}}.items()},"rows":results}
    dump(ROOT/"report.json",report)
    print(json.dumps(report["summary"],ensure_ascii=False),flush=True)

if __name__=="__main__":
    import sys
    selftest()
    if sys.argv[1]=="generate":generate()
    elif sys.argv[1]=="evaluate":evaluate(Path(sys.argv[2]),Path(sys.argv[3]))
    else:raise ValueError("Unknown command")
