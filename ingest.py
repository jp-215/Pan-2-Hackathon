#!/usr/bin/env python3
"""Refresh species data from government websites (Apify crawl + Claude extraction).

  uv run python ingest.py --species monk_seal
  uv run python ingest.py --all
  uv run python ingest.py --all --dry-run   # list the pages that would be crawled

Needs APIFY_TOKEN and ANTHROPIC_API_KEY in .env.
"""

from __future__ import annotations

import argparse
import json
import sys

from application_layer.ingest import GOV_SOURCES, ingest_species


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--species", choices=sorted(GOV_SOURCES))
    ap.add_argument("--all", action="store_true", help="ingest every species with registered sources")
    ap.add_argument("--dry-run", action="store_true", help="show the pages that would be crawled; no network")
    args = ap.parse_args()
    if not (args.species or args.all):
        ap.error("pick --species or --all")

    targets = sorted(GOV_SOURCES) if args.all else [args.species]
    for sid in targets:
        try:
            report = ingest_species(sid, dry_run=args.dry_run)
        except RuntimeError as e:
            print(f"[{sid}] BLOCKED: {e}", file=sys.stderr)
            return 1
        print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
