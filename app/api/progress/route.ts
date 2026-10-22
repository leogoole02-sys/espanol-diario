import {NextRequest,NextResponse} from 'next/server';
import {getChatGPTUser} from '../../chatgpt-auth';
import {getDb} from '../../../db';
import {attempts} from '../../../db/schema';
import {eq,asc} from 'drizzle-orm';
import {z} from 'zod';
import {questionById} from '../../../lib/questions';
import {grade} from '../../../lib/engine';
import {eligibleForGoal} from '../../../lib/calendar';
export const dynamic='force-dynamic';
const feedback=z.object({status:z.enum(['correct','accent','wrong','review']),tag:z.string().max(100),reason:z.string().max(4000),correction:z.string().max(1000),source:z.enum(['rules','ai']),naturalness:z.string().max(2000).optional(),confidence:z.string().max(50).optional()});
const attempt=z.object({id:z.string().uuid(),questionId:z.string().max(100),sessionId:z.string().max(100),answer:z.string().max(1500),status:z.enum(['correct','accent','wrong','review']),hinted:z.boolean(),mode:z.enum(['recognition','recall','context']).optional(),createdAt:z.string().datetime(),feedback});
const headers={'Cache-Control':'private, no-store'};
export async function GET(){const user=await getChatGPTUser();if(!user)return NextResponse.json({error:'请先登录。'},{status:401,headers});try{const rows=await getDb().select().from(attempts).where(eq(attempts.owner,user.userId)).orderBy(asc(attempts.createdAt)).limit(20000);return NextResponse.json({attempts:rows.map(({owner:_,feedback,...row})=>({...row,feedback:JSON.parse(feedback)}))},{headers})}catch{return NextResponse.json({error:'暂时无法同步，记录仍保留在当前设备。'},{status:503,headers})}}
export async function POST(req:NextRequest){const user=await getChatGPTUser();if(!user)return NextResponse.json({error:'请先登录。'},{status:401,headers});if(req.headers.get('origin')!==new URL(req.url).origin)return NextResponse.json({error:'请求来源无效。'},{status:403,headers});if(Number(req.headers.get('content-length'))>200000)return NextResponse.json({error:'数据过大。'},{status:413,headers});let parsed;try{parsed=z.object({attempts:z.array(attempt).max(40)}).safeParse(await req.json())}catch{return NextResponse.json({error:'记录格式无效。'},{status:400,headers})}if(!parsed.success||parsed.data.attempts.some(a=>!questionById.has(a.questionId)||a.status!==a.feedback.status))return NextResponse.json({error:'记录格式无效。'},{status:400,headers});try{const receivedAt=new Date().toISOString();for(let i=0;i<parsed.data.attempts.length;i+=7)await getDb().insert(attempts).values(parsed.data.attempts.slice(i,i+7).map(a=>{const checked=a.feedback.source==='rules'?grade(questionById.get(a.questionId)!,a.answer):a.feedback;return {...a,owner:user.userId,mode:a.mode||'recall',receivedAt,goalEligible:eligibleForGoal(a.createdAt,receivedAt),status:checked.status,feedback:JSON.stringify(checked)}})).onConflictDoNothing();return NextResponse.json({saved:parsed.data.attempts.map(a=>a.id)},{headers})}catch{return NextResponse.json({error:'同步失败，稍后可以重试。'},{status:503,headers})}}
