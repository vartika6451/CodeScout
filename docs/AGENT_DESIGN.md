# CodeScout Agent Design

Current agents on `main` (commit `ff054d1`), their limits, and the design for the controlled agent runtime in Phases 4 to 6. Labels follow [REPOSITORY_AUDIT.md](REPOSITORY_AUDIT.md): **Verified** (read in code), **Recommendation** (proposed design).

## 1. Current agents

### 1.1 Chat agent (`agents/graph.py`)

- **Verified**: LangGraph state machine over `CodeScoutState` (`agents/state.py`). Nodes: `understand_question`, `choose_tool`, `execute_tool`, `evaluate_evidence`, `generate` (`graph.py:98-475`).
- **Verified**: Tool choice is rule based. `choose_tool` matches phrases such as "who calls", "trace", "where is" against the lowercased question (`graph.py:127-163`) and extracts a symbol with regular expressions (`graph.py:31-95`). No LLM decides the tool.
- **Verified**: Limits: `MAX_TOOL_CALLS = 6` (`graph.py:28`), duplicate tool and argument pairs are refused (`graph.py:175-177`).
- **Verified**: The LLM is used once, in `generate_node` (`graph.py:343-398`). On missing key or any error a deterministic text is produced (`graph.py:396-400`, `409-434`).
- **Verified limitation**: Structural tools read CodeScout's own source, not the indexed repository (F-01).
- **Verified limitation**: Evidence strings are built from tool results and sent to the model as plain text next to the instructions (S-08).

### 1.2 Bug investigation agent (`agents/investigation/`)

- **Verified**: Edge order in `agents/investigation/graph.py`: `understand_bug`, `identify_entry_points`, `gather_evidence`, `trace_code`, `generate_hypotheses`, `execute_test_verification`, `analyze_runtime_failures`, `evaluate_hypotheses`. A conditional edge then goes to more test runs, `generate_patch` (then `verify_patch`, optionally `revise_patch` and back) or `generate_report`.
- **Verified**: Budgets `MAX_INVESTIGATION_STEPS=6`, `MAX_TEST_RUNS=3`, `MAX_TOTAL_TEST_RUNTIME=180.0`, `PER_TEST_TIMEOUT=60.0`, `MAX_PATCH_ITERATIONS=3` (`steps.py:43-47`).
- **Verified**: Patches apply to an isolated temporary copy (`patching/workspace.py`) and are checked by `PatchValidator` (traversal, symlink, size) before apply (`patching/validator.py:41-77`). The source tree is not modified.
- **Verified**: Final status values include `FIX_VERIFIED`, `PRE_EXISTING_FAILURES`, `INCONCLUSIVE` (`agents/investigation/graph.py:49-54`, `models.py:63`).
- **Verified limitation**: Input path from the client (S-02), weak sandbox (S-05), possible repeated full-suite run (F-11).

### 1.3 Legacy RAG loop

Retrieve, evaluate, refine, generate modules exist but nothing imports them (F-03). Treat as removable.

## 2. Design goals for the agent runtime (Recommendation)

1. An agent can only act through registered tools with validated input.
2. Every run has hard budgets and can be cancelled.
3. Every action is recorded in an audit log that can be replayed.
4. Risky changes need a recorded human approval.
5. Repository text is data. It never becomes an instruction.
6. The agent reports failure as failure.

## 3. Typed task state machine (`engineering/tasks.py`, Phase 4)

States: `pending`, `running`, `awaiting_approval`, `cancelled`, `failed`, `completed`.

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> running: start
    running --> awaiting_approval: change needs approval
    awaiting_approval --> running: approved
    awaiting_approval --> cancelled: rejected or cancelled
    running --> completed: goal met, checks pass
    running --> failed: error, timeout, budget exhausted
    running --> cancelled: cancel
    pending --> cancelled: cancel
    completed --> [*]
    failed --> [*]
    cancelled --> [*]
```

Each task carries: `max_iterations`, `timeout_seconds`, `step_budget`, `token_budget`, `cost_budget`, a cancellation flag checked between steps, an append-only list of audit entries (time, actor, action, inputs digest, outcome), and an execution trace. Illegal transitions raise an error. A task whose last test run failed cannot enter `completed`.

## 4. Tool registry (`engineering/tools.py`, Phase 4)

Each tool declares: name, input schema, required permission, timeout, and for command tools an allowlist of argv templates. Calls go through one function that:

1. Looks up the tool. Unknown name is rejected.
2. Validates input against the schema (types, lengths, path containment).
3. Checks the caller's permission set.
4. For commands, matches argv against the allowlist. No shell. Unlisted commands are rejected.
5. Runs with the tool timeout and writes an audit entry whether it succeeds or not.

Initial tools: read file (inside workspace), search code, run tests (allowlisted runners), git status, git diff. Write tools (apply patch, commit) require an approval record from section 5.

## 5. Change risk and approvals (`engineering/policy.py`, `approvals.py`, Phase 5)

`classify_change_risk(changed_paths, diff_text)` returns `low`, `medium` or `high`.

| Level | Examples of triggers (Recommendation, to be tuned with tests) |
|-------|--------------------------------------------------------------|
| high | Changes to auth, secrets, CI workflows, Dockerfiles, dependency manifests, database migrations, or a diff that adds `subprocess` with `shell=True`, `eval`, `exec` or disables TLS checks |
| medium | Changes outside tests that touch more than N files or more than M lines, changes to configuration |
| low | Test-only or documentation-only changes within the size limit |

`require_approval(level)` is true for medium and high. The approval gate stores who approved, when, and the diff digest that was approved. An approval is invalid if the diff changes afterwards.

## 6. Git operations (`engineering/gitops.py`, Phase 5)

- Branch name format `codescout/<slug>-<year>-<nnn>`.
- Refuse to commit on the default branch. Refuse force push and any history rewrite.
- Work in a separate `git worktree` so the user's checkout is untouched.
- Record the base commit so rollback instructions (`git switch <base>`, `git branch -D <branch>`) are stored with the task and shown to the user.
- Tests run against real temporary git repositories.

## 7. Webhooks (`engineering/webhooks.py`, Phase 6)

- Verify `X-Hub-Signature-256` with HMAC SHA-256 over the raw body and `hmac.compare_digest`.
- Reject missing or malformed signatures before parsing the body.
- Replay protection: reject a delivery id seen before, and a timestamp outside a window.
- Persist deliveries through an interface with an in-memory implementation first. Handling is idempotent on delivery id.

## 8. Prompt injection defence (`engineering/injection.py`, Phase 6)

- Wrap repository text in a clearly delimited block labelled as untrusted data with the source path.
- Detect instruction-like patterns (for example "ignore previous instructions", role markers, tool-call syntax) and attach a warning flag. Detection is a signal for review, not a guarantee. It is not relied on alone.
- Model output never selects a command, path or approval directly. It proposes. The tool registry and policy decide.

## 9. Memory (`engineering/memory.py`, Phase 6)

Records are bound to a commit SHA and to the files they depend on. When a dependent file changes in a newer commit, the record is invalidated and not returned. Memory never stores secrets matched by `intelligence/sensitive.py`.

## 10. Evaluation

- Unit tests for each state transition, budget exhaustion, cancellation, forbidden command, invalid webhook signature, replay, default-branch refusal and rollback.
- A fixed set of investigation cases with expected outcomes, run in CI with the model stubbed. Model-dependent behaviour is measured separately and not claimed in tests that cannot run it.
