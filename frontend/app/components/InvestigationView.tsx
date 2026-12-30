"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  Bug,
  Loader2,
  AlertTriangle,
  CheckCircle2,
  ShieldAlert,
  FlaskConical,
  GitBranch,
  FileCode2,
  ChevronDown,
  Square,
  Play,
  Lightbulb,
} from "lucide-react";
import DiffViewer from "./DiffViewer";
import { apiFetch } from "../api";
import {
  InvestigationHypothesis,
  InvestigationReport,
} from "../investigation-types";

interface InvestigationViewProps {
  apiBaseUrl: string;
  selectedRepo: string;
  onOpenAnalyzer: () => void;
}

const EXAMPLES = [
  "POST /analyze returns 500 for a repository URL that has a trailing slash",
  "Chat answers cite files that do not exist in the repository",
  "Deleting a repository leaves chunks behind in the vector store",
];

const STATUS_STYLE: Record<string, { label: string; cls: string }> = {
  FIX_VERIFIED: { label: "Fix verified", cls: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30" },
  PATCH_PROPOSED: { label: "Patch proposed", cls: "bg-cyan-500/10 text-cyan-300 border-cyan-500/30" },
  PATCH_FAILED: { label: "Patch failed", cls: "bg-rose-500/10 text-rose-300 border-rose-500/30" },
  PRE_EXISTING_FAILURES: { label: "Pre-existing failures", cls: "bg-amber-500/10 text-amber-300 border-amber-500/30" },
  INCONCLUSIVE: { label: "Inconclusive", cls: "bg-slate-500/10 text-slate-300 border-slate-500/30" },
};

const CONFIDENCE_STYLE: Record<string, string> = {
  High: "text-emerald-300",
  Medium: "text-amber-300",
  Low: "text-rose-300",
};

function Section({
  title,
  icon: Icon,
  children,
}: {
  title: string;
  icon?: React.ElementType;
  children: React.ReactNode;
}) {
  return (
    <section className="glass-panel rounded-xl p-4 sm:p-5 space-y-3">
      <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
        {Icon && <Icon className="w-3.5 h-3.5 text-cyan-400" />}
        {title}
      </h3>
      {children}
    </section>
  );
}

function MonoList({ items }: { items: string[] }) {
  return (
    <ul className="space-y-1.5">
      {items.map((item, i) => (
        <li key={i} className="text-xs font-mono text-slate-300 leading-relaxed break-words">
          <span className="text-slate-600 mr-2 select-none">›</span>
          {item}
        </li>
      ))}
    </ul>
  );
}

function HypothesisCard({ h }: { h: InvestigationHypothesis }) {
  const [open, setOpen] = useState(false);
  const pct = Math.round((h.confidence ?? 0) * 100);
  const rejected = h.status === "rejected" || h.status === "not supported";
  const barColor = rejected ? "bg-rose-500" : pct >= 70 ? "bg-emerald-500" : pct >= 40 ? "bg-amber-500" : "bg-slate-500";

  return (
    <div className="rounded-lg border border-[#1c212b] bg-[#0b0e13]">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="w-full flex items-center gap-3 p-3 text-left cursor-pointer"
      >
        <span className="font-mono text-[11px] px-1.5 py-0.5 rounded bg-[#1c212b] text-slate-300 shrink-0">
          {h.id}
        </span>
        <span className="flex-1 min-w-0">
          <span className="block text-sm text-slate-100 truncate">{h.title}</span>
          <span className="block text-[11px] text-slate-500 capitalize">{h.status ?? "inconclusive"}</span>
        </span>
        <span className="hidden sm:flex items-center gap-2 w-32 shrink-0">
          <span className="flex-1 h-1.5 rounded-full bg-[#1c212b] overflow-hidden">
            <span className={`block h-full ${barColor}`} style={{ width: `${pct}%` }} />
          </span>
          <span className="font-mono text-[11px] text-slate-400 w-8 text-right">{pct}%</span>
        </span>
        <ChevronDown className={`w-4 h-4 text-slate-500 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>

      {open && (
        <div className="px-3 pb-3 space-y-3 border-t border-[#1c212b] pt-3 animate-in">
          <p className="text-sm text-slate-300 leading-relaxed">{h.explanation}</p>
          {!!h.supporting_evidence?.length && (
            <div>
              <div className="text-[11px] font-semibold text-emerald-400 mb-1">Supporting evidence</div>
              <MonoList items={h.supporting_evidence} />
            </div>
          )}
          {!!h.contradicting_evidence?.length && (
            <div>
              <div className="text-[11px] font-semibold text-rose-400 mb-1">Contradicting evidence</div>
              <MonoList items={h.contradicting_evidence} />
            </div>
          )}
          {!!h.runtime_evidence?.length && (
            <div>
              <div className="text-[11px] font-semibold text-cyan-400 mb-1">Runtime evidence</div>
              <MonoList items={h.runtime_evidence} />
            </div>
          )}
          {!!h.relevant_files?.length && (
            <div className="flex flex-wrap gap-1.5">
              {h.relevant_files.map((f) => (
                <span key={f} className="px-2 py-0.5 rounded bg-[#141821] border border-[#2a313d] text-[11px] font-mono text-slate-300">
                  {f}
                </span>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function ReportView({ report }: { report: InvestigationReport }) {
  const status = STATUS_STYLE[report.verification_status ?? "INCONCLUSIVE"] ?? STATUS_STYLE.INCONCLUSIVE;
  const confidence = report.confidence ?? "Low";

  return (
    <div className="space-y-4 animate-in">
      {/* Headline */}
      <div className="glass-panel rounded-xl p-4 sm:p-5 space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-xs font-medium ${status.cls}`}>
            {report.verification_status === "FIX_VERIFIED" ? (
              <CheckCircle2 className="w-3.5 h-3.5" />
            ) : (
              <ShieldAlert className="w-3.5 h-3.5" />
            )}
            {status.label}
          </span>
          <span className="text-xs text-slate-400">
            Confidence <span className={`font-semibold ${CONFIDENCE_STYLE[confidence] ?? "text-slate-300"}`}>{confidence}</span>
          </span>
          {!!report.patch_iterations && (
            <span className="text-xs text-slate-500 font-mono">
              {report.patch_iterations} patch iteration{report.patch_iterations === 1 ? "" : "s"}
            </span>
          )}
        </div>
        {report.likely_root_cause && (
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1">Likely root cause</div>
            <p className="text-sm sm:text-base text-slate-100 leading-relaxed">{report.likely_root_cause}</p>
          </div>
        )}
        {report.recommended_next_step && (
          <div className="flex items-start gap-2 p-3 rounded-lg bg-indigo-500/5 border border-indigo-500/20 text-xs text-indigo-200 leading-relaxed">
            <Lightbulb className="w-4 h-4 text-indigo-300 shrink-0 mt-0.5" />
            <span>{report.recommended_next_step}</span>
          </div>
        )}
      </div>

      {/* Patch */}
      {report.diff && (
        <Section title="Proposed patch" icon={GitBranch}>
          {report.patch_summary && <p className="text-sm text-slate-300">{report.patch_summary}</p>}
          <DiffViewer diff={report.diff} filesChanged={report.files_changed} />
          {report.user_review_required !== false && (
            <p className="text-[11px] text-amber-300/90">
              Review required. The patch was only tested in an isolated copy; nothing was changed in your repository.
            </p>
          )}
          {!!report.new_failures?.length && (
            <div>
              <div className="text-[11px] font-semibold text-rose-400 mb-1">New failures introduced</div>
              <MonoList items={report.new_failures} />
            </div>
          )}
          {!!report.pre_existing_failures?.length && (
            <div>
              <div className="text-[11px] font-semibold text-amber-400 mb-1">Failures that already existed</div>
              <MonoList items={report.pre_existing_failures} />
            </div>
          )}
        </Section>
      )}

      {/* Hypotheses */}
      {!!report.hypotheses?.length && (
        <Section title={`Hypotheses (${report.hypotheses.length})`} icon={Lightbulb}>
          <div className="space-y-2">
            {report.hypotheses.map((h) => (
              <HypothesisCard key={h.id} h={h} />
            ))}
          </div>
        </Section>
      )}

      {/* Tests */}
      {!!report.test_results?.length && (
        <Section title="Test runs" icon={FlaskConical}>
          <div className="overflow-x-auto">
            <table className="w-full text-xs font-mono">
              <thead>
                <tr className="text-left text-slate-500">
                  <th className="pb-2 pr-4 font-medium">Target</th>
                  <th className="pb-2 pr-4 font-medium">Status</th>
                  <th className="pb-2 pr-4 font-medium">Failures</th>
                  <th className="pb-2 font-medium">Time</th>
                </tr>
              </thead>
              <tbody>
                {report.test_results.map((t, i) => {
                  const ok = t.status === "passed" || t.status === "success";
                  return (
                    <tr key={i} className="border-t border-[#1c212b]">
                      <td className="py-2 pr-4 text-slate-300 break-all">{t.target ?? "all tests"}</td>
                      <td className={`py-2 pr-4 ${ok ? "text-emerald-400" : "text-rose-400"}`}>{t.status ?? "unknown"}</td>
                      <td className="py-2 pr-4 text-slate-400">{t.failure_count ?? 0}</td>
                      <td className="py-2 text-slate-400">{typeof t.duration === "number" ? `${t.duration.toFixed(2)}s` : "-"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      {/* Evidence */}
      {!!report.call_chain?.length && (
        <Section title="Call chain" icon={GitBranch}>
          <MonoList items={report.call_chain} />
        </Section>
      )}
      {!!report.evidence?.length && (
        <Section title="Evidence">
          <MonoList items={report.evidence} />
        </Section>
      )}
      {!!report.runtime_evidence?.length && (
        <Section title="Runtime evidence">
          <MonoList items={report.runtime_evidence} />
        </Section>
      )}
      {!!report.relevant_files?.length && (
        <Section title="Relevant files" icon={FileCode2}>
          <div className="flex flex-wrap gap-1.5">
            {report.relevant_files.map((f) => (
              <span key={f} className="px-2 py-1 rounded bg-[#141821] border border-[#2a313d] text-[11px] font-mono text-slate-300">
                {f}
              </span>
            ))}
          </div>
        </Section>
      )}
      {!!report.limitations?.length && (
        <Section title="Limitations">
          <ul className="space-y-1.5 list-disc pl-4 marker:text-slate-600">
            {report.limitations.map((l, i) => (
              <li key={i} className="text-xs text-slate-400 leading-relaxed">{l}</li>
            ))}
          </ul>
        </Section>
      )}
    </div>
  );
}

export default function InvestigationView({
  apiBaseUrl,
  selectedRepo,
  onOpenAnalyzer,
}: InvestigationViewProps) {
  const [bugReport, setBugReport] = useState("");
  const [repoPath, setRepoPath] = useState("");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [isRunning, setIsRunning] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<InvestigationReport | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!isRunning) return;
    setElapsed(0);
    const t = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [isRunning]);

  // Cancel any in-flight request when leaving the tab
  useEffect(() => () => abortRef.current?.abort(), []);

  const handleRun = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!bugReport.trim() || !selectedRepo || isRunning) return;

    const controller = new AbortController();
    abortRef.current = controller;
    setIsRunning(true);
    setError(null);
    setReport(null);

    try {
      const res = await apiFetch(`${apiBaseUrl}/investigate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          repository: selectedRepo,
          bug_report: bugReport.trim(),
          repo_path: repoPath.trim() || null,
        }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => null);
        throw new Error(data?.detail || `API error (${res.status})`);
      }
      setReport(await res.json());
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        setError("Investigation cancelled.");
      } else {
        setError(err instanceof Error ? err.message : "Investigation failed.");
      }
    } finally {
      setIsRunning(false);
    }
  };

  return (
    <div className="w-full max-w-4xl mx-auto px-4 sm:px-6 py-8 space-y-6 animate-in">
      <div className="space-y-2">
        <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-md bg-[#0f1218] border border-[#1c212b] text-[11px] font-mono text-slate-400">
          <Bug className="w-3 h-3 text-rose-400" />
          bug investigation agent
        </div>
        <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-slate-50">
          Describe a bug. Get a root cause and a tested patch.
        </h1>
        <p className="text-sm text-slate-400 max-w-2xl leading-relaxed">
          The agent builds hypotheses from the code graph and retrieved code, runs tests in an isolated
          copy, and proposes a patch. Nothing is written to your repository.
        </p>
      </div>

      <form onSubmit={handleRun} className="glass-panel rounded-xl p-4 sm:p-5 space-y-4">
        <div className="flex items-center gap-2 text-xs text-slate-400">
          <span>Repository</span>
          {selectedRepo ? (
            <span className="font-mono text-slate-200">{selectedRepo}</span>
          ) : (
            <button type="button" onClick={onOpenAnalyzer} className="text-indigo-300 hover:text-indigo-200 cursor-pointer">
              Index a repository first →
            </button>
          )}
        </div>

        <textarea
          rows={4}
          value={bugReport}
          onChange={(e) => setBugReport(e.target.value)}
          disabled={isRunning}
          aria-label="Bug report"
          placeholder="What goes wrong? Include the endpoint or function, the input, and the error or wrong behaviour you see."
          className="w-full rounded-lg bg-[#07090d] border border-[#1c212b] focus:border-indigo-500/60 focus:ring-2 focus:ring-indigo-500/15 px-3 py-2.5 text-sm text-slate-100 placeholder:text-slate-600 focus:outline-none resize-y disabled:opacity-60"
        />

        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] text-slate-500">Try:</span>
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              type="button"
              disabled={isRunning}
              onClick={() => setBugReport(ex)}
              className="px-2 py-1 rounded-md bg-[#0f1218] hover:bg-[#141821] border border-[#1c212b] text-[11px] text-slate-400 hover:text-slate-200 text-left transition-colors cursor-pointer disabled:opacity-50"
            >
              {ex}
            </button>
          ))}
        </div>

        <div>
          <button
            type="button"
            onClick={() => setShowAdvanced((v) => !v)}
            aria-expanded={showAdvanced}
            className="flex items-center gap-1 text-[11px] text-slate-500 hover:text-slate-300 cursor-pointer"
          >
            <ChevronDown className={`w-3 h-3 transition-transform ${showAdvanced ? "rotate-180" : ""}`} />
            Advanced
          </button>
          {showAdvanced && (
            <div className="mt-2 space-y-1.5">
              <label className="block text-xs text-slate-400" htmlFor="repo-path">
                Local checkout path (optional)
              </label>
              <input
                id="repo-path"
                value={repoPath}
                onChange={(e) => setRepoPath(e.target.value)}
                disabled={isRunning}
                placeholder="my-project"
                className="w-full rounded-lg bg-[#07090d] border border-[#1c212b] focus:border-indigo-500/60 px-3 py-2 text-xs font-mono text-slate-100 placeholder:text-slate-600 focus:outline-none"
              />
              <p className="text-[11px] text-slate-500 leading-relaxed">
                The agent reads and tests code on the machine running the API. Leave blank to use its default
                project. A custom path is relative to your folder under the server&apos;s <code className="font-mono">REPO_WORKSPACE_ROOT</code>.
              </p>
            </div>
          )}
        </div>

        <div className="flex items-center justify-between gap-3">
          <span className="text-[11px] text-slate-500">
            {isRunning ? `Running for ${elapsed}s. This can take a few minutes.` : "Runs the agent and its tests in a sandbox."}
          </span>
          {isRunning ? (
            <button
              type="button"
              onClick={() => abortRef.current?.abort()}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#141821] hover:bg-[#1c212b] border border-[#2a313d] text-slate-200 text-sm font-medium cursor-pointer"
            >
              <Square className="w-3.5 h-3.5" /> Cancel
            </button>
          ) : (
            <button
              type="submit"
              disabled={!bugReport.trim() || !selectedRepo}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-gradient-to-r from-indigo-600 to-cyan-600 hover:from-indigo-500 hover:to-cyan-500 text-white text-sm font-medium transition-all disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
            >
              <Play className="w-3.5 h-3.5" /> Investigate
            </button>
          )}
        </div>
      </form>

      {isRunning && (
        <div className="glass-panel rounded-xl p-5 flex items-center gap-3 text-sm text-cyan-300">
          <Loader2 className="w-4 h-4 animate-spin" />
          Investigating: normalising the report, tracing code, running tests, generating a patch.
        </div>
      )}

      {error && (
        <div role="alert" className="flex items-start gap-3 p-4 rounded-xl border border-rose-500/30 bg-rose-950/30 text-sm text-rose-200">
          <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
          <span className="break-words">{error}</span>
        </div>
      )}

      {report && <ReportView report={report} />}
    </div>
  );
}
