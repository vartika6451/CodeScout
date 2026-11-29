# CodeScout Implementation Roadmap

Phases 1 to 7. Phase 1 is this audit. Status below describes what exists on branches at the time of writing. Nothing is deployed. IDs refer to [REPOSITORY_AUDIT.md](REPOSITORY_AUDIT.md) and [SECURITY_AUDIT.md](SECURITY_AUDIT.md). Design detail is in [ARCHITECTURE.md](ARCHITECTURE.md) and [AGENT_DESIGN.md](AGENT_DESIGN.md).

Constraint for phases 2 to 6 in this repository's current environment: core modules use the Python standard library only at import time, so tests run without Gemini, PostgreSQL, LangGraph or network. Integration with those services is a later step and is listed as remaining work.

## Phase 0: Merge open work (prerequisite)

| Item | PR | Closes |
|------|----|--------|
| Backend input hardening (CORS origins, GitHub URL parser, `repo_path` root) | #2 | S-01, S-03, part of S-02 |
| `requirements.txt`, Dockerfile, DB schema, CI | #3 | F-14, part of S-14 |
| Bug investigation UI | #4 | Missing UI feature |
| Chat history and export | #5 | Missing UI feature |

Exit criteria: PRs reviewed and merged, CI green on `main`.

## Phase 1: Audit and documentation (this change)

Deliverables: the six documents in `docs/`. Exit criteria: findings have IDs, line numbers and labels. No code changes.

## Phase 2: Repository intelligence

Branch `feature/repo-intelligence`. Module `backend/app/intelligence/`.

| Module | Purpose |
|--------|---------|
| `sensitive.py` | `is_sensitive_path` for `.env*`, `*.pem`, `id_rsa`, `credentials`, `*.key`, secrets files, plus content secret-pattern check. Addresses S-13. |
| `detect.py` | Language by extension, framework detection from manifests (`package.json`, `requirements.txt`, `pyproject.toml`, `Dockerfile`), dependency extraction. |
| `pygraph.py` | `ast`-based imports, functions, classes and FastAPI routes. Call graph where each edge has confidence `verified`, `inferred` or `unknown`. Reverse callers and impacted files. |
| `limits.py` | File and repository size limits. Addresses part of S-07. |
| `services/file_filter.py` | Conservative integration of sensitive-path blocking. |

Tests: real source fixtures, malformed files, edge confidence cases.
Remaining after the core: wire into `/analyze`, store line ranges and commit SHA (F-07), per-repository graphs for chat (F-01), tree-sitter for other languages.
Exit criteria: tests pass, existing `file_filter` behaviour unchanged for non-sensitive paths.

## Phase 3: Security intelligence

Branch `feature/security-intelligence`. Module `backend/app/securityintel/`.

| Module | Purpose |
|--------|---------|
| `models.py` | `Finding` (id, category, severity, file, line range, evidence, confidence, status) and `Risk` (kind `prediction`). |
| `scanners.py` | Adapters for bandit, semgrep, gitleaks, trivy, pip-audit. Allowlisted argv, timeout, no shell. Missing binary returns `unavailable`, never a clean result. JSON parsing tested on sample output. |
| `osv.py` | OSV query builder and response parser. Network failure returns `unavailable`. |
| `rules.py` | Deterministic checks: hardcoded secrets, `shell=True`, `eval` and `exec`, `yaml.load`, SQL string formatting, FastAPI route without auth dependency, CORS wildcard with credentials, Dockerfile running as root. File and line evidence. |
| `risk.py` | Transparent scoring with factors listed. Predictions labelled as predictions. |
| `report.py` | Aggregation, scanner coverage, score with coverage disclaimer. |

Tests include a controlled vulnerable fixture and a written demo of actual rule output (`docs/E2E_DEMO.md`).
Remaining: running real scanners in CI, storing findings, a dashboard.
Exit criteria: each rule has a positive and a negative test. Report states which scanners ran.

## Phase 4 to 6: Controlled agent engineering

Branch `feature/engineering-core`. Module `backend/app/engineering/`. Design in [AGENT_DESIGN.md](AGENT_DESIGN.md).

| Phase | Modules | Content |
|-------|---------|---------|
| 4 Agent runtime | `tasks.py`, `tools.py` | Typed task state machine with budgets, cancellation and audit log. Tool registry with schema, permission, timeout and allowlisted argv. |
| 5 Change control | `policy.py`, `approvals.py`, `gitops.py` | Risk classification, approval gate, branch creation, commit, diff, rollback. Refuses default branch and force push. |
| 6 Integrations and safety | `webhooks.py`, `injection.py`, `memory.py` | HMAC signature check, replay protection, idempotent store. Untrusted content wrapper and injection detector. Commit-bound memory. |

Tests cover: invalid signature, replay, timeout, budget exhaustion, cancellation, forbidden command, default-branch refusal, rollback, failed tests never reported as success. Git tests run real `git` in temporary directories.
Remaining: persistence, wiring to LangGraph agents, container runner, a user interface for approvals.

## Phase 7: Production readiness

Not started. Order is a proposal.

| Order | Work | Closes |
|-------|------|--------|
| 7.1 | Container or microVM test runner, fail closed, no network, non-root, memory and pid limits | S-05, S-12, T-17, T-19 |
| 7.2 | Authentication (GitHub OAuth), `tenant_id` on all tables and queries, ownership checks on delete | S-04, T-01, T-12 |
| 7.3 | Rate limits, size caps, job queue for indexing and investigation, move blocking calls off the event loop | S-07, F-02 |
| 7.4 | Database migrations tool, single transaction re-index, embedding dimension check, line ranges and commit SHA in chunks | F-04, F-05, F-07 |
| 7.5 | Settings object with lazy configuration, structured logging with request IDs, generic error bodies | F-06, F-09, S-06 |
| 7.6 | Per-repository graphs and tools for chat, remove or revive legacy RAG nodes, README corrected | F-01, F-03 |
| 7.7 | Skip symlinks in workspace copy, reject option-like test targets | S-09, S-11 |
| 7.8 | GitHub token, tarball download, truncation check | F-08 |
| 7.9 | Frontend: URL encoding, default branch in links, link scheme allow list, request timeouts, tests | F-13, S-10 |
| 7.10 | CI: unit tests, `pip-audit`, `npm audit`, lint, type checks, container build | S-14 |
| 7.11 | Observability: metrics, traces, cost tracking per tenant | none |

Exit criteria for Phase 7: a threat model review against [THREAT_MODEL.md](THREAT_MODEL.md) with every High or Critical item either closed or accepted in writing.

## Open decisions

- Migration tool (Alembic or plain SQL files).
- Job queue (a database-backed queue versus Redis).
- Container runtime for the runner (Docker, gVisor, Firecracker).
- Whether private repositories are in scope, which raises the priority of 7.2.
- Which languages beyond Python get structural analysis.

## Not verified in this audit

GitHub OAuth flow, database migrations, tree-sitter, Redis, a frontend dashboard, browser tests, and scanner binaries were not available or not tested here.
