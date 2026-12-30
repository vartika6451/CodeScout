// Mirrors BugInvestigationReport in backend/app/agents/investigation/models.py

export type VerificationStatus =
  | "FIX_VERIFIED"
  | "PATCH_PROPOSED"
  | "PATCH_FAILED"
  | "INCONCLUSIVE"
  | "PRE_EXISTING_FAILURES";

export interface InvestigationHypothesis {
  id: string;
  title: string;
  explanation: string;
  supporting_evidence?: string[];
  contradicting_evidence?: string[];
  relevant_files?: string[];
  relevant_symbols?: string[];
  confidence?: number; // 0..1
  status?: string;
  runtime_evidence?: string[];
}

export interface InvestigationTestResult {
  target?: string | null;
  status?: string | null;
  exit_code?: number | null;
  duration?: number | null;
  failure_count?: number;
}

export interface InvestigationReport {
  summary?: string;
  likely_root_cause?: string;
  confidence?: string; // High | Medium | Low
  entry_points?: string[];
  relevant_files?: string[];
  call_chain?: string[];
  evidence?: string[];
  runtime_evidence?: string[];
  tests_executed?: string[];
  test_results?: InvestigationTestResult[];
  hypotheses?: InvestigationHypothesis[];
  confirmed_hypotheses?: string[];
  rejected_hypotheses?: string[];
  patch_summary?: string | null;
  files_changed?: string[];
  diff?: string | null;
  verification_status?: VerificationStatus | string;
  pre_existing_failures?: string[];
  new_failures?: string[];
  patch_iterations?: number;
  user_review_required?: boolean;
  recommended_next_step?: string;
  limitations?: string[];
}
