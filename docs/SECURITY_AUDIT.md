# CodeScout Security Audit

Audit of `main` at commit `ff054d1`. Scope, labels and status values are defined in [REPOSITORY_AUDIT.md](REPOSITORY_AUDIT.md). Quality findings (`F-xx`) are listed there. This file covers security findings (`S-xx`).

No exploit was run against a live instance. No external scanner (bandit, semgrep, gitleaks, trivy, pip-audit) was available, so none ran. Findings come from code reading. A finding marked **Verified** means the cited code does what is described. It does not mean the weakness was exploited.

Open PRs referenced: #2 `fix/backend-security-hardening`, #3 `chore/docker-ci-requirements`, #4 `feature/bug-investigation-ui`, #5 `feature/chat-history-export`. "Fixed in open PR" means the change exists on that branch only.

## Summary

| ID | Title | Severity | Label | Status |
|----|-------|----------|-------|--------|
| S-01 | CORS wildcard with credentials | Medium | Verified | Fixed in open PR #2 |
| S-02 | `/investigate` accepts a host path and runs its tests | Critical | Verified | Fixed in open PR #2 (opt-in root) |
| S-03 | `/analyze` URL parsing | Medium | Verified | Fixed in open PR #2 |
| S-04 | No authentication or tenant isolation | High | Verified | Open |
| S-05 | Subprocess "sandbox" is not an isolation boundary | High | Verified | Open |
| S-06 | Exception text returned to clients | Low | Verified | Open |
| S-07 | No rate limit or size cap on costly endpoints | Medium | Verified | Open |
| S-08 | Prompt injection through repository content | Medium | Possible | Open |
| S-09 | Workspace copy follows file symlinks | Medium | Possible | Open |
| S-10 | Unvalidated link URLs in Markdown renderer | Low | Possible | Open |
| S-11 | Test target can start with an option character | Low | Verified (code), Possible (effect) | Open |
| S-12 | Docker sandbox gaps | Medium | Verified (code), Possible (effect) | Open |
| S-13 | Sensitive files are indexed if their extension is allowed | Low | Possible | Open |
| S-14 | Dependencies unpinned, no scanning on main | Low | Verified | Fixed in part by open PR #3 |

## Findings

### S-01 CORS wildcard with credentials

- **Label**: Verified
- **File**: `backend/app/main.py:18-30` (`"*"` at line 25, `allow_credentials=True` at line 27, `allow_methods=["*"]` at 28, `allow_headers=["*"]` at 29)
- **Description**: The origin list names four localhost origins and then `"*"`. Credentials are enabled. Any origin is therefore accepted.
- **Severity**: Medium. The API has no cookie or session auth today (S-04), so credentialed cross-site use is not yet a separate harm. Any website can already read responses from an API reachable by the visitor's browser.
- **Verification method**: Code reading. The behaviour of Starlette's `CORSMiddleware` with `"*"` plus credentials was not run here.
- **Impact**: A page on any origin can call `/analyze`, `/chat`, `/investigate` and `DELETE /repositories/...` on a developer's local or internal deployment ("drive-by" requests). Once auth is added, the wildcard would undermine it.
- **Recommendation**: Read allowed origins from an environment variable, never combine `"*"` with credentials, and restrict methods and headers.
- **Status**: Fixed in open PR #2 (`CORS_ALLOWED_ORIGINS`, methods limited to GET, POST, DELETE, OPTIONS). Not merged.

### S-02 `/investigate` accepts a host path and runs its tests

- **Label**: Verified
- **File**: `backend/app/routes/investigate.py:14` (`repo_path: Optional[str]`), `:24` (passed into state), `:27`; `backend/app/agents/investigation/steps.py:165,296` (graph build), `:456-461,488-492` (test discovery and `run_tests`); `backend/app/code_graph/analyzer.py:47-50`, `71-83`; `backend/app/execution/sandbox.py:166-175`
- **Description**: A client sets `repo_path` to any server path. The graph builder reads every `.py` file under it. The test step then runs pytest or unittest from that directory with `subprocess.Popen`. Running a test suite imports and executes the repository's code, including `conftest.py`.
- **Severity**: Critical when the API is reachable by untrusted users. Code on the server runs with the API's privileges.
- **Verification method**: Code reading of the full path from request model to `Popen`. No run.
- **Impact**: Arbitrary code execution on the host, file disclosure through error text (S-06) and parse failure maps (`analyzer.py:68`), and denial of service by pointing at a huge tree.
- **Recommendation**: Never take a path from the client. Resolve `repository` to a server-managed workspace. Run tests only in a container or microVM (S-05).
- **Status**: Fixed in part by open PR #2. `resolve_repo_path` there requires the path to be inside `INVESTIGATION_ROOT_DIR` (`security.py:64-94`). This limits where code can come from, but tests inside that root still run on the host through the weak sandbox (S-05). Not merged.

### S-03 `/analyze` URL parsing

- **Label**: Verified
- **File**: `backend/app/routes/analyze.py:36-42`; `backend/app/services/github_service.py:6,22,38`
- **Description**: The URL is split on `/` and the last two segments become `owner` and `repo`. There is no host check, no scheme check, no character validation. `https://github.com/o/r/tree/main` yields owner `tree`, repo `main`. `https://github.com/o/r.git` keeps `.git`. A query string stays in `repo`. Strings with `?`, `#`, `..` or `%2F` are interpolated into the GitHub API URL (`github_service.py:6`) and the content path (`:38`).
- **Severity**: Medium. Requests always go to `api.github.com`, so classic SSRF is not possible. The risks are request-path manipulation and wrong index names.
- **Verification method**: Code reading.
- **Impact**: Wrong or confusing repository names in the index. Calls to unintended GitHub API paths.
- **Recommendation**: Parse with `urllib.parse`, require host `github.com`, validate owner and repo against `^[A-Za-z0-9_.-]+$`, strip `.git`.
- **Status**: Fixed in open PR #2 (`parse_github_repo_url`). Not merged.

### S-04 No authentication or tenant isolation

- **Label**: Verified
- **File**: `backend/app/main.py:32-36` (routers mounted without dependencies); `backend/app/routes/repositories.py:10-34`, `47-63`; `backend/app/routes/chat.py:11-12,19-21`; `backend/app/rag/retriever.py:19-21`; `backend/app/rag/vector_store.py:7-13`
- **Description**: No route declares an auth dependency. The `repository` value is a client string and the only scope on `code_chunks` is `WHERE repository = %s`. `code_chunks` has no owner or tenant column (schema at `README.md:149-157`). `GET /repositories` lists every repository. `DELETE /repositories/{owner}/{repo}` deletes any.
- **Severity**: High for any shared deployment.
- **Verification method**: Code reading.
- **Impact**: Any caller can list, query or delete any indexed repository and can spend the Gemini and GitHub quota.
- **Recommendation**: Add authentication (GitHub OAuth planned in Phase 7), add `tenant_id` to every table and every query, check ownership before delete.
- **Status**: Open

### S-05 Subprocess "sandbox" is not an isolation boundary

- **Label**: Verified
- **File**: `backend/app/execution/sandbox.py:99-106` (network "isolation"), `:116-137` (limits), `:166-175` (`Popen`), `:108-112` (secret stripping); `backend/app/execution/models.py:25-26`
- **Description**: The class docstring (`sandbox.py:36-40`) claims isolation. In fact:
  - Network blocking only sets proxy environment variables (`sandbox.py:101-106`). Code that opens sockets directly is unaffected.
  - There is no filesystem confinement. The child runs as the API user and can read any file that user can read.
  - `max_memory_mb` (`models.py:26`) is not applied by `SubprocessSandbox`. Only `RLIMIT_CPU` and `RLIMIT_NPROC` are set (`sandbox.py:127-135`), and `RLIMIT_NPROC` counts per user, so it does not bound this child alone.
  - `os.setsid` and `killpg` are used, which is correct for timeouts.
  - Secret stripping removes environment variables whose names contain `KEY`, `SECRET`, `TOKEN` and similar (`sandbox.py:109-112`). It does not stop the child from reading `.env` files from disk.
- **Severity**: High
- **Verification method**: Code reading. `tests/test_execution_sandbox.py` exists, but two of its tests fail in this environment (see REPOSITORY_AUDIT.md) and none test for network or file isolation.
- **Impact**: Hostile test code can read `backend/.env` (Gemini key and database URL), connect to the database, call external hosts or exhaust memory.
- **Recommendation**: Run untrusted code in a container or microVM with no network, read-only root, a non-root user, memory and pid limits, and no host mounts other than a copy of the repository. Rename the current class to make clear it is not a sandbox.
- **Status**: Open

### S-06 Exception text returned to clients

- **Label**: Verified
- **File**: `backend/app/routes/analyze.py:152-157`; `backend/app/routes/chat.py:41-45`; `backend/app/routes/investigate.py:30-34`; `backend/app/routes/repositories.py:40-44`, `:59-63`; `backend/app/agents/tools/code_tools.py:64-69`
- **Description**: Handlers catch `Exception` and return `str(e)` in `detail`. Database and library exceptions can contain connection strings, SQL, file paths and hostnames.
- **Severity**: Low to Medium
- **Verification method**: Code reading.
- **Impact**: Information disclosure that helps further attacks.
- **Recommendation**: Log the exception with a request ID and return a generic message. Keep specific text only for validation errors you raise yourself.
- **Status**: Open. PR #2 changes only the `repo_path` error path in `investigate.py`.

### S-07 No rate limit or size cap on costly endpoints

- **Label**: Verified
- **File**: `backend/app/routes/analyze.py:63-134`; `backend/app/routes/chat.py:24`; `backend/app/agents/investigation/steps.py:43-47`
- **Description**: `/analyze` fetches every matching file, embeds every chunk and stores all of them. There is no cap on file count, file size, chunk count or concurrent requests. `/chat` makes up to six tool steps and an LLM call per request with no throttle.
- **Severity**: Medium
- **Verification method**: Code reading. Only the investigation graph has explicit budgets (`steps.py:43-47`).
- **Impact**: Cost exhaustion (Gemini embeddings, database growth) and denial of service from one client.
- **Recommendation**: Per-client rate limits, repository and file size caps, a job queue with concurrency limits, and budgets recorded per user.
- **Status**: Open

### S-08 Prompt injection through repository content

- **Label**: Possible
- **File**: `backend/app/rag/generator.py:23-40`; `backend/app/agents/graph.py:375-389`; `backend/app/agents/evaluate.py:46-72`; `backend/app/agents/refine.py:29-48`; `backend/app/patching/generator.py:190`
- **Description**: Retrieved source text is placed into prompts next to instructions with no delimiting or labelling as untrusted data. A repository can contain text such as "ignore previous instructions".
- **Severity**: Medium. The chat path only produces text. The patch generator (`patching/generator.py`) produces code that is then applied in an isolated copy and tested, which raises the stakes.
- **Verification method**: Code reading. No model was called.
- **Impact**: An attacker-controlled repository can steer answers or generated patches.
- **Recommendation**: Wrap repository text in labelled untrusted blocks, scan for instruction-like content, never let model output choose commands or paths without validation. Phase 5 and 6 modules (`engineering/injection.py`) cover this.
- **Status**: Open

### S-09 Workspace copy follows file symlinks

- **Label**: Possible
- **File**: `backend/app/patching/workspace.py:97-118` (copy loop; `shutil.copy2` at `:115`); `backend/app/patching/generator.py:64-69`
- **Description**: `os.walk` does not follow directory symlinks by default, but `shutil.copy2(src_file, dst_file)` follows symlinked files. A repository file that is a symlink to a path outside the repository is copied into the workspace as a regular file. `rglob` in `generator.py:68` can also list symlinked files. `PatchValidator` rejects symlink targets inside the workspace (`validator.py:51-53`), but the copy has already resolved them.
- **Severity**: Medium when combined with S-02 or S-05.
- **Verification method**: Code reading. Not run.
- **Impact**: Files outside the repository (for example `/etc/passwd`) become readable by tests and may reach prompts.
- **Recommendation**: Skip symlinks (`os.path.islink`) when copying, or copy with `follow_symlinks=False`.
- **Status**: Open

### S-10 Unvalidated link URLs in Markdown renderer

- **Label**: Possible
- **File**: `frontend/app/components/MarkdownView.tsx:195-207`
- **Description**: The renderer turns `[text](url)` into `<a href={url}>` with no scheme check. The Markdown comes from model output, which can reproduce repository text (S-08). A `javascript:` URL is the concern. React 19 is expected to block `javascript:` URLs in `href`, but that was not tested here.
- **Severity**: Low
- **Verification method**: Not run. Needs a render test with a `javascript:` link.
- **Impact**: Script execution in the app origin if the framework does not block it.
- **Recommendation**: Allow only `http:`, `https:` and `mailto:` schemes.
- **Status**: Open

### S-11 Test target can start with an option character

- **Label**: Verified (code), Possible (effect)
- **File**: `backend/app/execution/sandbox.py:43-75`, `:17-18`; `backend/app/execution/detector.py:87-88`
- **Description**: `validate_target` rejects shell metacharacters and `..`, and checks path containment only when the target ends with `.py` (`sandbox.py:66-68`). It does not reject a leading `-`. `build_test_command` appends the target to the pytest command with `cmd.append(target)` and no `--` separator (`detector.py:87-88`). A value such as `--rootdir=/x` or `-p plugin` is therefore read as a pytest option. The unittest branch rewrites the target (`detector.py:92-97`).
- **Severity**: Low
- **Verification method**: Code reading. Not run with a leading-dash target.
- **Impact**: Option injection into the test runner. Combined with S-05 this widens what a request can make the runner do.
- **Recommendation**: Reject targets starting with `-` and pass `--` before the target.
- **Status**: Open

### S-12 Docker sandbox gaps

- **Label**: Verified (code), Possible (effect)
- **File**: `backend/app/execution/sandbox.py:303-305`, `:309-326`, `:331-336`, `:361-362`
- **Description**:
  - Any exception in the Docker path falls back silently to `SubprocessSandbox` (`:361-362`), so a container failure downgrades isolation without notice.
  - On timeout, `subprocess.run(..., timeout=...)` kills the `docker` client, not necessarily the container (`:331-336`). The command has no `--name` or cleanup step.
  - The container runs as the image default user. There is no `--user`, `--read-only`, `--cap-drop ALL` or `--security-opt no-new-privileges`.
  - The image `python:3.12-slim` (`:325`) has no pytest and the host `python_bin` path may not exist inside it. Test runs would then report environment errors. Not run.
- **Severity**: Medium
- **Verification method**: Code reading. No Docker daemon in this environment.
- **Impact**: Weaker isolation than the code suggests, leaked containers.
- **Recommendation**: Fail closed (no fallback) when Docker is requested. Name and remove the container on timeout. Add `--user`, `--read-only`, `--cap-drop ALL`, `--security-opt no-new-privileges`. Build a pinned image with the needed runners.
- **Status**: Open

### S-13 Sensitive files are indexed if the extension is allowed

- **Label**: Possible
- **File**: `backend/app/services/file_filter.py:4-15`, `:30-38`
- **Description**: The filter allows by extension only. A committed file such as `config.py` that contains a key, or a `.js` file with a token, is embedded and stored and later shown in citations. No content check for secrets exists. `.env` and `.pem` are excluded today only because their extensions are not on the allow list.
- **Severity**: Low (public repositories only today)
- **Verification method**: Code reading.
- **Impact**: Secrets in source files are copied into the vector store and into model prompts.
- **Recommendation**: Add explicit sensitive-path blocking and a secret-pattern content check (Phase 2 `intelligence/sensitive.py`).
- **Status**: Open

### S-14 Dependencies unpinned and unscanned on main

- **Label**: Verified
- **File**: `README.md:188`; `frontend/package.json:11-16`
- **Description**: `main` has no `requirements.txt`, no lock file for Python and no CI. The README install line lists packages without versions. The frontend has `package-lock.json`.
- **Severity**: Low
- **Verification method**: `git ls-files`.
- **Impact**: Unreproducible installs, no automated vulnerability checks.
- **Recommendation**: Merge PR #3 and add `pip-audit` and `npm audit` to CI. Pin versions for deployment.
- **Status**: Fixed in part by open PR #3 (`requirements.txt` is still unpinned by design, with a comment suggesting a lock file).

## Positive observations (Verified)

- All SQL uses parameter placeholders (`rag/retriever.py:12-30`, `rag/vector_store.py:7-13`, `:33-52`, `routes/repositories.py:18-27`).
- The sandbox runs commands with `shell=False` and an argument list (`sandbox.py:166-175`). Targets are checked for shell metacharacters (`sandbox.py:17-18`, `:52-53`).
- `PatchValidator` rejects traversal, absolute paths, symlinks and oversize files (`patching/validator.py:41-77`).
- `.env` files are in `.gitignore` (lines 33-37). Secrets are read from the environment, not hard-coded.
- The investigation loop has explicit budgets (`steps.py:43-47`).

## Not covered

Items that need tools or access that were unavailable: dependency vulnerability scanning, secret scanning of git history, container image scanning, dynamic testing, a read of the Starlette CORS implementation, and any check of live Gemini or GitHub behaviour.
