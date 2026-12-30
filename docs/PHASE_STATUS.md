# Phase Status

This file records what each branch contains and the test results from running each branch's own tests in a separate checkout. Only commands that were actually run are listed. Each branch was created from `main` and has not been merged into the others.

Environment: Python 3.11 with pytest, no network, no Docker daemon. Compile check: `python -m compileall -q app` in `backend/`. Test command: `python -m pytest tests/test_<prefix>_*.py -q` in `backend/`.

## Pull requests that already exist

| PR | Branch |
| --- | --- |
| #2 | `fix/backend-security-hardening` |
| #3 | `chore/docker-ci-requirements` |
| #4 | `feature/bug-investigation-ui` |
| #5 | `feature/chat-history-export` |

These were not re-run for this document.

## Phase: audit and roadmap

Branch: `docs/audit-and-roadmap` (commit 10f176a)

- Implemented: six documents.
- Files created: `docs/AGENT_DESIGN.md`, `docs/ARCHITECTURE.md`, `docs/IMPLEMENTATION_ROADMAP.md`, `docs/REPOSITORY_AUDIT.md`, `docs/SECURITY_AUDIT.md`, `docs/THREAT_MODEL.md`. No files modified.
- Tests executed: none (documentation only).

## Phase: repository intelligence

Branch: `feature/repo-intelligence` (commit 846c1e7)

- Implemented: language and framework detection, sensitive path detection, size limits, and a Python import and symbol graph built on the standard library `ast` module. The existing file filter now blocks sensitive paths.
- Files created: `backend/app/intelligence/{__init__,detect,limits,pygraph,sensitive}.py`, `backend/tests/test_intelligence_{detect,pygraph,sensitive}.py`.
- Files modified: `backend/app/services/file_filter.py` (5 lines added).
- Tests executed: `python -m pytest tests/test_intelligence_*.py -q`: 29 passed. `compileall`: exit 0.

## Phase: security intelligence

Branch: `feature/security-intelligence` (commit 4015f2d)

- Implemented: models, a rule engine, scanner adapters, an OSV query module, a risk module and a report module. Scanner adapters report "unavailable" when the binary is missing and never report a clean result in that case.
- Files created: `backend/app/securityintel/{__init__,models,osv,report,risk,rules,scanners}.py`, `backend/tests/test_securityintel_models_scanners.py`, `backend/tests/test_securityintel_rules_e2e.py`, fixtures under `backend/tests/fixtures/vulnerable_repo/` (`Dockerfile`, `app/main.py`, `app/safe.py`), `docs/E2E_DEMO.md`.
- Files modified: none.
- Tests executed: `python -m pytest tests/test_securityintel_*.py -q`: 13 passed. `compileall`: exit 0.

## Phase: engineering core

Branch: `feature/engineering-core` (commit c8ccf79)

- Implemented: policy, approvals, task state, tool registry, git operations, webhooks, prompt injection checks and memory modules.
- Files created: `backend/app/engineering/{__init__,approvals,gitops,injection,memory,policy,tasks,tools,webhooks}.py`, `backend/tests/test_engineering_core.py`, `backend/tests/test_engineering_gitops.py`.
- Files modified: none.
- Tests executed: `python -m pytest tests/test_engineering_*.py -q`: 23 passed. `compileall`: exit 0.

## Other test files

Running the whole `backend/tests` directory on the feature branches fails at collection with 7 errors (for example `test_agent_workflow.py`, `test_bug_investigation.py`, `test_patching_core.py`). The context for this task notes that modules importing `app.rag.embeddings` or `app.services.database` raise without `GEMINI_API_KEY` and `DATABASE_URL`. This was seen on the repo-intelligence and security-intelligence branches. These errors were not investigated further and were not compared against `main`.

## Remaining limitations (not verified)

- GitHub OAuth
- Database migrations
- tree-sitter parsing (the new graph uses `ast` for Python only)
- Redis
- Frontend dashboard
- Vitest and Playwright
- Scanner binaries (semgrep, bandit, gitleaks, trivy are not installed here, so adapters were only tested for the unavailable path)
- OSV lookups (no network in this environment)

## Next priorities

1. Review and merge PRs #2 to #5, then rebase the feature branches onto `main`.
2. Run the full backend suite in an environment with `GEMINI_API_KEY`, `DATABASE_URL` and the dependencies from `requirements.txt` (PR #3).
3. Install the scanner binaries and run the adapters against `backend/tests/fixtures/vulnerable_repo/`.
4. Wire the intelligence, security and engineering modules into the API routes and the frontend.
5. Add the CI jobs and frontend tests listed above.
