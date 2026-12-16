#!/usr/bin/env python3
"""Build the initial cat-gallery site from harvest/final_selection.json.

Writes docs/images/*.jpg, docs/catalog.json, docs/catalog.js,
docs/attribution.json, docs/CREDITS.md and docs/README.md.
"""
import json
import re
from datetime import date
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
TODAY = date.today().isoformat()

GENERIC = {
    "cat", "cats", "domestic cat", "domestic cats", "kitten", "kittens",
    "kittens!", "kitten!", "fh000010.jpg", "cat portrait",
}
TIER_LABEL = {
    "portrait": "Portrait",
    "kitten": "Kitten",
    "tree": "In a tree / climbing",
    "sleep": "Sleeping / loafing",
    "play": "Play / hunt",
}


def slug(s, n=28):
    s = re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")
    return s[:n] or "cat"


def clean_credit(s):
    s = re.sub(r",?\s*\((?:CC|cc)[^)]*\)", "", s or "")
    s = s.replace("some rights reserved", "")
    return re.sub(r"\s+", " ", s).strip(" ,")


def pick_title(x):
    raw = (x.get("title") or "").strip()
    low = raw.lower().strip(" .!")
    if low in GENERIC or not raw:
        if x.get("source") == "iNaturalist":
            place = (x.get("place") or "").split(",")[0].strip()
            if place:
                return f"Domestic cat, {place}"
            return "Domestic cat"
        if x.get("tier") == "kitten":
            return "Kitten"
        if x.get("tier") == "sleep":
            return "Sleeping cat"
        if x.get("tier") == "play":
            return "Playful cat"
        if x.get("tier") == "tree":
            return "Cat in a tree"
        return "Domestic cat"
    return raw


def pick_caption(x):
    cap = (x.get("caption") or "").strip()
    generic = cap.lower().strip(" .!") in GENERIC
    bits = []
    if cap and not generic:
        bits.append(cap)
    if x.get("source") == "iNaturalist":
        place = (x.get("place") or "").strip()
        when = (x.get("observed_on") or "").strip()
        if place:
            bits.append(f"Observed in {place}" + (f" on {when}." if when else "."))
    if not bits:
        bits.append("Domestic cat (Felis catus).")
    return " ".join(bits)[:900]


def existing_names():
    """Map id -> existing filename so retouching the set does not rename everything."""
    p = DOCS / "catalog.json"
    if not p.exists():
        return {}
    try:
        old = json.loads(p.read_text())
    except Exception:
        return {}
    return {x["id"]: Path(x["file"]).name for x in old if x.get("id") and x.get("file")}


def main():
    items = json.loads((ROOT / "harvest" / "final_selection.json").read_text())
    DOCS.mkdir(exist_ok=True)
    (DOCS / "images").mkdir(exist_ok=True)
    old_names = existing_names()
    selected_ids = {x["id"] for x in items}
    keep = {i: n for i, n in old_names.items() if i in selected_ids}
    assigned = set(keep.values())
    cat = []
    for n, x in enumerate(items, 1):
        src = ROOT / x["local_file"]
        im = Image.open(src)
        im.load()
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((1400, 1400), Image.LANCZOS)
        title = pick_title(x)
        tier = x.get("tier", "portrait")
        name = keep.get(x["id"])
        if not name or name in {c["file"].split("/", 1)[1] for c in cat}:
            free = 1
            while any(a.startswith(f"{free:02d}_") for a in assigned):
                free += 1
            name = f"{free:02d}_{tier}_{slug(title)}.jpg"
            assigned.add(name)
        dest = DOCS / "images" / name
        im.save(dest, "JPEG", quality=88, optimize=True, progressive=True)
        credit = clean_credit(x.get("credit", ""))
        lic = x.get("license", "")
        flags = [f for f in (x.get("flags") or [])
                 if f and f not in ("awaiting review", "non-commercial licence")]
        cat.append({
            "id": x["id"],
            "title": title,
            "caption": pick_caption(x),
            "credit": credit,
            "license": lic,
            "license_url": x.get("license_url", ""),
            "page": x.get("page", ""),
            "tier": tier,
            "source": x.get("source", ""),
            "file": "images/" + name,
            "w": im.width,
            "h": im.height,
            "faves": int(x.get("faves") or 0),
            "faves_scope": x.get("faves_scope", ""),
            "commercial_ok": bool(x.get("commercial_ok")),
            "share_alike": "SA" in lic,
            "flags": flags,
            "added_at": TODAY,
        })
        print(f"{n:02d} {im.width}x{im.height} {tier:9} {lic:16} {title[:45]}")

    (DOCS / "catalog.json").write_text(json.dumps(cat, indent=1, ensure_ascii=False))
    keep = {Path(x["file"]).name for x in cat}
    for stale in (DOCS / "images").glob("*.jpg"):
        if stale.name not in keep:
            stale.unlink()
    js = "window.CATALOG = " + json.dumps(cat, indent=1, ensure_ascii=False) + ";\n"
    (DOCS / "catalog.js").write_text(js)

    att = []
    for n, m in enumerate(cat, 1):
        att.append({
            "n": n,
            "file": m["file"],
            "title": m["title"],
            "creator": m["credit"],
            "license": m["license"],
            "license_url": m["license_url"],
            "source": m["source"],
            "source_page": m["page"],
            "source_favorites": m["faves"],
            "commercial_ok": m["commercial_ok"],
            "share_alike": m["share_alike"],
            "modified": "resized to max 1400 px and re-encoded",
            "attribution": (
                f'"{m["title"]}" by {m["credit"]} — {m["license"]} — {m["page"]}'
            ),
        })
    (DOCS / "attribution.json").write_text(json.dumps(att, indent=1, ensure_ascii=False))
    lines = [
        "# Credits — cat gallery",
        "",
        "Every image is used under the licence shown below. The photographs remain",
        "the property of their photographers. Files in this gallery were resized to",
        "a maximum of 1400 px and re-encoded; that is the only modification.",
        "",
        "Source favorites are the counts from Flickr / iNaturalist at harvest time.",
        "",
    ]
    for a in att:
        lines += [
            f"{a['n']:02d}. {a['attribution']}",
            f"    licence: {a['license']} {a['license_url']}",
            f"    source favorites: {a['source_favorites']} ({a['source']})",
            f"    commercial use: {'yes' if a['commercial_ok'] else 'NO'} | "
            f"share-alike: {'yes' if a['share_alike'] else 'no'} | modified: {a['modified']}",
            "",
        ]
    (DOCS / "CREDITS.md").write_text("\n".join(lines), encoding="utf-8")

    nc = sum(1 for x in cat if not x["commercial_ok"])
    sources = sorted({x["source"] for x in cat})
    readme = f"""# Cat (*Felis catus*) — photo gallery

**Live site:** https://csnti.github.io/cat-gallery/

{len(cat)} real cat photographs, selected by source favorites from
{" and ".join(sources)}. The gallery keeps the same review-friendly structure as
the original gallery project: candidates are staged locally, reviewed, and only
then published.

## Features

- Favorites-first grid with top favorites / newest / curated sorting
- Filter chips for portrait, kitten, in a tree/climbing, sleeping/loafing, play/hunt
- Search across titles, captions, photographers, sources and review flags
- Lightbox with photographer, caption, licence, source link, dimensions and source favorites
- Keyboard: `←` `→` navigate, `Esc` close, `f` favorite, `/` search
- Favorites stored in `localStorage` (per browser, no accounts or tracking)

## Files

- `index.html` — self-contained gallery (no CDNs, works offline)
- `catalog.json` / `catalog.js` — approved photos (source of truth)
- `images/` — approved photos, max 1400 px
- `attribution.json` — per-image TASL credit, licence, source and favorites
- `CREDITS.md` — the same, human-readable

## Licences

{nc} of {len(cat)} photos carry a non-commercial licence and are flagged in
the catalogue and lightbox. No NoDerivatives or all-rights-reserved photos are
included. The code may be licensed separately (MIT) if desired; the photos
remain under their own licences.

## Notes

- Hosted with GitHub Pages (branch `main`, `/docs` folder).
- Source favorites were read from Flickr photo pages and iNaturalist
  observation `faves_count`.
- Images were screened with local vision models (CLIP + SmolVLM/Qwen2.5-VL) for
  statues, drawings, toys, other animals and dead cats; rejected frames were not
  published.
- Wikimedia Commons has no public favorites count, so this initial set is
  Flickr + iNaturalist only.
"""
    (DOCS / "README.md").write_text(readme, encoding="utf-8")
    (DOCS / ".nojekyll").write_text("")
    print(f"wrote {len(cat)} entries; {nc} non-commercial")


if __name__ == "__main__":
    main()
