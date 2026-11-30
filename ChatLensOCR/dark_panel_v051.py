"""Neutral dark paragraph rescue with verified narrow outer margin.
No reference text, document identifiers or screenshot-specific thresholds.
Preserve original canvas coordinates; reject nonuniform/graphic backgrounds.
"""
import numpy as np
from PIL import Image
from web_paragraph_v051 import paragraph_ink, dark_paragraph_image, rescue


def normalize_dark_panel(image):
    w,h=image.size
    if not (320<=w<=2400 and 16<=h<=300 and w>=3*h):return None
    a=np.asarray(image.convert('RGB')).astype(np.int16)
    # Reject any image already eligible for the RC2 paths.
    if paragraph_ink(image) is not None or dark_paragraph_image(image) is not None:return None
    neutral=(a.max(2)-a.min(2)<=6)
    v=np.rint(a.mean(2)).astype(np.int16)
    hist=np.bincount(v[neutral].ravel(),minlength=256)
    bg=int(np.argmax(hist[:65]))
    near=neutral&(abs(v-bg)<=3)
    if near.mean()<.70:return None
    ys,xs=np.nonzero(near)
    if not len(xs):return None
    l,t,r,b=int(xs.min()),int(ys.min()),int(xs.max()+1),int(ys.max()+1)
    # Only a narrow exterior margin is permitted; no arbitrary crop search.
    if max(l,t,w-r,h-b)>4:return None
    patch=a[t:b,l:r];mask=near[t:b,l:r]
    if mask.mean()<.72:return None
    if min(mask[0].mean(),mask[-1].mean())<.95 or min(mask[:,0].mean(),mask[:,-1].mean())<.80:return None
    outside=np.ones((h,w),bool);outside[t:b,l:r]=False
    if outside.any() and (a[outside].min(1)>=235).mean()<.98:return None
    # Text may be antialiased or colored; use luminance without binary erosion.
    lum=patch[:,:,0]*.2126+patch[:,:,1]*.7152+patch[:,:,2]*.0722
    gray=np.clip(255-(lum-bg)*255/max(1,235-bg),0,255).astype(np.uint8)
    canvas=np.full((h,w),255,np.uint8);canvas[t:b,l:r]=gray
    output=Image.fromarray(canvas).convert('RGB')
    return output if paragraph_ink(output) is not None else None


def rescue_panel(image,language,items,reader=None):
    if language!='한국어':return None
    normalized=normalize_dark_panel(image)
    if normalized is None:return None
    result=rescue(normalized,language,items,reader=reader)
    if result is None:return None
    text,boxes,meta=result
    return text,boxes,dict(meta,type='paragraph_dark_panel_rescue')
