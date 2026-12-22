#!/usr/bin/env python3
"""Pre-render habitat preview clips so the UI never waits during a demo.

  uv run python prerender_previews.py --endangered          # the 28 CR/EN/EW species
  uv run python prerender_previews.py --species vaquitas monk_seal
  uv run python prerender_previews.py --endangered --mock   # schematic cards, no Reactor

Sequential on purpose: the shared Reactor key 429s under parallel load. Each
species costs capacity once — already-rendered previews are skipped (cache).
"""

from __future__ import annotations

import argparse
import sys
import time

from application_layer.config import load_env


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--endangered", action="store_true", help="all CR/EN/EW species from the IFAW scrape")
    ap.add_argument("--species", nargs="*", default=[], help="specific species ids / IFAW slugs")
    ap.add_argument("--mock", action="store_true", help="local schematic renders (no Reactor)")
    args = ap.parse_args()
    load_env()

    from application_layer import intelligence
    from application_layer.preview import preview_state, render_preview

    targets = list(args.species)
    if args.endangered:
        targets += [a["slug"] for a in intelligence.list_animals(endangered_only=True)]
    if not targets:
        ap.error("pick --endangered and/or --species ...")

    done = skipped = failed = 0
    for i, slug in enumerate(dict.fromkeys(targets), 1):  # de-dup, keep order
        prefix = f"[{i}/{len(targets)}] {slug}"
        if preview_state(slug)["status"] == "ready":
            skipped += 1
            print(f"{prefix}: cached, skipping")
            continue
        t0 = time.time()
        try:
            state = render_preview(slug, mock=args.mock)
            done += 1
            print(f"{prefix}: {state['renderer']} in {time.time() - t0:.0f}s -> {state['video']}")
        except Exception as e:
            failed += 1
            print(f"{prefix}: FAILED after {time.time() - t0:.0f}s: {e}", file=sys.stderr)
    print(f"\nrendered {done}, cached {skipped}, failed {failed} of {len(targets)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
