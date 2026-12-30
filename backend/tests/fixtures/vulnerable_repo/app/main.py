import subprocess
import yaml
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True)

DB_PASSWORD = "hunter2hunter2"


@app.get("/admin/users")
def list_users():
    return []


def run(cmd):
    return subprocess.run(cmd, shell=True)


def calc(expr):
    return eval(expr)


def load(text):
    return yaml.load(text)


def find_user(cur, name):
    cur.execute(f"SELECT * FROM users WHERE name = '{name}'")
