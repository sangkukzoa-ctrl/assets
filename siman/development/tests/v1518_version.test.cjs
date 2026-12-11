/* v1.5.18 regression: one build identity across both worlds, verified tab reload,
   and Grok lineage that survives a parent missing from the payload. */
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const root=path.resolve(__dirname,'..');
const read=f=>fs.readFileSync(path.join(root,f),'utf8');
const app=f=>read(path.join('app',f));
const manifest=JSON.parse(app('manifest.json'));
const coreSrc=app('core.js'),pageSrc=app('page.js'),contentSrc=app('content.js'),searchSrc=app('search.js');
const grokSrc=app('grok-web.js'),htmlSrc=app('search.html'),csSrc=read('installer/SimanSetup.cs');
const stripComments=s=>s.replace(/\/\*[\s\S]*?\*\//g,'').replace(/(^|[^:])\/\/[^\n]*/g,'$1');
const cases=[];
const ok=(name,fn)=>cases.push([name,fn]);

ok('core.js exposes the single build identity',()=>{
 const m=coreSrc.match(/const BUILD_VERSION='([^']+)'/);
 assert.ok(m,'BUILD_VERSION constant missing');
 assert.strictEqual(m[1],manifest.version);
 assert.ok(/G\.SimanCore=\{BUILD_VERSION,/.test(coreSrc),'BUILD_VERSION is not exported');
});

ok('every version label agrees with the manifest',()=>{
 assert.ok(htmlSrc.includes('v'+manifest.version),'options page label drifted');
 assert.ok(csSrc.includes('AppVersion = "'+manifest.version+'"'),'installer version drifted');
});

ok('the page world never reads chrome.runtime for its version',()=>{
 assert.ok(!stripComments(pageSrc).includes('chrome.runtime.getManifest'),'page.js still reads chrome.runtime');
 assert.ok(pageSrc.includes('SimanCore'),'page.js does not read the shared identity');
 assert.ok(/const VERSION=String\(C\?\.BUILD_VERSION\|\|''\)/.test(pageSrc),'page.js does not derive VERSION from core.js');
});

ok('a runner from an older build is replaced, not kept',()=>{
 assert.ok(pageSrc.includes('previous.__build===VERSION'),'stale runner guard missing');
 assert.ok(/previous\.stop\?\.\(\)/.test(pageSrc),'stale runner is never stopped');
 assert.ok(pageSrc.includes('__build:VERSION'),'runner does not stamp its build');
});

ok('both worlds share one bridge tag',()=>{
 const a=pageSrc.match(/TAG='([^']+)'/),b=contentSrc.match(/TAG='([^']+)'/);
 assert.ok(a&&b,'bridge tag missing');
 assert.strictEqual(a[1],b[1]);
 assert.strictEqual(a[1],'siman-heart-v1518');
});

ok('the isolated world prefers the shared identity',()=>{
 assert.ok(contentSrc.includes('SimanCore.BUILD_VERSION'),'content.js ignores core.js');
 assert.ok(searchSrc.includes('SimanCore.BUILD_VERSION'),'search.js ignores core.js');
});

ok('reload is verified by a nonce instead of trusting status complete',()=>{
 const code=stripComments(searchSrc);
 assert.strictEqual((code.match(/chrome\.tabs\.reload\(/g)||[]).length,1,'raw reload still used outside reloadTab');
 assert.ok(/async function reloadTab\(id\)/.test(code),'reloadTab missing');
 assert.ok(code.includes('__simanReloadNonce'),'nonce marker missing');
 assert.strictEqual((code.match(/await reloadTab\(/g)||[]).length,5,'not every reload call site was migrated');
 assert.ok(code.includes("sawLoading"),'loading state is not observed');
});

ok('the version mismatch message names both sides',()=>{
 assert.ok(searchSrc.includes("'수집기 버전 연결 실패: 확장 '+VERSION+' / 수집기 '"),'diagnostic message lost the collector version');
});

function grokBoot(){
 const ctx={console,Map,Set,String,Array,Object,Error,URL,AbortController,setTimeout,clearTimeout,
  location:{hostname:'grok.com',origin:'https://grok.com'},
  SimanCore:{record:(provider,id,title,messages,extra)=>Object.assign({provider,id,title,messages},extra)}};
 ctx.globalThis=ctx;
 vm.createContext(ctx);
 vm.runInContext(grokSrc,ctx);
 return ctx.SimanGrokWeb;
}
const CID='11111111-1111-1111-1111-111111111111';
const A='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa';
const B='bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';
const GONE='99999999-9999-9999-9999-999999999999';
const meta={conversation:{conversationId:CID,title:'t'}};

ok('a parent missing from the payload does not break the lineage',()=>{
 const g=grokBoot();
 const nodes={responseNodes:[{responseId:A,parentResponseId:GONE},{responseId:B,parentResponseId:A}]};
 const responses={responses:[
  {responseId:A,sender:'human',message:'질문',createTime:'1'},
  {responseId:B,sender:'assistant',message:'답변',createTime:'2'}]};
 const rec=g.activeMessages(meta,nodes,responses,{});
 assert.strictEqual(rec.messages.length,2);
 assert.strictEqual(rec.messages[0].text,'질문');
 assert.strictEqual(rec.messages[1].text,'답변');
 assert.strictEqual(rec.complete,true);
});

ok('a preferred response id under a missing parent still resolves',()=>{
 const g=grokBoot();
 const nodes={responseNodes:[{responseId:A,parentResponseId:GONE},{responseId:B,parentResponseId:A}]};
 const responses={responses:[
  {responseId:A,sender:'human',message:'질문',createTime:'1'},
  {responseId:B,sender:'assistant',message:'답변',createTime:'2'}]};
 const rec=g.activeMessages(meta,nodes,responses,{responseId:B});
 assert.strictEqual(rec.messages.length,2);
});

ok('a response body that is genuinely absent is still refused',()=>{
 const g=grokBoot();
 const nodes={responseNodes:[{responseId:A,parentResponseId:null},{responseId:B,parentResponseId:A}]};
 const responses={responses:[{responseId:A,sender:'human',message:'질문',createTime:'1'}]};
 assert.throws(()=>g.activeMessages(meta,nodes,responses,{}),/일부가 누락/);
});

ok('an unknown parent id is never placed on the path',()=>{
 const g=grokBoot();
 const nodes={responseNodes:[{responseId:A,parentResponseId:GONE}]};
 const responses={responses:[{responseId:A,sender:'human',message:'질문',createTime:'1'}]};
 const rec=g.activeMessages(meta,nodes,responses,{});
 assert.strictEqual(rec.messages.length,1);
 assert.strictEqual(rec.messages[0].uid,A);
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
