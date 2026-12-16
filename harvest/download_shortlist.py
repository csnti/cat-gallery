#!/usr/bin/env python3
"""Download a shortlist of candidates and build numbered contact sheets.

Usage:
    python3 harvest/download_shortlist.py harvest/shortlist.json
"""
import concurrent.futures as cf
import io
import json
import sys
import time
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "harvest" / "downloads"
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def font(size):
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except Exception:
        return ImageFont.load_default()


def download_one(session, item):
    idx = item["_n"]
    urls = [u for u in (item.get("url"), item.get("url_fallback"),
                        item.get("url_large")) if u]
    dest = OUT / f"{idx:03d}_{item['id'].replace(':', '_').replace('/', '_')[:60]}.jpg"
    if dest.exists():
        try:
            im = Image.open(dest)
            im.load()
            item["local_file"] = str(dest.relative_to(ROOT))
            item["_size"] = im.size
            return item
        except Exception:
            dest.unlink(missing_ok=True)
    for url in urls:
        for attempt in range(2):
            try:
                r = session.get(url, timeout=70)
                if r.status_code != 200 or len(r.content) < 8000:
                    raise RuntimeError(f"HTTP {r.status_code} {len(r.content)}")
                im = Image.open(io.BytesIO(r.content))
                im.load()
                im = ImageOps.exif_transpose(im).convert("RGB")
                if min(im.size) < 600:
                    raise RuntimeError(f"too small {im.size}")
                im.save(dest, "JPEG", quality=95)
                item["local_file"] = str(dest.relative_to(ROOT))
                item["_size"] = im.size
                return item
            except Exception as e:
                item["_error"] = str(e)
                time.sleep(0.6)
    return item


def make_sheets(items, per_sheet=20, cols=5, cell_w=300, cell_h=250):
    sheets = []
    f_small = font(13)
    f_tiny = font(11)
    for start in range(0, len(items), per_sheet):
        chunk = items[start:start + per_sheet]
        rows = (len(chunk) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), (18, 24, 32))
        draw = ImageDraw.Draw(sheet)
        for j, it in enumerate(chunk):
            x = (j % cols) * cell_w
            y = (j // cols) * cell_h
            try:
                im = Image.open(ROOT / it["local_file"])
                im.thumbnail((cell_w - 14, 175), Image.LANCZOS)
                ox = x + (cell_w - im.width) // 2
                oy = y + 8 + (175 - im.height) // 2
                sheet.paste(im, (ox, oy))
            except Exception as e:
                draw.text((x + 8, y + 60), "missing", fill=(255, 120, 120), font=f_small)
            badge = "NC" if not it.get("commercial_ok") else "OK"
            line1 = f"#{it['_n']:03d}  ♥{it.get('faves', 0)}  {badge}  {it.get('license', '')[:16]}"
            line2 = f"{it.get('source', '')} · {it.get('tier', '')} · {it.get('credit', '')[:26]}"
            line3 = (it.get("title") or "")[:44]
            draw.text((x + 8, y + 188), line1, fill=(230, 237, 243), font=f_small)
            draw.text((x + 8, y + 205), line2, fill=(147, 161, 177), font=f_tiny)
            draw.text((x + 8, y + 221), line3, fill=(147, 161, 177), font=f_tiny)
            draw.rectangle([x, y, x + cell_w - 1, y + cell_h - 1], outline=(36, 48, 64))
        path = ROOT / "harvest" / f"contact_{start // per_sheet + 1:02d}.jpg"
        sheet.save(path, quality=88)
        sheets.append(str(path))
    return sheets


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "harvest" / "shortlist.json"
    items = json.loads(src.read_text())
    for n, it in enumerate(items, 1):
        it["_n"] = n
    OUT.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": UA})
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        items = list(ex.map(lambda it: download_one(session, it), items))
    ok = [it for it in items if it.get("local_file")]
    for it in ok:
        it.pop("_error", None)
    bad = [it for it in items if not it.get("local_file")]
    (ROOT / "harvest" / "shortlist_downloaded.json").write_text(
        json.dumps(ok, indent=1, ensure_ascii=False))
    sheets = make_sheets(ok)
    print(f"downloaded {len(ok)} / {len(items)}")
    if bad:
        print("failed:")
        for it in bad[:20]:
            print(f"  #{it['_n']:03d} {it['id']} {it.get('_error', '')}")
    print("contact sheets:")
    for s in sheets:
        print(" ", s)


if __name__ == "__main__":
    main()
