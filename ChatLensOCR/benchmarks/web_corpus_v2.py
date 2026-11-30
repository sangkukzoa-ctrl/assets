"""Capture independent live law paragraphs, paired real browser styles.
Dark appearance is explicitly CSS-rendered, not screenshot color inversion
and not claimed to be a website's native dark mode. No private data.
"""
import hashlib,json,random,time,sys
from pathlib import Path
from urllib.parse import quote,urlsplit,unquote
from web_corpus_v1 import TITLES,SELECTOR,browser,candidates,snap,norm,sha,dump

PRIOR_SHA='3e48fe81b693374a3fb76569d83214a8bc1be9600c207140301b3df9d7c6f8ad'
EXTRA='국민건강보험법|국민연금법|산업안전보건법|주택법|도시가스사업법|관세법|지방세법|지방재정법|국가계약법|공직선거법|상속세 및 증여세법|소득세법|법인세법|부가가치세법|주민등록법|여권법|자동차관리법|공간정보의 구축 및 관리 등에 관한 법률|물환경보전법|대기환경보전법|자연환경보전법|산림자원의 조성 및 관리에 관한 법률|전기사업법|소방기본법|경찰관 직무집행법|청소년 기본법|청소년 보호법|근로복지기본법|장애인복지법|아동복지법|노인복지법|국민기초생활 보장법|사회복지사업법|근로자퇴직급여 보장법|행정심판법|행정소송법|감사원법|국가배상법|헌법재판소법|전자서명법|전자문서 및 전자거래 기본법|공직자윤리법'.split('|')
SEED=2026112902
BACKGROUNDS=['#101010','#181818','#242424']

def key(url):return unquote(urlsplit(url).path).replace('_',' ').strip()
def main(prior,out):
    from playwright.sync_api import sync_playwright
    prior,out=Path(prior),Path(out);assert sha(prior)==PRIOR_SHA
    old=json.loads(prior.read_text(encoding='utf8'))
    assert old['complete'] and len(old['records'])==30
    excluded={key(x['source_url']) for x in old['records']}
    oldtext={norm(x['text']) for x in old['records']}
    oldrevs={x['revision'] for x in old['records'] if x['revision']}
    oldtitles={norm(x['title']) for x in old['records']}
    seen_revs=set();seen_titles=set()
    (out/'images').mkdir(parents=True,exist_ok=False)
    rng=random.Random(SEED);titles=list(dict.fromkeys(TITLES+EXTRA));rng.shuffle(titles)
    records=[];failures=[];seen=set()
    with sync_playwright() as p,browser(p) as b:
        for title in titles:
            if len(records)==15:break
            width=rng.choice([1024,1280,1440]);bg=BACKGROUNDS[len(records)%3]
            context=b.new_context(viewport={'width':width,'height':900},locale='ko-KR',user_agent='ChatLensOCR-PublicDomainBenchmark/2.0 (sequential educational OCR research)')
            page=context.new_page()
            url='https://ko.wikisource.org/wiki/'+quote(('대한민국_'+title if not title.startswith('대한민국헌법') else title).replace(' ','_'))
            paths=[out/'images'/f'web2_{len(records)+1:02d}_{theme}.png' for theme in ('light','dark')]
            try:
                resp=page.goto(url,wait_until='domcontentloaded',timeout=30000)
                if not resp or resp.status!=200 or urlsplit(page.url).hostname!='ko.wikisource.org':raise ValueError('ineligible page')
                canonical=key(page.url)
                if canonical in excluded or canonical in seen:raise ValueError('prior or duplicate source')
                page.evaluate('document.fonts.ready')
                body=page.locator('#mw-content-text').inner_text(timeout=10000)
                if '퍼블릭 도메인' not in body or '제7조' not in body:raise ValueError('public domain notice absent')
                opts=[x for x in candidates(page) if norm(x['text']) not in oldtext]
                if not opts:raise ValueError('no eligible text')
                entry=rng.choice(opts);snap(page,entry,paths[0])
                el=page.locator(SELECTOR).nth(entry['i']);before=el.bounding_box()
                # Re-render the exact element through CSS; do not invert pixels.
                el.evaluate("""(e,bg)=>{
                    e.style.setProperty('background-color',bg,'important');
                    e.style.setProperty('color','#ededed','important');
                    for(const c of e.querySelectorAll('*')){
                       c.style.setProperty('color',c.tagName==='A'?'#9fc9ff':'#ededed','important');
                       c.style.setProperty('background-color','transparent','important');
                    }
                }""",bg)
                after=el.bounding_box()
                if not before or not after or abs(before['width']-after['width'])>0.1 or abs(before['height']-after['height'])>0.1:raise ValueError('layout changed')
                if el.inner_text()!=entry['text']:raise ValueError('text changed')
                snap(page,entry,paths[1])
                if sha(paths[0])==sha(paths[1]):raise ValueError('identical screenshots')
                # The URL may have changed after navigation or screenshots. Check final identity.
                final_url=page.url.split('#')[0];canonical=key(final_url)
                title_final=page.locator('#firstHeading').inner_text(timeout=10000)
                rev=page.evaluate("() => window.mw?.config?.get('wgRevisionId') || null")
                if (urlsplit(final_url).hostname!='ko.wikisource.org' or not rev or canonical in excluded or canonical in seen or rev in oldrevs or rev in seen_revs or norm(title_final) in oldtitles or norm(title_final) in seen_titles):raise ValueError('final document identity overlaps prior corpus')
                text=norm(entry['text']);records.append({'source_url':final_url,'source_key':canonical,'title':title_final,'revision':rev,'captured_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'viewport':[width,900],'browser_version':b.version,'raw_inner_text':entry['text'],'text':text,'text_sha256':hashlib.sha256(entry['text'].encode()).hexdigest(),'dom_index':entry['i'],'light':{'filename':paths[0].name,'sha256':sha(paths[0]),'style':'original'},'dark':{'filename':paths[1].name,'sha256':sha(paths[1]),'style':'CSS re-render','background':bg,'text_color':'#ededed'},'license':'Korean law text, public-domain notice; source attribution retained'})
                seen.add(canonical);seen_revs.add(rev);seen_titles.add(norm(title_final));oldtext.add(text);print('Captured independent pair',len(records),records[-1]['title'],bg,flush=True)
            except Exception as e:
                for f in paths:f.unlink(missing_ok=True)
                failures.append({'url':url,'reason':str(e)[:400]});print('Skip',title,str(e)[:120],flush=True)
            finally:context.close();time.sleep(1.1)
    dump(out/'manifest.json',{'seed':SEED,'source_manifest_sha256':PRIOR_SHA,'complete':len(records)==15,'records':records,'failures':failures,'purpose':'independent paired real DOM screenshot, synthetic CSS dark style; no OCR selection or tuning'})
    if len(records)!=15:raise RuntimeError(f'Incomplete independent corpus: {len(records)}/15')
if __name__=='__main__':main(sys.argv[1],sys.argv[2])
