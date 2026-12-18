"""Evaluate change extraction and impact detection on the scenarios.

    python eval/run_eval.py            # parser and rules
    python eval/run_eval.py --llm      # also Solar, needs UPSTAGE_API_KEY

Metrics per scenario:
- raw diff lines: changed lines in a plain unified diff of the two files
- kinds exact: the structured diff found exactly the expected change kinds
- part recall: required parts found / required parts
- part false positives: parts flagged that are neither required nor optional
- category recall and precision against the labelled software areas
"""
from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.scenarios import SCENARIOS  # noqa: E402
from sdv_agent.pipeline import analyze_change  # noqa: E402


def _raw_diff_lines(a: str, b: str) -> int:
    lines = difflib.unified_diff(a.splitlines(), b.splitlines(), lineterm="", n=0)
    return sum(1 for line in lines if line[:1] in "+-" and not line.startswith(("+++", "---")))


def _score(found_parts: set[str], cats: set[str], sc: dict) -> dict:
    req, opt = sc["required"], sc["optional"]
    recall = len(found_parts & req) / len(req) if req else None
    fp = sorted(found_parts - req - opt)
    exp = sc["categories"]
    cat_recall = len(cats & exp) / len(exp) if exp else None
    cat_prec = len(cats & exp) / len(cats) if cats else None
    return {"part_recall": recall, "false_positive_parts": fp, "cat_recall": cat_recall, "cat_precision": cat_prec}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    rows = []
    for sc in SCENARIOS:
        rep = analyze_change(sc["base"], sc["head"], sc["bom"], use_llm=args.llm)
        kinds = {c["kind"] for c in rep["changes"]}
        rule_parts = {p["part_id"] for p in rep["rules"]["parts"]}
        row = {
            "id": sc["id"],
            "name": sc["name"],
            "raw_diff_lines": _raw_diff_lines(sc["base"], sc["head"]),
            "structured_changes": len(rep["changes"]),
            "kinds_exact": kinds == sc["kinds"],
            "rules": _score(rule_parts, set(rep["rules"]["categories"]), sc),
            "rule_parts": sorted(rule_parts),
        }
        if args.llm and rep.get("llm"):
            llm_parts = {p["part_id"] for p in rep["llm"].get("impacted_parts", [])}
            llm_cats = {a["category"] for a in rep["llm"].get("artifacts", [])} | ({"bom"} if llm_parts else set())
            row["llm"] = _score(llm_parts, llm_cats, sc)
            row["llm_parts"] = sorted(llm_parts)
            row["elapsed_s"] = rep["elapsed_s"]
        elif args.llm:
            row["llm_error"] = rep.get("llm_error", "no changes, model not called")
        rows.append(row)

    fmt = lambda v: "n/a" if v is None else f"{v:.2f}"  # noqa: E731
    print(f"{'id':<3} {'raw':>4} {'chg':>4} {'kinds':>6} {'p.rec':>6} {'fp':>4} {'c.rec':>6} {'c.prec':>6}  parts")
    for r in rows:
        s = r["rules"]
        print(
            f"{r['id']:<3} {r['raw_diff_lines']:>4} {r['structured_changes']:>4} {str(r['kinds_exact']):>6} "
            f"{fmt(s['part_recall']):>6} {len(s['false_positive_parts']):>4} {fmt(s['cat_recall']):>6} {fmt(s['cat_precision']):>6}  "
            f"{','.join(r['rule_parts']) or '-'}   {r['name']}"
        )
    out = Path(__file__).with_name("results_llm.json" if args.llm else "results_rules.json")
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nwritten to {out.name}")


if __name__ == "__main__":
    main()
