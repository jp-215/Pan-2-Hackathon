#!/usr/bin/env python3
"""CLI for the what-if encounter simulator.

Examples:
  uv run python run.py --species monk_seal --branch selfie --dry-run
  uv run python run.py --all --dry-run --seed 42
  uv run python run.py --species monk_seal --what-if "what if I feed it?" --dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from application_layer.pipeline import run_branch, simulate_branch
from application_layer.scenarios import BRANCHES, plan_from_text
from application_layer.species import list_species
from application_layer.species_gen import ensure_species


def print_summary(summary: dict) -> None:
    print(f"\n=== {summary['species']} / {summary['branch']} (seed {summary['seed']}"
          f"{', DRY-RUN' if summary['dry_run'] else ''}) ===")
    from application_layer.config import from_root; tl = json.loads((from_root(summary["out_dir"]) / "timeline.json").read_text())
    print(f"Events:")
    for e in tl["events"]:
        print(f"  [{e['t']:5.1f}s] {e['text']}")
    enf = summary["enforcement"]
    print(f"Closest approach: {enf['closest_approach_m']} m"
          + (f" (dog: {enf['closest_dog_approach_m']} m)" if enf["closest_dog_approach_m"] is not None else ""))
    print(f"Seconds inside {enf['rule_applied']['min_distance_m']} m buffer "
          f"({enf['rule_applied']['tier']}): {enf['seconds_inside_buffer']}")
    print(f"Enforcement: {enf['outcome']}")
    flags = [k for k, v in summary["risk_flags"].items() if v]
    print(f"Risk flags: {', '.join(flags) if flags else 'none'}")
    print(f"Hours later: {summary['ecology']['hours']}")
    print(f"Season: {summary['ecology']['season']['text']}")
    print(f"Clips: " + ", ".join(f"{c['entry']}={c['status']}" for c in summary["clips"]))
    print(f"Artifacts in {summary['out_dir']}/")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    # Curated ids tab-complete; any IFAW slug (e.g. amur-leopard) also works —
    # its profile is generated on first use.
    ap.add_argument("--species", default="monk_seal",
                    help=f"curated: {', '.join(list_species())}; or any IFAW slug from /api/animals")
    ap.add_argument("--branch", choices=BRANCHES)
    ap.add_argument("--all", action="store_true", help="run all four preset branches")
    ap.add_argument("--what-if", help="free text, e.g. 'what if I feed it?' (needs ANTHROPIC_API_KEY)")
    ap.add_argument("--dry-run", action="store_true",
                    help="write captions/requests to disk without calling PAN 2")
    ap.add_argument("--mock", action="store_true",
                    help="render schematic previsualization videos locally (no PAN 2)")
    ap.add_argument("--space", action="store_true",
                    help="render with the REAL PAN 2 model via a HF Space (slow; uses HF ZeroGPU quota)")
    ap.add_argument("--yes", action="store_true", help="skip the free-text plan review prompt")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    if not (args.branch or args.all or args.what_if):
        ap.error("pick --branch, --all, or --what-if")

    scenario = None
    if args.what_if:
        species = ensure_species(args.species)
        scenario = plan_from_text(args.what_if, species)
        print(f"Planned scenario: {scenario['summary']}")
        print(json.dumps(scenario["plan"], indent=2))
        print(f"has_dog={scenario['has_dog']} has_pup={scenario['has_pup']}")
        if not args.yes:
            if input("Run this plan? [y/N] ").strip().lower() != "y":
                print("Aborted.")
                return 1

    branches = BRANCHES if args.all else [args.branch] if args.branch else [None]
    for branch in branches:
        summary = run_branch(args.species, branch=branch, scenario=scenario,
                             seed=args.seed, dry_run=args.dry_run, mock=args.mock,
                             space=args.space)
        print_summary(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
