"use client";

import React, { useState } from "react";
import { Check, Copy, Download, FileDiff } from "lucide-react";

interface DiffViewerProps {
  diff: string;
  filesChanged?: string[];
}

function lineClass(line: string): string {
  if (line.startsWith("+++") || line.startsWith("---")) return "text-slate-500";
  if (line.startsWith("@@")) return "text-cyan-300 bg-cyan-500/5";
  if (line.startsWith("+")) return "text-emerald-300 bg-emerald-500/10";
  if (line.startsWith("-")) return "text-rose-300 bg-rose-500/10";
  if (line.startsWith("diff ") || line.startsWith("index ")) return "text-slate-500";
  return "text-slate-300";
}

export default function DiffViewer({ diff, filesChanged = [] }: DiffViewerProps) {
  const [copied, setCopied] = useState(false);
  const lines = diff.replace(/\n$/, "").split("\n");
  const added = lines.filter((l) => l.startsWith("+") && !l.startsWith("+++")).length;
  const removed = lines.filter((l) => l.startsWith("-") && !l.startsWith("---")).length;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(diff);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard can be unavailable (insecure context); download still works.
    }
  };

  const handleDownload = () => {
    const blob = new Blob([diff.endsWith("\n") ? diff : diff + "\n"], { type: "text/x-diff" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "codescout-fix.patch";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="rounded-xl border border-[#1c212b] bg-[#07090d] overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 border-b border-[#1c212b] bg-[#0b0e13]">
        <div className="flex items-center gap-2 text-xs text-slate-400 min-w-0">
          <FileDiff className="w-4 h-4 text-cyan-400 shrink-0" />
          <span className="font-mono truncate">
            {filesChanged.length > 0 ? filesChanged.join(", ") : "proposed patch"}
          </span>
          <span className="font-mono text-emerald-400 shrink-0">+{added}</span>
          <span className="font-mono text-rose-400 shrink-0">-{removed}</span>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleCopy}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs bg-[#141821] hover:bg-[#1c212b] text-slate-300 border border-[#2a313d] transition-colors cursor-pointer"
          >
            {copied ? (
              <>
                <Check className="w-3.5 h-3.5 text-emerald-400" />
                <span className="text-emerald-400">Copied</span>
              </>
            ) : (
              <>
                <Copy className="w-3.5 h-3.5" />
                <span>Copy</span>
              </>
            )}
          </button>
          <button
            onClick={handleDownload}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs bg-[#141821] hover:bg-[#1c212b] text-slate-300 border border-[#2a313d] transition-colors cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" />
            <span>.patch</span>
          </button>
        </div>
      </div>
      <pre className="overflow-x-auto py-2 text-[12px] leading-relaxed font-mono">
        {lines.map((line, i) => (
          <div key={i} className={`px-4 whitespace-pre ${lineClass(line)}`}>
            {line || " "}
          </div>
        ))}
      </pre>
    </div>
  );
}
