#!/usr/bin/env python3
"""Merge harvested candidates into a review shortlist.

Ranking is by source favorites, with a per-creator cap and extra slots for
category and licence diversity.  The contact sheets are the real review step.
"""
import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    files = ["harvest/flickr_candidates.json", "harvest/inat_candidates.json"]
    cands = []
    for f in files:
        p = ROOT / f
        if p.exists():
            cands += json.loads(p.read_text())
    cands.sort(key=lambda x: x.get("faves", 0), reverse=True)
    sel, seen, per = [], set(), collections.Counter()

    def add(x):
        if x["id"] in seen:
            return False
        seen.add(x["id"])
        sel.append(x)
        return True

    # 1. favorites-first, max 2 per creator
    for x in cands:
        if per[x.get("credit", "")] >= 2:
            continue
        if add(x):
            per[x.get("credit", "")] += 1
        if len(sel) >= 100:
            break

    # 2. make sure the less common categories are represented
    for tier in ("tree", "sleep", "play", "kitten"):
        n = 0
        for x in cands:
            if x.get("tier") == tier and add(x):
                n += 1
                if n >= 8:
                    break

    # 3. add commercial-friendly options beyond the top-favorites list
    n = 0
    for x in cands:
        if x.get("commercial_ok") and add(x):
            n += 1
            if n >= 25:
                break

    out = ROOT / "harvest" / "shortlist.json"
    out.write_text(json.dumps(sel, indent=1, ensure_ascii=False))
    print(f"wrote {len(sel)} candidates -> {out}")
    print("tiers:", dict(collections.Counter(x.get("tier") for x in sel)))
    print("sources:", dict(collections.Counter(x.get("source") for x in sel)))
    print("commercial_ok:", sum(1 for x in sel if x.get("commercial_ok")))


if __name__ == "__main__":
    main()
