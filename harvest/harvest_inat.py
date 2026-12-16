#!/usr/bin/env python3
"""Harvest high-favorite domestic-cat observations from iNaturalist.

Favorites on iNaturalist are observation-level, so the ranking signal is
observation faves_count.  We keep the best licensed photo from each observation.

Usage:
    python3 harvest/harvest_inat.py
    python3 harvest/harvest_inat.py --pages 3 --out harvest/inat_candidates.json
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

import requests

UA = "cat-gallery-harvest/1.0 (personal photo gallery; https://github.com/csnti)"
API = "https://api.inaturalist.org/v1/observations"
TAXON = 118552  # Felis catus
LICENSE_NAMES = {
    "cc0": "CC0 1.0",
    "cc-by": "CC BY 4.0",
    "cc-by-sa": "CC BY-SA 4.0",
    "cc-by-nc": "CC BY-NC 4.0",
    "cc-by-nc-sa": "CC BY-NC-SA 4.0",
}
LICENSE_URLS = {
    "cc0": "https://creativecommons.org/publicdomain/zero/1.0/",
    "cc-by": "https://creativecommons.org/licenses/by/4.0/",
    "cc-by-sa": "https://creativecommons.org/licenses/by-sa/4.0/",
    "cc-by-nc": "https://creativecommons.org/licenses/by-nc/4.0/",
    "cc-by-nc-sa": "https://creativecommons.org/licenses/by-nc-sa/4.0/",
}
SUSPICIOUS = re.compile(
    r"\b(?:drawing|painting|illustration|sketch|cartoon|toy|statue|sculpture|"
    r"museum|zoo|captive|dead|injured|sick|hand|person|logo|poster|screenshot)\b",
    re.I,
)


def clean(s):
    s = re.sub(r"<[^>]+>", "", s or "")
    return re.sub(r"\s+", " ", s).strip()


def classify(text):
    s = (text or "").lower()
    if re.search(r"\bkitten|kittens|cub\b", s):
        return "kitten"
    if re.search(r"\btree|climb|branch|fence|roof|wall|arbor", s):
        return "tree"
    if re.search(r"\bsleep|sleeping|nap|loaf|resting\b", s):
        return "sleep"
    if re.search(r"\bplay|playing|hunt|hunting|pounce|stalk|chase\b", s):
        return "play"
    return "portrait"


def fetch_page(session, page, per_page):
    params = {
        "taxon_id": TAXON,
        "photos": "true",
        "order_by": "votes",
        "per_page": per_page,
        "page": page,
        # This keeps the payload smaller, though iNat still includes faves.
        "fields": "id,uri,description,place_guess,observed_on,quality_grade,"
                  "faves_count,photos,taxon,species_guess,user",
    }
    for attempt in range(4):
        try:
            r = session.get(API, params=params, timeout=60)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            print(f"  page {page} attempt {attempt + 1} failed: {e}", file=sys.stderr)
            time.sleep(2 + attempt * 2)
    return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=3)
    ap.add_argument("--per-page", type=int, default=100)
    ap.add_argument("--out", default="harvest/inat_candidates.json")
    args = ap.parse_args()

    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Accept": "application/json"})
    out = []
    seen_obs = set()

    for page in range(1, args.pages + 1):
        d = fetch_page(session, page, args.per_page)
        rows = d.get("results", [])
        print(f"page {page}: {len(rows)} observations (total {d.get('total_results')})", flush=True)
        for obs in rows:
            oid = obs.get("id")
            if oid in seen_obs:
                continue
            seen_obs.add(oid)
            desc = clean(obs.get("description") or "")
            taxon = obs.get("taxon") or {}
            title = taxon.get("preferred_common_name") or obs.get("species_guess") or "Domestic cat"
            photos = obs.get("photos") or []
            candidates = []
            for ph in photos:
                lic = (ph.get("license_code") or "").lower()
                if lic not in LICENSE_NAMES:
                    continue
                dims = ph.get("original_dimensions") or {}
                w, h = dims.get("width") or 0, dims.get("height") or 0
                candidates.append((w * h, ph, lic, w, h))
            if not candidates:
                continue
            # Prefer the largest licensed photo from the observation.
            _, ph, lic, w, h = max(candidates, key=lambda x: x[0])
            pid = ph.get("id")
            raw_url = ph.get("url") or ""
            ext = raw_url.rsplit(".", 1)[-1].lower() if "." in raw_url else "jpeg"
            photo_base = raw_url.rsplit("/", 1)[0] if raw_url else (
                f"https://inaturalist-open-data.s3.amazonaws.com/photos/{pid}")
            page_url = obs.get("uri") or f"https://www.inaturalist.org/observations/{oid}"
            caption = desc or title
            credit = clean(ph.get("attribution") or "").replace("(c) ", "© ")
            credit = re.sub(r"\s*some rights reserved\s*", "", credit).strip(" ,")
            flags = []
            for m in sorted({m.group(0).lower() for m in SUSPICIOUS.finditer(caption + " " + title)}):
                flags.append(f"check: {m}")
            if "nc" in lic:
                flags.append("non-commercial licence")
            if w and h and min(w, h) < 800:
                flags.append("small source image")
            out.append({
                "id": f"inat:{pid}",
                "obs_id": oid,
                "title": title,
                "caption": caption[:900],
                "credit": credit or "iNaturalist contributor",
                "license": LICENSE_NAMES[lic],
                "license_url": LICENSE_URLS[lic],
                "commercial_ok": "nc" not in lic,
                "source": "iNaturalist",
                "page": page_url,
                "tier": classify(caption + " " + title),
                "faves": int(obs.get("faves_count") or 0),
                "faves_scope": "observation",
                "width": w,
                "height": h,
                "url": f"{photo_base}/original.{ext}",
                "url_fallback": f"{photo_base}/large.{ext}",
                "flags": flags,
                "place": obs.get("place_guess") or "",
                "observed_on": obs.get("observed_on") or "",
            })
        if len(rows) < args.per_page:
            break

    out.sort(key=lambda c: c["faves"], reverse=True)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"wrote {len(out)} candidates -> {args.out}")
    print("top 10:")
    for c in out[:10]:
        print(f"  {c['faves']:4d}  {c['license']:12}  {c['tier']:9}  {c['title'][:60]}")


if __name__ == "__main__":
    main()
