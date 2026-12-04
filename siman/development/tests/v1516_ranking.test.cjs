const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const app=p=>fs.readFileSync(path.join(__dirname,'../app',p),'utf8');
function loadCore(){const ctx={console};ctx.globalThis=ctx;vm.createContext(ctx);vm.runInContext(app('core.js'),ctx);return ctx.SimanCore}
const C=loadCore();
function rec(key,title,messages){
 return {key,provider:'chatllm',title,projectName:'',url:'https://apps.abacus.ai/chatllm/?convoId='+key,
  updated:'2026-12-04T10:00:00Z',complete:true,
  messages:messages.map((m,i)=>({index:i,role:m[0],text:m[1],uid:key+'-'+i}))};
}
const keys=r=>Array.from(r.groups,g=>g.key);

// The reported case: typing 준법 정신 returned 정신질환자 / 세부 기준 법.
const records=[
 rec('a','준법 정신',[['assistant','준법 정신이 무엇보다 중요하다']]),
 rec('b','정신질환자',[['assistant','정신질환자의 세부 기준 법을 확인했다']]),
 rec('c','정신력',[['assistant','정신력이 약해졌다']]),
];

// 1. the words together outrank the words scattered
const r=C.search(records,'준법 정신');
assert.deepEqual(keys(r),['a','b'],'both conversations still match, the right one first');
assert.ok(r.groups[0].score>r.groups[1].score,'phrase conversation must score higher');

// 2. the row says which kind of hit it is
const rowA=r.groups[0].rows[0],rowB=r.groups[1].rows[0];
assert.equal(rowA.phrase,true,'준법 정신 is a phrase hit');
assert.equal(rowB.phrase,false,'정신질환자 / 기준 법 is not a phrase hit');
assert.equal(rowA.matched,2);
assert.equal(rowB.matched,2);

// 3. the filter removes the scattered hit instead of only ranking it lower
assert.deepEqual(keys(C.search(records,'준법 정신',null,{exactOnly:true})),['a'],'구문 일치만 must drop the scattered hit');

// 4. a single word has no phrase to require, so the filter stays inert
assert.deepEqual(keys(C.search(records,'정신',null,{exactOnly:true})),keys(C.search(records,'정신')),'one word must not be filtered away');

// 5. a word buried inside a longer word ranks below the same word standing alone
const words=[
 rec('d','준법',[['assistant','준법, 정신을 지켰다']]),
 rec('e','기준법',[['assistant','기준법을 지켰다']]),
];
assert.deepEqual(keys(C.search(words,'준법')),['d','e'],'a standalone word beats the same letters inside 기준법');

// 6. the quoted form keeps working and is never treated as a scattered hit
assert.deepEqual(keys(C.search(records,'"준법 정신"')),['a']);

// 7. exclusion, OR mode and the legacy wrapper are untouched
assert.deepEqual(keys(C.search(records,'준법 정신 -정신질환자')),['a']);
assert.deepEqual(keys(C.search(records,'준법 정신',null,{mode:'or'})).sort(),['a','b','c']);
assert.ok(Array.isArray(C.find(records,'준법 정신')));

// 8. the option is wired from the page to the engine
const html=app('search.html'),ui=app('search.js');
assert.ok(html.includes('id="optExact"'),'missing 구문 일치만 control');
assert.ok(ui.includes("exactOnly:$('optExact')"),'the control must reach the engine');
assert.ok(ui.includes("'구문 일치'")&&ui.includes("'부분 일치'"),'rows must label the hit kind');
assert.ok(ui.includes('row.phrase'),'the label must follow the engine result');

// 9. the default stays the old behaviour so nothing disappears without asking
assert.equal(C.SEARCH_DEFAULTS.exactOnly,false);

console.log('PASS v1.5.16 ranking: 9 groups of assertions');
