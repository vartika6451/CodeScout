import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from app.securityintel import checkout
from app.securityintel.checkout import (
    CheckoutError, clone_argv, enforce_limits, github_url, open_checkout, resolve_local,
    shallow_clone, validate_repo_name,
)
from app.securityintel.scanners import (
    BanditAdapter, GitleaksAdapter, PipAuditAdapter, all_adapters,
)
from app.securityintel.service import scan_checkout

FIXTURE = Path(__file__).parent / "fixtures" / "vulnerable_repo"


def _git_repo(path: Path, files: dict) -> str:
    path.mkdir(parents=True)
    for name, content in files.items():
        f = path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content)
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t"}
    for cmd in (["init", "-q"], ["add", "."], ["commit", "-qm", "init"]):
        subprocess.run(["git", *cmd], cwd=path, check=True, env=env, capture_output=True)
    return "file://" + str(path)


# ---- name validation and local path resolution ----

@pytest.mark.parametrize("owner,repo", [("..", "x"), ("a", ".."), ("a/b", "c"), ("a", "b c"),
                                        ("a;rm", "b"), ("", "b"), ("a", "b.git"), ("a", "$(x)")])
def test_invalid_owner_repo_rejected(owner, repo):
    with pytest.raises(CheckoutError) as e:
        validate_repo_name(owner, repo)
    assert e.value.status == 400


def test_github_url_is_https_only():
    assert github_url("o", "r") == "https://github.com/o/r.git"


def test_local_disabled_when_root_unset(monkeypatch):
    monkeypatch.delenv(checkout.ENV_ROOT, raising=False)
    assert resolve_local("o", "r") is None


def test_local_resolves_under_root(tmp_path):
    (tmp_path / "o" / "r").mkdir(parents=True)
    assert resolve_local("o", "r", str(tmp_path)) == str((tmp_path / "o" / "r").resolve())
    assert resolve_local("o", "missing", str(tmp_path)) is None


def test_local_symlink_escape_rejected(tmp_path):
    root = tmp_path / "root"
    (root / "o").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    os.symlink(outside, root / "o" / "r")
    with pytest.raises(CheckoutError) as e:
        resolve_local("o", "r", str(root))
    assert e.value.status == 400


def test_local_traversal_rejected(tmp_path):
    with pytest.raises(CheckoutError):
        resolve_local("..", "x", str(tmp_path))


# ---- limits and symlinks ----

def test_size_limits_reject(tmp_path):
    (tmp_path / "a.txt").write_text("x" * 100)
    (tmp_path / "b.txt").write_text("x" * 100)
    with pytest.raises(CheckoutError) as e:
        enforce_limits(str(tmp_path), max_bytes=150)
    assert e.value.status == 413
    with pytest.raises(CheckoutError):
        enforce_limits(str(tmp_path), max_files=1)
    with pytest.raises(CheckoutError):
        enforce_limits(str(tmp_path), max_file_bytes=50)
    enforce_limits(str(tmp_path))


def test_escaping_symlink_rejected_or_removed(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("s")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "ok.txt").write_text("ok")
    os.symlink(secret, repo / "link")
    with pytest.raises(CheckoutError):
        enforce_limits(str(repo))
    enforce_limits(str(repo), remove_escaping_symlinks=True)
    assert not (repo / "link").exists() and not os.path.islink(repo / "link")
    assert secret.exists()


# ---- clone ----

def test_clone_argv_hardening_flags():
    argv = clone_argv("https://github.com/o/r.git", "/tmp/d")
    assert isinstance(argv, list) and argv[0] == "git"
    joined = " ".join(argv)
    for flag in ("--depth 1", "--no-tags", "--single-branch", "--no-recurse-submodules",
                 "core.hooksPath=/dev/null", "filter.lfs.smudge=", "filter.lfs.process=",
                 "filter.lfs.required=false", "protocol.allow=never", "protocol.https.allow=always"):
        assert flag in joined
    assert "protocol.file" not in joined
    assert argv[-3:] == ["--", "https://github.com/o/r.git", "/tmp/d"]


def test_clone_runs_with_list_argv_scrubbed_env_and_timeout(tmp_path):
    seen = {}

    def recorder(argv, **kw):
        seen["argv"], seen["kw"] = argv, kw
        return subprocess.CompletedProcess(argv, 1, "", "")

    with pytest.raises(CheckoutError) as e:
        with shallow_clone("https://github.com/o/r.git", runner=recorder):
            pass
    assert e.value.status == 502
    assert isinstance(seen["argv"], list) and seen["kw"]["shell"] is False
    assert seen["kw"]["timeout"] == checkout.CLONE_TIMEOUT
    assert seen["kw"]["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert "AWS_SECRET_ACCESS_KEY" not in seen["kw"]["env"]


def test_clone_timeout_maps_to_504():
    def runner(argv, **kw):
        raise subprocess.TimeoutExpired(argv, 1)

    with pytest.raises(CheckoutError) as e:
        with shallow_clone("https://github.com/o/r.git", runner=runner):
            pass
    assert e.value.status == 504


def test_real_local_clone_and_cleanup(tmp_path):
    url = _git_repo(tmp_path / "src", {"a.py": "print(1)\n", "sub/b.txt": "hi"})
    with shallow_clone(url, allow_file_protocol=True) as path:
        assert (Path(path) / "a.py").read_text() == "print(1)\n"
        tmp_parent = Path(path).parent
    assert not tmp_parent.exists()


def test_github_url_blocked_by_protocol_allow_never_for_file(tmp_path):
    # without the test-only seam, a file:// URL must be refused by git itself
    url = _git_repo(tmp_path / "src", {"a.py": "x"})
    with pytest.raises(CheckoutError) as e:
        with shallow_clone(url):
            pass
    assert e.value.status == 502


def test_clone_size_limit_rejects_and_cleans_up(tmp_path):
    url = _git_repo(tmp_path / "src", {"big.txt": "x" * 5000})
    holder = {}
    with pytest.raises(CheckoutError) as e:
        with shallow_clone(url, allow_file_protocol=True, max_bytes=1000) as p:
            holder["p"] = p
    assert e.value.status == 413
    assert not holder


def test_clone_removes_escaping_symlink(tmp_path):
    src = tmp_path / "src"
    url = _git_repo(src, {"a.txt": "a"})
    os.symlink("/etc/passwd", src / "pw")
    subprocess.run(["git", "add", "."], cwd=src, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "l"], cwd=src, check=True)
    with shallow_clone(url, allow_file_protocol=True) as path:
        assert not os.path.lexists(os.path.join(path, "pw"))


def test_open_checkout_disabled_clone_and_local(tmp_path, monkeypatch):
    monkeypatch.delenv(checkout.ENV_ALLOW_CLONE, raising=False)
    with pytest.raises(CheckoutError) as e:
        with open_checkout("o", "r", root=str(tmp_path)):
            pass
    assert e.value.status == 404
    (tmp_path / "o" / "r").mkdir(parents=True)
    with open_checkout("o", "r", root=str(tmp_path)) as p:
        assert p == str((tmp_path / "o" / "r").resolve())


def test_open_checkout_clones_via_injected_url(tmp_path):
    url = _git_repo(tmp_path / "src", {"a.py": "x = 1\n"})
    with open_checkout("o", "r", allow_clone=True, root=str(tmp_path / "none"),
                       url_builder=lambda o, r: url, allow_file_protocol=True) as p:
        assert (Path(p) / "a.py").exists()
        parent = Path(p).parent
    assert not parent.exists()


# ---- scanners: FAKE executables on PATH ----

def _fake_bin(tmp_path, name, body):
    d = tmp_path / "bin"
    d.mkdir(exist_ok=True)
    f = d / name
    f.write_text(f"#!{sys.executable}\n{body}")
    f.chmod(f.stat().st_mode | stat.S_IEXEC)
    return str(d)


def test_FAKE_bandit_receives_checkout_dir_as_list_target(tmp_path, monkeypatch):
    log = tmp_path / "argv.json"
    body = ("import sys, json\njson.dump(sys.argv, open(%r, 'w'))\n"
            "print(json.dumps({'results': []}))\n" % str(log))
    monkeypatch.setenv("PATH", _fake_bin(tmp_path, "bandit", body) + os.pathsep + os.environ["PATH"])
    res = BanditAdapter().run_dir(str(tmp_path))
    assert res.status == "ok"
    assert json.loads(log.read_text())[1:4] == ["-r", str(tmp_path), "-f"]


def test_FAKE_timeout_maps_to_error(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", _fake_bin(tmp_path, "bandit", "import time\ntime.sleep(5)\n") + os.pathsep + os.environ["PATH"])
    a = BanditAdapter()
    a.timeout = 1
    assert a.run_dir(str(tmp_path)).status == "error"


def test_FAKE_non_json_maps_to_error(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", _fake_bin(tmp_path, "bandit", "print('not json')\n") + os.pathsep + os.environ["PATH"])
    assert BanditAdapter().run_dir(str(tmp_path)).status == "error"


def test_missing_binary_is_unavailable(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    for a in all_adapters():
        res = a.run_dir(str(tmp_path))
        assert res.status == "unavailable" and res.findings == []


def test_FAKE_gitleaks_report_outside_checkout_and_redacted(tmp_path, monkeypatch):
    log = tmp_path / "argv.json"
    body = ("import sys, json\nargv = sys.argv\njson.dump(argv, open(%r, 'w'))\n"
            "rp = argv[argv.index('--report-path') + 1]\n"
            "json.dump([{'RuleID': 'aws', 'File': argv[argv.index('--source') + 1] + '/a.env', 'StartLine': 1,"
            " 'EndLine': 1, 'Description': 'AWS key', 'Secret': 'AKIAABCDEFGHIJKLMNOP'}], open(rp, 'w'))\n"
            % str(log))
    monkeypatch.setenv("PATH", _fake_bin(tmp_path, "gitleaks", body) + os.pathsep + os.environ["PATH"])
    checkout_dir = tmp_path / "co"
    checkout_dir.mkdir()
    res = GitleaksAdapter().run_dir(str(checkout_dir))
    argv = json.loads(log.read_text())
    assert "--redact" in argv
    assert not argv[argv.index("--report-path") + 1].startswith(str(checkout_dir))
    assert res.status == "ok" and len(res.findings) == 1
    assert "AKIA" not in json.dumps(res.to_dict())


def test_FAKE_pip_audit_runs_per_requirements_file(tmp_path, monkeypatch):
    co = tmp_path / "co"
    (co / "svc").mkdir(parents=True)
    (co / "requirements.txt").write_text("a==1\n")
    (co / "svc" / "requirements-dev.txt").write_text("b==1\n")
    log = tmp_path / "calls.txt"
    body = ("import sys, json\nopen(%r, 'a').write(sys.argv[sys.argv.index('-r') + 1] + '\\n')\n"
            "print(json.dumps({'dependencies': []}))\n" % str(log))
    monkeypatch.setenv("PATH", _fake_bin(tmp_path, "pip-audit", body) + os.pathsep + os.environ["PATH"])
    res = PipAuditAdapter().run_dir(str(co))
    assert res.status == "ok"
    assert log.read_text().split() == [str(co / "requirements.txt"), str(co / "svc" / "requirements-dev.txt")]


def test_pip_audit_argv_never_installs():
    argv = PipAuditAdapter().argv("/x/requirements.txt")
    assert argv == ["pip-audit", "-f", "json", "--no-deps", "--disable-pip",
                    "--progress-spinner", "off", "-r", "/x/requirements.txt"]


def test_FAKE_pip_audit_called_with_no_install_flags(tmp_path, monkeypatch):
    co = tmp_path / "co"
    co.mkdir()
    (co / "requirements.txt").write_text("a==1\n")
    log = tmp_path / "argv.json"
    body = "import sys, json\njson.dump(sys.argv[1:], open(%r, 'w'))\nprint(json.dumps({'dependencies': []}))\n" % str(log)
    monkeypatch.setenv("PATH", _fake_bin(tmp_path, "pip-audit", body) + os.pathsep + os.environ["PATH"])
    assert PipAuditAdapter().run_dir(str(co)).status == "ok"
    argv = json.loads(log.read_text())
    assert "--no-deps" in argv and "--disable-pip" in argv


def test_FAKE_pip_audit_failure_is_error_not_ok(tmp_path, monkeypatch):
    co = tmp_path / "co"
    co.mkdir()
    (co / "requirements.txt").write_text("a\n")
    body = "import sys\nsys.stderr.write('requirement a is not pinned')\nsys.exit(1)\n"
    monkeypatch.setenv("PATH", _fake_bin(tmp_path, "pip-audit", body) + os.pathsep + os.environ["PATH"])
    res = PipAuditAdapter().run_dir(str(co))
    assert res.status == "error" and "not pinned" in res.detail and res.findings == []


def test_FAKE_pip_audit_skips_install_style_requirements(tmp_path, monkeypatch):
    co = tmp_path / "co"
    co.mkdir()
    called = tmp_path / "called"
    for line in ["-e .", "./pkg", "pkg @ https://evil/x.zip", "git+https://evil/x.git#egg=x", "-r other.txt"]:
        (co / "requirements.txt").write_text("a==1\n" + line + "\n")
        body = "open(%r, 'w').write('x')\nprint('{\"dependencies\": []}')\n" % str(called)
        monkeypatch.setenv("PATH", _fake_bin(tmp_path, "pip-audit", body) + os.pathsep + os.environ["PATH"])
        res = PipAuditAdapter().run_dir(str(co))
        assert res.status == "error" and "not audited" in res.detail, line
    assert not called.exists()


def test_pip_audit_not_applicable_without_requirements(tmp_path, monkeypatch):
    res = PipAuditAdapter().run_dir(str(tmp_path))
    assert res.status == "unavailable" and "not applicable" in res.detail


# ---- end to end ----

def test_scan_checkout_fixture_end_to_end():
    report = scan_checkout(str(FIXTURE))
    assert report["source"] == "checkout"
    assert len([f for f in report["findings"] if f["source"] == "rules"]) == 8
    by_name = {s["scanner"]: s for s in report["scanners"]}
    assert set(by_name) == {"bandit", "semgrep", "gitleaks", "trivy", "pip-audit"}
    for name, s in by_name.items():
        if name != "pip-audit" and shutil.which(name) is None:
            assert s["status"] == "unavailable"
    # fixture has no requirements*.txt, so pip-audit can never report ok here
    assert by_name["pip-audit"]["status"] != "ok"
    for name in ("bandit", "semgrep", "gitleaks", "trivy"):
        if by_name[name]["status"] != "ok":
            assert name in report["coverage"]["scanners_unavailable"] + report["coverage"]["scanners_errored"]
