# CodeScout Architecture

Describes `main` at commit `ff054d1` (current state), then the target architecture for the phases in [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md). Finding IDs (`F-xx`, `S-xx`) refer to [REPOSITORY_AUDIT.md](REPOSITORY_AUDIT.md) and [SECURITY_AUDIT.md](SECURITY_AUDIT.md).

## 1. Current architecture

### Components

| Component | Location | Role |
|-----------|----------|------|
| Frontend | `frontend/app` | Next.js 16, React 19, Tailwind v4. Single page with Overview, Explorer and Repositories views. Calls the API at `NEXT_PUBLIC_API_BASE_URL` (default `http://127.0.0.1:8000`, `page.tsx:10-11`). Chat history lives in `localStorage` (`lib/chatStorage.ts`). |
| API | `backend/app/main.py`, `routes/` | FastAPI. Routers: `/health`, `/analyze`, `/chat`, `/repositories`, `/investigate`. |
| GitHub client | `services/github_service.py` | Unauthenticated `httpx` calls to the repository, tree and contents endpoints. |
| File filter | `services/file_filter.py` | Extension allow list (10 extensions) and ignored directory names. |
| RAG | `rag/` | Character chunker (1000/200), Gemini embeddings (`gemini-embedding-001`), pgvector store and cosine retriever, Gemini answer generator. |
| Database | `services/database.py` | One `psycopg` connection per call. Table `code_chunks` (schema only in README on `main`). |
| Chat agent | `agents/graph.py` | LangGraph: `understand_question`, `choose_tool`, `execute_tool`, `evaluate_evidence`, `generate`. At most 6 tool calls (`MAX_TOOL_CALLS`). |
| Agent tools | `agents/tools/` | `search_code` (RAG), graph queries (definition, callers, callees, references, structure, class info, trace, dependencies, dependents), `run_tests`, patch generation and verification. |
| Code graph | `code_graph/` | Python `ast` parser, symbol table, call and import graph, with resolution status for calls. |
| Execution | `execution/` | Framework detection (pytest or unittest), test runner, output parser, `SubprocessSandbox` and `DockerSandbox`. |
| Patching | `patching/` | Isolated workspace copy, patch generator (LLM with deterministic fallback), validator, applier, verifier. |
| Investigation agent | `agents/investigation/` | LangGraph pipeline from bug report to hypotheses, test runs, patch proposal and report. Used by `/investigate`. |
| Legacy RAG agent | `agents/retrieve.py`, `evaluate.py`, `refine.py`, `generate.py` | Not wired into any graph (F-03). |

### Context diagram

```mermaid
flowchart LR
    User["Developer (browser)"] --> FE["Next.js frontend"]
    FE -->|HTTP JSON| API["FastAPI"]
    API --> GH["GitHub REST API"]
    API --> GEM["Gemini API (embeddings, text)"]
    API --> PG[("PostgreSQL + pgvector")]
    API --> FS["Server filesystem (repo_path, temp workspaces)"]
    API --> PROC["Test subprocess / Docker"]
```

### Index flow (`POST /analyze`)

```mermaid
sequenceDiagram
    participant C as Client
    participant A as analyze.py
    participant G as GitHub
    participant E as Gemini embeddings
    participant D as PostgreSQL
    C->>A: repo_url
    A->>A: split URL into owner/repo (analyze.py:36-42)
    A->>G: repo info, recursive tree
    A->>A: filter paths (file_filter)
    loop each file, sequential
        A->>G: contents API
        A->>A: chunk_code
    end
    A->>E: embeddings in batches of 100
    A->>D: DELETE old chunks (own commit)
    A->>D: INSERT chunks (second commit)
    A-->>C: counts
```

Notes: the delete and insert are separate transactions (F-04). All steps run inside the request (F-02, S-07).

### Chat flow (`POST /chat`)

```mermaid
flowchart TD
    Q["question + repository"] --> U["understand_question"]
    U --> CT["choose_tool: keyword rules"]
    CT -->|tool chosen| ET["execute_tool"]
    ET --> EE["evaluate_evidence"]
    EE -->|insufficient and steps < 6| CT
    EE -->|sufficient| GEN["generate"]
    CT -->|nothing new| GEN
    GEN -->|GEMINI_API_KEY set| LLM["Gemini"]
    GEN -->|no key or error| FB["deterministic fallback text"]
```

`search_code` queries pgvector for the named repository. All other tools read the CodeScout source tree, not the indexed repository (F-01).

### Investigation flow (`POST /investigate`)

Node order from `agents/investigation/graph.py`: `understand_bug`, `identify_entry_points`, `gather_evidence`, `trace_code`, `generate_hypotheses`, `execute_test_verification`, `analyze_runtime_failures`, `evaluate_hypotheses`, then routing (`graph.py:23-43`) to more tests, `generate_patch`, `verify_patch`, `revise_patch`, or `generate_report`. Step functions are in `steps.py`. Budgets: 6 steps, 3 test runs, 180 s total test time, 60 s per test, 3 patch iterations (`steps.py:43-47`). Patches are applied to a temporary copy, never to the source tree.

### Trust boundaries (current)

1. Browser to API: no authentication (S-04), wildcard CORS (S-01).
2. API to GitHub and Gemini: outbound, API key for Gemini from environment.
3. API to database: single credential, no tenant column.
4. API to server filesystem: client-provided `repo_path` (S-02).
5. API to test subprocess: weak isolation (S-05).
6. Repository content to prompts: no separation of data and instructions (S-08).

### Data model

`code_chunks(id, repository, file_path, content, chunk_index, embedding vector(768), created_at)` with an index on `repository` (`README.md:149-159`). No tenant, commit SHA, branch, line range or content hash columns.

## 2. Target architecture

The target keeps the single FastAPI service and adds modules in the order given in the roadmap. Each new module is dependency-free at import time so it can be tested without Gemini or PostgreSQL.

```mermaid
flowchart TD
    subgraph Edge
        AUTH["Auth + tenant context"]
        RL["Rate limits + budgets"]
        WH["Webhook receiver (HMAC)"]
    end
    subgraph Ingestion
        FETCH["Repo fetch (tarball, token)"]
        SENS["intelligence/sensitive + limits"]
        DET["intelligence/detect"]
        PYG["intelligence/pygraph"]
        CHK["Chunker with line ranges"]
    end
    subgraph Analysis
        SEC["securityintel: rules + scanner adapters + OSV"]
        RISK["risk scoring (predictions labelled)"]
    end
    subgraph Agents
        TASK["engineering/tasks: typed state machine"]
        TOOLS["engineering/tools: registry, allowlisted argv"]
        POL["engineering/policy + approvals"]
        INJ["engineering/injection"]
        MEM["engineering/memory (commit-bound)"]
        GIT["engineering/gitops: branch, commit, diff, rollback"]
    end
    subgraph Storage
        PG[("PostgreSQL + pgvector, tenant_id on every table")]
        Q[("Job queue")]
    end
    subgraph Execution
        BOX["Container / microVM runner"]
    end
    AUTH --> RL --> TASK
    WH --> Q
    FETCH --> SENS --> DET --> PYG --> CHK --> PG
    PG --> SEC --> RISK
    TASK --> TOOLS --> BOX
    TASK --> POL --> GIT
    INJ --> TASK
    MEM --> PG
```

Design rules:

- Every edge in the code graph carries a confidence: `verified`, `inferred` or `unknown`. Answers cite only `verified` edges as fact.
- Scanner adapters return `unavailable` when a binary is missing. An empty result is never reported as clean.
- Agent tasks have iteration, time, step and cost budgets, and an audit log. Failed tests are never reported as success.
- Changes are classified low, medium or high risk. Medium and high need an approval record before any commit.
- Git operations never touch the default branch and never force push.
- Untrusted content (repository text, webhook bodies) is wrapped and labelled before it enters a prompt and is never treated as instructions.

## 3. Target data model additions

| Table | Key fields |
|-------|------------|
| `tenants`, `users` | ids, GitHub identity, role |
| `repositories` | tenant, owner/name, default branch, indexed commit SHA, status |
| `code_chunks` | add tenant, commit SHA, `start_line`, `end_line`, content hash |
| `graph_edges` | repository, commit SHA, source, target, kind, confidence |
| `findings`, `risks` | scan id, category, severity, file, line range, evidence, confidence, status |
| `agent_tasks`, `audit_log` | task state, budgets, per-step entries, approver |
| `webhook_deliveries` | delivery id, received at, outcome (idempotency and replay) |
| `memory_records` | repository, commit SHA, key, value, invalidated at |

Migrations are not implemented in the repository. Choosing a migration tool is an open decision (see roadmap).
