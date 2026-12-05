"""Parity audit for standalone candidate and exact existing production backend."""
import hashlib,json,sys,subprocess,argparse,time
from pathlib import Path
import cv2,numpy as np
from PIL import Image
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import ffxiv_visual_candidate_v1 as candidate
import visual_domain_profile_v1 as d
import domain_stroke_preserve_v2 as v
import jamo_baselines_v1 as b
import tess_backend
COHORTS=(
 ("prior","old","a3829a1f461b85601a9a946413b7bbdc0f36bcc12cdeb895114ba1c2510d33e7",72),
 ("domain","domain-old","d5ef2875f763fae4e92d3ffa9091d5c5f880a12fb1aec470c7eecc0d863b6d60",72),
 ("preserve","preserve-old","484f823c586112c4efe292d7fc8a71201858b12f28d91ed5b6bcd5f2f1de7cb0",162),
 ("router","router-old","b09a61a00d246ca824edb7f674e99c579714f750ac75559b2ca4e6fca319428d",216))
def selftest():
    a=Image.new("RGB",(100,48),(25,25,25));calls=[]
    def backend(im,mode,language,**kw):
        calls.append((im.size,mode,language,kw))
        return "가 Lv ??",[{"text":"가","score":.9,"box":(50,50,80,80)},{"text":"?","score":.8,"box":(0,0,10,10)},{"text":"나","score":.7,"box":(float("nan"),1,20,20)}],92
    text,boxes,conf,m=candidate.read_candidate(a,"opening",backend=backend,origin=(100,200))
    assert text=="가 Lv ??" and conf==92
    assert calls==[((340,184),"파판14","한국어",{"psm":7,"tess_lang":"kor+eng"})]
    assert boxes==[{"text":"가","score":.9,"box":(110.,210.,120.,220.)}]
    assert m["rejected_boxes"]==2 and m["experimental"] and not m["human_verified"]
    assert candidate.prepare_row(a,"stroke_v2")[0].size==a.size
    for image,method in ((a,"bad"),(Image.new("RGB",(4,4)),"opening")):
        try:candidate.prepare_row(image,method)
        except ValueError:pass
        else:raise AssertionError("bad input accepted")
    print("RUNTIME candidate tests PASS",flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--exe",required=True);p.add_argument("--tessdata",required=True);p.add_argument("--previous",required=True);args=p.parse_args()
    cv2.setNumThreads(1);selftest()
    parity={}
    for name,folder,sha,count in COHORTS:
        root=Path(folder);assert d.sha(root/"manifest.json")==sha
        rs=json.loads((root/"manifest.json").read_text(encoding="utf-8"))["records"];assert len(rs)==count
        for r in rs:
            path=root/"images"/r["filename"];assert d.sha(path)==r["sha256"]
            im=Image.open(path).convert("RGB");a=np.array(im)
            # Prior corpus was originally evaluated as grayscale; equal RGB
            # channels preserve luminance. Domain metadata differs by input
            # rank but the gate and pixel output do not use chroma features.
            original=np.array(im.convert("L")) if name=="prior" else a
            old={"opening":b.prepare(d.luminance(original),"opening"),"domain_v1":d.gated(original)[0],"stroke_v2":v.restore(original)[0]}
            # PIL convert L and cv2 grayscale can differ on RGB by 1; use
            # actual grayscale source as three repeated channels for prior.
            if name=="prior":im=Image.fromarray(original).convert("RGB")
            for k in candidate.METHODS:
                got,_=candidate.prepare_row(im,k)
                assert np.array_equal(np.array(got),old[k]),(name,r["filename"],k)
        parity[name]={"rows":count,"pixel_checks":count*3}
        print("RUNTIME PARITY",name,count,flush=True)
    # The actual unchanged app backend is used, with a test-only resolver
    # for the explicitly installed engine. No import of app GUI required.
    exe=str(Path(args.exe).resolve());data=str(Path(args.tessdata).resolve())
    tess_backend.resolve_tesseract_paths=lambda:(exe,data)
    prev=Path(args.previous);cfg=json.loads((prev/"audit/config.json").read_text(encoding="utf-8"))
    current={"executable_sha256":d.sha(Path(exe)),"traineddata":{k:d.sha(Path(data)/(k+".traineddata")) for k in ("kor","eng")},"opencv":cv2.__version__,"numpy":np.__version__,"pillow":Image.__version__}
    same=all(cfg.get(k)==val for k,val in current.items())
    root=Path("domain-old");rs=json.loads((root/"manifest.json").read_text(encoding="utf-8"))["records"];rows=[]
    for i,r in enumerate(rs):
        im=Image.open(root/"images"/r["filename"]).convert("RGB")
        record=json.loads((prev/"audit"/f"row{i:03d}.json").read_text(encoding="utf-8"))
        assert record["source_sha256"]==r["sha256"]
        methods={}
        for k in candidate.METHODS:
            text,boxes,conf,m=candidate.read_candidate(im,k)
            assert all(0<=q["box"][0]<q["box"][2]<=im.width and 0<=q["box"][1]<q["box"][3]<=im.height for q in boxes)
            actual=d.norm(text)
            prior=d.norm(record["methods"][k]["text"])
            methods[k]={"text":actual,"matches_prior":actual==prior,"errors":d.edit(d.norm(r["text"]),actual),"boxes":len(boxes),"rejected_boxes":m["rejected_boxes"],"confidence":conf}
        rows.append({"filename":r["filename"],"sha256":r["sha256"],"methods":methods})
    summary={k:{"errors":sum(r["methods"][k]["errors"] for r in rows),"matched_prior":sum(r["methods"][k]["matches_prior"] for r in rows),"boxes":sum(r["methods"][k]["boxes"] for r in rows),"rejected_boxes":sum(r["methods"][k]["rejected_boxes"] for r in rows)} for k in candidate.METHODS}
    out={"parity":parity,"same_engine_and_packages":same,"backend_sha256":d.sha(Path(tess_backend.__file__)),"candidate_sha256":d.sha(Path(candidate.__file__)),"engine":current,"rows":rows,"summary":summary,"actual_backend_calls":len(rows)*3}
    d.dump(Path("runtime-candidate-report.json"),out)
    print("RUNTIME AUDIT",json.dumps({k:v for k,v in out.items() if k!="rows"},ensure_ascii=False),flush=True)
    if same:assert all(x["matched_prior"]==72 for x in summary.values()),"same environment native output changed"
if __name__=="__main__":main()
