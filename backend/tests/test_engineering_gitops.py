import subprocess

import pytest

from app.engineering import gitops


def run(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path):
    p = str(tmp_path)
    run(p, "init", "-q", "-b", "main")
    run(p, "config", "user.name", "t")
    run(p, "config", "user.email", "t@example.com")
    run(p, "config", "commit.gpgsign", "false")
    (tmp_path / "a.txt").write_text("one\n")
    run(p, "add", ".")
    run(p, "commit", "-q", "-m", "init")
    return gitops.GitRepo(p)


def test_branch_names():
    n = gitops.make_branch_name("Fix: Null pointer in Parser!", 2025, 7)
    assert n == "codescout/fix-null-pointer-in-parser-2025-007"
    gitops.validate_branch_name(n)
    for bad in ("main", "master", "feature/x", "codescout/x"):
        with pytest.raises(gitops.GitOpsError):
            gitops.validate_branch_name(bad)
    with pytest.raises(gitops.GitOpsError):
        gitops.make_branch_name("x", 2025, 1000)


def test_default_branch_refused(repo):
    with pytest.raises(gitops.GitOpsError):
        repo.create_branch("main")
    (open(repo.path + "/a.txt", "a")).write("two\n")
    with pytest.raises(gitops.GitOpsError):
        repo.commit("direct to main")
    assert run(repo.path, "log", "--oneline").count("\n") == 1
    with pytest.raises(gitops.GitOpsError):
        repo.rollback("HEAD")
    with pytest.raises(gitops.GitOpsError):
        repo.push_args("main")


def test_force_push_refused(repo):
    with pytest.raises(gitops.GitOpsError):
        repo.push_args("codescout/x-2025-001", force=True)
    assert repo.push_args("codescout/x-2025-001") == ["git", "push", "origin", "codescout/x-2025-001"]


def test_branch_commit_diff_rollback(repo):
    base = repo.head_sha()
    name = repo.create_branch(gitops.make_branch_name("edit a", 2025, 1))
    assert repo.current_branch() == name
    with open(repo.path + "/a.txt", "a") as f:
        f.write("two\n")
    with open(repo.path + "/new.txt", "w") as f:
        f.write("n\n")
    d = repo.diff()
    assert "+two" in d and "new.txt" in d
    res = repo.commit("codescout: edit")
    assert res.base_sha == base and res.sha != base and res.branch == name
    assert res.sha in res.rollback.replace(res.sha[:12], res.sha) or res.sha[:12] in res.rollback
    assert base in res.rollback
    repo.rollback(res.base_sha)
    assert repo.head_sha() == base
    assert open(repo.path + "/a.txt").read() == "one\n"
    # main untouched
    assert run(repo.path, "rev-parse", "main").strip() == base
