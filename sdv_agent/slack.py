"""Turn a report into a Slack message and send it to an incoming webhook."""
from __future__ import annotations

import os

import httpx


def _change_lines(report: dict) -> str:
    lines = [f"- `{c['kind']}` {c['signal']}: {c['before']} -> {c['after']}" for c in report["changes"]]
    return "\n".join(lines) or "- no signal-level change"


def _part_lines(report: dict) -> str:
    if report.get("llm"):
        parts = report["llm"].get("impacted_parts", [])
        lines = [f"- *{p['part_id']}* ({p.get('severity', '?')}): {p.get('reason', '')} -> {p.get('action', '')}" for p in parts]
        lines += [f"- *{p['part_id']}* (rule check): {'; '.join(p['evidence'])}" for p in report.get("rule_only_parts", [])]
    else:
        lines = [f"- *{p['part_id']}* (rule check): {'; '.join(p['evidence'])}" for p in report["rules"]["parts"]]
    return "\n".join(lines) or "- none found"


def build_message(report: dict, pr: dict | None = None) -> dict:
    title = f"ECU change impact: {report['ecu']}"
    if pr:
        title += f" (PR #{pr['number']})"
    summary = (report.get("llm") or {}).get("summary") or "Rule-based check only (no LLM result)."
    cats = ", ".join(report["rules"]["categories"]) or "none"
    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": title}},
        {"type": "section", "text": {"type": "mrkdwn", "text": summary}},
        {"type": "section", "text": {"type": "mrkdwn", "text": "*Changes*\n" + _change_lines(report)}},
        {"type": "section", "text": {"type": "mrkdwn", "text": "*Affected hardware*\n" + _part_lines(report)}},
        {"type": "context", "elements": [{"type": "mrkdwn", "text": f"Software areas to update: {cats}"}]},
    ]
    if pr:
        blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": f"<{pr['html_url']}|Open the pull request>"}]})
    return {"text": title, "blocks": blocks}


def post(message: dict, webhook_url: str | None = None) -> None:
    url = webhook_url or os.environ["SLACK_WEBHOOK_URL"]
    httpx.post(url, json=message, timeout=10).raise_for_status()
