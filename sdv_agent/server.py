"""GitHub pull request webhook.

GitHub stops waiting for a webhook response after 10 seconds, and the
analysis with the LLM takes longer, so the endpoint acknowledges at once
and runs the analysis as a background task.

    uvicorn sdv_agent.server:app --port 8000
"""
from __future__ import annotations

import json
import logging
import os

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request

from . import github, slack
from .pipeline import analyze_change

log = logging.getLogger("sdv_agent")
app = FastAPI(title="ECU change impact agent")

BOM_PATH = os.environ.get("BOM_PATH", "data/bom_structure.json")
ACTIONS = {"opened", "synchronize", "reopened"}


def run_for_pr(repo: str, pr: dict) -> None:
    base_sha, head_sha = pr["base"]["sha"], pr["head"]["sha"]
    bom_text = github.file_at(repo, BOM_PATH, head_sha)
    bom = json.loads(bom_text) if bom_text else {}
    for f in github.changed_files(repo, pr["number"]):
        if not f["filename"].endswith(".arxml") or f["status"] != "modified":
            continue
        base_xml = github.file_at(repo, f["filename"], base_sha)
        head_xml = github.file_at(repo, f["filename"], head_sha)
        if base_xml is None or head_xml is None:
            continue
        report = analyze_change(base_xml, head_xml, bom)
        log.info("PR #%s %s: %d changes in %.1fs", pr["number"], f["filename"], len(report["changes"]), report["elapsed_s"])
        if report["changes"]:
            slack.post(slack.build_message(report, pr))


@app.post("/webhook/github")
async def github_webhook(
    request: Request,
    background: BackgroundTasks,
    x_github_event: str | None = Header(default=None),
    x_hub_signature_256: str | None = Header(default=None),
):
    body = await request.body()
    secret = os.environ.get("GITHUB_WEBHOOK_SECRET")
    if secret and not github.verify_signature(body, x_hub_signature_256, secret):
        raise HTTPException(status_code=401, detail="bad signature")
    if x_github_event != "pull_request":
        return {"status": "ignored", "reason": f"event {x_github_event}"}
    payload = json.loads(body)
    if payload.get("action") not in ACTIONS:
        return {"status": "ignored", "reason": f"action {payload.get('action')}"}
    background.add_task(run_for_pr, payload["repository"]["full_name"], payload["pull_request"])
    return {"status": "accepted", "pr": payload["pull_request"]["number"]}


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True}
