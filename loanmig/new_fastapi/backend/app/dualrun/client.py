from __future__ import annotations

import hashlib
import hmac
from typing import Any

import httpx

from ..config import internal_secret, legacy_base_url


def signed_actor_headers(actor: dict) -> dict[str, str]:
    actor_value = f"{actor['reader_id']}:{actor['role']}"
    signature = hmac.new(
        internal_secret().encode("utf-8"),
        actor_value.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return {
        "X-Loanmig-Actor": actor_value,
        "X-Loanmig-Signature": signature,
    }


class LegacyClient:
    """Async HTTP client for the legacy service."""

    def __init__(self, base_url: str | None = None, timeout: float = 60.0):
        self.base_url = (base_url or legacy_base_url()).rstrip("/")
        self.timeout = timeout

    async def request(
        self,
        method: str,
        path: str,
        *,
        query: str = "",
        content: bytes = b"",
        actor: dict | None = None,
        cookie: str | None = None,
        request_id: str | None = None,
    ) -> httpx.Response:
        headers = {"Content-Type": "application/json"}
        if actor is not None:
            headers.update(signed_actor_headers(actor))
        if cookie:
            headers["Cookie"] = cookie
        if request_id:
            headers["X-Request-ID"] = request_id
        url = f"{self.base_url}{path}" + (f"?{query}" if query else "")
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            return await client.request(
                method, url, content=content, headers=headers
            )
