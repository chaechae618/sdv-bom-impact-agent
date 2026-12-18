"""Minimal GitHub REST calls the webhook needs."""
from __future__ import annotations

import hashlib
import hmac
import os

import httpx

API = "https://api.github.com"


def verify_signature(body: bytes, signature: str | None, secret: str) -> bool:
    if not signature or not signature.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature.removeprefix("sha256="), expected)


def _headers(raw: bool = False) -> dict:
    headers = {"Accept": "application/vnd.github.raw" if raw else "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def changed_files(repo: str, number: int) -> list[dict]:
    resp = httpx.get(f"{API}/repos/{repo}/pulls/{number}/files", headers=_headers(), params={"per_page": 100}, timeout=15)
    resp.raise_for_status()
    return resp.json()


def file_at(repo: str, path: str, ref: str) -> str | None:
    resp = httpx.get(f"{API}/repos/{repo}/contents/{path}", headers=_headers(raw=True), params={"ref": ref}, timeout=15)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.text
