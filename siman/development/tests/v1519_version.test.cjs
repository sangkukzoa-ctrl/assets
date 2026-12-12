/* v1.5.19 regression: conversation-level phrase ranking, adaptive pacing that keeps
   the v1.5.4 fifteen-minute 429 floor, pacing state carried across a resume, and a
   search screen that stays disabled until the archive has been read. */
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const root=path.resolve(__dirname,'..');
const read=f=>fs.readFileSync(path.join(root,f),'utf8');
const app=f=>read(path.join('app',f));
const manifest=JSON.parse(app('manifest.json'));
const coreSrc=app('core.js'),pageSrc=app('page.js'),contentSrc=app('content.js'),searchSrc=app('search.js');
const htmlSrc=app('search.html'),csSrc=read('installer/SimanSetup.cs');
const stripComments=s=>s.replace(/\/\*[\s\S]*?\*\//g,'').replace(/(^|[^:])\/\/[^\n]*/g,'$1');
const cases=[];
const ok=(name,fn)=>cases.push([name,fn]);

function coreContext(){
 const c={console,Date,URL,URLSearchParams,Math,JSON,Set,Map,RegExp,String,Number,Array,Object,Error};
 c.globalThis=c;vm.createContext(c);vm.runInContext(coreSrc,c);return c.SimanCore;
}
const C=coreContext();
const rec=(key,title,texts,extra={})=>Object.assign({key,provider:'chatgpt',title,url:'',updated:'2026-12-12',complete:true,
 messages:texts.map((t,i)=>({index:i,role:i%2?'assistant':'user',uid:key+'-'+i,text:t}))},extra);

ok('core.js exposes the single build identity',()=>{
 const m=coreSrc.match(/const BUILD_VERSION='([^']+)'/);
 assert.ok(m,'BUILD_VERSION constant missing');
 assert.strictEqual(m[1],manifest.version);
 assert.strictEqual(m[1],'1.5.19');
 assert.ok(/G\.SimanCore=\{BUILD_VERSION,/.test(coreSrc),'BUILD_VERSION is not exported');
});

ok('every version label agrees with the manifest',()=>{
 assert.ok(htmlSrc.includes('v'+manifest.version),'options page label drifted');
 assert.ok(csSrc.includes('AppVersion = "'+manifest.version+'"'),'installer version drifted');
 assert.strictEqual(manifest.version,'1.5.19');
});

ok('the bridge tag stays at v1518 for installed profiles',()=>{
 const a=pageSrc.match(/TAG='([^']+)'/),b=contentSrc.match(/TAG='([^']+)'/);
 assert.ok(a&&b,'bridge tag missing');
 assert.strictEqual(a[1],b[1]);
 assert.strictEqual(a[1],'siman-heart-v1518','changing the tag orphans every installed profile');
});

ok('a phrase bonus is counted once per conversation, not once per row',()=>{
 const phrase=rec('p','준법 정신',['준법 정신','준법 정신','준법 정신']);
 const plain=rec('q','준법 정신',['준법 그리고 정신','준법 그리고 정신','준법 그리고 정신']);
 const r=C.search([phrase,plain],'준법 정신',{}, {});
 const gP=r.groups.find(g=>g.key==='p'),gQ=r.groups.find(g=>g.key==='q');
 assert.ok(gP&&gQ,'both conversations must be found');
 assert.strictEqual(gP.phrase,true,'phrase conversation not flagged');
 assert.strictEqual(gQ.phrase,false,'non-adjacent tokens must not be flagged as a phrase');
 assert.strictEqual(gP.score-gQ.score,25,'phrase bonus must be added once (25), not once per matching row');
});

ok('conversations holding the phrase come first as a block',()=>{
 const phrase=rec('p','제목',['준법 정신']);
 const plain=rec('q','제목',['준법 그리고 정신','준법 그리고 정신','준법 그리고 정신','준법 그리고 정신','준법 그리고 정신','준법 그리고 정신']);
 const r=C.search([plain,phrase],'준법 정신',{},{});
 assert.strictEqual(r.groups[0].key,'p','phrase block must sort ahead of a higher-scoring loose match');
 assert.strictEqual(r.phraseConversations,1,'phraseConversations must report the block size');
});

ok('pacing widens while healthy and decays back to base',()=>{
 assert.ok(/PACE_BASE_MS=2700/.test(pageSrc),'base interval changed');
 assert.ok(/PACE_MAX_MS=15000/.test(pageSrc),'ceiling changed');
 const d=Number((pageSrc.match(/PACE_DECAY=([0-9.]+)/)||[])[1]);
 assert.ok(d>0&&d<1,'decay factor must be between 0 and 1');
 assert.ok(pageSrc.includes('paceMs=Math.max(PACE_BASE_MS,Math.round(paceMs*PACE_DECAY))'),'success path does not decay the interval');
 assert.ok(pageSrc.includes('rateStreak=0'),'success path does not reset the 429 streak');
});

ok('the v1.5.4 fifteen-minute 429 floor is preserved',()=>{
 const base=pageSrc.match(/RATE_BASE_MS=([^,]+),RATE_MAX_MS=([^;]+);/);
 assert.ok(base,'rate constants missing');
 const b=Function('return '+base[1])(),m=Function('return '+base[2])();
 assert.ok(b>=15*60*1000,'first 429 must wait at least fifteen minutes');
 assert.ok(m>=b&&m<=60*60*1000,'ceiling must stay between the floor and one hour');
 assert.ok(pageSrc.includes('Math.pow(2,rateStreak-1)'),'repeated limits must back off further');
});

ok('pacing state survives a paused or cancelled run',()=>{
 const carried=(pageSrc.match(/,rateStreak,paceMs\}/g)||[]).length;
 assert.ok(carried>=2,'the paused and cancelled DONE exits must carry rateStreak and paceMs (found '+carried+')');
 assert.ok(pageSrc.includes('result.rateStreak=rateStreak;result.paceMs=paceMs'),'the normal DONE exit does not carry the pacing state');
 assert.ok(/scanChatGPT\(\{resumeOnly=false,rateStreak:carryStreak=0,paceMs:carryPace=0\}/.test(pageSrc),'scanChatGPT does not accept the carried state');
 assert.ok(pageSrc.includes('rateStreak:Number(previous.last?.[p]?.rateStreak||0)')===false,'search.js carries it, not page.js');
 assert.ok(searchSrc.includes('rateStreak:Number(previous.last?.[p]?.rateStreak||0)'),'search.js does not carry the state into the next run');
});

ok('the search screen is disabled until the archive is read',()=>{
 assert.ok(searchSrc.includes('function setSearchReady(ready,note)'),'gate helper missing');
 assert.ok(searchSrc.includes("setSearchReady(false,'저장된 원문을 읽는 중입니다."),'gate is not closed at boot');
 assert.ok(searchSrc.includes('if(!searchReady){'),'doSearch does not honour the gate');
 assert.ok(/setSearchReady\(true/.test(searchSrc),'the gate is never opened');
});

ok('the apply path accepts both v1.5.18 and v1.5.19 runners',()=>{
 const m=searchSrc.match(/const APPLY_VERSIONS=\[([^\]]+)\]/);
 assert.ok(m,'APPLY_VERSIONS missing');
 assert.ok(m[1].includes("'1.5.18'")&&m[1].includes("'1.5.19'"),'a live v1.5.18 runner must stay applicable');
});

ok('auto-resume counts only real failures',()=>{
 assert.ok(searchSrc.includes('autoResumeStreak=(r?.ok||r?.already)?0:autoResumeStreak+1'),'an in-flight run still counts as a failure');
 assert.ok(searchSrc.includes('if(autoResumeStreak>=5)'),'the stop condition is missing');
 assert.ok(searchSrc.includes('setInterval(()=>maybeAutoResumeChatGPT().catch(e=>debug(\'AUTO_RESUME_ERROR\',e.message,\'WARN\',\'chatgpt\')),60000)'),'the sweep must stay at sixty seconds');
});

(async()=>{
 let failed=0;
 for(const [name,fn] of cases){
  try{await fn();console.log('ok   '+name)}
  catch(e){failed++;console.error('FAIL '+name+' :: '+e.message)}
 }
 console.log((failed?'FAILED ':'PASS ')+(cases.length-failed)+'/'+cases.length);
 process.exit(failed?1:0);
})();
