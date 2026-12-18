"""Run the analysis on two local ARXML files.

    python -m sdv_agent.cli data/cooling_ctrl_v1.arxml data/cooling_ctrl_v2.arxml
    python -m sdv_agent.cli OLD NEW --bom data/bom_structure.json --no-llm --slack
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import slack
from .pipeline import analyze_change


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base")
    ap.add_argument("head")
    ap.add_argument("--bom", default="data/bom_structure.json")
    ap.add_argument("--no-llm", action="store_true", help="rules only, even if UPSTAGE_API_KEY is set")
    ap.add_argument("--slack", action="store_true", help="post the result to SLACK_WEBHOOK_URL")
    args = ap.parse_args(argv)

    bom = json.loads(Path(args.bom).read_text(encoding="utf-8"))
    report = analyze_change(
        Path(args.base).read_bytes(),
        Path(args.head).read_bytes(),
        bom,
        use_llm=False if args.no_llm else None,
    )
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.slack:
        slack.post(slack.build_message(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
