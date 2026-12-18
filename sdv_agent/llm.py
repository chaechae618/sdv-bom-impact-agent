"""Impact reasoning with Upstage Solar through its OpenAI-compatible API."""
from __future__ import annotations

import json
import os
import re

import httpx

SYSTEM_PROMPT = """You review AUTOSAR software changes for a vehicle E/E team.
You receive (1) structured changes to one ECU's ports and signals and (2) the
bill of materials of hardware connected to that ECU.

Decide what the change affects. Reason about dependencies, not wording:
a signal that becomes wider or changes encoding affects the sensor that
produces it, the PDU and signal mapping in the communication stack, RTE
buffers, and every validation or plausibility rule on that value.

Rules:
- Use only the parts in the BOM. Never invent a part.
- A part is affected only if the change alters what it must produce,
  accept or be validated against. Say "review" when the link is indirect.
- If information needed for a decision is missing, list it in "unknowns".

Reply with JSON only:
{
  "summary": "one sentence",
  "impacted_parts": [
    {"part_id": "...", "severity": "replace|verify|review",
     "reason": "...", "action": "..."}
  ],
  "artifacts": [
    {"category": "interface_contract|comm_stack|buffer|validation",
     "reason": "...", "action": "..."}
  ],
  "unknowns": ["..."]
}"""


def build_context(ecu: str, changes: list[dict], bom_entry: dict) -> str:
    return json.dumps(
        {
            "ecu": ecu,
            "description": bom_entry.get("description"),
            "upstream": bom_entry.get("upstream"),
            "downstream": bom_entry.get("downstream"),
            "changes": changes,
            "bom": bom_entry.get("connected_hw", []),
        },
        ensure_ascii=False,
        indent=2,
    )


def _extract_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise ValueError("model did not return JSON")
    return json.loads(match.group(0))


def analyze(context: str, bom_ids: set[str], *, timeout: float = 60.0) -> dict:
    api_key = os.environ["UPSTAGE_API_KEY"]
    base_url = os.environ.get("UPSTAGE_BASE_URL", "https://api.upstage.ai/v1")
    model = os.environ.get("UPSTAGE_MODEL", "solar-pro2")
    resp = httpx.post(
        f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": context},
            ],
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    result = _extract_json(resp.json()["choices"][0]["message"]["content"])

    # Grounding guard: drop any part the BOM does not contain.
    kept, dropped = [], []
    for part in result.get("impacted_parts", []):
        (kept if part.get("part_id") in bom_ids else dropped).append(part)
    result["impacted_parts"] = kept
    if dropped:
        result.setdefault("unknowns", []).append(
            "model named parts outside the BOM: " + ", ".join(str(p.get("part_id")) for p in dropped)
        )
    return result
