from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from urllib.parse import quote

DEFAULT_TODAY = "2026-12-29"
DEFAULT_INTERNAL_SECRET = "loanmig-internal-benchmark-secret"


def _db_url(env_name: str, default_database: str) -> str:
    explicit = os.environ.get(env_name)
    if explicit:
        return explicit
    user = quote(os.environ.get("PGUSER", "postgres"), safe="")
    password = os.environ.get("PGPASSWORD", "")
    auth = f"{user}:{quote(password, safe='')}" if password else user
    host = os.environ.get("PGHOST", "127.0.0.1")
    port = os.environ.get("PGPORT", "5433")
    return f"postgresql://{auth}@{host}:{port}/{default_database}"


def database_url() -> str:
    return _db_url("LOANMIG_NEW_DATABASE_URL", "loanmig_new")


def legacy_database_url() -> str:
    return _db_url("LOANMIG_LEGACY_DATABASE_URL", "loanmig_legacy")


def legacy_base_url() -> str:
    return os.environ.get("LOANMIG_LEGACY_BASE_URL", "http://127.0.0.1:9003").rstrip("/")


def self_base_url() -> str:
    return os.environ.get("LOANMIG_NEW_BASE_URL", "http://127.0.0.1:8231").rstrip("/")


def today() -> date:
    return date.fromisoformat(os.environ.get("LOANMIG_TODAY", DEFAULT_TODAY))


def session_ttl_seconds() -> int:
    return int(os.environ.get("LOANMIG_SESSION_TTL_SECONDS", "7200"))


def internal_secret() -> str:
    return os.environ.get("LOANMIG_INTERNAL_SECRET", DEFAULT_INTERNAL_SECRET)


def log_file() -> str:
    return os.environ.get(
        "LOANMIG_LOG_FILE", str(Path(__file__).resolve().parents[1] / "loanmig-new.log")
    )


def alert_log_file() -> str:
    return os.environ.get(
        "LOANMIG_ALERT_LOG", str(Path(__file__).resolve().parents[1] / "dualrun-alert.log")
    )
