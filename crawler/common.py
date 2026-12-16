"""Shared helpers for the cat-gallery crawler + review tool.

Layout (everything relative to the project root):
    docs/                 the live site (git repo, GitHub Pages root)
      catalog.json        live catalog (approved images only)
      catalog.js          same data as window.CATALOG (no fetch, works on file://)
      images/             approved images
    crawler/
      inbox/              candidates waiting for review (never published)
      inbox/pending.json  metadata for those candidates
      rejected/           rejected files (kept as a paper trail)
      state.json          seen / rejected ids so we don't re-fetch them
"""
import hashlib, json, os, re, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "docs")
CRAWLER = os.path.join(ROOT, "crawler")
INBOX = os.path.join(CRAWLER, "inbox")
REJECTED = os.path.join(CRAWLER, "rejected")
STATE = os.path.join(CRAWLER, "state.json")
PENDING = os.path.join(INBOX, "pending.json")

ALLOWED_NC = {  # licences we accept, with a non-commercial flag
    "cc0": False, "cc-by": False, "cc-by-sa": False,
    "cc-by-nc": True, "cc-by-nc-sa": True,
}
SUSPICIOUS = re.compile(
    r"\b(?:drawing|painting|illustration|sketch|cartoon|toy|statue|sculpture|"
    r"museum|zoo|captive|dead|injured|sick|logo|poster|screenshot|hand|person)\b", re.I)
TREE_WORDS = re.compile(r"climb|tree|branch|fence|roof|wall|garden|outdoor", re.I)
KITTEN_WORDS = re.compile(r"\bkitten|kittens|cub\b", re.I)
SLEEP_WORDS = re.compile(r"\bsleep|sleeping|nap|loaf|resting|yawn\b", re.I)
PLAY_WORDS = re.compile(r"\bplay|playing|hunt|hunting|pounce|stalk|chase|ambush\b", re.I)


def ensure_dirs():
    for d in (INBOX, REJECTED):
        os.makedirs(d, exist_ok=True)


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def license_url(lic):
    """Canonical Creative Commons URL for a licence string like 'CC BY-NC-SA 2.0'."""
    s = (lic or "").lower()
    if "cc0" in s:
        return "https://creativecommons.org/publicdomain/zero/1.0/"
    if "public domain" in s:
        return "https://creativecommons.org/publicdomain/mark/1.0/"
    m = re.search(r"cc\s+by((?:-[a-z]+)*)\s*([0-9.]+)?", s)
    if m:
        return f"https://creativecommons.org/licenses/by{m.group(1)}/{m.group(2) or '4.0'}/"
    return ""


def slugify(s, n=34):
    s = re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")
    return s[:n] or "photo"


def classify(text):
    s = text or ""
    if KITTEN_WORDS.search(s):
        return "kitten"
    if SLEEP_WORDS.search(s):
        return "sleep"
    if PLAY_WORDS.search(s):
        return "play"
    if TREE_WORDS.search(s):
        return "tree"
    return "portrait"


def suspicion(text):
    hits = sorted({m.lower() for m in SUSPICIOUS.findall(text or "")})
    return [f"check: {h}" for h in hits]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def dhash(img):
    """64-bit difference hash; cheap near-duplicate detector."""
    from PIL import Image
    g = img.convert("L").resize((9, 8), Image.LANCZOS)
    px = list(g.getdata())
    bits = 0
    for row in range(8):
        for col in range(8):
            left = px[row * 9 + col]
            right = px[row * 9 + col + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return bits


def hamming(a, b):
    return bin(a ^ b).count("1")


def load_catalog():
    return load_json(os.path.join(DIST, "catalog.json"), [])


def save_catalog(cat):
    save_json(os.path.join(DIST, "catalog.json"), cat)


def write_derived():
    """Regenerate catalog.js, attribution.json and CREDITS.md from catalog.json."""
    cat = load_catalog()
    js = "window.CATALOG = " + json.dumps(cat, indent=1, ensure_ascii=False) + ";\n"
    with open(os.path.join(DIST, "catalog.js"), "w", encoding="utf-8") as f:
        f.write(js)
    att = []
    for i, m in enumerate(cat, 1):
        credit = re.sub(r",?\s*\((?:CC|cc)[^)]*\)", "", m.get("credit", ""))
        credit = re.sub(r"\s*some rights reserved\s*", "", credit).strip(" ,")
        att.append({"n": i, "file": m["file"], "title": m["title"], "creator": credit,
                    "license": m["license"], "license_url": m.get("license_url", ""),
                    "source": m["source"], "source_page": m["page"],
                    "source_favorites": m.get("faves", 0),
                    "modified": "resized to max 1400 px and re-encoded",
                    "attribution": f'"{m["title"]}" by {credit} — {m["license"]} — {m["page"]}',
                    "commercial_ok": "NC" not in m["license"],
                    "share_alike": "SA" in m["license"]})
    save_json(os.path.join(DIST, "attribution.json"), att)
    lines = ["# Credits — cat gallery", "",
             "Every image is used under the licence shown below; files were resized",
             "to max 1400 px and re-encoded. Source favorites are from harvest time.", ""]
    for a in att:
        lines += [f"{a['n']:02d}. {a['attribution']}",
                  f"    licence: {a['license']} {a['license_url']}",
                  f"    source favorites: {a['source_favorites']} ({a['source']})",
                  f"    commercial use: {'yes' if a['commercial_ok'] else 'NO'} | "
                  f"share-alike: {'yes' if a['share_alike'] else 'no'} | modified: {a['modified']}",
                  ""]
    with open(os.path.join(DIST, "CREDITS.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def next_index(cat):
    return len(cat) + 1


def log(msg):
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)
