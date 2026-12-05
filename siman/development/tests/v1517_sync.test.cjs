/* v1.5.17 regression: completion must be verifiable, growth must win, conflicts must re-sync. */
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const root=path.resolve(__dirname,'..');
const coreSrc=fs.readFileSync(path.join(root,'app/core.js'),'utf8');
const storeSrc=fs.readFileSync(path.join(root,'app/store.js'),'utf8');
function boot(){
 const data={};
 const chrome={storage:{local:{
  get:async k=>{if(Array.isArray(k)){const o={};for(const x of k)if(x in data)o[x]=data[x];return o}if(typeof k==='string')return k in data?{[k]:data[k]}:{};return {...data}},
  set:async o=>{Object.assign(data,o)},
  remove:async k=>{for(const x of [].concat(k))delete data[x]},
  getKeys:async()=>Object.keys(data)
 }}};
 const ctx={console,chrome,setTimeout,clearTimeout,Promise,Date,JSON,Math,String,Number,Array,Object,Error,RegExp,Map,Set};
 ctx.globalThis=ctx;
 vm.createContext(ctx);
 vm.runInContext(coreSrc,ctx);
 vm.runInContext(storeSrc,ctx);
 return {data,S:ctx.SimanStore};
}
const msg=(role,text,index)=>({role,text,index});
const cases=[];
const ok=(name,fn)=>cases.push([name,fn]);

ok('growth supersedes a shorter complete record',async()=>{
 const {S}=boot();
 const a={provider:'chatgpt',id:'c1',title:'t',source:'web-api',complete:true,expected:2,messages:[msg('user','A',0),msg('assistant','B',1)]};
 const b={provider:'chatgpt',id:'c1',title:'t',source:'web-api',complete:false,messages:[msg('user','A',0),msg('assistant','B',1),msg('user','C',2),msg('assistant','D',3)]};
 const m=S.merge(a,b);
 assert.strictEqual(m.messages.length,4);
 assert.strictEqual(m.complete,true);
 assert.strictEqual(!!m.needsResync,false);
});

ok('shorter capture is rejected',async()=>{
 const {S}=boot();
 const a={provider:'claude',id:'c2',title:'t',source:'web-api',complete:true,expected:4,messages:[msg('user','A',0),msg('assistant','B',1),msg('user','C',2),msg('assistant','D',3)]};
 const b={provider:'claude',id:'c2',title:'t',source:'visited-dom',complete:false,messages:[msg('user','A',0),msg('assistant','B',1)]};
 const m=S.merge(a,b);
 assert.strictEqual(m.messages.length,4);
 assert.strictEqual(m.complete,true);
});

ok('disjoint slices flag needsResync',async()=>{
 const {S}=boot();
 const a={provider:'gemini',id:'c3',title:'t',source:'web-api',complete:true,messages:[msg('user','A',0),msg('assistant','B',1)]};
 const b={provider:'gemini',id:'c3',title:'t',source:'web-api',complete:false,messages:[msg('user','X',0),msg('assistant','Y',1)]};
 const m=S.merge(a,b);
 assert.strictEqual(m.needsResync,true);
 assert.strictEqual(m.complete,false);
});

ok('completeIds enforces expected count',async()=>{
 const {S}=boot();
 await S.save({provider:'deepseek',id:'d1',title:'t',source:'deepseek-web-api',complete:true,expected:6,messages:[msg('user','A',0),msg('assistant','B',1)]});
 assert.strictEqual(JSON.stringify(await S.completeIds('deepseek',['d1'])),'[]');
});

ok('resync clears the skip list and a verified capture restores completeness',async()=>{
 const {S}=boot();
 await S.save({provider:'grok',id:'g1',title:'t',source:'web-api',complete:true,expected:2,messages:[msg('user','A',0),msg('assistant','B',1)]});
 assert.strictEqual(JSON.stringify(await S.completeIds('grok',['g1'])),'["g1"]');
 assert.strictEqual(await S.resync('grok'),1);
 assert.strictEqual(JSON.stringify(await S.completeIds('grok',['g1'])),'[]');
 await S.save({provider:'grok',id:'g1',title:'t',source:'web-api',complete:true,expected:2,messages:[msg('user','A',0),msg('assistant','B',1)]});
 const rec=await S.one('grok:g1');
 assert.strictEqual(rec.complete,true);
 assert.strictEqual(!!rec.needsResync,false);
 assert.strictEqual(JSON.stringify(await S.completeIds('grok',['g1'])),'["g1"]');
});

ok('mark accepts a resync demotion only',async()=>{
 const {S}=boot();
 await S.mark('chatllm','x1','complete');
 await S.mark('chatllm','x1','partial');
 let cat=(await S.getCatalogs()).chatllm;
 assert.strictEqual(cat.x1.status,'complete');
 await S.mark('chatllm','x1','partial','resync');
 cat=(await S.getCatalogs()).chatllm;
 assert.strictEqual(cat.x1.status,'partial');
});

ok('save records an overwrite event when the message count changes',async()=>{
 const {S}=boot();
 await S.save({provider:'chatgpt',id:'c9',title:'t',source:'web-api',complete:false,messages:[msg('user','A',0)]});
 await S.save({provider:'chatgpt',id:'c9',title:'t',source:'web-api',complete:false,messages:[msg('user','A',0),msg('assistant','B',1)]});
 const logs=await S.getDebug();
 assert.ok(logs.some(e=>e.stage==='RECORD_OVERWRITE'),'RECORD_OVERWRITE missing');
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
