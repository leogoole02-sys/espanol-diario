import StudyApp from './study-app';
import { requireChatGPTUser } from './chatgpt-auth';
export const dynamic='force-dynamic';
export default async function Home(){const user=await requireChatGPTUser('/');return <StudyApp accountKey={user.userId}/>;}
