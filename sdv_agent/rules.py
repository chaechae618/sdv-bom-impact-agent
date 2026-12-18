"""Deterministic impact floor.

Two simple rules that never depend on a model:

1. Each change kind always touches the same software artefacts. A wider
   signal needs a longer PDU mapping and a bigger RTE buffer; a new
   encoding needs new validation and conversion; a rename breaks every
   consumer of the interface contract.
2. A BOM part is flagged when its specification literally mentions
   something the change removed: the old type name, the old value range
   or the old interface name.

Rule 2 is intentionally literal. It is a safety net under the LLM, not a
replacement for it: a part described as "8-bit digital output" is missed
because it never says "uint8". The evaluation shows this gap.
"""
from __future__ import annotations

from .diff import Change

CATEGORIES = ("interface_contract", "comm_stack", "buffer", "validation", "bom")

CATEGORY_RULES: dict[str, set[str]] = {
    "PORT_RENAMED": {"interface_contract"},
    "INTERFACE_RENAMED": {"interface_contract"},
    "TYPE_CHANGED": {"interface_contract"},
    "BIT_WIDTH_CHANGED": {"interface_contract", "comm_stack", "buffer"},
    "ENCODING_CHANGED": {"interface_contract", "comm_stack", "validation"},
    "RANGE_CHANGED": {"validation"},
    "SIGNAL_ADDED": {"interface_contract", "comm_stack", "buffer"},
    "SIGNAL_REMOVED": {"interface_contract", "comm_stack", "buffer"},
}

# Change kinds whose "before" value can appear in a hardware specification.
_TOKEN_KINDS = {"TYPE_CHANGED", "RANGE_CHANGED", "INTERFACE_RENAMED"}


def rule_categories(changes: list[Change]) -> set[str]:
    cats: set[str] = set()
    for change in changes:
        cats |= CATEGORY_RULES.get(change.kind, set())
    return cats


def rule_parts(changes: list[Change], parts: list[dict]) -> list[dict]:
    hits: dict[str, dict] = {}
    for change in changes:
        if change.kind not in _TOKEN_KINDS or not change.before:
            continue
        token = change.before.lower()
        for part in parts:
            spec = f"{part.get('spec', '')} {part.get('name', '')}".lower()
            if token in spec:
                hit = hits.setdefault(
                    part["part_id"],
                    {"part_id": part["part_id"], "name": part.get("name"), "evidence": []},
                )
                hit["evidence"].append(f"{change.kind}: spec mentions '{change.before}'")
    return list(hits.values())


def rule_assessment(changes: list[Change], parts: list[dict]) -> dict:
    found = rule_parts(changes, parts)
    cats = rule_categories(changes)
    if found:
        cats.add("bom")
    return {"categories": sorted(cats), "parts": found}
