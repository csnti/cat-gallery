#!/usr/bin/env python3
"""Write the cat gallery front end (docs/index.html) from site_template.html."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
html = (ROOT / "site_template.html").read_text(encoding="utf-8")
(ROOT / "docs" / "index.html").write_text(html, encoding="utf-8")
print("wrote docs/index.html", len(html), "bytes")
