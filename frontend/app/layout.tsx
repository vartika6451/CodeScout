import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "CodeScout — AI Codebase Explorer",
  description:
    "Index GitHub repositories and ask questions about them. A multi-step LangGraph agent retrieves code with pgvector and answers with line-level citations.",
  keywords: [
    "CodeScout",
    "AI Code Assistant",
    "GitHub Analysis",
    "LangGraph Agent",
    "RAG",
    "pgvector",
  ],
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col bg-[#0a0c10] text-slate-200 antialiased">
        {children}
      </body>
    </html>
  );
}
