const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const app=p=>fs.readFileSync(path.join(__dirname,'../app',p),'utf8');
function loadCore(){
 const ctx={console};ctx.globalThis=ctx;vm.createContext(ctx);
 vm.runInContext(app('core.js'),ctx);
 return ctx.SimanCore;
}
const C=loadCore();
function rec(key,title,messages,extra={}){
 return {key,provider:'chatllm',title,projectName:'',url:'https://apps.abacus.ai/chatllm/?convoId='+key,
  updated:'2026-11-30T10:00:00Z',complete:true,
  messages:messages.map((m,i)=>({index:i,role:m[0],text:m[1],uid:key+'-'+i})),...extra};
}
const records=[
 rec('a','마군 3000원 합의',[['user','마군이 3000원을 요구했다'],['assistant','3000원은 과하다'],['user','다른 이야기'],['assistant','마군 관련 마무리']]),
 rec('b','백절불굴 훈련',[['user','백절불굴 정신으로 버텼다'],['assistant','마군은 언급 없음']]),
 rec('c','잡담',[['user','오늘 날씨'],['assistant','맑음']]),
 rec('d','마굼 오타 대화',[['user','마굼 이야기']]),
];
const keys=r=>Array.from(r.groups,g=>g.key);

// 1. grouping: one card per conversation, never one row per hit
const g1=C.search(records,'마군');
assert.deepEqual(keys(g1),['a','b'],'conversation grouping and relevance order');
assert.equal(g1.groups[0].messageCount,2,'two matching messages inside one conversation');
assert.equal(g1.conversations,2);

// 2. multi-term AND
assert.deepEqual(keys(C.search(records,'3000원 마군')),['a']);
assert.deepEqual(keys(C.search(records,'3000원 마군',null,{mode:'or'})).sort(),['a','b']);

// 3. whitespace-insensitive by default, strict when disabled
assert.deepEqual(keys(C.search(records,'마 군')),['a','b']);
assert.deepEqual(keys(C.search(records,'"마 군"')),['a','b'],'quoted phrase ignores spacing by default');
assert.deepEqual(keys(C.search(records,'"마 군"',null,{ignoreSpace:false})),[],'strict spacing keeps the literal phrase');

// 4. wildcard, phrase, exclusion, regex
assert.deepEqual(keys(C.search(records,'마군*')),['a','b']);
assert.deepEqual(keys(C.search(records,'"3000원을 요구"')),['a']);
assert.deepEqual(keys(C.search(records,'마군 -3000원')),['b']);
assert.deepEqual(keys(C.search(records,'/마.은/')),['b'],'regex matches the literal pattern only');
assert.deepEqual(keys(C.search(records,'/마군|마굼/')).sort(),['a','b','d'],'regex alternation');

// 5. Korean initial consonants
assert.deepEqual(keys(C.search(records,'ㅁㄱ')).sort(),['a','b','d'],'initial-consonant search; order among equal scores is not asserted');

// 6. fuzzy (one edit) only when enabled
assert.deepEqual(keys(C.search(records,'마굼')),['d']);
assert.deepEqual(keys(C.search(records,'마군',null,{fuzzy:true})).sort(),['a','b','d']);

// 7. title match ranks first and is flagged
const t=C.search(records,'백절불굴');
assert.equal(t.groups[0].key,'b');
assert.equal(t.groups[0].titleMatch,true);
assert.ok(t.groups[0].titleRanges.length>0);

// 8. snippet ranges point at the real matched characters in the snippet text
const s=C.search(records,'3000원').groups[0].rows[0];
const marked=Array.from(s.snippetRanges,r=>s.snippet.slice(r[0],r[1]));
assert.ok(marked.every(x=>x==='3000원'),'snippet ranges must slice to the matched term: '+JSON.stringify(marked));

// 9. perConversation truncation is reported, not silently dropped
const many=rec('e','많은 일치',Array.from({length:9},(_,i)=>['user','마군 '+i]));
const tr=C.search([many],'마군',null,{perConversation:3});
assert.equal(tr.groups[0].rows.length,3);
assert.equal(tr.groups[0].messageCount,9);
assert.equal(tr.groups[0].rowsTruncated,true);

// 10. provider and role filters still apply
assert.deepEqual(keys(C.search(records,'마군',{provider:'chatgpt'})),[]);
const roleOnly=C.search(records,'마군',{role:'assistant'});
assert.deepEqual(keys(roleOnly),['a','b']);
assert.ok(Array.from(roleOnly.groups[0].rows).every(r=>r.role==='assistant'));

// 11. empty query returns nothing instead of every record
assert.equal(C.search(records,'   ').groups.length,0);

// 12. legacy find() wrapper still returns flat rows for old callers
const flat=C.find(records,'마군');
assert.ok(Array.isArray(flat)&&flat.length>0&&flat[0].key&&flat[0].snippet!=null);

// 13. the UI must use the grouped engine, not the legacy flat list
const ui=app('search.js');
assert.ok(ui.includes('SimanCore.search('),'search.js must call SimanCore.search');
assert.ok(!ui.includes('SimanCore.find('),'search.js must not call the legacy flat find()');
assert.ok(ui.includes('groupCard(')&&ui.includes('highlightRanges('),'grouped renderer missing');
assert.ok(ui.includes("$('hits').querySelectorAll('.hit')"),'selection must be keyed by row, not list index');

// 14. the option controls the UI reads must exist in the page
const html=app('search.html');
for(const id of ['searchMode','optSpace','optFuzzy','queryNote'])assert.ok(html.includes('id="'+id+'"'),'missing control '+id);
const ver=JSON.parse(app('manifest.json')).version;
assert.ok(html.includes('v'+ver),'page version label must match manifest '+ver);

console.log('PASS v1.5.15 search R2: 14 groups of assertions');
