import {env} from 'cloudflare:workers';
import {getChatGPTUser} from '../../chatgpt-auth';
export const dynamic='force-dynamic';
export async function GET(){if(!await getChatGPTUser())return Response.json({error:'请先登录。'},{status:401});const e=env as unknown as {OPENAI_API_KEY?:string};return Response.json({ai:!!e.OPENAI_API_KEY},{headers:{'Cache-Control':'private, no-store'}})}
