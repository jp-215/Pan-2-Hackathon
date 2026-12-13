#!/usr/bin/env python3
"""Load the scraped IFAW data (data/ifaw/) into MongoDB.

  uv run python load_mongo.py

Upserts into the `animals`, `animal-behavior`, and `characteristics`
collections. Needs MONGO_DB_CONNECTION_STRING in .env; run ingest_ifaw.py first.
"""

from __future__ import annotations

import json
import sys

from application_layer.config import load_env
from application_layer.mongo_store import load_ifaw_into_mongo


def main() -> int:
    load_env()
    try:
        report = load_ifaw_into_mongo()
    except RuntimeError as e:
        print(f"BLOCKED: {e}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
