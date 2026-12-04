const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const app=p=>fs.readFileSync(path.join(__dirname,'../app',p),'utf8');
function loadCore(){const ctx={console};ctx.globalThis=ctx;vm.createContext(ctx);vm.runInContext(app('core.js'),ctx);return ctx.SimanCore}
const C=loadCore();

// A real ChatLLM assistant message: the markdown the API returns embeds ChatLLM's
// own layout components, which is exactly what the archive stored verbatim.
const SAMPLE=[
'<box gap={3}>',
'  <row align="start" gap={3}>',
'    <AsyncImage query="Abacus AI ChatLLM official logo" aspectRatio="1:1" maxWidth="88px"/>',
'    <box flex="1" gap={1}>',
'      <row align="center" gap={2}>',
'        **<Entity category="software" value="Abacus.AI ChatLLM" disambig="Abacus AI multi-model chat assistant"/>**',
'        <badge color="success">최우선 후보</badge>',
'      </row>',
'      <text color="secondary" size="xs">월 $10 · API 키 불필요</text>',
'      GPT, Claude, Gemini, DeepSeek, GLM 등을 한 계정으로 이용하는 서비스야.',
'      특히 공식 정책에서 **GLM-5.3과 DeepSeek V4 Pro를 무제한 사용 대상 모델로 명시**하고 있어. <Cite ref="turn739506search0"/>',
'      <Link url="https://abacus.ai/teams/hxi" title="ChatLLM 공식 사이트"/>',
'    </box>',
'  </row>',
'  <divider color="subtle"/>',
'</box>'
].join('\n');

const flat=C.plainText(SAMPLE);

// 1. no layout tag survives
assert.ok(!/[<>]/.test(flat),'flattened text must not contain markup: '+flat);
for(const tag of ['box','row','AsyncImage','badge','text','Cite','Link','divider'])assert.ok(!flat.includes('<'+tag),'tag survived: '+tag);

// 2. the words a reader actually saw are kept
for(const keep of ['Abacus.AI ChatLLM','최우선 후보','월 $10 · API 키 불필요','ChatLLM 공식 사이트','GPT, Claude, Gemini, DeepSeek, GLM 등을 한 계정으로 이용하는 서비스야.'])
 assert.ok(flat.includes(keep),'lost visible text: '+keep);

// 3. attributes that are not labels are dropped
for(const gone of ['turn739506search0','Abacus AI multi-model chat assistant','aspectRatio','88px','secondary'])
 assert.ok(!flat.includes(gone),'attribute leaked into prose: '+gone);

// 4. a Cite whose ref array contains '>' and '/>' must not end the tag early
const arr='결론은 명확하다<Cite refs={["turn924870search1","turn924870search2"]}/>.';
assert.equal(C.plainText(arr),'결론은 명확하다.','citation array must be removed whole');

// 5. fenced and inline code keep real markup untouched
const fenced='설명\n```html\n<box gap={3}>안쪽</box>\n```\n끝';
assert.equal(C.plainText(fenced),fenced,'fenced code must survive verbatim');
const inline='`<Entity value="x"/>` 는 태그다';
assert.equal(C.plainText(inline),inline,'inline code must survive verbatim');

// 6. the platform reminder block is not conversation content
const rem='본문\n<system_reminder>\n내부 지시\n</system_reminder>\n끝';
assert.ok(!C.plainText(rem).includes('내부 지시'),'system_reminder must be removed');
assert.ok(C.plainText(rem).includes('본문'));

// 7. plain text and unknown tags pass through unchanged
assert.equal(C.plainText('그냥 문장입니다.'),'그냥 문장입니다.');
assert.equal(C.plainText(''),'');
assert.equal(C.plainText('<div>본문</div>'),'<div>본문</div>','unknown tags are not ours to strip');

// 8. plainOf memoises and never rewrites the stored source
const m={index:0,role:'assistant',text:SAMPLE};
assert.equal(C.plainOf(m),flat);
assert.equal(C.plainOf(m),C.plainOf(m),'memoised result must be stable');
assert.equal(m.text,SAMPLE,'stored source must not be rewritten');
assert.deepEqual(Object.keys(m),['index','role','text'],'no derived field is written onto the message');

// 9. search matches and highlights the flattened words, not the markup
const rec={key:'k',provider:'chatllm',title:'티',projectName:'',url:'',updated:'',complete:true,
 messages:[{index:0,role:'assistant',text:SAMPLE,uid:'u'}]};
const r=C.search([rec],'최우선 후보');
assert.equal(r.groups.length,1,'flattened text must be searchable');
const row=r.groups[0].rows[0];
assert.ok(row.snippet.includes('최우선 후보'));
assert.ok(!row.snippet.includes('<badge'),'snippet must not show markup');
// Two words are two marks: the space between them belongs to neither match, and
// a range must never carry the line break that follows the word.
const marked=Array.from(row.snippetRanges,x=>row.snippet.slice(x[0],x[1]));
assert.equal(marked.join(' '),'최우선 후보','snippet ranges must land on the flattened words: '+JSON.stringify(marked));

// 10. the reader and the copy path both use the flattened text
const ui=app('search.js');
assert.ok(ui.includes('SimanCore.plainOf(m)'),'reader must render the flattened message');
assert.ok(!/highlightRanges\(body,m\.text/.test(ui),'reader must not highlight the raw markup');
assert.ok(!/\$\{m\.text\|\|''\}/.test(ui),'copy path must not use the raw markup');

console.log('PASS v1.5.16 plaintext: 10 groups of assertions');
