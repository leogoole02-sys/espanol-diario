import {Question,questions} from './questions';
import {formsFor,TENSES} from './morphology';
export type Feedback={status:'correct'|'accent'|'wrong'|'review';tag:string;reason:string;correction:string;naturalness?:string;source:'rules'|'ai';confidence?:string};
export type Attempt={id:string;questionId:string;sessionId:string;answer:string;status:Feedback['status'];hinted:boolean;createdAt:string;feedback:Feedback;mode?:'recognition'|'recall'|'context';receivedAt?:string|null;goalEligible?:boolean};
export function normalize(s:string){return s.normalize('NFC').toLocaleLowerCase('es').replace(/[¿?¡!.,;:]/g,' ').replace(/\s+/g,' ').trim()}
export function withoutAccents(s:string){return s.replace(/[áéíóúü]/g,c=>({'á':'a','é':'e','í':'i','ó':'o','ú':'u','ü':'u'}[c]||c))}
function valueFor(q:Question,s:string){let v=normalize(s);if(q.kind==='conjugation'&&q.subject)for(const p of q.subject.split(' / '))if(v.startsWith(`${normalize(p)} `))v=v.slice(normalize(p).length+1);return v}
export function grade(q:Question,input:string):Feedback{const a=valueFor(q,input),accepted=q.answers.map(s=>valueFor(q,s)),base={correction:q.answers[0],source:'rules' as const};
if(accepted.includes(a))return {...base,status:'correct',tag:'回答正确',reason:q.explanation};
if(accepted.some(s=>withoutAccents(s)===withoutAccents(a)))return {...base,status:'accent',tag:'重音 / 拼写',reason:'结构基本正确，但重音符号不准确。严格模式下不算全对。'+q.rule};
for(const [pattern,reason]of Object.entries(q.errors||{}))if(a.includes(normalize(pattern)))return {...base,status:'wrong',tag:'结构错误',reason};
if(q.kind==='sentence')return {...base,status:'review',tag:'待复核',reason:'你的表达与已收录参考答案不同，可能仍然成立。先对照句型解析；自由表达需要进一步复核，暂不计入正确率。'};
if(q.forms?.some(s=>normalize(s)===a))return {...base,status:'wrong',tag:'人称对应',reason:'这是该动词的另一个人称形式。请核对题目指定的人称。'+q.rule};
if((q.id.startsWith('subpast-poder')||(q.lemma==='poder'&&q.tense==='subpast'))&&/pusie/.test(a))return {...base,status:'wrong',tag:'动词混淆',reason:'pusiera / pusiese 来自 poner。poder 的过去虚拟式使用 pudie-。还要检查单复数。'};
if(q.lemma&&q.tense){for(const t of TENSES){if(t.id!==q.tense&&formsFor(q.lemma,t.id,q.person||0).some(s=>normalize(s)===a))return {...base,status:'wrong',tag:'时态混淆',reason:`你写的是 ${t.name} 的形式；题目要求 ${TENSES.find(t=>t.id===q.tense)?.name}。`+q.rule}}}
if(q.topic==='复合时态')return {...base,status:'wrong',tag:/salito|abrido|hacido|volvido/.test(a)?'过去分词':'助动词 / 分词',reason:q.explanation};
return {...base,status:'wrong',tag:q.topic==='过去虚拟式'?'虚拟式变位':q.kind==='grammar'?'语法选择':'词干 / 词尾',reason:q.explanation}}
export function latestByQuestion(attempts:Attempt[]){const m=new Map<string,Attempt>();for(const a of [...attempts].sort((a,b)=>a.createdAt.localeCompare(b.createdAt)))m.set(a.questionId,a);return m}
export function firstAttempts(attempts:Attempt[]){const seen=new Set<string>();return [...attempts].sort((a,b)=>a.createdAt.localeCompare(b.createdAt)).filter(a=>{const k=a.sessionId+':'+a.questionId;if(seen.has(k))return false;seen.add(k);return true})}
export function isDue(a:Attempt,now=Date.now()){return now-new Date(a.createdAt).getTime()>=(a.status==='correct'&&!a.hinted?3:1)*86400000}
export function dailyQuestions(attempts:Attempt[],seed:string){const latest=latestByQuestion(attempts);let h=7;for(const c of seed)h=(Math.imul(h,31)+c.charCodeAt(0))>>>0;const hash=(s:string)=>{let x=h;for(const c of s)x=(Math.imul(x,31)+c.charCodeAt(0))>>>0;return x};const weight=(q:Question)=>{const a=latest.get(q.id);return a?(isDue(a)?(a.status==='correct'?1:0):4):2};return (['conjugation','grammar','sentence'] as const).flatMap(kind=>questions.filter(q=>q.kind===kind).sort((a,b)=>weight(a)-weight(b)||hash(a.id)-hash(b.id)).slice(0,4))}
export const madridDate=(d:Date|string=new Date())=>new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Madrid',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(d));
// Same-question retries within 24 hours are practice, not a new independent assessment.
export function assessmentAttempts(attempts:Attempt[]){const previous=new Map<string,number>();return firstAttempts(attempts).filter(a=>{const time=new Date(a.createdAt).getTime(),last=previous.get(a.questionId);previous.set(a.questionId,time);return last===undefined||time-last>=86400000})}
