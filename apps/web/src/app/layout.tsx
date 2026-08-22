import type { Metadata } from "next";import "./globals.css";
export const metadata:Metadata={title:"AURA — Sovereign Agentic AI Workbench",description:"Private AI. Autonomous Agents. Complete Control."};
export default function RootLayout({children}:{children:React.ReactNode}){return <html lang="en"><body>{children}</body></html>}