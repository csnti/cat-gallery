#!/usr/bin/env python3
"""Fetch NEW candidate photos into crawler/inbox for manual review.

Nothing is published: no file lands in docs/, no git commit, no push.
Approve/reject with review.py; only an explicit Publish pushes to GitHub.

Usage:
    python3 crawl.py                  # fetch up to 12 new candidates
    python3 crawl.py --dry-run        # show what would be fetched, touch nothing
    python3 crawl.py --limit 5 --sources inat
    python3 crawl.py --status         # show pending queue summary
"""
import argparse, datetime, fcntl, json, os, re, sys, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
from PIL import Image

UA = "cat-crawler/1.0 (personal gallery; https://github.com/csnti/cat-gallery)"
INAT_TAXON = 118552
MAX_TOTAL = 1800          # keep under the 1 GB GitHub Pages cap
INAT_LIC = {"cc0": "CC0 1.0", "cc-by": "CC BY 4.0", "cc-by-sa": "CC BY-SA 4.0",
            "cc-by-nc": "CC BY-NC 4.0", "cc-by-nc-sa": "CC BY-NC-SA 4.0"}
COMMONS_OK = re.compile(r"(cc0|public domain|cc by)", re.I)
COMMONS_ND = re.compile(r"\bnd\b|no ?deriv", re.I)


def http(url, timeout=40):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout).read()


def http_json(url, **kw):
    return json.loads(http(url, **kw))


def clean(s):
    s = re.sub(r"<[^>]+>", "", s or "")
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------- sources
def fetch_inat(state, days):
    since = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
    out, seen_here = [], set()
    for page in (1, 2):
        q = urllib.parse.urlencode({"taxon_id": INAT_TAXON, "created_d1": since, "photos": "true",
                                    "per_page": 100, "order_by": "created_at", "page": page})
        d = http_json("https://api.inaturalist.org/v1/observations?" + q)
        rows = d.get("results", [])
        for obs in rows:
            cap = clean(obs.get("description") or "")
            for ph in obs.get("photos", []):
                lic = (ph.get("license_code") or "").lower()
                if lic not in INAT_LIC:
                    continue
                pid = str(ph.get("id"))
                if "inat:" + pid in state["seen"] or pid in seen_here:
                    continue
                seen_here.add(pid)
                raw_url = ph.get("url") or ""
                ext = raw_url.rsplit(".", 1)[-1].lower() if "." in raw_url else "jpeg"
                photo_base = raw_url.rsplit("/", 1)[0] if raw_url else (
                    f"https://inaturalist-open-data.s3.amazonaws.com/photos/{pid}")
                url = f"{photo_base}/large.{ext}"
                credit = clean(ph.get("attribution") or "").replace("(c) ", "© ")
                out.append(dict(id="inat:" + pid, title="Domestic cat", caption=cap or "Domestic cat",
                                credit=credit or "iNaturalist contributor", license=INAT_LIC[lic],
                                license_url="", page=obs.get("uri", ""), source="iNaturalist",
                                tier=C.classify(cap), url=url,
                                faves=int(obs.get("faves_count") or 0), faves_scope="observation",
                                commercial_ok=not C.ALLOWED_NC.get(lic, False),
                                flags=C.suspicion(cap) + (["non-commercial licence"] if C.ALLOWED_NC.get(lic) else [])))
        if len(rows) < 100:
            break
    return out


def fetch_commons(state, per_page=50):
    q = urllib.parse.urlencode({"action": "query", "format": "json", "list": "categorymembers",
                                "cmtitle": "Category:Domestic cats", "cmtype": "file", "cmlimit": "500"})
    members = http_json("https://commons.wikimedia.org/w/api.php?" + q)["query"]["categorymembers"]
    new_titles = [m["title"] for m in members
                  if "commons:" + m["title"] not in state["seen"]][:per_page]
    if not new_titles:
        return []
    q = urllib.parse.urlencode({"action": "query", "format": "json", "titles": "|".join(new_titles),
                                "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
                                "iiurlwidth": "1400"})
    pages = http_json("https://commons.wikimedia.org/w/api.php?" + q)["query"]["pages"]
    out = []
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]
        if not ii or ii.get("mime") not in ("image/jpeg", "image/png"):
            continue
        meta = ii.get("extmetadata", {})
        lic = clean(meta.get("LicenseShortName", {}).get("value", ""))
        if not COMMONS_OK.search(lic) or COMMONS_ND.search(lic):
            continue
        if (ii.get("width") or 0) < 800 or (ii.get("height") or 0) < 600:
            continue
        desc = clean(meta.get("ImageDescription", {}).get("value", "")) or p["title"][5:]
        out.append(dict(id="commons:" + p["title"], title=p["title"][5:].rsplit(".", 1)[0],
                        caption=desc, credit=clean(meta.get("Artist", {}).get("value", "")) or "Wikimedia Commons",
                        license=lic, license_url="", page=ii.get("descriptionurl", ""),
                        source="Wikimedia Commons", tier=C.classify(desc + " " + p["title"]),
                        url=(ii.get("thumburl") or ii.get("url")),
                        faves=0, faves_scope="none",
                        commercial_ok="nc" not in lic.lower(),
                        flags=C.suspicion(desc)))
    return out


def fetch_flickr(state):
    key = os.environ.get("FLICKR_API_KEY", "").strip()
    if not key:
        return []
    q = urllib.parse.urlencode({"method": "flickr.photos.search", "api_key": key, "format": "json",
                                "nojsoncallback": "1", "text": "domestic cat", "license": "9,10,4,5,2,1",
                                "sort": "date-posted-desc", "per_page": "50", "extras": "owner_name,license,date_upload,count_faves"})
    d = http_json("https://api.flickr.com/services/rest/?" + q)
    licmap = {"1": "CC BY-NC-SA 2.0", "2": "CC BY-NC 2.0", "4": "CC BY 2.0", "5": "CC BY-SA 2.0",
              "9": "CC0 1.0", "10": "Public Domain Mark"}
    out = []
    for ph in d.get("photos", {}).get("photo", []):
        pid = ph["id"]
        if pid in state["seen"]:
            continue
        out.append(dict(id="flickr:" + pid, title=clean(ph.get("title") or "Domestic cat"),
                        caption=clean(ph.get("title") or ""), credit=ph.get("ownername", "Flickr user"),
                        license=licmap.get(ph.get("license"), "see source"), license_url="",
                        page=f"https://www.flickr.com/photos/{ph.get('owner')}/{pid}",
                        source="Flickr", tier=C.classify(ph.get("title", "")),
                        url=f"https://live.staticflickr.com/{ph['server']}/{pid}_{ph['secret']}_h.jpg",
                        faves=int(ph.get("count_faves") or 0), faves_scope="photo",
                        commercial_ok=ph.get("license") in ("4", "5", "9", "10"),
                        flags=["caption unavailable — verify manually"]))
    return out


# ---------------------------------------------------------------- staging
def load_hashes():
    cache = C.load_json(os.path.join(C.CRAWLER, "hashes.json"), {})
    cat = C.load_catalog()
    for m in cat:
        path = os.path.join(C.DIST, m["file"])
        key = f"{path}:{os.path.getsize(path) if os.path.exists(path) else 0}"
        if key not in cache and os.path.exists(path):
            try:
                im = Image.open(path)
                cache[key] = {"sha": C.sha256_file(path), "dh": C.dhash(im)}
            except Exception:
                pass
    return cache


def is_dup(img, sha, hashes, pending):
    for h in hashes.values():
        if h.get("sha") == sha:
            return True
    dh = C.dhash(img)
    for h in hashes.values():
        if "dh" in h and C.hamming(h["dh"], dh) <= 5:
            return True
    for p in pending:
        if p.get("dh") and C.hamming(p["dh"], dh) <= 5:
            return True
    return False


def download(url, dest):
    permanent = False
    for attempt in range(3):
        try:
            data = http(url, timeout=60)
            with open(dest, "wb") as f:
                f.write(data)
            im = Image.open(dest); im.load()
            return im, False
        except urllib.error.HTTPError as e:
            permanent = e.code in (404, 410)
            C.log(f"    download failed (HTTP {e.code}) {url[:90]}")
            if permanent:
                break
        except Exception as e:
            C.log(f"    download failed ({e.__class__.__name__}) {url[:90]}")
    if os.path.exists(dest):
        os.remove(dest)
    return None, permanent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=12)
    ap.add_argument("--sources", default="inat,commons,flickr")
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args()

    C.ensure_dirs()
    lock = open(os.path.join(C.CRAWLER, ".lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        C.log("another crawl is running; exiting")
        return

    state = C.load_json(C.STATE, {"seen": [], "rejected": []})
    pending = C.load_json(C.PENDING, [])
    cat = C.load_catalog()

    if args.status:
        C.log(f"catalog: {len(cat)} approved | pending: {len(pending)} | rejected: {len(state['rejected'])}")
        for p in pending:
            C.log(f"  pending  {p['id']}  {p['title'][:50]}")
        return

    if len(cat) >= MAX_TOTAL:
        C.log(f"catalog at cap ({MAX_TOTAL}); prune before crawling")
        return

    sources = [s.strip() for s in args.sources.split(",") if s.strip()]
    cands = []
    for name in sources:
        try:
            found = {"inat": lambda: fetch_inat(state, args.days),
                     "commons": lambda: fetch_commons(state),
                     "flickr": lambda: fetch_flickr(state)}[name]()
            C.log(f"{name}: {len(found)} unseen candidate(s)")
            cands += found
        except Exception as e:
            C.log(f"{name}: failed — {e}")

    # Known ids (anything ever fetched) never come back
    known = set(state["seen"]) | set(state["rejected"]) | {p["id"] for p in pending}
    cands = [c for c in cands if c["id"] not in known]
    C.log(f"{len(cands)} new candidate(s) after de-duplication against history")

    if args.dry_run:
        for c in cands[: args.limit]:
            C.log(f"  would fetch {c['id']}  [{c['license']}]  {c['title'][:60]}")
        return

    hashes = load_hashes()
    added = 0
    for c in cands:
        if added >= args.limit:
            break
        C.log(f"  fetching {c['id']}  [{c['license']}]")
        tmp = os.path.join(C.INBOX, "tmp.jpg")
        im, permanent = download(c["url"], tmp)
        if im is None:
            if permanent:
                state["seen"].append(c["id"])
            continue
        if min(im.size) < 600:
            C.log("    skipped: too small")
            os.remove(tmp); state["seen"].append(c["id"]); continue
        sha = C.sha256_file(tmp)
        if is_dup(im, sha, hashes, pending):
            C.log("    skipped: duplicate (sha/dhash)")
            os.remove(tmp); state["seen"].append(c["id"]); continue
        im = im.convert("RGB"); im.thumbnail((1400, 1400))
        safe = re.sub(r"[^a-z0-9]+", "-", c["id"].lower())[:40]
        dest = os.path.join(C.INBOX, f"{safe}.jpg")
        im.save(dest, quality=88, optimize=True)
        os.remove(tmp)
        dh = C.dhash(im)
        hashes[f"{dest}:{os.path.getsize(dest)}"] = {"sha": C.sha256_file(dest), "dh": dh}
        pending.append({**c, "file": os.path.relpath(dest, C.ROOT), "w": im.size[0], "h": im.size[1],
                        "dh": dh, "fetched_at": datetime.date.today().isoformat(),
                        "flags": c["flags"] + ["awaiting review"]})
        state["seen"].append(c["id"])
        added += 1

    C.save_json(C.PENDING, pending)
    C.save_json(C.STATE, state)
    C.save_json(os.path.join(C.CRAWLER, "hashes.json"), hashes)
    C.log(f"done: {added} staged in crawler/inbox | review with: python3 review.py")


if __name__ == "__main__":
    main()
