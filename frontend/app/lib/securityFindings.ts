export type Severity = "info" | "low" | "medium" | "high" | "critical";

export interface SecurityFinding {
  id: string;
  category: string;
  severity: Severity;
  file: string;
  line_start: number;
  line_end: number;
  evidence: string;
  confidence: string;
  status: string;
  source: string;
  title: string;
}

export interface SecurityPrediction {
  id: string;
  category: string;
  evidence: string[];
  affected: string[];
  impact: string;
  confidence: string;
  horizon: string;
  action: string;
  kind: string;
}

export interface SecurityReport {
  repository: string;
  findings: SecurityFinding[];
  predictions: SecurityPrediction[];
  score: Record<string, unknown>;
  coverage: {
    scanners_ran: string[];
    scanners_unavailable: string[];
    scanners_errored: string[];
    explanation: string;
  };
  disclaimer: string;
  files_scanned: number;
  line_numbers_approximate: boolean;
}

export const SEVERITY_ORDER: Severity[] = ["critical", "high", "medium", "low", "info"];

export function severityRank(s: string): number {
  const i = SEVERITY_ORDER.indexOf(s as Severity);
  return i === -1 ? SEVERITY_ORDER.length : i;
}

/** Sort by severity (worst first), then file, then line. Does not mutate the input. */
export function sortFindings(findings: SecurityFinding[]): SecurityFinding[] {
  return [...findings].sort(
    (a, b) =>
      severityRank(a.severity) - severityRank(b.severity) ||
      a.file.localeCompare(b.file) ||
      a.line_start - b.line_start
  );
}

export function countBySeverity(findings: SecurityFinding[]): Record<Severity, number> {
  const counts: Record<Severity, number> = { critical: 0, high: 0, medium: 0, low: 0, info: 0 };
  for (const f of findings) {
    if (f.severity in counts) counts[f.severity] += 1;
  }
  return counts;
}

export function filterFindings(
  findings: SecurityFinding[],
  severity: Severity | "all"
): SecurityFinding[] {
  return severity === "all" ? findings : findings.filter((f) => f.severity === severity);
}
