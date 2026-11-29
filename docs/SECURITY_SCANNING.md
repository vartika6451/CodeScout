# Security scanning

## Checkout scanning (feature/security-checkout-scan)

`GET /security/{owner}/{repo}?source=checkout` scans a real directory. The default
`source=indexed` is unchanged (built-in rules over stored chunks, external scanners reported unavailable).

Checkout order: local `SECURITY_SCAN_ROOT_DIR/<owner>/<repo>` (realpath must stay under the root), then a shallow
clone only if `SECURITY_ALLOW_CLONE=1`. Otherwise the route returns 404. Other errors: 400 (bad name, path or
symlink escape), 413 (size limits), 502 (clone failed), 504 (clone timeout).

Environment variables (see `backend/.env.example`):

- `SECURITY_SCAN_ROOT_DIR`: root for local checkouts. Unset disables local scanning.
- `SECURITY_ALLOW_CLONE`: `1` enables cloning of public GitHub repos.

Clone hardening: argv list, no shell, `--depth 1 --no-tags --single-branch --no-recurse-submodules`, hooks and LFS
filters disabled, only https allowed, no terminal prompts, scrubbed environment, 120 s timeout, temp dir always
removed. Limits: 200 MB total, 20000 files, 50 MB per file (clone). Built-in rules skip files over 1 MB, binaries,
symlinks and `.git`. Repository code is never executed.

Scanner handling: each scanner reports `ok`, `unavailable` (binary missing, or not applicable) or `error`
(timeout, unparseable output). None of these are counted as clean. pip-audit runs once per `requirements*.txt`
and is `unavailable` ("not applicable") when none exist. gitleaks runs with `--redact` and writes its report to a
temp file outside the checkout. Secret values do not appear in findings.

pip-audit never installs or builds anything from the scanned repository. It runs with
`pip-audit -f json --no-deps --disable-pip --progress-spinner off -r <file>`, so it only reads the declared
requirements. Requirement lines that would need pip to install or fetch (editable `-e`, local paths, URLs,
`name @ url`, VCS, `-r`/`-c` includes) are not audited and make the result `error`. If pip-audit exits without
JSON (for example unpinned requirements under `--no-deps`), the result is `error` with its stderr, never `ok`.
These flags follow pip-audit's documented semantics (`--disable-pip` requires `--no-deps`); real pip-audit was
not available to confirm the behavior.

### Verified
- Unit tests with real local git repos (clone via `file://` test seam, cleanup, limits, symlinks, traversal).
- Scanner invocation tests using FAKE executables on PATH (argv, timeout, bad JSON, redaction).
- `scan_checkout` on `backend/tests/fixtures/vulnerable_repo` (built-in findings; missing scanners unavailable).

### Not verified
- bandit, semgrep, gitleaks, trivy and pip-audit against real binaries (none installed in the dev sandbox).
  Real output schemas and the gitleaks flags are untested.
- Cloning from github.com.
- The FastAPI route (fastapi is not installable in the sandbox).

### Limitations
- Size limits are checked after the clone, so a very large repository is still downloaded first.
- Scanners may follow symlinks inside a local root; escaping symlinks are rejected, in-tree ones are allowed.
- Pre-existing: 7 backend test modules need `dotenv`, and 2 tests in `test_execution_sandbox.py` fail without this change.
- Out of scope: login and per-user isolation, agents.
