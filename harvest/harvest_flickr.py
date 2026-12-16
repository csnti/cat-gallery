#!/usr/bin/env python3
"""Harvest highly-favorited, openly-licensed cat photos from Flickr.

No API key is required: the public photo pages expose the favorite count in
the `fave-count-label` element.  The official API is nicer if a key is
available, but this keeps the project runnable out of the box.

Usage:
    python3 harvest/harvest_flickr.py
    python3 harvest/harvest_flickr.py --max-details 300
"""
import argparse
import concurrent.futures as cf
import html
import json
import re
import sys
import time
import urllib.parse
from pathlib import Path

import requests

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
SEARCH = "https://www.flickr.com/search/"
# Flickr licence ids: 1 NC-SA, 2 NC, 4 BY, 5 BY-SA, 7 no known copyright,
# 9 CC0, 10 Public Domain Mark.  Exclude 3/6 (ND) and 8 (US gov).
LICENSE_FILTER = "1,2,4,5,7,9,10"
LICENSE_NAMES = {
    "1": ("CC BY-NC-SA 2.0", "https://creativecommons.org/licenses/by-nc-sa/2.0/", False),
    "2": ("CC BY-NC 2.0", "https://creativecommons.org/licenses/by-nc/2.0/", False),
    "4": ("CC BY 2.0", "https://creativecommons.org/licenses/by/2.0/", True),
    "5": ("CC BY-SA 2.0", "https://creativecommons.org/licenses/by-sa/2.0/", True),
    "7": ("No known copyright restrictions", "https://www.flickr.com/commons/usage/", True),
    "9": ("CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/", True),
    "10": ("Public Domain Mark", "https://creativecommons.org/publicdomain/mark/1.0/", True),
}
QUERIES = [
    "cat", "kitten", "domestic cat", "cat portrait", "cat in tree",
    "cat climbing", "cat climbing tree", "cat sleeping", "cat loaf",
    "cat playing", "kitten playing", "cat hunting", "cat stalking",
    "cat jumping", "cat on fence", "cat on roof", "cat outdoors",
    "cat in garden", "street cat", "stray cat", "tabby cat",
    "ginger cat", "black cat", "white cat", "cat eyes", "felis catus",
]
CACHE_PATH = Path(__file__).resolve().parent / "flickr_detail_cache.json"
SUSPICIOUS = re.compile(
    r"\b(?:drawing|painting|illustration|sketch|cartoon|toy|statue|sculpture|"
    r"museum|zoo|captive|dead|injured|sick|logo|poster|screenshot)\b", re.I)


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


def get(session, url, timeout=35):
    last = None
    for attempt in range(3):
        try:
            r = session.get(url, timeout=timeout)
            if r.status_code == 200:
                return r.text
            last = f"HTTP {r.status_code}"
        except Exception as e:
            last = str(e)
        time.sleep(1.0 + attempt)
    raise RuntimeError(last)


def collect_ids(session):
    found = {}
    for q in QUERIES:
        for page in (1, 2):
            url = SEARCH + "?" + urllib.parse.urlencode(
                {"text": q, "license": LICENSE_FILTER, "page": page})
            try:
                text = get(session, url)
            except Exception as e:
                print(f"  search fail {q!r} p{page}: {e}", file=sys.stderr)
                continue
            before = len(found)
            for m in re.finditer(
                    r"//live\.staticflickr\.com/(\d+)/(\d+)_([0-9a-f]{6,})_([a-z])\.jpg",
                    text):
                server, pid, secret, size = m.groups()
                found.setdefault(pid, {
                    "id": pid, "server": server, "secret": secret,
                    "search_size": size, "query": q,
                })
            print(f"  {q!r} p{page}: +{len(found) - before} (total {len(found)})", flush=True)
            time.sleep(0.35)
    return found


def detail(session, item):
    pid = item["id"]
    if pid in CACHE:
        cached = dict(CACHE[pid])
        cached["query"] = item.get("query", cached.get("query", ""))
        return cached
    try:
        text = get(session, f"https://www.flickr.com/photo.gne?id={pid}", timeout=45)
    except Exception as e:
        item["error"] = str(e)
        return item

    def og(prop):
        m = re.search(r'<meta property="%s" content="([^"]*)"' % prop, text)
        return html.unescape(m.group(1)).strip() if m else ""

    item["title"] = og("og:title") or "Cat"
    item["desc"] = og("og:description") or item["title"]
    m = re.search(r'"ownerNsid":"([^"]+)"', text)
    item["owner"] = m.group(1) if m else ""
    m = re.search(r'"username":"([^"]+)"', text)
    item["user"] = m.group(1) if m else ""
    m = re.search(r'"license":\s*(\d+)', text)
    item["license_id"] = m.group(1) if m else ""
    m = re.search(r'fave-count-label">\s*([\d,]+)', text)
    item["faves"] = int(m.group(1).replace(",", "")) if m else 0
    item["page"] = (f"https://www.flickr.com/photos/{item['owner']}/{pid}"
                    if item.get("owner") else f"https://www.flickr.com/photo.gne?id={pid}")
    item["image_base"] = f"https://live.staticflickr.com/{item['server']}/{pid}_{item['secret']}"
    return item


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-details", type=int, default=280)
    ap.add_argument("--out", default="harvest/flickr_candidates.json")
    args = ap.parse_args()

    global CACHE
    CACHE = json.loads(CACHE_PATH.read_text()) if CACHE_PATH.exists() else {}
    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    found = collect_ids(session)
    items = list(found.values())[: args.max_details]
    print(f"unique search results: {len(found)}; fetching details for {len(items)} "
          f"({len(CACHE)} cached)", flush=True)

    with cf.ThreadPoolExecutor(max_workers=5) as ex:
        items = list(ex.map(lambda it: detail(session, it), items))
    for it in items:
        if not it.get("error") and it.get("faves") is not None:
            CACHE[it["id"]] = {k: v for k, v in it.items() if k != "error"}
    CACHE_PATH.write_text(json.dumps(CACHE, indent=1, ensure_ascii=False))
    time.sleep(0.5)

    out = []
    for it in items:
        if it.get("error") or not it.get("faves"):
            continue
        lid = str(it.get("license_id") or "")
        if lid not in LICENSE_NAMES:
            continue
        name, url, commercial = LICENSE_NAMES[lid]
        caption = clean(it.get("desc") or it.get("title") or "")
        title = clean(it.get("title") or "Domestic cat")
        flags = []
        for m in sorted({m.group(0).lower() for m in SUSPICIOUS.finditer(caption + " " + title)}):
            flags.append(f"check: {m}")
        if not commercial:
            flags.append("non-commercial licence")
        out.append({
            "id": "flickr:" + it["id"],
            "title": title[:160],
            "caption": caption[:900],
            "credit": it.get("user") or it.get("owner") or "Flickr photographer",
            "license": name,
            "license_url": url,
            "commercial_ok": commercial,
            "source": "Flickr",
            "page": it["page"],
            "tier": classify(caption + " " + title),
            "faves": int(it.get("faves") or 0),
            "faves_scope": "photo",
            "url": it["image_base"] + "_h.jpg",
            "url_fallback": it["image_base"] + "_b.jpg",
            "url_large": it["image_base"] + "_k.jpg",
            "query": it.get("query", ""),
            "flags": flags,
        })

    out.sort(key=lambda c: c["faves"], reverse=True)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"wrote {len(out)} candidates -> {args.out}")
    print("top 15:")
    for c in out[:15]:
        print(f"  {c['faves']:5d}  {c['license']:14}  {c['tier']:9}  {c['title'][:60]}")


if __name__ == "__main__":
    main()
