"""PR change -> structured diff -> rules + LLM -> one report."""
from __future__ import annotations

import os
import time

from . import llm
from .arxml import parse_arxml
from .diff import diff_models
from .rules import rule_assessment


def analyze_change(base_xml: str | bytes, head_xml: str | bytes, bom: dict, *, use_llm: bool | None = None) -> dict:
    started = time.perf_counter()
    base, head = parse_arxml(base_xml), parse_arxml(head_xml)
    changes = diff_models(base, head)
    components = sorted({c.name for c in head.components.values()} | {c.name for c in base.components.values()})
    ecu = components[0] if components else "unknown"
    bom_entry = bom.get(f"ECU_{ecu}", {})
    parts = bom_entry.get("connected_hw", [])

    report: dict = {
        "ecu": ecu,
        "changes": [c.to_dict() for c in changes],
        "rules": rule_assessment(changes, parts),
        "llm": None,
    }
    if use_llm is None:
        use_llm = bool(os.environ.get("UPSTAGE_API_KEY"))
    if changes and use_llm:
        context = llm.build_context(ecu, report["changes"], bom_entry)
        try:
            report["llm"] = llm.analyze(context, {p["part_id"] for p in parts})
        except Exception as exc:  # the rule result still goes out
            report["llm_error"] = f"{type(exc).__name__}: {exc}"

    # Anything the rules found that the model did not mention is surfaced, not dropped.
    if report["llm"]:
        llm_ids = {p["part_id"] for p in report["llm"].get("impacted_parts", [])}
        report["rule_only_parts"] = [p for p in report["rules"]["parts"] if p["part_id"] not in llm_ids]
    report["elapsed_s"] = round(time.perf_counter() - started, 2)
    return report
