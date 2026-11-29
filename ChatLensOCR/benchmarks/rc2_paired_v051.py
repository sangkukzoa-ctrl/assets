"""Paired exact frozen public corpus comparison, no private input."""
import hashlib,json,math,unicodedata
from pathlib import Path

PIN={
 'corpus/manifest.json':'3e48fe81b693374a3fb76569d83214a8bc1be9600c207140301b3df9d7c6f8ad',
 'rc1-corpus/candidate-audit.jsonl':'b7ae68fc1a0a6a342fda24c40678d5c52dcaeef6664403a13fa1bc2b5f7e9530',
 'rc1-stress/stress/manifest.json':'acb89d92973c14e772f9a56592444d3290d8a50aa8143b2948bcb1387961eee0',
 'rc1-stress/new-audit.jsonl':'b4bdbeb8a9ddf3915c413c68b5681563a4191e8cf7dec8b830e676a6d4e96985'
}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def norm(s):return ' '.join(unicodedata.normalize('NFC',s).split())
def dist(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        cur=[i]
        for j,y in enumerate(b,1):cur.append(min(prev[j]+1,cur[-1]+1,prev[j-1]+(x!=y)))
        prev=cur
    return prev[-1]
def audit(path,version,names):
    rows=[json.loads(x) for x in Path(path).read_text(encoding='utf-8-sig').splitlines() if x.strip()]
    assert len(rows)==len(names) and {r['filename'] for r in rows}==names
    assert all(not r['failed'] and r['settings']==['자동','한국어',True,'모그리',version] and isinstance(r['result'],str) and math.isfinite(r['elapsed_seconds']) and r['elapsed_seconds']>=0 for r in rows)
    return {r['filename']:r for r in rows}
def compare(root,old,new,count):
    root=Path(root);rs=json.loads((root/'manifest.json').read_text(encoding='utf-8'))['records']
    names={r['filename'] for r in rs};assert len(rs)==len(names)==count
    a=audit(old,'0.5.1-rc.1',names);b=audit(new,'0.5.1-rc.2',names)
    out=[]
    for r in rs:
        n=r['filename'];x,y=a[n],b[n]
        assert sha(root/'images'/n)==r['sha256']==x['sha256']==y['sha256']
        gt=norm(r['text']);assert gt
        out.append({'filename':n,'group':r.get('condition',r.get('split','original')),'chars':len(gt),
                    'old_errors':dist(gt,norm(x['result'])),'new_errors':dist(gt,norm(y['result'])),
                    'old_seconds':x['elapsed_seconds'],'new_seconds':y['elapsed_seconds'],
                    'mode_changed':x['mode']!=y['mode'],'raw_changed':any(x.get(k)!=y.get(k) for k in ('result','ocr_lines','icons','messages')),
                    'dark_rescue':any(isinstance(t,dict) and t.get('type')=='paragraph_dark_pixel_rescue' for t in y['messages'])})
    return out
def agg(rows):
    n=sum(x['chars'] for x in rows);a=sum(x['old_errors'] for x in rows);b=sum(x['new_errors'] for x in rows)
    return {'count':len(rows),'chars':n,'old_errors':a,'new_errors':b,'old_cer':a/n,'new_cer':b/n,
            'improved':sum(x['new_errors']<x['old_errors'] for x in rows),'equal':sum(x['new_errors']==x['old_errors'] for x in rows),'worse':sum(x['new_errors']>x['old_errors'] for x in rows),
            'old_seconds':sum(x['old_seconds'] for x in rows),'new_seconds':sum(x['new_seconds'] for x in rows),
            'raw_changed':sum(x['raw_changed'] for x in rows),'mode_changed':sum(x['mode_changed'] for x in rows),'dark_rescue':sum(x['dark_rescue'] for x in rows)}
def main():
    for p,digest in PIN.items():assert sha(p)==digest,p
    a=compare('corpus','rc1-corpus/candidate-audit.jsonl','candidate-audit.jsonl',30)
    b=compare('rc1-stress/stress','rc1-stress/new-audit.jsonl','candidate-stress-audit.jsonl',84)
    assert sum(r['old_errors'] for r in a)==139 and sum(r['old_errors'] for r in b)==1218
    assert sum(r['old_errors'] for r in b if r['group']=='inverted')==804
    unchanged=a+[r for r in b if r['group']!='inverted']
    gate=not any(r['raw_changed'] or r['mode_changed'] or r['dark_rescue'] for r in unchanged) and not any(r['new_errors']>r['old_errors'] or r['mode_changed'] for r in a+b)
    report={'corpus':agg(a),'stress':agg(b),'stress_by_condition':{c:agg([r for r in b if r['group']==c]) for c in ('small75','large125','jpeg50','inverted')},'unchanged_bright_gate':gate,'rows':a+b}
    Path('rc2-paired-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='rows'},ensure_ascii=False))
    assert gate,'Regression gate failed; inspect saved report before release'
if __name__=='__main__':main()
