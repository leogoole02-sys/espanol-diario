export const STUDY_ZONE='Europe/Madrid';export const DAILY_TARGET=12;
export const studyDate=(value:Date|string=new Date())=>new Intl.DateTimeFormat('en-CA',{timeZone:STUDY_ZONE,year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(value));
export function shiftDay(day:string,n:number){return new Date(new Date(day+'T12:00:00Z').getTime()+n*86400000).toISOString().slice(0,10)}
function midnight(day:string){let utc=new Date(day+'T00:00:00Z').getTime(),guess=utc;for(let i=0;i<3;i++){const part=new Intl.DateTimeFormat('en-US',{timeZone:STUDY_ZONE,timeZoneName:'shortOffset'}).formatToParts(new Date(guess)).find(p=>p.type==='timeZoneName')?.value||'GMT';const m=part.match(/GMT([+-])(\d{1,2})(?::(\d{2}))?/);const offset=m?(m[1]==='-'?-1:1)*(Number(m[2])*60+Number(m[3]||0))*60000:0;guess=utc-offset}return new Date(guess).toISOString()}
export function dayRange(day:string){return {start:midnight(day),end:midnight(shiftDay(day,1))}}
export function eligibleForGoal(createdAt:string,receivedAt:string){return studyDate(createdAt)===studyDate(receivedAt)&&new Date(createdAt).getTime()<=new Date(receivedAt).getTime()+300000}
export function checkinStreak(days:string[],today:string){const set=new Set(days);let day=set.has(today)?today:shiftDay(today,-1),n=0;while(set.has(day)){n++;day=shiftDay(day,-1)}return n}
