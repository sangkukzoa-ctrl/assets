"""Paired frozen Windows OCR on WebCorpus v2, stratified by prior document overlap."""
import hashlib,json,math,unicodedata,sys
from pathlib import Path
from urllib.parse import unquote,urlsplit
from PIL import Image

OLD='3e48fe81b693374a3fb76569d83214a8bc1be9600c207140301b3df9d7c6f8ad'
NEW='952288a6a74ae84f73b91cd5cb99b7ce30610313c9bf21f671935c9f65c7a0ce'
BUILDS={'public':'0.5.0','rc1':'0.5.1-rc.1','rc2':'0.5.1-rc.2'}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def norm(s):return ' '.join(unicodedata.normalize('NFC',s).split())
def key(u):return unquote(urlsplit(u).path).replace('_',' ').strip()
def dist(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        cur=[i]
        for j,y in enumerate(b,1):cur.append(min(prev[j]+1,cur[-1]+1,prev[j-1]+(x!=y)))
        prev=cur
    return prev[-1]
def verify():
    prior=Path('prior/manifest.json');now=Path('corpus-v2/manifest.json')
    assert sha(prior)==OLD and sha(now)==NEW
    a=json.loads(prior.read_text(encoding='utf-8'));b=json.loads(now.read_text(encoding='utf-8'))
    assert a['complete'] and b['complete'] and len(a['records'])==30 and len(b['records'])==15
    assert b['source_manifest_sha256']==OLD
    urls={key(r['source_url']) for r in a['records']};revs={r['revision'] for r in a['records'] if r['revision']};titles={norm(r['title']) for r in a['records']}
    texts={norm(r['text']) for r in a['records']};seen=set();seen_rev=set();rows=[]
    for r in b['records']:
        u=key(r['source_url']);rev=r['revision'];title=norm(r['title']);t=norm(r['raw_inner_text'])
        assert u not in seen and rev and rev not in seen_rev and t not in texts and t==r['text']
        assert hashlib.sha256(r['raw_inner_text'].encode()).hexdigest()==r['text_sha256']
        overlap=u in urls or rev in revs or title in titles
        seen.add(u);seen_rev.add(rev);texts.add(t)
        dims=[]
        for theme in ('light','dark'):
            item=r[theme];p=Path('corpus-v2/images')/item['filename']
            assert sha(p)==item['sha256']
            with Image.open(p) as im:
                assert im.format=='PNG';dims.append(im.size);im.verify()
            rows.append({'filename':item['filename'],'sha256':item['sha256'],'theme':theme,
                         'background':r['dark']['background'],'source_overlap':overlap,'chars':len(t),'text':t})
        assert dims[0]==dims[1] and r['light']['sha256']!=r['dark']['sha256']
    assert len(rows)==30 and len({r['filename'] for r in rows})==30
    assert sum(r['source_overlap'] for r in rows)==6
    assert {p.name for p in Path('corpus-v2/images').iterdir()}=={r['filename'] for r in rows}
    return rows
def load(path,version,rows):
    records=[json.loads(x) for x in Path(path).read_text(encoding='utf-8-sig').splitlines() if x.strip()]
    hashes={r['filename']:r['sha256'] for r in rows}
    assert len(records)==30 and {r['filename'] for r in records}==hashes.keys()
    assert all(r['sha256']==hashes[r['filename']] and not r['failed'] and r['settings']==['자동','한국어',True,'모그리',version] and isinstance(r['result'],str) and math.isfinite(r['elapsed_seconds']) and r['elapsed_seconds']>=0 for r in records)
    return {r['filename']:r for r in records}
def score():
    rows=verify()
    results={k:load(k+'-audit.jsonl',v,rows) for k,v in BUILDS.items()}
    for r in rows:
        ref=r.pop('text')
        r['builds']={}
        for k,data in results.items():
            x=data[r['filename']]
            r['builds'][k]={'errors':dist(ref,norm(x['result'])),'mode':x['mode'],'seconds':x['elapsed_seconds'],
                'dark_rescue':any(isinstance(m,dict) and m.get('type')=='paragraph_dark_pixel_rescue' for m in x['messages'])}
    def agg(rs):
        chars=sum(r['chars'] for r in rs)
        if not chars:return None
        result={'count':len(rs),'chars':chars}
        for k in BUILDS:
            errors=sum(r['builds'][k]['errors'] for r in rs)
            result[k]={'errors':errors,'cer':errors/chars,'exact':sum(r['builds'][k]['errors']==0 for r in rs),
                       'seconds':sum(r['builds'][k]['seconds'] for r in rs),'dark_rescue':sum(r['builds'][k]['dark_rescue'] for r in rs)}
        for baseline in ('public','rc1'):
            ds=[r['builds']['rc2']['errors']-r['builds'][baseline]['errors'] for r in rs]
            result['rc2_vs_'+baseline]={'improved':sum(x<0 for x in ds),'equal':sum(x==0 for x in ds),'worse':sum(x>0 for x in ds)}
        return result
    groups={'all':rows,'new_sources':[r for r in rows if not r['source_overlap']],'repeated_sources_new_passages':[r for r in rows if r['source_overlap']]}
    for group,rs in list(groups.items()):
        for theme in ('light','dark'):groups[group+'_'+theme]=[r for r in rs if r['theme']==theme]
    for bg in ('#101010','#181818','#242424'):
        groups['dark_'+bg]=[r for r in rows if r['theme']=='dark' and r['background']==bg]
    summary={k:agg(v) for k,v in groups.items()}
    Path('v2-paired-report.json').write_text(json.dumps({'manifest_sha':NEW,'summary':summary,'rows':rows},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=='__main__':
    assert dist('가나다','가마')==2
    if sys.argv[1]=='verify':
        rows=verify();print('Verified 30 PNGs, 15 distinct passages, 12 independent source documents, 3 repeated source documents; no recapture.')
    elif sys.argv[1]=='score':score()
    else:raise ValueError('unknown mode')
