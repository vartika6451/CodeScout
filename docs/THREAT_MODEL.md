# CodeScout Threat Model

Applies to `main` at commit `ff054d1` and to the target design in [ARCHITECTURE.md](ARCHITECTURE.md). Findings are in [SECURITY_AUDIT.md](SECURITY_AUDIT.md). This is a design-time analysis from code reading. No testing against a running system was done.

## 1. Assets

| Asset | Where | Why it matters |
|-------|-------|----------------|
| `GEMINI_API_KEY` | process environment, `backend/.env` | Cost and abuse. |
| `DATABASE_URL` | process environment, `backend/.env` | Access to all indexed data. |
| Indexed source code and embeddings | `code_chunks` | Confidentiality once private repositories are supported. |
| Host filesystem and process privileges | API server | Code execution target (S-02, S-05). |
| Availability of the API | event loop, database, quotas | Single-process, synchronous work (F-02). |
| Integrity of generated patches and answers | investigation and chat outputs | Users act on them. |
| GitHub tokens (future) | OAuth, webhooks | Write access to repositories. |

## 2. Actors

| Actor | Assumption |
|-------|-----------|
| Anonymous network user | Can reach the API today because no auth exists. |
| Malicious website visited by a developer | Can send browser requests to a local or internal API (S-01). |
| Repository author (untrusted) | Controls file contents, test code, symlinks, file names, committed text. |
| Authenticated tenant (future) | Should see only their own data. |
| Operator | Trusted. Holds secrets. |
| Gemini and GitHub | Trusted services, but their output is untrusted data. |

## 3. Trust boundaries

1. Internet or browser to API.
2. API to GitHub and Gemini.
3. API to PostgreSQL.
4. API to host filesystem.
5. API to the test runner (subprocess today, container target).
6. Repository content to model prompts.
7. Model output to tools, paths, commands and git.
8. (Future) GitHub webhook to API.

## 4. Threats (STRIDE)

Status refers to `main`. "PR" means an open, unmerged pull request.

### Spoofing

| ID | Threat | Related | Status |
|----|--------|---------|--------|
| T-01 | Any caller acts as any user because there is no authentication. | S-04 | Open |
| T-02 | Forged webhook requests trigger agent tasks (future). | AGENT_DESIGN section 7 | Design: HMAC and replay checks |

### Tampering

| ID | Threat | Related | Status |
|----|--------|---------|--------|
| T-03 | Unauthenticated `DELETE /repositories/{owner}/{repo}` removes any index. | S-04 | Open |
| T-04 | Patch generator writes outside the workspace. | `patching/validator.py:41-77` rejects traversal, absolute paths and symlinks | Mitigated for the apply step |
| T-05 | Repository text alters model output or generated patches (prompt injection). | S-08 | Open |
| T-06 | Failed re-index leaves a repository empty or half indexed. | F-04 | Open |
| T-07 | Option injection into the test runner through the target string. | S-11 | Open |

### Repudiation

| ID | Threat | Related | Status |
|----|--------|---------|--------|
| T-08 | No audit trail of who indexed, queried, deleted or ran tests. | F-09 | Open. Design: audit log in `engineering/tasks.py` |

### Information disclosure

| ID | Threat | Related | Status |
|----|--------|---------|--------|
| T-09 | Test code or a hostile repository reads `backend/.env` or other host files and exfiltrates over the network. | S-05, S-02 | Open |
| T-10 | A symlink in a repository exposes host files after the workspace copy. | S-09 | Open |
| T-11 | Error text exposes connection strings, paths or SQL. | S-06 | Open |
| T-12 | One tenant reads another tenant's chunks through the `repository` string. | S-04 | Open until `tenant_id` exists |
| T-13 | Secrets committed in source are embedded and shown in citations. | S-13 | Open |
| T-14 | Cross-origin page reads API responses. | S-01 | Fixed in open PR #2 |

### Denial of service

| ID | Threat | Related | Status |
|----|--------|---------|--------|
| T-15 | A long investigation or index run blocks the event loop. | F-02 | Open |
| T-16 | Unbounded repository size or request rate exhausts quota and storage. | S-07 | Open |
| T-17 | Fork bomb or memory exhaustion from test code. | S-05 (`RLIMIT_AS` not set, `models.py:26` unused by the subprocess sandbox) | Open |
| T-18 | `repo_path` pointing at a very large tree. | S-02 | Fixed in part by open PR #2 (restricted root) |

### Elevation of privilege

| ID | Threat | Related | Status |
|----|--------|---------|--------|
| T-19 | `/investigate` executes attacker-controlled code on the host. | S-02, S-05 | Open for execution isolation. Path restriction in open PR #2 |
| T-20 | Agent tool chooses or builds a command from model output. | AGENT_DESIGN sections 4 and 8 | Design: registry with allowlisted argv |
| T-21 | Agent commits to the default branch or force pushes (future). | AGENT_DESIGN section 6 | Design: refused by `gitops` |
| T-22 | Agent merges risky changes without a human. | AGENT_DESIGN section 5 | Design: approval gate |
| T-23 | Stale or poisoned memory changes agent behaviour across commits. | AGENT_DESIGN section 9 | Design: commit-bound records |

## 5. Attack paths worth tracing

1. **Remote code execution.** Anonymous request to `/investigate` with `repo_path` set to a directory containing a `conftest.py` with attacker code, then `execute_test_verification` runs it with `Popen` (`steps.py:488`, `sandbox.py:166`). Needs write access to a path on the server, or a path to a repository the attacker can place. Not exploited here.
2. **Secret theft from a hostile repository.** Index or investigate a repository whose tests read `backend/.env`. The environment variable stripping (`sandbox.py:108-112`) does not cover files.
3. **Index poisoning.** Re-index a victim's repository name with different content, because names are global and there is no ownership (S-04).
4. **Prompt injection to patch.** A repository file instructs the model to add a backdoor line. The validator checks paths and sizes, not meaning. Tests run in the same weak sandbox.

## 6. Mitigations in place (Verified by reading)

- Parameterised SQL everywhere (`rag/retriever.py`, `rag/vector_store.py`, `routes/repositories.py`).
- `shell=False` command execution, argument lists, forbidden characters check, own session and `killpg` on timeout (`sandbox.py:17-18`, `:119-123`, `:166-190`).
- Output size caps (`sandbox.py:227-240`).
- Patch validation and isolated workspace (`patching/validator.py`, `patching/workspace.py`).
- Investigation budgets (`steps.py:43-47`).
- Secrets read from the environment and `.env` ignored by git (`.gitignore:33-37`).

## 7. Required mitigations, in priority order (Recommendation)

1. Merge PR #2 (CORS, URL parsing, `repo_path` root).
2. Run all test execution in a container or microVM with no network and no host secrets. Fail closed if unavailable (S-05, S-12).
3. Add authentication and `tenant_id` to every table and query (S-04).
4. Skip symlinks in workspace copy (S-09).
5. Add rate limits, size caps and a job queue (S-07, F-02).
6. Return generic error bodies with request IDs (S-06).
7. Label repository text as untrusted in prompts and keep model output away from direct command selection (S-08).
8. Block sensitive paths and secret-bearing content at ingestion (S-13).

## 8. Assumptions and open questions

- Assumed deployment: single FastAPI process behind a trusted network today. The model changes if exposed publicly.
- Private repository support does not exist. T-12 and T-13 become more severe when it does.
- Whether the Starlette CORS middleware echoes arbitrary origins with credentials, and whether React 19 blocks `javascript:` hrefs, was not tested here.
