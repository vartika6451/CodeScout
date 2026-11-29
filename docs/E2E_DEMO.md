# Security intelligence E2E demo

Rules in `backend/app/securityintel/rules.py` were run over `backend/tests/fixtures/vulnerable_repo/`
(a deliberately vulnerable fixture; `app/safe.py` is the clean counterpart and yields no findings).

Command: `cd backend && python -c "from app.securityintel.rules import scan_tree; ..."` (calls `scan_tree` on the fixture path).

## Actual findings

| file:line | category | severity | evidence |
|---|---|---|---|
| Dockerfile:1 | dockerfile-root | medium | `no USER instruction (runs as root)` |
| app/main.py:7 | cors-wildcard-credentials | high | `app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True)` |
| app/main.py:9 | hardcoded-secret | high | `DB_PASSWORD = "hunter2hunter2"` |
| app/main.py:13 | route-without-auth | medium | `@app.get("/admin/users") -> def list_users` |
| app/main.py:18 | subprocess-shell-true | high | `return subprocess.run(cmd, shell=True)` |
| app/main.py:22 | eval-exec | high | `return eval(expr)` |
| app/main.py:26 | yaml-unsafe-load | high | `return yaml.load(text)` |
| app/main.py:30 | sql-string-format | high | `cur.execute(f"SELECT * FROM users WHERE name = '{name}'")` |

These match the planted vulnerabilities asserted in `backend/tests/test_securityintel_rules_e2e.py`.

## Scanner coverage in this environment

bandit, semgrep, gitleaks, trivy and pip-audit are not installed here. Their adapters return
`status: unavailable`, which the report lists as unavailable and does not count as clean. The OSV
lookup needs network and also reports unavailable on failure. Only the built-in rules above ran.

## Predictions

`risk.py` output has `kind: "prediction"`. Predictions are indicators (new endpoints without auth,
no security tests, sensitive modules without matching tests) and are not confirmed vulnerabilities.
The score includes a coverage disclaimer: a low score is not proof of safety.
