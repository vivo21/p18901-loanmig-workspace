from __future__ import annotations

import json
import os
import shutil
import sys
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import httpx

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "loanmig" / "new_fastapi" / "backend"
FRONTEND = REPO / "loanmig" / "new_fastapi" / "frontend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

LEGACY_URL = os.environ.get("LOANMIG_LEGACY_BASE_URL", "http://127.0.0.1:9003").rstrip("/")
NEW_URL = os.environ.get("LOANMIG_NEW_BASE_URL", "http://127.0.0.1:8231").rstrip("/")


def _dsn(explicit_name: str, database: str) -> str:
    explicit = os.environ.get(explicit_name)
    if explicit:
        return explicit
    user = quote(os.environ.get("PGUSER", "postgres"), safe="")
    password = os.environ.get("PGPASSWORD", "")
    auth = f"{user}:{quote(password, safe='')}" if password else user
    host = os.environ.get("PGHOST", "127.0.0.1")
    port = os.environ.get("PGPORT", "5433")
    return f"postgresql://{auth}@{host}:{port}/{database}"


def new_dsn() -> str:
    return _dsn("LOANMIG_NEW_DATABASE_URL", "loanmig_new")


def legacy_dsn() -> str:
    return _dsn("LOANMIG_LEGACY_DATABASE_URL", "loanmig_legacy")


def db_connect(which: str):
    import psycopg2

    return psycopg2.connect(new_dsn() if which == "new" else legacy_dsn())


def new_token(card_no: str = "C0001", pin: str = "admin123") -> str:
    client = httpx.Client(base_url=NEW_URL, timeout=60)
    try:
        response = client.post("/api/session", json={"card_no": card_no, "pin": pin})
        assert response.status_code == 200, response.text
        return response.json()["token"]
    finally:
        client.close()


def admin_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {new_token()}"}


def reader_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {new_token('C0002', 'reader123')}"}


def new_client(token: str | None = None) -> httpx.Client:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx.Client(base_url=NEW_URL, timeout=120, headers=headers)


def legacy_client(card_no: str | None = "C0001", pin: str = "admin123") -> httpx.Client:
    client = httpx.Client(base_url=LEGACY_URL, timeout=60)
    if card_no is not None:
        response = client.post("/api/session", json={"card_no": card_no, "pin": pin})
        assert response.status_code == 200, response.text
    return client


def set_mode(client: httpx.Client, headers: dict[str, str], mode: str) -> None:
    response = client.post("/api/admin/switch", headers=headers, json={"mode": mode})
    assert response.status_code == 200, response.text


def ensure_new_mode(client: httpx.Client | None = None, headers: dict[str, str] | None = None) -> None:
    headers = headers or admin_headers()
    client = client or new_client()
    set_mode(client, headers, "new")


@lru_cache(maxsize=1)
def golden_cases() -> list[dict]:
    path = REPO / "loanmig" / "golden" / "loan_golden_600.jsonl"
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def new_log_file() -> Path:
    return Path(
        os.environ.get("LOANMIG_LOG_FILE", str(BACKEND / "loanmig-new.log"))
    )


def alert_log_file() -> Path:
    return Path(
        os.environ.get("LOANMIG_ALERT_LOG", str(BACKEND / "dualrun-alert.log"))
    )


def node_executable() -> str:
    explicit = os.environ.get("LOANMIG_NODE")
    if explicit and Path(explicit).exists():
        return explicit
    found = shutil.which("node")
    if not found:
        raise AssertionError("node executable not found; set LOANMIG_NODE")
    return found


def npm_command() -> str:
    node = Path(node_executable())
    candidate = node.with_name("npm.cmd" if os.name == "nt" else "npm")
    return str(candidate) if candidate.exists() else shutil.which("npm") or "npm"


def node_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PATH"] = str(Path(node_executable()).parent) + os.pathsep + env.get("PATH", "")
    return env


def assert_error_envelope(payload: dict) -> None:
    assert set(payload) == {"error"}, payload
    error = payload["error"]
    assert set(error) == {"code", "message", "details"}, error
    assert isinstance(error["code"], str) and error["code"]
    assert isinstance(error["message"], str) and error["message"]
    assert isinstance(error["details"], dict)
