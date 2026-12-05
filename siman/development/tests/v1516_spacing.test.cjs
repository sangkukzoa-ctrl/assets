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
  updated:'2026-12-05T10:00:00Z',complete:true,
  messages:messages.map((m,i)=>({index:i,role:m[0],text:m[1],uid:key+'-'+i})),...extra};
}
const keys=r=>Array.from(r.groups,g=>g.key).sort();
const ZW='\u200b',SH='\u00ad',WJ='\u2060',BOM='\ufeff';
const INVISIBLE=/[\u00ad\u200b-\u200f\u2060\ufeff]/g;

// Bodies copied out of a rendered page can carry zero-width characters that
// NFKC keeps and /\s/ does not match. They must not split a word.
const records=[
 rec('zw','보이지 않는 문자',[['user','마'+ZW+'군이 '+ZW+'3000원을 요구했다']]),
 rec('sh','소프트 하이픈',[['user','마'+SH+'군 이야기']]),
 rec('wj','워드 조이너',[['user','마'+WJ+'군 메모']]),
 rec('bom','바이트 순서 표식',[['user','마'+BOM+'군 기록']]),
 rec('sp','정상 표기',[['user','마 군 합의'],['assistant','마군은 과하다']]),
 rec('plain','무관',[['user','오늘 날씨']]),
];
const ALL=['bom','sh','sp','wj','zw'];

// 1. an invisible character inside a word never hides the record
assert.deepEqual(keys(C.search(records,'마군')),ALL,'ZWSP/SHY/WJ/BOM must not split a word');
assert.deepEqual(keys(C.search(records,'마 군')),ALL,'the spaced query must reach the same records');

// 2. the query itself may carry an invisible character
assert.deepEqual(keys(C.search(records,'마'+ZW+'군')),ALL,'invisible characters in the query are stripped too');

// 3. strict spacing keeps working, and the phrase filter is not dead
assert.deepEqual(keys(C.search(records,'마 군',null,{ignoreSpace:false})),ALL,'with spacing on the space is a word break, so both words still match');
const strict=C.search(records,'마 군',null,{ignoreSpace:false,exactOnly:true});
assert.deepEqual(keys(strict),['sp'],'strict spacing + phrase filter must not return zero rows');
assert.equal(strict.groups[0].rows.length,1);
assert.equal(strict.groups[0].rows[0].index,0);
assert.equal(strict.groups[0].rows[0].phrase,true,'the phrase flag must be true when the words are adjacent');

// 4. a regex sees the text as it reads, spaces included
assert.deepEqual(keys(C.search(records,'/마 군/')),['sp'],'regex must see the real space');
assert.deepEqual(keys(C.search(records,'/마군/')),ALL,'a glued regex still matches the glued word');
assert.deepEqual(keys(C.search(records,'/마\\s*군/')),ALL,'a regex can express its own spacing');

// 5. exclusion follows the same rule
assert.deepEqual(keys(C.search(records,'마군 -/마 군/')),['bom','sh','wj','zw'],'an excluded regex must use the same text as a positive one');

// 6. highlight ranges still land on the visible characters
const hit=C.search(records,'마군').groups.find(g=>g.key==='zw').rows[0];
const marked=Array.from(hit.snippetRanges,r=>hit.snippet.slice(r[0],r[1]));
assert.ok(marked.length>0,'a highlight range is expected');
assert.ok(marked.every(x=>x.replace(INVISIBLE,'')==='마군'),'range must cover the visible word: '+JSON.stringify(marked));

// 7. the option controls the page reads must still exist
const html=app('search.html');
for(const id of ['searchMode','optSpace','optFuzzy','optExact'])assert.ok(html.includes('id="'+id+'"'),'missing control '+id);

console.log('PASS v1.5.16 spacing: 7 groups of assertions');
