"use client";

import React, { useEffect, useState } from "react";
import {
  ArrowRight,
  Search,
  Database,
  FileCode2,
  GitBranch,
  Quote,
  RefreshCw,
  Layers,
} from "lucide-react";
import { GithubIcon } from "./Icons";
import { Repository } from "../types";

interface HeroShowcaseProps {
  onStartAnalysis: () => void;
  onExploreChat: (initialQuery?: string) => void;
  onSelectRepo: (repo: string) => void;
  selectedRepo: string;
  repositories: Repository[];
}

type TraceLine = {
  kind: "cmd" | "step" | "ok" | "warn" | "answer" | "cite";
  text: string;
};

// A sample run of the real pipeline (retrieve -> evaluate -> refine -> generate).
const SAMPLE_TRACE: TraceLine[] = [
  { kind: "cmd", text: 'ask "Where is the checkout session created?"' },
  { kind: "step", text: "retrieve   top-5 chunks from pgvector" },
  { kind: "warn", text: "evaluate   context too weak, refining query" },
  { kind: "step", text: "refine     \"create-checkout-session stripe route\"" },
  { kind: "step", text: "retrieve   top-5 chunks (attempt 2)" },
  { kind: "ok", text: "evaluate   context sufficient" },
  { kind: "step", text: "generate   composing answer" },
  { kind: "answer", text: "Created in handleCheckout(), which POSTs to /api/payments/create-checkout-session." },
  { kind: "cite", text: "src/components/Cart.jsx  ·  chunk 11  ·  69% match" },
];

const LINE_STYLE: Record<TraceLine["kind"], string> = {
  cmd: "text-slate-100",
  step: "text-slate-400",
  ok: "text-emerald-400",
  warn: "text-amber-400",
  answer: "text-slate-200",
  cite: "text-cyan-300",
};

const PIPELINE = [
  { icon: Database, title: "Index", desc: "Fetch the repo tree, filter noise, chunk code and embed it into pgvector." },
  { icon: Search, title: "Retrieve", desc: "Semantic search finds the chunks closest to your question." },
  { icon: RefreshCw, title: "Refine", desc: "If the context is weak the agent rewrites the query and retries, up to 3 times." },
  { icon: Quote, title: "Cite", desc: "Answers name the files and chunks they came from, with match scores." },
];

export default function HeroShowcase({
  onStartAnalysis,
  onExploreChat,
  onSelectRepo,
  selectedRepo,
  repositories,
}: HeroShowcaseProps) {
  const [quickQuery, setQuickQuery] = useState("");
  const [visibleLines, setVisibleLines] = useState(0);

  // Reveal the sample trace line by line, then hold the final state
  useEffect(() => {
    if (visibleLines >= SAMPLE_TRACE.length) return;
    const reduce =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) {
      setVisibleLines(SAMPLE_TRACE.length);
      return;
    }
    const t = setTimeout(() => setVisibleLines((n) => n + 1), visibleLines === 0 ? 400 : 650);
    return () => clearTimeout(t);
  }, [visibleLines]);

  const handleQuickSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (quickQuery.trim() && selectedRepo) {
      onExploreChat(quickQuery.trim());
    }
  };

  const totalFiles = repositories.reduce((s, r) => s + r.total_files, 0);
  const totalChunks = repositories.reduce((s, r) => s + r.total_chunks, 0);

  return (
    <div className="w-full max-w-[1200px] mx-auto px-4 sm:px-6 py-10 sm:py-14 space-y-14 animate-in">
      {/* Hero */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-10 lg:gap-12 items-center">
        <div className="space-y-6">
          <span className="inline-flex items-center gap-2 px-2.5 py-1 rounded-md bg-[#0f1218] border border-[#1c212b] text-[11px] font-mono text-slate-400">
            <GitBranch className="w-3 h-3 text-cyan-400" />
            LangGraph agent · pgvector · Gemini
          </span>

          <h1 className="text-4xl sm:text-5xl font-semibold tracking-tight text-slate-50 leading-[1.1]">
            Ask your codebase.
            <br />
            <span className="bg-gradient-to-r from-indigo-400 to-cyan-400 bg-clip-text text-transparent">
              Get answers with sources.
            </span>
          </h1>

          <p className="text-slate-400 text-base leading-relaxed max-w-lg">
            Index any public GitHub repository, then ask how it works. CodeScout retrieves the
            relevant code, checks it is good enough to answer from, and cites the exact files it used.
          </p>

          <div className="flex flex-wrap items-center gap-3">
            <button
              onClick={onStartAnalysis}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-gradient-to-r from-indigo-600 to-cyan-600 hover:from-indigo-500 hover:to-cyan-500 text-white text-sm font-medium shadow-lg shadow-indigo-600/20 transition-all cursor-pointer"
            >
              <GithubIcon className="w-4 h-4" />
              Index a repository
            </button>
            <button
              onClick={() => onExploreChat()}
              disabled={!selectedRepo}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#0f1218] border border-[#2a313d] hover:border-[#3a4352] text-slate-200 text-sm font-medium transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
            >
              Open explorer
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>

          <form
            onSubmit={handleQuickSubmit}
            className="flex items-center gap-2 max-w-md w-full bg-[#0f1218] rounded-lg p-1.5 border border-[#1c212b] focus-within:border-indigo-500/60 focus-within:ring-2 focus-within:ring-indigo-500/15 transition-all"
          >
            <Search className="w-4 h-4 text-slate-500 ml-2 shrink-0" />
            <input
              type="text"
              aria-label="Quick question"
              placeholder={
                selectedRepo ? `Ask about ${selectedRepo}` : "Index a repository to start asking"
              }
              disabled={!selectedRepo}
              value={quickQuery}
              onChange={(e) => setQuickQuery(e.target.value)}
              className="flex-1 min-w-0 bg-transparent text-sm text-slate-100 placeholder:text-slate-600 focus:outline-none disabled:cursor-not-allowed"
            />
            <button
              type="submit"
              disabled={!selectedRepo || !quickQuery.trim()}
              className="px-3 py-1.5 bg-[#1c212b] hover:bg-[#2a313d] text-slate-100 rounded-md text-xs font-medium transition-colors disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
            >
              Ask
            </button>
          </form>
        </div>

        {/* Terminal sample run */}
        <div className="terminal-window rounded-xl overflow-hidden" aria-label="Example agent run">
          <div className="flex items-center gap-2 px-4 py-2.5 border-b border-[#1c212b] bg-[#0b0e13]">
            <span className="w-2.5 h-2.5 rounded-full bg-[#3a4352]" />
            <span className="w-2.5 h-2.5 rounded-full bg-[#3a4352]" />
            <span className="w-2.5 h-2.5 rounded-full bg-[#3a4352]" />
            <span className="ml-3 text-[11px] font-mono text-slate-500">codescout · example run</span>
          </div>
          <div className="p-4 sm:p-5 font-mono text-[12px] sm:text-[13px] leading-relaxed min-h-[340px] space-y-1.5">
            {SAMPLE_TRACE.slice(0, visibleLines).map((line, i) => (
              <div key={i} className={`animate-in ${LINE_STYLE[line.kind]} ${line.kind === "answer" ? "pt-2" : ""}`}>
                {line.kind === "cmd" && <span className="text-cyan-400 select-none">$ </span>}
                {line.kind === "cite" && <span className="text-slate-600 select-none">↳ </span>}
                {line.text}
              </div>
            ))}
            {visibleLines < SAMPLE_TRACE.length && (
              <span className="inline-block w-2 h-4 bg-slate-400 align-middle cursor-blink" />
            )}
          </div>
        </div>
      </section>

      {/* How it works */}
      <section aria-labelledby="pipeline-heading" className="space-y-4">
        <h2 id="pipeline-heading" className="text-xs font-semibold uppercase tracking-wider text-slate-500">
          How a question is answered
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {PIPELINE.map(({ icon: Icon, title, desc }, i) => (
            <div key={title} className="glass-panel rounded-xl p-4 space-y-2.5">
              <div className="flex items-center justify-between">
                <div className="w-8 h-8 rounded-lg bg-indigo-500/10 border border-indigo-500/20 text-indigo-300 flex items-center justify-center">
                  <Icon className="w-4 h-4" />
                </div>
                <span className="font-mono text-[11px] text-slate-600">0{i + 1}</span>
              </div>
              <h3 className="text-sm font-semibold text-slate-100">{title}</h3>
              <p className="text-xs text-slate-400 leading-relaxed">{desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Workspace: real indexed repositories */}
      <section aria-labelledby="workspace-heading" className="space-y-4">
        <div className="flex items-end justify-between gap-4">
          <h2 id="workspace-heading" className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Your workspace
          </h2>
          {repositories.length > 0 && (
            <div className="flex items-center gap-4 text-xs font-mono text-slate-500">
              <span className="flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5" /> {repositories.length} repos
              </span>
              <span className="flex items-center gap-1.5">
                <FileCode2 className="w-3.5 h-3.5" /> {totalFiles} files
              </span>
              <span className="flex items-center gap-1.5">
                <Database className="w-3.5 h-3.5" /> {totalChunks} chunks
              </span>
            </div>
          )}
        </div>

        {repositories.length === 0 ? (
          <div className="glass-panel rounded-xl p-8 text-center space-y-3">
            <p className="text-sm text-slate-400">No repositories indexed yet.</p>
            <button
              onClick={onStartAnalysis}
              className="text-sm text-indigo-300 hover:text-indigo-200 font-medium cursor-pointer"
            >
              Index your first repository →
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {repositories.map((repo) => {
              const active = repo.repository === selectedRepo;
              return (
                <button
                  key={repo.repository}
                  onClick={() => {
                    onSelectRepo(repo.repository);
                    onExploreChat();
                  }}
                  className={`glass-panel glass-panel-hover rounded-xl p-4 text-left space-y-3 cursor-pointer ${
                    active ? "!border-indigo-500/50" : ""
                  }`}
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <GithubIcon className="w-4 h-4 text-slate-500 shrink-0" />
                    <span className="font-mono text-sm text-slate-100 truncate">{repo.repository}</span>
                    {active && (
                      <span className="ml-auto text-[10px] px-1.5 py-0.5 rounded bg-indigo-500/15 text-indigo-300 shrink-0">
                        active
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-4 text-xs font-mono text-slate-500">
                    <span>{repo.total_files} files</span>
                    <span>{repo.total_chunks} chunks</span>
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
