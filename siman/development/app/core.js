/* 心眼 (Siman): deterministic conversation extraction. No model calls. */
(function(G){'use strict';
/* v1.5.18: the single build identity for every world.
   core.js is the only file injected into BOTH the page world and the isolated
   world, so this constant is the only version string both sides can read.
   chrome.runtime.getManifest() does not exist in the MAIN world: v1.5.17 read it
   there, always fell back to '0.0.0', and every bridge version check failed. */
const BUILD_VERSION='1.5.19';
/* v1.5.19: a phrase hit is a conversation-level signal. v1.5.18 added 25 points to
   every matching row, so a conversation with five phrase rows outranked one whose
   sentence was actually intact. The bonus is now applied once per conversation. */
const PHRASE_BONUS=25;
const PROVIDERS={chatllm:'ChatLLM',chatgpt:'ChatGPT',claude:'Claude',gemini:'Gemini',deepseek:'DeepSeek',grok:'Grok'};
const clean=(x)=>String(x??'').normalize('NFKC').toLocaleLowerCase();
const val=(o,keys)=>{for(const k of keys){if(o&&o[k]!=null&&o[k]!=='')return o[k]}return null};
function providerFromUrl(s){try{const h=new URL(s).hostname;if(h==='chatgpt.com'||h==='chat.openai.com')return 'chatgpt';if(h==='claude.ai')return 'claude';if(h==='apps.abacus.ai'||h.endsWith('.abacus.ai'))return 'chatllm';if(h==='gemini.google.com')return 'gemini';if(h==='chat.deepseek.com')return 'deepseek';if(h==='grok.com'||h==='x.com')return 'grok';}catch{}return ''}
function sourceUrl(p,id,proposed=''){if(proposed){try{let u=new URL(proposed);if(u.protocol==='https:'&&providerFromUrl(u.href)===p && !/\/api\//.test(u.pathname)){
    if(p==='chatllm'){const params=['deploymentConversationId','conversationId','chatSessionId','chatId'].map(k=>u.searchParams.get(k));if(params.includes(String(id))||u.pathname.split('/').includes(String(id)))return u.href;}
    else if(u.href.includes(encodeURIComponent(String(id))))return u.href;
   }}catch{}}
 if(p==='chatgpt'&&/^[a-f0-9-]{8,80}$/i.test(id))return 'https://chatgpt.com/c/'+id;
 if(p==='claude'&&/^[a-f0-9-]{8,80}$/i.test(id))return 'https://claude.ai/chat/'+id;
 if(p==='deepseek'&&/^[a-z0-9-]{8,100}$/i.test(id))return 'https://chat.deepseek.com/a/chat/s/'+id;
 if(p==='grok'&&/^[a-f0-9-]{36}$/i.test(id))return 'https://grok.com/c/'+id;
 return '';
}
function textFrom(obj,d=0){if(d>12||obj==null)return '';if(typeof obj==='string')return obj;if(Array.isArray(obj))return obj.map(x=>textFrom(x,d+1)).filter(Boolean).join('\n');if(typeof obj!=='object')return '';
 for(const k of ['text','markdown','outputText','responseText','textContent','value'])if(typeof obj[k]==='string'&&obj[k].trim())return obj[k];
 for(const k of ['parts','segments','responseSegments','response_segments','content','message','data','response','textSegments','blocks'])if(obj[k]){let t=textFrom(obj[k],d+1);if(t)return t;}return ''}
function msg(m,i){if(!m)return null;let r=String(m.role||m.sender||m.author?.role||m.messageRole||(m.isUser===true?'user':m.isUser===false?'assistant':'unknown')).toLowerCase();if(r==='human')r='user';if(['bot','ai','model','agent'].includes(r))r='assistant';let text=textFrom(m),idx=Number(m.index??m.conversationSequenceNumber??i);return text.trim()?{index:Number.isFinite(idx)?idx:i,role:r||'unknown',text,uid:String(m.uuid||m.id||'')}:null}
function record(provider,id,title,messages,opts={}){const m=(messages||[]).map(msg).filter(Boolean);return {key:provider+':'+id,id:String(id),provider,title:String(title||'제목 없는 대화'),url:sourceUrl(provider,String(id),opts.url),projectId:String(opts.projectId||''),projectName:String(opts.projectName||''),updated:String(opts.updated||''),messages:m,complete:opts.complete===true,expected:Number(opts.expected||0),source:opts.source||'api',storedAt:new Date().toISOString()}}
function chatgpt(obj){let id=String(obj.id||obj.conversation_id||'');if(!id)return null;let m=[];if(obj.mapping&&typeof obj.mapping==='object'){
 let nodes=Object.values(obj.mapping).filter(n=>n?.message);
 nodes.sort((a,b)=>Number(a.message?.create_time||0)-Number(b.message?.create_time||0));
 m=nodes.map((n,i)=>{const a=n.message,content=a.content;return msg({index:i,role:a.author?.role,text:textFrom(content),uuid:a.id})}).filter(Boolean);
 }else if(Array.isArray(obj.messages))m=obj.messages.map(msg).filter(Boolean);
 return record('chatgpt',id,obj.title,m,{url:obj.url,projectId:obj.project_id||obj.project_id_str,projectName:obj.project_name,updated:obj.update_time||obj.updated_at,complete:m.length>0,expected:m.length,source:'chatgpt'});
}
function claude(obj){let id=String(obj.uuid||obj.conversation_uuid||obj.id||'');if(!id)return null;let a=obj.chat_messages||obj.messages||obj.conversation?.chat_messages||[];if(!Array.isArray(a))a=[];
 let messages=a.map((v,i)=>msg({...v,role:v.sender||v.role,index:i,text:textFrom(v.content)||v.text||''},i)).filter(Boolean);
 return record('claude',id,obj.name||obj.title||obj.summary,messages,{url:obj.url,projectId:obj.project_uuid||obj.project_id,projectName:obj.project_name,updated:obj.updated_at||obj.created_at,complete:messages.length>0,expected:messages.length,source:'claude'});
}
function pickArray(obj,depth=0){if(depth>8||!obj||typeof obj!=='object')return [];if(Array.isArray(obj)){if(obj.length&&obj.some(x=>x&&typeof x==='object'&&('role'in x||'isUser'in x||'sender'in x||'messageRole'in x||'conversationSequenceNumber'in x)))return obj;for(const v of obj){const r=pickArray(v,depth+1);if(r.length)return r}return []}
 for(const k of ['history','messages','events','conversationEvents','deploymentConversationEvents','chatHistory','chat_messages','items','result','data']){if(obj[k]){let a=pickArray(obj[k],depth+1);if(a.length)return a}}return []}
function chatllm(obj,idHint=''){const root=obj?.result||obj?.data||obj||{};let id=String(val(root,['deploymentConversationId','conversationId','chatSessionId','id'])||idHint);if(!id)return null;let a=pickArray(root),m=a.map(msg).filter(Boolean);
 // totalEvents can include internal/intermediate events and is NOT a user-visible turn count.
 // A detail response with no continuation marker is treated as a complete detail page;
 // explicit continuation indicators still mark the transcript as partial.
 const page=root.pagination||root.pageInfo||{};
 const hasMore=[root.hasMore,root.has_more,root.hasNextPage,root.has_next_page,page.hasMore,page.has_more,page.hasNextPage,page.has_next_page]
   .some(x=>x===true||x===1||x==='true');
 const nextCursor=root.nextCursor||root.next_cursor||root.nextPageToken||root.next_page_token||(page.hasNextPage===true?page.endCursor:'');
 const isPartial=hasMore||!!nextCursor;
 const expected=isPartial?Math.max(m.length+1,Number(root.totalEvents||root.total_events||0)):m.length;
 return record('chatllm',id,val(root,['deploymentConversationName','name','title'])||'ChatLLM 대화',m,{url:root.conversationUrl||root.url,projectId:root.chatllmProjectId,projectName:root.chatllmProjectName,updated:root.lastEventCreatedAt,expected,complete:m.length>0&&!isPartial,source:'chatllm'});
}
function htmlMessages(html){if(!html||typeof html!=='string'||typeof DOMParser==='undefined')return [];let d=new DOMParser().parseFromString(html,'text/html');d.querySelectorAll('script,style,noscript,svg,template').forEach(n=>n.remove());const out=[];
 for(const n of d.querySelectorAll('[data-message-author-role],[data-role],.chat-message,.message-item,.conversation-turn')){if(n.parentElement?.closest('[data-message-author-role],[data-role],.chat-message,.message-item,.conversation-turn'))continue;const text=(n.innerText||n.textContent||'').trim();if(text)out.push({index:out.length,role:n.getAttribute('data-message-author-role')||n.getAttribute('data-role')||'unknown',text})}
 if(!out.length){for(const n of d.querySelectorAll('pre')){let label=(n.previousElementSibling?.textContent||n.parentElement?.firstElementChild?.textContent||'').slice(0,60).toLowerCase();let text=n.textContent.trim();if(text)out.push({index:out.length,role:/user|human/.test(label)?'user':/assistant|bot|ai/.test(label)?'assistant':'unknown',text})}}
 if(!out.length){let text=(d.body?.textContent||'').trim();if(text)out.push({index:0,role:'unknown',text})}
 return out;
}
// Gemini browser-export JSON and official Google Takeout My Activity (Gemini Apps).
// Activity data can contain only user-visible prompts; those records stay partial.
function geminiImport(data,filename=''){
 const result=[];
 if(data?.source==='gemini.google.com'&&Array.isArray(data.conversations)){
  for(const row of data.conversations){
   const raw=String(row.url||'').match(/gemini\.google\.com\/app\/([\w-]+)/);
   const id=raw?.[1]||String(row.id||'');
   if(!/^[\w-]{8,128}$/.test(id))continue;
   const messages=(row.messages||[]).map((m,i)=>msg({role:m.role||m.author||'unknown',text:m.content||m.text||'',index:i},i)).filter(Boolean);
   if(!messages.length)continue;
   result.push(record('gemini',id,row.title,messages,{url:row.url,complete:false,source:'gemini-web-export'}));
  }
  return result;
 }
 const items=Array.isArray(data)?data:Array.isArray(data?.activities)?data.activities:[];
 if(!/gemini|myactivity/i.test(filename)||!items.length)return [];
 for(const [index,row] of items.entries()){
  if(!row||typeof row!=='object')continue;
  const product=String([row.header,...(row.products||[])].join(' '));
  if(!/gemini/i.test(product) && !/gemini/i.test(String(row.titleUrl||'')))continue;
  const details=Array.isArray(row.details)?row.details.map(x=>typeof x.value==='string'?x.value:'').filter(Boolean):[];
  const value=String(row.description||details.join('\n')||row.title||'').trim();
  if(!value)continue;
  const existing=String(row.titleUrl||'').match(/gemini\.google\.com\/app\/([\w-]+)/)?.[1];
  // Stable local id for activity items without a reusable Gemini conversation URL.
  const signature=String(row.time||'')+'|'+index+'|'+value;
  let hash=2166136261;for(let i=0;i<signature.length;i++)hash=Math.imul(hash^signature.charCodeAt(i),16777619);
  const id=existing||'activity-'+(hash>>>0).toString(16).padStart(8,'0');
  result.push(record('gemini',id,String(row.title||'Gemini 과거 활동'),[{role:'user',text:value}],{
   url:existing?'https://gemini.google.com/app/'+existing:'',
   complete:false,source:'gemini-takeout-activity',updated:row.time||''}));
 }
 return result;
}
function parseImport(data,filename=''){
 const gemini=geminiImport(data,filename);if(gemini.length)return gemini;let files=[];if(Array.isArray(data)){for(const x of data){let c=x?.mapping?chatgpt(x):x?.chat_messages?claude(x):x?.deploymentConversationId?chatllm(x):null;if(c&&c.messages.length)files.push(c)}}else if(typeof data==='object'&&data){let arr=data.conversations||data.chats||data.items||data.data;if(Array.isArray(arr))files=parseImport(arr,filename);else{const c=data.mapping?chatgpt(data):data.chat_messages?claude(data):data.deploymentConversationId?chatllm(data):null;if(c?.messages.length)files.push(c)}}return files}
/* ===== Rich-component flattening (v1.5.16) =====
   ChatLLM returns an assistant message as the markdown it renders, and that
   markdown embeds ChatLLM's own layout components (<box>, <row>, <Entity/>,
   <Cite/>, <Link/> ...). An archive built from the API therefore stores those
   tags verbatim, so the reader showed raw markup instead of the sentence the
   user actually read. plainText() rewrites a component into the words a reader
   saw, and leaves fenced or inline code untouched so real markup inside a
   conversation survives. Stored records are never rewritten: flattening runs
   when a record is searched or displayed, which also repairs older archives. */
const COMPONENT_KEEP=new Set(['box','row','column','col','stack','grid','card','group','section','frame','text','badge','label','caption','note','callout','tabs','tab','accordion','panel','steps','step','list','item','quote','heading','title']);
const COMPONENT_DROP=new Set(['divider','spacer','AsyncImage','Image','Video','Chart','Icon','Avatar','Spinner','Skeleton','Progress','Cite','Ref','Footnote']);
const COMPONENT_SUB={Entity:'value',Link:'title'};
const COMPONENT_HINT=new RegExp('</?(?:'+[...COMPONENT_KEEP,...COMPONENT_DROP,...Object.keys(COMPONENT_SUB)].join('|')+')(?=[\\s/>])');
const CODE_SPAN=/```[\s\S]*?```|`[^`\n]*`/g;
const REMINDER_BLOCK=/<system_reminder\b[^>]*>[\s\S]*?<\/system_reminder>/gi;
const CLOSE_TAG=/<\/\s*([A-Za-z0-9_.:-]+)\s*>/y;
const TAG_CHAR=/[A-Za-z0-9_.:-]/;
function readClose(s,i){CLOSE_TAG.lastIndex=i;const m=CLOSE_TAG.exec(s);return m?{name:m[1],end:CLOSE_TAG.lastIndex}:null}
// Reads one opening tag with a real scanner, so an attribute value that contains
// '>' or '/>' (a URL, an array of citation refs) never ends the tag early.
function readOpen(s,i){
 let j=i+1;const ns=j;
 while(j<s.length&&TAG_CHAR.test(s[j]))j++;
 const name=s.slice(ns,j);
 if(!name)return null;
 const attrs={};
 while(j<s.length){
  while(j<s.length&&/\s/.test(s[j]))j++;
  if(j>=s.length)return null;
  if(s[j]==='>')return {name,attrs,selfClose:false,end:j+1};
  if(s[j]==='/'&&s[j+1]==='>')return {name,attrs,selfClose:true,end:j+2};
  const an=j;
  while(j<s.length&&!/[\s=>/]/.test(s[j]))j++;
  const key=s.slice(an,j);
  if(!key){j++;continue}
  while(j<s.length&&/\s/.test(s[j]))j++;
  if(s[j]!=='='){attrs[key]=true;continue}
  j++;
  while(j<s.length&&/\s/.test(s[j]))j++;
  if(s[j]==='"'||s[j]==="'"){
   const q=s[j];j++;const vs=j;
   while(j<s.length&&s[j]!==q)j++;
   attrs[key]=s.slice(vs,j);j++;
  }else if(s[j]==='{'){
   let depth=0;const vs=j;
   while(j<s.length){
    const c=s[j];
    if(c==='"'||c==="'"){const q=c;j++;while(j<s.length&&s[j]!==q)j++;j++;continue}
    if(c==='{')depth++;
    else if(c==='}'){depth--;if(!depth){j++;break}}
    j++;
   }
   attrs[key]=s.slice(vs+1,Math.max(vs+1,j-1));
  }else{
   const vs=j;
   while(j<s.length&&!/[\s>]/.test(s[j]))j++;
   attrs[key]=s.slice(vs,j);
  }
 }
 return null;
}
function tidyProse(s){return s.replace(/^[ \t]+/gm,'').replace(/[ \t]+$/gm,'').replace(/\n{3,}/g,'\n\n').trim()}
function flattenProse(s){
 if(s.indexOf('<')<0)return s;
 let out='',i=0,changed=false;
 while(i<s.length){
  const lt=s.indexOf('<',i);
  if(lt<0){out+=s.slice(i);break}
  out+=s.slice(i,lt);
  if(s[lt+1]==='/'){
   const c=readClose(s,lt);
   if(c&&(COMPONENT_KEEP.has(c.name)||COMPONENT_DROP.has(c.name)||COMPONENT_SUB[c.name])){i=c.end;changed=true;continue}
   out+='<';i=lt+1;continue;
  }
  const t=readOpen(s,lt);
  if(!t||!(COMPONENT_KEEP.has(t.name)||COMPONENT_DROP.has(t.name)||COMPONENT_SUB[t.name])){out+='<';i=lt+1;continue}
  changed=true;
  // A self-closing Entity/Link carries its label in an attribute; a paired one
  // carries it as inner text, which the walk keeps anyway.
  if(COMPONENT_SUB[t.name]&&t.selfClose){
   const v=t.attrs[COMPONENT_SUB[t.name]];
   out+=typeof v==='string'?v:(t.name==='Link'&&typeof t.attrs.url==='string'?t.attrs.url:'');
  }
  i=t.end;
 }
 return changed?tidyProse(out):s;
}
function plainText(raw){
 let s=String(raw??'');
 if(!s||s.indexOf('<')<0)return s;
 // The platform reminder is not conversation content, so it goes before the
 // component test: a message that carries only a reminder has no layout tag to
 // hint at, and used to slip through with the reminder intact.
 if(/system_reminder/i.test(s))s=s.replace(REMINDER_BLOCK,'');
 if(!COMPONENT_HINT.test(s))return s;
 let out='',last=0,m;CODE_SPAN.lastIndex=0;
 while((m=CODE_SPAN.exec(s))){out+=flattenProse(s.slice(last,m.index))+m[0];last=m.index+m[0].length}
 out+=flattenProse(s.slice(last));
 return out;
}
// Flattening is memoised per message object, so one search or one reader pass
// pays for it once and later passes reuse the result.
const PLAIN_CACHE=new WeakMap();
function plainOf(m){
 const t=String(m?.text??'');
 if(!m||typeof m!=='object')return plainText(t);
 const hit=PLAIN_CACHE.get(m);
 if(hit&&hit.src===t)return hit.out;
 const out=plainText(t);
 PLAIN_CACHE.set(m,{src:t,out});
 return out;
}
/* ===== Search engine R2: grouped, ranked and tolerant matching =====
   The v1.5.13 baseline matched one literal substring per message and returned
   flat, unranked rows. R2 keeps the same stored data and adds: conversation
   grouping, relevance ranking, multi-term AND/OR, quoted phrases, -exclusion,
   * wildcards, /regex/, whitespace-insensitive and Korean initial-consonant
   matching, plus optional one-edit fuzzy matching. */
const HANGUL_FIRST=['ㄱ','ㄲ','ㄴ','ㄷ','ㄸ','ㄹ','ㅁ','ㅂ','ㅃ','ㅅ','ㅆ','ㅇ','ㅈ','ㅉ','ㅊ','ㅋ','ㅌ','ㅍ','ㅎ'];
const JAMO_ONLY=/^[\u3131-\u318E]+$/;
const SEARCH_DEFAULTS={mode:'and',ignoreSpace:true,fuzzy:false,initial:false,regex:false,exactOnly:false,limit:400,perConversation:5,around:90};
const PROBE_CACHE=new WeakMap();

// Zero-width and formatting characters survive NFKC and are not matched by
// /\s/, so a body pasted from a rendered page can hide one inside a word and
// break both "마군" and "마 군". They are stripped from every normalized view
// and from the query, so the compact and strict paths agree.
const INVISIBLE=/[\u00ad\u200b-\u200f\u2060\ufeff]/g;
function normOf(raw){return String(raw??'').normalize('NFKC').toLocaleLowerCase().replace(INVISIBLE,'')}
function initialsOf(text){let out='';for(let i=0;i<text.length;i++){const c=text.charCodeAt(i);out+=(c>=0xAC00&&c<=0xD7A3)?HANGUL_FIRST[Math.floor((c-0xAC00)/588)]:text[i]}return out}
function makeProbe(raw){return {raw:String(raw??''),norm:null,compact:null,initial:null,initialCompact:null,map:null,mapIgnore:null,rawMap:null}}
function probeFor(key,raw){
 const s=String(raw??'');
 if(key&&typeof key==='object'){
  const e=PROBE_CACHE.get(key);
  if(e&&e.raw===s)return e;
  const n=makeProbe(s);PROBE_CACHE.set(key,n);return n;
 }
 return makeProbe(s);
}
function ensureNorm(p){if(p.norm==null)p.norm=normOf(p.raw);return p.norm}
function ensureCompact(p,ignoreSpace){
 const n=ensureNorm(p);
 if(!ignoreSpace)return n;
 if(p.compact==null)p.compact=n.replace(/\s+/g,'');
 return p.compact;
}
function ensureInitial(p,ignoreSpace){
 const n=ensureNorm(p);
 if(p.initial==null)p.initial=initialsOf(n);
 if(!ignoreSpace)return p.initial;
 if(p.initialCompact==null)p.initialCompact=p.initial.replace(/\s+/g,'');
 return p.initialCompact;
}
function compactMap(p,ignoreSpace){
 if(p.map&&p.mapIgnore===ignoreSpace)return p.map;
 const m=new Int32Array(p.norm.length+1);let ci=0;
 for(let i=0;i<p.norm.length;i++){if(ignoreSpace&&/\s/.test(p.norm[i]))continue;m[ci++]=i}
 while(ci<m.length){m[ci]=p.norm.length;ci++}
 p.map=m;p.mapIgnore=ignoreSpace;return m;
}
function normToRawMap(p){
 if(p.rawMap)return p.rawMap;
 const start=[],end=[];let i=0;
 for(const ch of p.raw){const n=ch.normalize('NFKC').toLocaleLowerCase().replace(INVISIBLE,'');for(let k=0;k<n.length;k++){start.push(i);end.push(i+ch.length)}i+=ch.length}
 p.rawMap={start,end};return p.rawMap;
}
function toRaw(p,a,b,ignoreSpace){
 const m=compactMap(p,ignoreSpace);
 const na=m[Math.max(0,Math.min(a,m.length-1))],nb=m[Math.max(0,Math.min(b,m.length-1))];
 let s,e;
 if(p.norm.length===p.raw.length){s=na;e=nb}
 else{
  const r=normToRawMap(p);
  s=r.start[Math.max(0,Math.min(na,r.start.length-1))]??0;
  e=r.end[Math.max(0,Math.min(nb-1,r.end.length-1))]??p.raw.length;
  if(e<s)e=s;
 }
 // Whitespace-insensitive matching ends a hit on the next non-space character,
 // so the range used to swallow the line break that followed the word and the
 // highlight bled past it. A match never ends on whitespace.
 while(e>s&&/\s/.test(p.raw[e-1]))e--;
 return [s,e];
}
/* v1.5.16 ranking. Two signals decide which conversation answers the query.
   (1) Where a hit lands: "준법" inside "기준법" is not the word 준법, so a hit
   that touches a word edge on both sides outranks one buried inside a longer
   word. Korean particles attach without a space, so this is a ranking weight,
   never a filter.
   (2) Whether the words are together: "준법 정신" typed as one thought must beat
   a message where 준법 and 정신 happen to appear far apart. */
const WORD_CHAR=/[0-9a-z\uac00-\ud7a3\u3131-\u318e]/;
function isWordChar(ch){return !!ch&&WORD_CHAR.test(ch)}
function boundaryQuality(p,a,b,ignoreSpace){
 const n=ensureNorm(p);
 let s=a,e=b;
 if(ignoreSpace){const m=compactMap(p,true);s=m[Math.max(0,Math.min(a,m.length-1))];e=m[Math.max(0,Math.min(b,m.length-1))]}
 const left=s<=0||!isWordChar(n[s-1]);
 const right=e>=n.length||!isWordChar(n[e]);
 return (left?1:0)+(right?1:0);
}
// Phrase adjacency follows the same spacing rule as the tokens. With
// "띄어쓰기 무시" on, the words must be adjacent in the compact text; with it
// off the text still holds its spaces, so the words are joined by one-or-more
// spaces instead of being glued into a string that can never occur there.
function phraseHit(text,tokens,ignoreSpace){
 if(tokens.length<2)return false;
 for(const t of tokens)if(t.initial||t.regex||t.wildcard)return false;
 if(ignoreSpace){const joined=tokens.map(t=>t.text).join('');return !!joined&&text.indexOf(joined)>=0}
 const pattern=tokens.map(t=>t.text.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('\\s+');
 try{return new RegExp(pattern).test(text)}catch{return false}
}
function wildcardRegExp(token){
 const parts=String(token).split('*').map(x=>x.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'));
 return new RegExp(parts.join('[\\s\\S]*?'),'g');
}
function bitapEnds(text,pattern,k){
 const m=pattern.length;if(!m||m>31)return [];
 const mask=new Map();
 for(let i=0;i<m;i++){const ch=pattern[i];mask.set(ch,(mask.get(ch)||0)|(1<<i))}
 const R=new Array(k+1).fill(-1);const ends=[];
 for(let i=0;i<text.length;i++){
  const cm=mask.get(text[i])||0;let prev=R[0];
  R[0]=((R[0]<<1)|1)&cm;
  for(let d=1;d<=k;d++){const tmp=R[d];R[d]=(((R[d]<<1)|1)&cm)|prev|(prev<<1)|(tmp<<1);prev=tmp}
  if(R[k]&(1<<(m-1)))ends.push(i);
 }
 return ends;
}
function fuzzySpan(text,s,pattern,k){
 const m=pattern.length,n=Math.min(text.length-s,m+k);
 let prev=new Array(m+1),cur=new Array(m+1);
 for(let i=0;i<=m;i++)prev[i]=i;
 for(let j=1;j<=n;j++){
  cur[0]=j;
  for(let i=1;i<=m;i++){
   const cost=text[s+j-1]===pattern[i-1]?0:1;
   cur[i]=Math.min(prev[i]+1,cur[i-1]+1,prev[i-1]+cost);
  }
  if(cur[m]<=k)return s+j;
  const t=prev;prev=cur;cur=t;
 }
 return -1;
}
function matchToken(text,token,opts){
 const t=token.text;const out=[];if(!t)return out;
 if(token.regex){
  let re;try{re=new RegExp(t,'gi')}catch{return out}
  let m,guard=0;
  while((m=re.exec(text))&&guard++<300){if(!m[0].length){re.lastIndex++;continue}out.push([m.index,m.index+m[0].length])}
  return out;
 }
 if(t.includes('*')){
  const re=wildcardRegExp(t);let m,guard=0;
  while((m=re.exec(text))&&guard++<300){if(!m[0].length){re.lastIndex++;continue}out.push([m.index,m.index+m[0].length])}
  return out;
 }
 if(opts.fuzzy&&t.length>=2&&t.length<=31){
  const seen=new Set();
  for(const e of bitapEnds(text,t,1).slice(0,600)){
   for(const s of [e-t.length+1,e-t.length]){
    if(s<0||seen.has(s))continue;
    seen.add(s);
    if(text[s]!==t[0])continue;
    const end=fuzzySpan(text,s,t,1);
    if(end>s)out.push([s,end]);
    if(out.length>=300)return out;
   }
  }
  return out;
 }
 let from=0,at,guard=0;
 while((at=text.indexOf(t,from))>=0&&guard++<300){out.push([at,at+t.length]);from=at+Math.max(1,t.length)}
 return out;
}
function tokenizeQuery(raw){
 const out=[];let i=0;
 while(i<raw.length){
  if(/\s/.test(raw[i])){i++;continue}
  let neg=false;
  if(raw[i]==='-'&&i+1<raw.length&&!/\s/.test(raw[i+1])){neg=true;i++}
  if(raw[i]==='"'){
   const j=raw.indexOf('"',i+1);const end=j<0?raw.length:j;
   out.push({text:raw.slice(i+1,end),neg,quoted:true});i=end+1;continue;
  }
  if(raw[i]==='/'){
   const j=raw.indexOf('/',i+1);
   if(j>i+1){out.push({text:raw.slice(i+1,j),neg,regex:true});i=j+1;continue}
  }
  let j=i;while(j<raw.length&&!/\s/.test(raw[j]))j++;
  out.push({text:raw.slice(i,j),neg});i=j;
 }
 return out;
}
function parseQuery(query,opts){
 const o=opts||SEARCH_DEFAULTS;
 const raw=String(query??'').trim();const tokens=[],errors=[];
 if(!raw)return {tokens,errors,raw};
 for(const t of tokenizeQuery(raw)){
  if(t.regex){
   try{new RegExp(t.text,'i');tokens.push({text:t.text,neg:t.neg,regex:true})}
   catch(e){errors.push('/'+t.text+'/')}
   continue;
  }
  if(!t.quoted&&JAMO_ONLY.test(t.text)){tokens.push({text:t.text,neg:t.neg,initial:true});continue}
  let text=t.text.normalize('NFKC').toLocaleLowerCase().replace(INVISIBLE,'');
  if(!text)continue;
  if(o.ignoreSpace)text=text.replace(/\s+/g,'');
  if(!text)continue;
  if(!t.quoted&&text.includes('*')){tokens.push({text,neg:t.neg,wildcard:true});continue}
  tokens.push({text,neg:t.neg,quoted:!!t.quoted});
 }
 return {tokens,errors,raw};
}
function mergeRanges(list){
 const sorted=list.slice().sort((a,b)=>a[0]-b[0]||a[1]-b[1]);const out=[];
 for(const r of sorted){const last=out[out.length-1];if(last&&r[0]<=last[1])last[1]=Math.max(last[1],r[1]);else out.push([r[0],r[1]])}
 return out;
}
function matchText(raw,parsed,opts,key){
 if(!parsed.tokens.length)return null;
 const p=probeFor(key,raw);
 const base=ensureCompact(p,opts.ignoreSpace);
 let ini=null;
 let score=0,matched=0,positive=0,quality=2;const all=[],pos=[];
 for(const tk of parsed.tokens){
  if(!tk.neg)positive++;
  let space=base,mapSpace=opts.ignoreSpace;
  if(tk.initial){if(!ini)ini=ensureInitial(p,opts.ignoreSpace);space=ini}
  // A regex is written against the text as it reads, spaces included, so it
  // runs on the normalized text and its hit is mapped back without compaction.
  if(tk.regex){space=ensureNorm(p);mapSpace=false}
  const hits=matchToken(space,tk,opts);
  if(tk.neg){if(hits.length)return null;continue}
  if(!hits.length){if(opts.mode==='or')continue;return null}
  matched++;score+=10+Math.min(hits.length,5);
  // A quoted phrase, a wildcard, a regex and an initial-consonant probe are
  // explicit requests for that exact shape, so their word edges are not scored.
  const literal=!tk.initial&&!tk.regex&&!tk.wildcard&&!tk.quoted;
  let best=literal?0:2;
  for(let i=0;i<hits.length;i++){
   if(literal)best=Math.max(best,boundaryQuality(p,hits[i][0],hits[i][1],opts.ignoreSpace));
   if(i<8)all.push(toRaw(p,hits[i][0],hits[i][1],mapSpace));
  }
  if(literal)quality=Math.min(quality,best);
  score+=best*3;
  pos.push(tk);
 }
 if(!matched)return null;
 if(opts.mode==='or'&&matched===positive)score+=8;
 const phrase=phraseHit(base,pos,opts.ignoreSpace);
 if(phrase)score+=PHRASE_BONUS;
 // "구문 일치만" is a filter, not a hint: once the reader types two words they
 // mean the words together, so a message where the words sit far apart is not
 // an answer. A single word has no phrase to require, so the filter is inert.
 if(opts.exactOnly&&pos.length>1&&!phrase)return null;
 return {score,ranges:mergeRanges(all),matched,quality,phrase};
}
function makeSnippet(text,ranges,around){
 const s=String(text??'');
 if(!ranges||!ranges.length)return {text:s.slice(0,around*2),ranges:[]};
 const a=ranges[0][0],b=ranges[0][1];
 const start=Math.max(0,a-around),end=Math.min(s.length,b+around);
 const prefix=start>0?'…':'',suffix=end<s.length?'…':'';
 const shift=prefix.length-start;
 return {text:prefix+s.slice(start,end)+suffix,
  ranges:ranges.filter(r=>r[1]>start&&r[0]<end).map(r=>[Math.max(r[0],start)+shift,Math.min(r[1],end)+shift])};
}
function negHit(raw,negs,opts,key){
 if(!negs.length)return false;
 const p=probeFor(key,raw);
 const base=ensureCompact(p,opts.ignoreSpace);
 let ini=null;
 for(const tk of negs){
  let space=base;
  if(tk.initial){if(!ini)ini=ensureInitial(p,opts.ignoreSpace);space=ini}
  if(tk.regex)space=ensureNorm(p);
  if(matchToken(space,tk,opts).length)return true;
 }
 return false;
}
function search(records,query,filters,options){
 const opts={...SEARCH_DEFAULTS,...(options||{})};
 const parsed=parseQuery(query,opts);
 const empty={groups:[],conversations:0,messageTotal:0,truncated:false,parsed};
 if(!parsed.tokens.length)return empty;
 // Exclusion (-term) is a conversation-level filter: one hit anywhere in a
 // conversation drops the whole conversation, not just that one message.
 const negs=parsed.tokens.filter(t=>t.neg);
 const pos=negs.length?{...parsed,tokens:parsed.tokens.filter(t=>!t.neg)}:parsed;
 if(!pos.tokens.length)return empty;
 const groups=[];
 for(const r of records||[]){
  if(filters&&filters.provider&&r.provider!==filters.provider)continue;
  if(negs.length){
   let excluded=negHit(r.title,negs,opts,r);
   if(!excluded)for(const m of r.messages||[]){if(negHit(plainOf(m),negs,opts,m)){excluded=true;break}}
   if(excluded)continue;
  }
  const titleRes=matchText(r.title,pos,opts,r);
  const rows=[];
  for(const m of r.messages||[]){
   if(filters&&filters.role&&filters.role!=='all'&&m.role!==filters.role)continue;
   const res=matchText(plainOf(m),pos,opts,m);
   if(!res)continue;
   // v1.5.15: keep only the match position here. Preview text is built after sorting
   // and truncation, so rows that are never displayed allocate no snippet strings.
   rows.push({key:r.key,provider:r.provider,title:r.title,projectName:r.projectName||'',index:m.index,role:m.role,uid:m.uid,score:res.score,text:plainOf(m),ranges:res.ranges,phrase:res.phrase,matched:res.matched});
  }
  if(!titleRes&&!rows.length)continue;
  rows.sort((a,b)=>b.score-a.score||a.index-b.index);
  const shown=rows.slice(0,opts.perConversation).map(x=>{
   const sn=makeSnippet(x.text,x.ranges,opts.around);
   return {key:x.key,provider:x.provider,title:x.title,projectName:x.projectName,index:x.index,role:x.role,uid:x.uid,score:x.score,snippet:sn.text,snippetRanges:sn.ranges,phrase:x.phrase,matched:x.matched};
  });
  // Strip the per-row phrase bonus before the per-row cap, then add it back once.
  const phraseRows=rows.filter(x=>x.phrase).length;
  const rowScore=rows.reduce((s,x)=>s+Math.min(x.score-(x.phrase?PHRASE_BONUS:0),40),0);
  const groupScore=(titleRes?60+titleRes.score:0)+rowScore+Math.min(rows.length,10)*3+(phraseRows?PHRASE_BONUS:0);
  groups.push({key:r.key,provider:r.provider,title:r.title,projectName:r.projectName||'',url:r.url||'',updated:r.updated||'',complete:!!r.complete,
   titleMatch:!!titleRes,titleRanges:titleRes?titleRes.ranges:[],messageCount:rows.length,totalMessages:(r.messages||[]).length,
   phrase:phraseRows>0,score:groupScore,rows:shown,rowsTruncated:rows.length>shown.length});
 }
 // v1.5.19: conversations holding the sentence the reader typed come first as a block.
 groups.sort((a,b)=>(b.phrase?1:0)-(a.phrase?1:0)||b.score-a.score||String(b.updated).localeCompare(String(a.updated))||String(a.title).localeCompare(String(b.title)));
 const messageTotal=groups.reduce((s,g)=>s+g.messageCount,0);
 const out=groups.slice(0,opts.limit);
 return {groups:out,conversations:groups.length,messageTotal,truncated:groups.length>opts.limit,parsed,phraseConversations:out.filter(g=>g.phrase).length};
}
function matchRanges(text,query,options){
 const opts={...SEARCH_DEFAULTS,...(options||{})};
 const res=matchText(text,parseQuery(query,opts),opts,null);
 return res?res.ranges:[];
}
function snippet(str,q,around=115){return makeSnippet(str,matchRanges(str,q,{around}),around).text}
function find(records,query,filters={},limit=300){
 const res=search(records,query,filters,{limit,perConversation:limit});
 const out=[];
 for(const g of res.groups)for(const row of g.rows)out.push({key:row.key,provider:row.provider,title:row.title,projectName:row.projectName,index:row.index,role:row.role,snippet:row.snippet,url:g.url,uid:row.uid});
 return out.slice(0,limit);
}
G.SimanCore={BUILD_VERSION,PROVIDERS,clean,providerFromUrl,sourceUrl,textFrom,record,msg,chatgpt,claude,chatllm,htmlMessages,parseImport,geminiImport,find,snippet,pickArray,
 plainText,plainOf,search,parseQuery,matchRanges,SEARCH_DEFAULTS,normOf,initialsOf};
})(globalThis);
