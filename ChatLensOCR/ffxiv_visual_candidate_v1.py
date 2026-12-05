"""Experimental row preprocessing candidate, not wired to the released app.
Pixel algorithms ported unchanged from verified domain v1 and stroke v2 research.
No benchmark imports, filesystem writes, model downloads or network calls.
Caller chooses the experimental method explicitly; no automatic text replacement.
"""
import math
import cv2
import numpy as np
from PIL import Image, ImageOps

def opening(a):
    bg=cv2.morphologyEx(a,cv2.MORPH_OPEN,np.ones((7,7),np.uint8))
    return 255-np.clip(cv2.subtract(a,bg).astype(np.float32)*1.4,0,255).astype(np.uint8)

def luminance(a):
    if a.ndim==2:return a.copy()
    if a.ndim==3 and a.shape[2]==3:return cv2.cvtColor(a,cv2.COLOR_RGB2GRAY)
    raise ValueError("expected grayscale or RGB")
def op(a,k):return cv2.subtract(a,cv2.morphologyEx(a,cv2.MORPH_OPEN,np.ones((k,k),np.uint8)))
def profile(a):
    g=luminance(a)
    if g.dtype!=np.uint8 or not 8<=g.shape[0]<=128 or not 8<=g.shape[1]<=4096:raise ValueError("expected cropped uint8 text row")
    r=op(g,7);peak=float(np.quantile(r,.985))
    mask=r>=max(32,peak*.32)
    counts=mask.sum(1);n=int(counts.sum())
    if not n:return {"valid":False,"reason":"no_residual","height":0,"peak":peak}
    c=np.cumsum(counts)
    t=int(np.searchsorted(c,n*.05));bot=int(np.searchsorted(c,n*.95))+1
    height=bot-t
    if not 5<=height<=48:return {"valid":False,"reason":"uncertain_height","height":height,"peak":peak}
    band=np.zeros_like(mask);band[t:bot]=True;fg=mask&band
    bg=cv2.morphologyEx(g,cv2.MORPH_OPEN,np.ones((7,7),np.uint8))
    background=bg[t:bot];span=float(np.quantile(background,.90)-np.quantile(background,.10))
    dt=cv2.distanceTransform(fg.astype(np.uint8),cv2.DIST_L2,3)
    # Approximate bright stroke diameter, not ground-truth glyph width.
    diameter=float(2*np.quantile(dt[fg],.75)) if fg.any() else 0.
    surround=cv2.dilate(fg.astype(np.uint8),np.ones((3,3),np.uint8)).astype(bool)&~fg
    dark_neighbor=float(np.mean(g[surround]<45)) if surround.any() else 0.
    ret={"valid":True,"height":height,"peak":peak,"band":[t,bot],"background_span":span,
         "stroke_diameter_proxy":diameter,"dark_neighbor_fraction":dark_neighbor,
         "foreground_fraction":float(fg.mean()),"edge_fraction":float(np.mean(fg[:,[0,-1]])),
         "height_over_canvas":height/g.shape[0],"shape":list(g.shape)}
    if a.ndim==3:
        rgb=a[fg].astype(float);ret["foreground_rgb_median"]=np.median(rgb,axis=0).tolist()
        ret["foreground_chroma_median"]=float(np.median(rgb.max(1)-rgb.min(1)))
    return ret
def normalized(a):
    g=luminance(a);p=profile(a)
    if not p["valid"]:return opening(g),p
    # Height-conditioned opening, fixed before evaluation. No label or OCR text.
    k=int(np.clip(2*round(p["height"]*.22)+1,5,13))
    res=op(g,k).astype(np.float32)
    t,bot=p["band"]
    peak=float(np.quantile(res[t:bot],.96))
    if peak<35:return opening(g),{**p,"fallback":"weak_residual"}
    # Keep intensity ordering and antialiasing. No hard binary threshold.
    gain=float(np.clip(200/max(peak,1),1.,3.))
    ink=np.clip((res-8)*gain,0,255)
    # Only down-weight margins; avoid removing ascenders or punctuation.
    weight=np.full(g.shape[0],.55,np.float32)
    weight[max(0,t-4):min(g.shape[0],bot+4)]=1.
    out=255-np.rint(ink*weight[:,None]).astype(np.uint8)
    return out,{**p,"kernel":k,"gain":gain}
def gated(a):
    g=luminance(a);n,p=normalized(a)
    # Gate prioritizes complex nonuniform backgrounds, not normal clean text.
    enabled=bool(p.get("valid") and p.get("background_span",0)>=40 and p["peak"]>=70 and .008<=p["foreground_fraction"]<=.40)
    return (n if enabled else opening(g)),enabled,p

def restore(a):
    g=luminance(a);v1,enabled,p=gated(a)
    if not enabled or "kernel" not in p:return v1,{"enabled":False,"changed":0}
    # Candidate ink is bounded by the original grayscale evidence.
    # Grow one pixel around strong strokes only, not entire connected regions.
    ink=255-v1
    seed=(ink>=150).astype(np.uint8)
    near=cv2.dilate(seed,np.ones((3,3),np.uint8)).astype(bool)
    residual=op(g,7).astype(np.float32)
    original=255-opening(g)
    # A dark immediate neighbor supports a genuine outlined bright stroke.
    local_min=cv2.erode(g,np.ones((3,3),np.uint8)).astype(np.int16)
    contrast=g.astype(np.int16)-local_min
    support=near&(ink<150)&(residual>=28)&(contrast>=18)
    t,bot=p["band"];band=np.zeros(g.shape,bool);band[max(0,t-3):min(g.shape[0],bot+3)]=True
    support&=band
    # Do not manufacture pixels beyond the input-supported opening response.
    target=np.minimum(original.astype(np.float32)*.85,145).astype(np.uint8)
    out=ink.copy();out[support]=np.maximum(out[support],target[support])
    return 255-out,{"enabled":True,"changed":int(np.count_nonzero(out!=ink)),"supported":int(support.sum()),"profile":p}

METHODS=("opening","domain_v1","stroke_v2")
def prepare_row(image,method):
    if method not in METHODS:raise ValueError("unknown method")
    if not isinstance(image,Image.Image):raise TypeError("PIL image required")
    w,h=image.size
    if not (8<=w<=4096 and 8<=h<=128):raise ValueError("unsupported cropped row")
    a=np.asarray(image.convert("RGB"))
    if method=="opening":return Image.fromarray(opening(luminance(a))),{"method":method,"enabled":True}
    if method=="domain_v1":
        out,enabled,_=gated(a)
        return Image.fromarray(out),{"method":method,"enabled":enabled}
    out,meta=restore(a)
    return Image.fromarray(out),{"method":method,"enabled":meta["enabled"],"changed_pixels":meta["changed"]}

def read_candidate(image,method,language="한국어",scale=3.,backend=None,origin=(0,0)):
    """Explicit experimental single-row OCR. Coordinates mapped to original.
    Does not infer names, change original text, or choose a production result.
    """
    if language!="한국어":raise ValueError("candidate limited to Korean rows")
    if not math.isfinite(scale) or not 1<=scale<=5:raise ValueError("invalid scale")
    if len(origin)!=2 or not all(type(v)==int and v>=0 for v in origin):raise ValueError("invalid origin")
    if backend is None:
        from tess_backend import read as backend
    g,meta=prepare_row(image,method)
    w,h=g.size;rw,rh=round(w*scale),round(h*scale)
    sx,sy=rw/w,rh/h
    canvas=ImageOps.expand(g.resize((rw,rh),Image.Resampling.LANCZOS),border=20,fill=255)
    text,boxes,confidence=backend(canvas,"파판14",language,psm=7,tess_lang="kor+eng")
    if not isinstance(text,str):raise ValueError("invalid backend text")
    if not math.isfinite(float(confidence)) or not 0<=float(confidence)<=100:raise ValueError("invalid backend confidence")
    mapped=[];rejected=0
    for item in boxes:
        try:
            x0,y0,x1,y1=map(float,item["box"])
            sc=float(item["score"])
            if not all(map(math.isfinite,(x0,y0,x1,y1,sc))) or not 0<=sc<=1 or not isinstance(item["text"],str):raise ValueError("bad geometry")
            l=max(0.,(x0-20)/sx);t=max(0.,(y0-20)/sy)
            r=min(float(w),(x1-20)/sx);b=min(float(h),(y1-20)/sy)
            if not l<r or not t<b:raise ValueError("outside source")
            mapped.append({**item,"box":(l+origin[0],t+origin[1],r+origin[0],b+origin[1])})
        except (ValueError,TypeError,KeyError,OverflowError):rejected+=1
    return text,mapped,float(confidence),{**meta,"source_size":[w,h],"origin":list(origin),"scale_xy":[sx,sy],"rejected_boxes":rejected,"human_verified":False,"experimental":True}
