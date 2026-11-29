from app.intelligence.detect import (
    detect_frameworks,
    detect_language,
    detect_languages,
    extract_dependencies,
)

PKG = '{"dependencies": {"next": "16.0.0", "react": "19"}, "devDependencies": {"jest": "^29"}}'
REQ = "fastapi==0.110\n# c\nlanggraph>=0.2  # x\n-r other.txt\npytest\n"
PYPROJECT = '[project]\nname="x"\ndependencies=["flask>=3", "requests"]\n'


def test_language_by_extension():
    assert detect_language("a/b.PY") == "python"
    assert detect_language("x.tsx") == "typescript"
    assert detect_language("x.unknown") is None
    assert detect_languages(["a.py", "b.py", "c.go", "d.txt"]) == {"python": 2, "go": 1}


def test_dependency_extraction():
    deps = extract_dependencies(
        {"package.json": PKG, "backend/requirements.txt": REQ, "pyproject.toml": PYPROJECT}
    )
    assert deps["package.json"] == ["jest", "next", "react"]
    assert deps["backend/requirements.txt"] == ["fastapi", "langgraph", "pytest"]
    assert deps["pyproject.toml"] == ["flask", "requests"]


def test_frameworks():
    found = detect_frameworks(
        {"package.json": PKG, "requirements.txt": REQ, "Dockerfile": "FROM python:3.11"}
    )
    assert {"nextjs", "react", "jest", "fastapi", "langgraph", "docker"} <= set(found)


def test_malformed_manifests_do_not_raise():
    manifests = {"package.json": "{not json", "pyproject.toml": "[[[", "Cargo.toml": "= ="}
    assert extract_dependencies(manifests) == {
        "package.json": [], "pyproject.toml": [], "Cargo.toml": []
    }
    assert detect_frameworks(manifests) == ["cargo"]
