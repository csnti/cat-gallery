#!/usr/bin/env python3
"""Pick the final 40 from the downloaded shortlist.

Favorites-first, with a per-photographer cap so one prolific Flickr account
does not take over the gallery.  A cap of 4 keeps the 452-favorite "Good
morning..." tree shot (the highest-favorited cat-in-a-tree image found) while
still leaving 36 photos by other people.  Every candidate was already checked
for licence and resolution when it was downloaded.
"""
import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXCLUDE = {
    "inat:312592789",   # caption mentions a dog nursing the kittens
    "inat:331094942",   # caption says the photo is a bad observation
    "inat:79420032",    # roadkill cat with a "get well soon" balloon
    "inat:250577036",   # photo of a statue of people on a bench
    "inat:341692849",   # dog in a bamboo forest, not a cat
}
PER_CREATOR = 4
PER_SOURCE = 30


def main():
    pool = json.loads((ROOT / "harvest" / "pool_metrics.json").read_text())
    pool = [x for x in pool if x["id"] not in EXCLUDE and x.get("_bright", 99) >= 20]
    pool = list({x["id"]: x for x in pool}.values())
    pool.sort(key=lambda x: x.get("faves", 0), reverse=True)

    sel, used = [], set()
    per, per_src = collections.Counter(), collections.Counter()
    for x in pool:
        if len(sel) == 40:
            break
        if x["id"] in used:
            continue
        if per[x.get("credit", "")] >= PER_CREATOR:
            continue
        if per_src[x.get("source", "")] >= PER_SOURCE:
            continue
        used.add(x["id"])
        sel.append(x)
        per[x.get("credit", "")] += 1
        per_src[x.get("source", "")] += 1

    sel.sort(key=lambda x: x.get("faves", 0), reverse=True)
    for n, x in enumerate(sel, 1):
        x["_final"] = n
    out = ROOT / "harvest" / "final_selection.json"
    out.write_text(json.dumps(sel, indent=1, ensure_ascii=False))
    print(f"wrote {len(sel)} -> {out}")
    print("tiers:", dict(collections.Counter(x["tier"] for x in sel)))
    print("licences:", dict(collections.Counter(x["license"] for x in sel)))
    print("commercial_ok:", sum(1 for x in sel if x["commercial_ok"]))
    print("sources:", dict(collections.Counter(x["source"] for x in sel)))
    print("favorites range:", sel[-1]["faves"], "-", sel[0]["faves"])
    for x in sel:
        print(f"{x['_final']:02d} {x['faves']:4d} {'NC' if not x['commercial_ok'] else 'OK'} "
              f"{x['tier']:9} {x['credit'][:24]:24} | {x['title'][:50]}")


if __name__ == "__main__":
    main()
