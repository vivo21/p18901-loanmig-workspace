from __future__ import annotations

import os
from datetime import date, datetime, timezone
from urllib.parse import quote

DEFAULT_SECRET_KEY = "loanmig-legacy-benchmark-secret"
DEFAULT_INTERNAL_SECRET = "loanmig-internal-benchmark-secret"
DEFAULT_TODAY = "2026-12-29"


def database_url() -> str:
    explicit = os.environ.get("LOANMIG_LEGACY_DATABASE_URL")
    if explicit:
        return explicit
    user = quote(os.environ.get("PGUSER", "postgres"), safe="")
    password = os.environ.get("PGPASSWORD", "")
    auth = f"{user}:{quote(password, safe='')}" if password else user
    host = os.environ.get("PGHOST", "127.0.0.1")
    port = os.environ.get("PGPORT", "5433")
    return f"postgresql://{auth}@{host}:{port}/loanmig_legacy"


def secret_key() -> str:
    return os.environ.get("LOANMIG_SECRET_KEY", DEFAULT_SECRET_KEY)


def internal_secret() -> str:
    return os.environ.get("LOANMIG_INTERNAL_SECRET", DEFAULT_INTERNAL_SECRET)


def today() -> date:
    configured = os.environ.get("LOANMIG_TODAY")
    return date.fromisoformat(configured or DEFAULT_TODAY)


def session_ttl_seconds() -> int:
    return int(os.environ.get("LOANMIG_SESSION_TTL_SECONDS", "7200"))


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
