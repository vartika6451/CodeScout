"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ShieldAlert, Loader2, RefreshCw } from "lucide-react";
import {
  SEVERITY_ORDER,
  Severity,
  SecurityReport,
  countBySeverity,
  filterFindings,
  sortFindings,
} from "../lib/securityFindings";
import { apiFetch } from "../api";

interface SecurityFindingsProps {
  apiBaseUrl: string;
  selectedRepo: string;
}

const SEVERITY_STYLE: Record<Severity, string> = {
  critical: "text-rose-300 border-rose-500/40 bg-rose-950/30",
  high: "text-orange-300 border-orange-500/40 bg-orange-950/30",
  medium: "text-amber-300 border-amber-500/40 bg-amber-950/30",
  low: "text-cyan-300 border-cyan-500/40 bg-cyan-950/30",
  info: "text-slate-300 border-slate-500/40 bg-slate-800/30",
};

export default function SecurityFindings({ apiBaseUrl, selectedRepo }: SecurityFindingsProps) {
  const [report, setReport] = useState<SecurityReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Severity | "all">("all");

  const load = useCallback(async () => {
    if (!selectedRepo) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch(`${apiBaseUrl}/security/${selectedRepo}`, { cache: "no-store" });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Request failed (${res.status})`);
      }
      setReport((await res.json()) as SecurityReport);
    } catch (e) {
      setReport(null);
      setError(e instanceof Error ? e.message : "Request failed");
    } finally {
      setLoading(false);
    }
  }, [apiBaseUrl, selectedRepo]);

  useEffect(() => {
    setReport(null);
    setFilter("all");
    load();
  }, [load]);

  if (!selectedRepo) {
    return (
      <div className="p-8 text-sm text-slate-400">Select an indexed repository to scan it.</div>
    );
  }

  const findings = report ? sortFindings(filterFindings(report.findings, filter)) : [];
  const counts = report ? countBySeverity(report.findings) : null;

  return (
    <div className="mx-auto w-full max-w-5xl p-4 sm:p-6 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
          <ShieldAlert className="h-4 w-4 text-indigo-400" />
          Security findings
          <span className="font-mono text-xs text-slate-500">{selectedRepo}</span>
        </h2>
        <button
          onClick={load}
          disabled={loading}
          className="flex items-center gap-1.5 rounded-md border border-[#1c212b] px-2.5 py-1.5 text-xs text-slate-300 hover:bg-white/5 disabled:opacity-50 cursor-pointer"
        >
          {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
          Rescan
        </button>
      </div>

      {error && (
        <div role="alert" className="rounded-md border border-rose-500/20 bg-rose-950/30 p-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      {report && counts && (
        <>
          <div className="glass-panel rounded-lg p-3 text-xs text-slate-400 space-y-1">
            <div>
              Scanned {report.files_scanned} files with built-in rules. {report.coverage.explanation}
            </div>
            {report.line_numbers_approximate && (
              <div>Line numbers are approximate because files are rebuilt from indexed chunks.</div>
            )}
            <div className="text-slate-500">{report.disclaimer}</div>
          </div>

          <div className="flex flex-wrap gap-2">
            {(["all", ...SEVERITY_ORDER] as const).map((s) => (
              <button
                key={s}
                onClick={() => setFilter(s)}
                aria-pressed={filter === s}
                className={`rounded-md border px-2.5 py-1 text-xs font-mono cursor-pointer ${
                  filter === s ? "border-indigo-400 text-indigo-200" : "border-[#1c212b] text-slate-400"
                }`}
              >
                {s}
                {s !== "all" ? ` ${counts[s]}` : ` ${report.findings.length}`}
              </button>
            ))}
          </div>

          {findings.length === 0 ? (
            <div className="text-sm text-slate-400">
              No findings from the checks that ran. This does not prove the repository is safe.
            </div>
          ) : (
            <ul className="space-y-2">
              {findings.map((f) => (
                <li key={f.id} className="rounded-lg border border-[#1c212b] bg-[#0f1218] p-3">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className={`rounded border px-1.5 py-0.5 font-mono ${SEVERITY_STYLE[f.severity] ?? SEVERITY_STYLE.info}`}>
                      {f.severity}
                    </span>
                    <span className="text-slate-200">{f.title || f.category}</span>
                    <span className="font-mono text-slate-500">
                      {f.file}:{f.line_start}
                    </span>
                    <span className="text-slate-600">confidence {f.confidence}</span>
                  </div>
                  <pre className="mt-2 overflow-x-auto rounded bg-black/30 p-2 font-mono text-[11px] text-slate-400">
                    {f.evidence}
                  </pre>
                </li>
              ))}
            </ul>
          )}

          {report.predictions.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-xs font-semibold text-slate-300">
                Predicted risks (estimates, not confirmed vulnerabilities)
              </h3>
              <ul className="space-y-2">
                {report.predictions.map((p) => (
                  <li key={p.id} className="rounded-lg border border-[#1c212b] p-3 text-xs text-slate-400">
                    <div className="text-slate-200">{p.impact}</div>
                    <div>Action: {p.action}</div>
                    <div className="text-slate-500">
                      confidence {p.confidence}, horizon {p.horizon}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </div>
  );
}
