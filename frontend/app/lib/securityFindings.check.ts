// Run with: node --experimental-strip-types app/lib/securityFindings.check.ts
import { sortFindings, countBySeverity, filterFindings } from "./securityFindings.ts";
import type { SecurityFinding, Severity } from "./securityFindings.ts";

const mk = (severity: Severity, file: string, l: number): SecurityFinding => ({
  id: file + l, category: "c", severity, file, line_start: l, line_end: l,
  evidence: "", confidence: "m", status: "open", source: "r", title: "",
});
const fs = [mk("low", "b", 1), mk("critical", "z", 9), mk("high", "a", 5), mk("high", "a", 2)];
const assert = (c: boolean, m: string) => {
  if (!c) { console.log("FAIL " + m); process.exit(1); }
};
const s = sortFindings(fs);
assert(s.map((f) => f.severity + f.line_start).join() === "critical9,high2,high5,low1", "sort");
assert(fs[0].severity === "low", "sort must not mutate input");
assert(countBySeverity(fs).high === 2, "count");
assert(filterFindings(fs, "high").length === 2 && filterFindings(fs, "all").length === 4, "filter");
console.log("ok");
