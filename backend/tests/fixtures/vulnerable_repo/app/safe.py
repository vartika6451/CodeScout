import os
import subprocess
import yaml
from fastapi import APIRouter, Depends

router = APIRouter()
API_KEY = os.environ.get("API_KEY")


def get_current_user():
    return "u"


@router.get("/me")
def me(user=Depends(get_current_user)):
    return user


def run(args):
    return subprocess.run(args, check=True)


def load(text):
    return yaml.safe_load(text)


def find_user(cur, name):
    cur.execute("SELECT * FROM users WHERE name = %s", (name,))
