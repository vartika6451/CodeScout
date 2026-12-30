from app.intelligence.pygraph import INFERRED, UNKNOWN, VERIFIED, build_graph

UTIL = '''
def helper():
    return 1

class Store:
    def save(self):
        return self.validate()

    def validate(self):
        return helper()
'''

SERVICE = '''
import os
from app.util import helper
from . import util
from .util import missing

def run(store):
    helper()
    store.save()
    store.nothing_like_this()
    missing()
    os.getcwd()
    util.helper()
'''

MAIN = '''
from fastapi import FastAPI
from app.service import run

app = FastAPI()

@app.get("/items")
async def items():
    return run(None)

@app.post("/items")
def create():
    return run(None)
'''

FILES = {
    "app/util.py": UTIL,
    "app/service.py": SERVICE,
    "app/main.py": MAIN,
    "app/broken.py": "def oops(:\n    pass\n",
}


def edge(graph, caller, callee):
    return [e for e in graph.edges if e.caller == caller and e.callee == callee]


def test_malformed_file_is_recorded_not_fatal():
    g = build_graph(FILES)
    assert "app/broken.py" in g.errors
    assert "app/broken.py" not in g.modules
    assert "app/util.py" in g.modules


def test_extraction():
    g = build_graph(FILES)
    util = g.modules["app/util.py"]
    assert util.classes == {"Store": ["save", "validate"]}
    assert {f.qualname for f in util.functions} == {
        "app.util:helper", "app.util:Store.save", "app.util:Store.validate"
    }
    assert "app.util" in g.modules["app/service.py"].imports
    assert "os" in g.modules["app/service.py"].imports


def test_fastapi_routes():
    routes = build_graph(FILES).routes()
    assert [(r.method, r.path, r.handler) for r in routes] == [
        ("GET", "/items", "app.main:items"),
        ("POST", "/items", "app.main:create"),
    ]


def test_edge_confidence():
    g = build_graph(FILES)
    assert edge(g, "app.util:Store.save", "app.util:Store.validate")[0].confidence == VERIFIED
    assert edge(g, "app.util:Store.validate", "app.util:helper")[0].confidence == VERIFIED
    assert edge(g, "app.service:run", "app.util:helper")[0].confidence == VERIFIED
    assert edge(g, "app.main:items", "app.service:run")[0].confidence == VERIFIED
    # attribute call on an unknown object matches by name only
    assert edge(g, "app.service:run", "app.util:Store.save")[0].confidence == INFERRED
    # unresolved
    assert edge(g, "app.service:run", "?:nothing_like_this")[0].confidence == UNKNOWN
    assert edge(g, "app.service:run", "?:missing")[0].confidence == UNKNOWN
    assert edge(g, "app.service:run", "?:getcwd")[0].confidence == UNKNOWN


def test_inferred_edges_never_verified():
    g = build_graph(FILES)
    for e in g.edges:
        if e.callee.startswith("?:"):
            assert e.confidence == UNKNOWN
        if e.callee == "app.util:Store.save" and e.caller != "app.util:Store.save":
            assert e.confidence == INFERRED


def test_reverse_callers():
    g = build_graph(FILES)
    callers = {e.caller for e in g.callers_of("app.util:helper")}
    assert callers == {"app.util:Store.validate", "app.service:run"}


def test_impacted_files():
    g = build_graph(FILES)
    impacted = g.impacted_files(["app/util.py"])
    assert impacted["app/service.py"] == VERIFIED
    assert impacted["app/main.py"] == VERIFIED
    assert "app/util.py" not in impacted


def test_impacted_files_weakest_link():
    files = {
        "a.py": "class A:\n    def go(self):\n        return 1\n",
        "b.py": "def use(x):\n    return x.go()\n",
        "c.py": "from b import use\n\ndef top():\n    return use(1)\n",
    }
    g = build_graph(files)
    impacted = g.impacted_files(["a.py"])
    assert impacted["b.py"] == INFERRED
    assert impacted["c.py"] == INFERRED
