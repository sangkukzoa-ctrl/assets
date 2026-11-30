"""Compare fixed RC2 observations with candidate on identical public input.
All comparisons are paired; never recapture or modify a ground truth.
"""
import hashlib,json,math,unicodedata
from pathlib import Path
from urllib.parse import unquote,urlsplit

PIN={
'corpus/manifest.json':'3e48fe81b693374a3fb76569d83214a8bc1be9600c207140301b3df9d7c6f8ad',
'rc2-corpus/candidate-audit.jsonl':'bc90e325f3034e33ceaec8f7267f9d17978810685e91eec558e6e499478686a8',
'stress/stress/manifest.json':'acb89d92973c14e772f9a56592444d3290d8a50aa8143b2948bcb1387961eee0',
'rc2-stress/candidate-stress-audit.jsonl':'adcbe5890813264c45a12586969b4a71bfba89a19f6955823dc6978f76391819',
'v2/manifest.json':'952288a6a74ae84f73b91cd5cb99b7ce30610313c9bf21f671935c9f65c7a0ce',
'rc2-v2/rc2-audit.jsonl':'d168bdc2bd888e68dc0f59edaf676428c85ac8d886865e39adf498ef805b0444',
'rc2-v2/v2-paired-report.json':'4335d64743cb2280b00f4fd7b06d4ac08917c969640aa7bda95d1d34e9849d7c'}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def norm(s):return ' '.join(unicodedata.normalize('NFC',s).split())
def dist(a,b):
    old=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        cur=[i]
        for j,y in enumerate(b,1):cur.append(min(old[j]+1,cur[-1]+1,old[j-1]+(x!=y)))
        old=cur
    return old[-1]
def records():
    a=read('corpus/manifest.json')['records'];b=read('stress/stress/manifest.json')['records']
    c=read('v2/manifest.json')['records'];prior={r['filename']:r for r in read('rc2-v2/v2-paired-report.json')['rows']}
    assert len(a)==30 and len(b)==84 and len(c)==15 and len(prior)==30
    out=[]
    for row in c:
        assert hashlib.sha256(row['raw_inner_text'].encode()).hexdigest()==row['text_sha256']
        assert norm(row['raw_inner_text'])==row['text']
        for theme in ('light','dark'):
            item=row[theme];p=prior[item['filename']]
            assert p['theme']==theme and p['chars']==len(row['text'])
            out.append(dict(item,text=row['text'],theme=theme,source_overlap=p['source_overlap']))
    assert sum(r['source_overlap'] for r in out)==6
    return [('v1','corpus',a,'rc2-corpus/candidate-audit.jsonl'),('stress','stress/stress',b,'rc2-stress/candidate-stress-audit.jsonl'),('v2','v2',out,'rc2-v2/rc2-audit.jsonl')]
def check_inputs():
    for path,d in PIN.items():assert sha(path)==d,path
    for group,root,rows,old in records():
        assert len(rows)==len({r['filename'] for r in rows})
        for r in rows:assert sha(Path(root,'images',r['filename']))==r['sha256']
        assert {p.name for p in Path(root,'images').iterdir()}=={r['filename'] for r in rows}
def load(path,version,rows):
    rec=[json.loads(x) for x in Path(path).read_text(encoding='utf-8-sig').splitlines() if x.strip()]
    hashes={r['filename']:r['sha256'] for r in rows}
    assert len(rec)==len(hashes) and {r['filename'] for r in rec}==hashes.keys()
    assert all(not r['failed'] and r['sha256']==hashes[r['filename']] and r['settings']==['자동','한국어',True,'모그리',version] and isinstance(r['result'],str) and math.isfinite(r['elapsed_seconds']) and r['elapsed_seconds']>=0 for r in rec)
    return {r['filename']:r for r in rec}
def compare():
    check_inputs();out=[]
    for group,root,rows,old in records():
        a=load(old,'0.5.1-rc.2',rows);b=load(group+'-audit.jsonl','0.5.1-rc.3',rows)
        for r in rows:
            n=r['filename'];x,y=a[n],b[n];gt=norm(r['text'])
            out.append({'group':group,'filename':n,'theme':r.get('theme'),'source_overlap':r.get('source_overlap'),'condition':r.get('condition'),'chars':len(gt),'old_errors':dist(gt,norm(x['result'])),'new_errors':dist(gt,norm(y['result'])),'old_seconds':x['elapsed_seconds'],'new_seconds':y['elapsed_seconds'],'mode_changed':x['mode']!=y['mode'],'raw_changed':any(x.get(k)!=y.get(k) for k in ('result','ocr_lines','icons','messages')),'panel_rescue':any(isinstance(m,dict) and m.get('type')=='paragraph_dark_panel_rescue' for m in y['messages'])})
    assert len(out)==144
    def agg(rs):
        c=sum(r['chars'] for r in rs);a=sum(r['old_errors'] for r in rs);b=sum(r['new_errors'] for r in rs)
        return dict(count=len(rs),chars=c,old_errors=a,new_errors=b,old_cer=a/c,new_cer=b/c,improved=sum(r['new_errors']<r['old_errors'] for r in rs),equal=sum(r['new_errors']==r['old_errors'] for r in rs),worse=sum(r['new_errors']>r['old_errors'] for r in rs),raw_changed=sum(r['raw_changed'] for r in rs),mode_changed=sum(r['mode_changed'] for r in rs),panel_rescue=sum(r['panel_rescue'] for r in rs),old_seconds=sum(r['old_seconds'] for r in rs),new_seconds=sum(r['new_seconds'] for r in rs))
    v1=[r for r in out if r['group']=='v1'];stress=[r for r in out if r['group']=='stress'];v2=[r for r in out if r['group']=='v2'];light=[r for r in v2 if r['theme']=='light'];dark=[r for r in v2 if r['theme']=='dark'];ind=[r for r in dark if not r['source_overlap']];dev=[r for r in dark if r['source_overlap']]
    assert [sum(r['old_errors'] for r in rs) for rs in (v1,stress,v2,light,dark,ind,dev)]==[139,616,918,150,768,673,95]
    unchanged=v1+stress+light
    gate=not any(r['raw_changed'] or r['mode_changed'] or r['panel_rescue'] for r in unchanged) and not any(r['mode_changed'] or r['new_errors']>r['old_errors'] for r in out)
    summary={k:agg(rs) for k,rs in [('v1',v1),('stress',stress),('v2',v2),('v2_light',light),('v2_dark',dark),('v2_dark_independent',ind),('v2_dark_development',dev)]}
    report={'summary':summary,'unchanged_129_and_no_regression_gate':gate,'rows':out}
    Path('rc3-paired-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='rows'},ensure_ascii=False))
    assert gate,'Regression detected; saved report is mandatory review'
if __name__=='__main__':
    import sys
    assert dist('가나다','가마')==2
    if sys.argv[1]=='verify':check_inputs();print('Verified 144 frozen public images and all baseline audit hashes')
    elif sys.argv[1]=='score':compare()
    else:raise ValueError('unknown command')
