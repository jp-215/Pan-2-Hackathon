#!/usr/bin/env python3
"""Pre-render all four preset branches end to end (fallback assets for the demo
if the hosted PAN 2 instance is slow or down).

Uses the full PAN 2 model by default (hero clips); FastPAN2 stays for live runs.
Without PAN2_URL set this degrades to a dry-run and still writes all captions.

  uv run python prerender.py [--species monk_seal] [--seed 42] [--model pan2]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from application_layer.pan2_client import Pan2Client
from application_layer.pipeline import run_branch
from application_layer.scenarios import BRANCHES
from application_layer.species import list_species


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--species", default="monk_seal", choices=list_species())
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--model", default="pan2", help="PAN2_MODEL override for hero clips (STUB name)")
    ap.add_argument("--mock", action="store_true",
                    help="pre-render schematic previs videos locally instead of calling PAN 2")
    args = ap.parse_args()

    from application_layer.config import OUT_DIR; out_root = OUT_DIR / "prerendered"
    if args.mock:
        from application_layer.pan2_client import MockPan2Client
        client = MockPan2Client(log_path=out_root / "api_log.jsonl")
    else:
        client = Pan2Client(model=args.model, log_path=out_root / "api_log.jsonl")
        if client.dry_run:
            print("PAN2_URL not set -> dry-run pre-render (captions only). "
                  "Use --mock for local previs videos.", file=sys.stderr)

    report = []
    for branch in BRANCHES:
        t0 = time.time()
        print(f"[{branch}] rendering…", flush=True)
        summary = run_branch(args.species, branch=branch, seed=args.seed,
                             out_root=out_root, client=client)
        statuses = {c["entry"]: c["status"] for c in summary["clips"]}
        print(f"[{branch}] done in {time.time() - t0:.0f}s: {statuses}")
        report.append({"branch": branch, "seconds": round(time.time() - t0, 1),
                       "clips": summary["clips"], "monitor": summary["monitor"]})
    (out_root / "prerender_report.json").write_text(json.dumps(report, indent=2))
    print(f"Report: {out_root}/prerender_report.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
