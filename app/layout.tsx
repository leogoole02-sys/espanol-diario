import type { Metadata } from 'next';
import './globals.css';
export const metadata:Metadata={title:'西语每日练习 · Español diario',description:'每天练一点，把西班牙语用起来。变位、语法、造句与中文错因分析。',manifest:'/manifest.webmanifest',icons:{icon:'/favicon.svg'},appleWebApp:{capable:true,title:'西语练习',statusBarStyle:'default'}};
export default function Layout({children}:{children:React.ReactNode}){return <html lang="zh-CN"><body>{children}</body></html>}
