# CodeScout Repository Audit

Audit of `main` at commit `ff054d1`. Security findings are in [SECURITY_AUDIT.md](SECURITY_AUDIT.md). This file covers feature status and quality or reliability findings.

## Method and labels

Every source file under `backend/app` (68 Python files, about 6,900 lines) and every file under `frontend/app` (components, `lib`, `types.ts`, `page.tsx`, `layout.tsx`) was read. Line numbers were taken from `grep -n` or `cat -n` output on `main`. Line numbers in the "fix" PRs refer to those branches and are not cited.

Each finding carries one label:

- **Verified**: confirmed by reading the cited lines, or by running a command in this audit.
- **Possible**: follows from the code but depends on runtime conditions, external services or library behaviour that were not run here.
- **Recommendation**: a suggested improvement, not a defect.

Implementation status values:

- **Open**: not addressed on any branch.
- **Fixed in open PR #N**: addressed on an unmerged branch. Not fixed on `main` until the PR merges.

Open pull requests at audit time:

| PR | Branch | Content |
|----|--------|---------|
| #2 | `fix/backend-security-hardening` | `app/security.py` (CORS origins from env, GitHub URL parser, `repo_path` root check), routes updated, `tests/test_security.py` |
| #3 | `chore/docker-ci-requirements` | `requirements.txt`, Dockerfile, `docker-compose.yml`, `db/init.sql`, CI workflow, README install section |
| #4 | `feature/bug-investigation-ui` | Investigate tab, `InvestigationView.tsx`, `DiffViewer.tsx` |
| #5 | `feature/chat-history-export` | per-repository chat history, copy, retry, Markdown export |

## Environment observations (Verified)

Run in this audit with Python 3.11 and no network: `python -m pytest tests -q --continue-on-collection-errors` in `backend/` gave 25 passed, 2 failed, 7 collection errors.

- Collection errors: `ModuleNotFoundError: No module named 'dotenv'` (4 files) and `No module named 'langgraph'` (3 files). These dependencies are not installed in the sandbox. They are not code defects.
- Failures: `tests/test_execution_sandbox.py::TestExecutionSandbox::test_02_failed_test_execution` and `::test_04_output_truncation`. Their cause was not investigated. They may depend on the environment (for example pytest availability inside the sandbox subprocess). Not classified further.
- `backend/test_database.py`, `test_embedding.py`, `test_retriever.py` are scripts that run at import time (see F-10), not tests.

## Feature classification

| Area | Status | Notes |
|------|--------|-------|
| `GET /health` (`routes/health.py:6-7`) | Fully implemented | Static response, no dependency check. |
| `POST /analyze` (`routes/analyze.py`) | Partially implemented, insecure | Works end to end for public repos. URL parsing is weak (S-03), no auth (S-04), no size or rate limits (S-07), non-atomic re-index (F-04), sequential fetch (F-08). |
| `POST /chat` (`routes/chat.py`) | Partially implemented, broken for structural questions | Structural tools analyse CodeScout's own source, not the indexed repository (F-01). Blocks the event loop (F-02). |
| `GET/DELETE /repositories` (`routes/repositories.py`) | Fully implemented, insecure | Unauthenticated delete of any repository (S-04). |
| `POST /investigate` (`routes/investigate.py`) | Implemented, insecure | Accepts a host path and runs tests from it (S-02). |
| RAG: chunker, embeddings, vector store, retriever, generator (`app/rag`) | Partially implemented | Character-based chunks, no line ranges (F-07). Embedding dimension unverified (F-05). Import-time failures (F-06). |
| Legacy RAG agent nodes (`agents/retrieve.py`, `evaluate.py`, `refine.py`, `generate.py`) | Placeholder (dead code) | Not imported by anything (F-03). README still describes this pipeline. |
| Phase 2 agent graph (`agents/graph.py`) | Partially implemented | Keyword rules choose tools. Hard-coded CodeScout defaults (F-01). |
| Agent tools (`agents/tools/*`) | Fully implemented for local paths | Ten graph and search tools, plus test and patch tools. Graph cache is unbounded (F-12). |
| Code graph (`app/code_graph/*`) | Fully implemented for Python only | Python `ast` parsing. No other language. |
| Execution (`app/execution/*`) | Partially implemented | Detector, runner and parser work. The "sandbox" is process level only (S-05). |
| Patching (`app/patching/*`) | Fully implemented | Isolated workspace copy, path and symlink validation, verification loop. Workspace copy follows file symlinks (S-09). |
| Bug investigation graph (`agents/investigation/*`) | Fully implemented | Bounded by `MAX_INVESTIGATION_STEPS=6`, `MAX_TEST_RUNS=3`, `PER_TEST_TIMEOUT=60.0` (`steps.py:43-47`). Possible repeat of the full suite (F-11). |
| Frontend `page.tsx`, `layout.tsx` | Fully implemented | Health poll, repository list. |
| Frontend `Header.tsx`, `HeroShowcase.tsx`, `Icons.tsx` | Fully implemented | Presentational. |
| Frontend `RepositoryAnalyzer.tsx` | Fully implemented | Unencoded path in DELETE (F-13). Progress steps are timer-driven, not real progress (`RepositoryAnalyzer.tsx:60-62`). |
| Frontend `ChatWorkspace.tsx`, `CitationViewer.tsx` | Fully implemented | Assumes branch `main` (F-13). |
| Frontend `MarkdownView.tsx` | Partially implemented | Hand-written Markdown subset, unvalidated link URLs (S-10). |
| Frontend `lib/chatStorage.ts` | Fully implemented | Stores up to 40 messages per repository in `localStorage`. |
| Bug investigation UI | Missing on `main` | Fixed in open PR #4. |
| Chat export and history actions | Missing on `main` | Fixed in open PR #5. |
| Authentication, tenants, rate limits | Missing | S-04, S-07. |
| Dockerfile, CI, `requirements.txt`, DB schema file | Missing on `main` | Fixed in open PR #3. |
| Structured logging, metrics, tracing | Missing | Only `logging.getLogger` in some modules and one `print`. |
| Background jobs for indexing | Missing | Indexing runs inside the request. |
| Security scanners, dependency audit | Missing | Planned in Phase 3 (see IMPLEMENTATION_ROADMAP.md). |

## Findings

### F-01 Structural chat tools analyse the wrong repository

- **Label**: Verified
- **File**: `backend/app/agents/graph.py:218` (and the other tool calls at 225-292), `backend/app/agents/tools/code_tools.py:10-20`
- **Description**: `execute_tool` calls `find_definition(symbol=...)` and the other graph tools without a `repo_path`. `get_repository_graph` then defaults to the CodeScout backend directory (`code_tools.py:12-15`). `ChatRequest.repository` (`routes/chat.py:11`) is only passed to `search_code` (`graph.py:203`). Related hard-coded CodeScout defaults: `graph.py:43-50` (domain mappings), `128`, `132`, `136` (`"chat"`), `154` (`"app/routes/chat.py"`), `158` (`"CodeGraph"`).
- **Severity**: High (wrong answers presented with file and line evidence)
- **Verification method**: Code reading. No runtime run, because importing the graph needs `langgraph`, which is not installed here.
- **Impact**: For a question like "who calls X" on an indexed GitHub repository, the evidence comes from CodeScout's own code. The answer step cites it as structural evidence.
- **Recommendation**: Materialise indexed repositories to a per-repository workspace (or store the graph per repository) and pass its path into each tool. Until then, disable structural tools in `/chat` or label their evidence as "CodeScout source".
- **Status**: Open

### F-02 Synchronous graph calls inside async handlers

- **Label**: Verified
- **File**: `backend/app/routes/chat.py:16,24`; `backend/app/routes/investigate.py:18,27`; `backend/app/routes/analyze.py:121-134`
- **Description**: `async def` handlers call `graph.invoke(...)` and the synchronous embedding and `psycopg` functions directly. The investigation graph can run tests for up to `MAX_TOTAL_TEST_RUNTIME=180.0` seconds (`steps.py:45`).
- **Severity**: High
- **Verification method**: Code reading.
- **Impact**: One slow request blocks the event loop, so `/health` and every other request stall until it ends.
- **Recommendation**: Declare these handlers with `def` (FastAPI runs them in a thread pool), or use `await asyncio.to_thread(...)` or `graph.ainvoke`. Move indexing and investigation to a job queue (Phase 7).
- **Status**: Open

### F-03 Dead legacy RAG agent nodes and outdated README pipeline

- **Label**: Verified
- **File**: `backend/app/agents/retrieve.py:7`, `evaluate.py:19`, `refine.py:16`, `generate.py:5`; `backend/app/agents/graph.py:475`; `README.md:14-17`, `README.md:314`
- **Description**: `grep` for imports of these four modules finds none outside themselves. `code_scout_graph = build_graph()` (`graph.py:475`) builds the Phase 2 tool graph (`understand_question`, `choose_tool`, `execute_tool`, `evaluate_evidence`, `generate`). The README still documents a retrieve, evaluate, refine, generate loop with up to 3 attempts. `evaluate.py:12` and `refine.py:11` create a Gemini client at import with a possibly empty key.
- **Severity**: Low
- **Verification method**: `grep -rn` for the module names across `backend/app`.
- **Impact**: Misleading documentation. Maintenance cost. The query-refinement feature advertised in the README does not run.
- **Recommendation**: Either delete the four modules and update the README, or wire the refinement loop into `search_code`.
- **Status**: Open

### F-04 Re-index is not atomic

- **Label**: Verified
- **File**: `backend/app/routes/analyze.py:121-134`; `backend/app/rag/vector_store.py:4-15`, `18-54`
- **Description**: `delete_repository_chunks` commits in its own connection (`vector_store.py:15`). `store_chunks` then inserts in a second connection and commits at the end (`vector_store.py:54`). A failure between the two leaves the repository with no chunks. Inserts run one statement per chunk (`vector_store.py:31-52`).
- **Severity**: Medium
- **Verification method**: Code reading.
- **Impact**: A failed re-analyze erases the previous index. Concurrent analyses of the same repository can interleave.
- **Recommendation**: Delete and insert in one transaction, or write under a new index version and swap. Use `executemany` or `COPY`.
- **Status**: Open

### F-05 Embedding dimension may not match the schema

- **Label**: Possible
- **File**: `backend/app/rag/embeddings.py:16-35`; `README.md:154`
- **Description**: The README schema declares `embedding vector(768)`. `embeddings.py` calls `embed_content` for `gemini-embedding-001` without `output_dimensionality`. Public Gemini documentation lists a larger default output size for that model. This was not checked against the live API (no network).
- **Severity**: Medium if the mismatch is real (inserts fail)
- **Verification method**: Not verified. Needs one embedding call and `len(values)`.
- **Impact**: If the default is larger than 768, `INSERT` fails and `/analyze` returns 400 with the database error.
- **Recommendation**: Set `output_dimensionality` explicitly to match the column, and assert the length in `store_chunks`.
- **Status**: Open (PR #3 adds `backend/db/init.sql`; its dimension was not compared in this audit)

### F-06 Import-time configuration failures

- **Label**: Verified
- **File**: `backend/app/services/database.py:12-13`; `backend/app/rag/embeddings.py:10-11`; `backend/app/rag/generator.py:11-12`
- **Description**: These modules raise `ValueError` at import when `DATABASE_URL` or `GEMINI_API_KEY` is unset. Because `routes/analyze.py`, `repositories.py` and `rag/retriever.py` import them at module level, `app.main` cannot be imported without both variables.
- **Severity**: Low
- **Verification method**: Code reading.
- **Impact**: Unit tests of any module that imports them need the environment variables or stubs. `/health` cannot start without a database URL.
- **Recommendation**: Read configuration lazily in a settings object and fail on first use. Keep new modules free of these imports.
- **Status**: Open

### F-07 Chunks carry no line ranges, chunking ignores syntax

- **Label**: Verified
- **File**: `backend/app/rag/chunker.py:4-19`; `README.md:11,18`; `frontend/app/components/CitationViewer.tsx:30`
- **Description**: `RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)` splits on characters. Chunks store `file_path`, `content`, `chunk_index` only. The README claims "semantic chunks" and "line-numbered code snippets". The viewer numbers lines from 1 within the chunk (`CitationViewer.tsx:30`), not from the file.
- **Severity**: Medium
- **Verification method**: Code reading.
- **Impact**: Citations cannot link to the right lines on GitHub. Functions can be cut mid-body.
- **Recommendation**: Store `start_line` and `end_line`. Chunk Python by `ast` node and other languages by the splitter's language presets.
- **Status**: Open

### F-08 GitHub client has no token, timeout control, pagination handling or truncation check

- **Label**: Verified (code), Possible (runtime effect)
- **File**: `backend/app/services/github_service.py:5-55`; `backend/app/routes/analyze.py:67,79-98`
- **Description**: Requests are unauthenticated. `httpx.AsyncClient()` uses library default timeouts. The tree response field `truncated` is ignored (`analyze.py:67`). File contents are fetched one at a time (`analyze.py:79-98`). Non-UTF-8 files raise in `.decode("utf-8")` (`github_service.py:52`) and are skipped. Error bodies are parsed with `response.json()` (`github_service.py:12`), which raises on a non-JSON error page.
- **Severity**: Medium
- **Verification method**: Code reading. Rate-limit behaviour not run (no network). Unauthenticated GitHub API limits are documented as 60 requests per hour per IP.
- **Impact**: Larger repositories can exhaust the unauthenticated limit during indexing. Very large trees are silently partial.
- **Recommendation**: Optional `GITHUB_TOKEN`, explicit timeouts, bounded concurrency, check `truncated`, and download a tarball instead of per-file calls.
- **Status**: Open

### F-09 Logging and error handling

- **Label**: Verified
- **File**: `backend/app/routes/analyze.py:96`; `backend/app/routes/analyze.py:152-157`; `backend/app/routes/chat.py:41-45`; `backend/app/routes/investigate.py:30-34`; `backend/app/routes/repositories.py:40-44,59-63`
- **Description**: `analyze.py:96` uses `print()` for skipped files. Other modules use `logging`. Every route catches `Exception` and returns `str(e)`. `/analyze` returns HTTP 400 for every failure including database and API outages. No request IDs.
- **Severity**: Medium (see S-06 for the disclosure side)
- **Verification method**: Code reading.
- **Impact**: Failures are hard to diagnose and clients cannot tell bad input from server faults.
- **Recommendation**: Module loggers, typed exceptions mapped to 4xx, generic 5xx body with a request ID.
- **Status**: Open

### F-10 Root-level scripts named like tests

- **Label**: Verified
- **File**: `backend/test_database.py:1-12`; `backend/test_embedding.py`; `backend/test_retriever.py`
- **Description**: These files open a database connection or call Gemini at import. They sit outside `backend/tests/`. `pytest` run from `backend/` without a path would collect them.
- **Severity**: Low
- **Verification method**: Read `test_database.py`.
- **Impact**: `pytest` without arguments fails without live services.
- **Recommendation**: Move to `scripts/` or mark as integration tests behind an environment flag.
- **Status**: Open

### F-11 Test step can re-run the full suite

- **Label**: Possible
- **File**: `backend/app/agents/investigation/steps.py:463-472,488-492`
- **Description**: When every candidate was already run and `test_runs` is non-empty, `target_to_run` stays `None` (`steps.py:463-472`). `run_tests(test_target=None, ...)` is still called (`steps.py:488`). `validate_target` accepts `None` (`sandbox.py:48-49`), so the whole suite may run again.
- **Severity**: Low
- **Verification method**: Code reading. Not run (needs `langgraph`).
- **Impact**: Wasted test budget, up to `MAX_TEST_RUNS`.
- **Recommendation**: Return early when no new target remains.
- **Status**: Open

### F-12 Unbounded, never-invalidated graph cache

- **Label**: Verified (code), Possible (impact)
- **File**: `backend/app/agents/tools/code_tools.py:7,17-20`
- **Description**: `_GRAPH_CACHE` is keyed by the resolved path and never expires. Entries do not notice file changes. With a client-chosen `repo_path` (S-02) the key space is client controlled.
- **Severity**: Low
- **Verification method**: Code reading.
- **Impact**: Stale results after code changes. Memory growth in a long-running process.
- **Recommendation**: Key by commit SHA or tree hash, use an LRU bound.
- **Status**: Open

### F-13 Frontend robustness

- **Label**: Verified
- **File**: `frontend/app/components/RepositoryAnalyzer.tsx:97-102`; `frontend/app/components/CitationViewer.tsx:32`; `frontend/app/components/RepositoryAnalyzer.tsx:85`; `frontend/app/components/ChatWorkspace.tsx:125`
- **Description**: The DELETE URL is built from `repoString.split("/")` without `encodeURIComponent` (`RepositoryAnalyzer.tsx:97,102`). GitHub links assume branch `main` (`CitationViewer.tsx:32`). `catch (err: any)` in two places. No request abort or timeout on `fetch`.
- **Severity**: Low
- **Verification method**: Code reading.
- **Impact**: Broken source links for repositories whose default branch is not `main`. Hung requests never time out in the UI.
- **Recommendation**: Store the default branch and commit SHA at index time. Encode path segments. Use `AbortController`.
- **Status**: Open

### F-14 Missing build, CI and schema files on main

- **Label**: Verified
- **File**: repository root (`git ls-files` shows no Dockerfile, workflow, `requirements.txt` or SQL file)
- **Description**: The only install instruction is `README.md:188`, which omits `langchain-text-splitters` (imported at `rag/chunker.py:1`) and `pytest`. The schema exists only as a README snippet (`README.md:149-159`).
- **Severity**: Medium
- **Verification method**: `git ls-files`, `grep -n "pip install" README.md`.
- **Impact**: A fresh install following the README fails at import of `app.rag.chunker`.
- **Recommendation**: Merge PR #3.
- **Status**: Fixed in open PR #3 (adds `backend/requirements.txt` with `langchain-text-splitters`, Dockerfile, `db/init.sql`, CI). Not merged.

### F-15 Prompt model name inconsistency

- **Label**: Possible
- **File**: `backend/app/rag/generator.py:43`; `backend/app/agents/refine.py:51-54`; `backend/app/agents/evaluate.py:75-78`; `backend/app/agents/graph.py:390`
- **Description**: Defaults are `gemini-3.7-flash` in three files and `gemini-2.5-flash` in `graph.py:390`. Whether `gemini-3.7-flash` exists was not checked.
- **Severity**: Low
- **Verification method**: Not verified (no network).
- **Impact**: If the name is invalid, calls that use the default fail. The active chat graph catches the failure and falls back to a deterministic answer (`graph.py:396-398`), which hides it.
- **Recommendation**: One `GEMINI_MODEL` setting with one default. Log the fallback at error level.
- **Status**: Open

## Summary of PR coverage

| Finding | Status |
|---------|--------|
| F-14 README missing `langchain-text-splitters` | Fixed in open PR #3 |
| S-01, S-02, S-03 (see SECURITY_AUDIT.md) | Fixed in open PR #2 (S-02 partly, see that finding) |
| All other findings | Open |
