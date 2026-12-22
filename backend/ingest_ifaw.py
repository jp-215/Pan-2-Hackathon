#!/usr/bin/env python3
"""Scrape IFAW's animal directory (ifaw.org/animals) into data/ifaw/.

  uv run python ingest_ifaw.py               # full Apify crawl (needs APIFY_TOKEN)
  uv run python ingest_ifaw.py --from-cache  # re-extract statuses from cached crawl (Claude only, no Apify)
  uv run python ingest_ifaw.py --dry-run     # show what would be crawled; no network
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from application_layer.config import load_env
from application_layer.ifaw import IFAW_DIR, INDEX_URL, ingest_ifaw, reparse_from_cache


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="show what would be crawled; no network")
    ap.add_argument("--from-cache", action="store_true", help="re-extract from data/ifaw/crawl.json (Claude only, no Apify)")
    args = ap.parse_args()
    load_env()

    if args.dry_run:
        print(json.dumps({"would_crawl": INDEX_URL, "follow": "https://www.ifaw.org/animals/** (depth 1)",
                          "writes": [str(IFAW_DIR / "crawl.json"), str(IFAW_DIR / "animals.json")]}, indent=2))
        return 0

    if args.from_cache:
        try:
            report = reparse_from_cache()
        except RuntimeError as e:
            print(f"BLOCKED: {e}", file=sys.stderr)
            return 1
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    token = os.environ.get("APIFY_TOKEN", "")
    if not token:
        print("BLOCKED: APIFY_TOKEN is not set. Create one at apify.com (Settings -> "
              "API tokens) and add `APIFY_TOKEN=apify_api_...` to .env.", file=sys.stderr)
        return 1
    report = ingest_ifaw(token)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
