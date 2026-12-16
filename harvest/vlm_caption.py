#!/usr/bin/env python3
"""Caption images with a small local VLM (SmolVLM-500M via llama.cpp).

Usage:
    /home/chris/.venvs/catvision/bin/python harvest/vlm_caption.py [paths...]

If no paths are given, captions the 40 published images.  Results are saved to
harvest/vlm_captions.json (merged with any existing captions).
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLI = Path("/home/chris/.local/llama/llama-b13304/llama-mtmd-cli")
MODEL = ROOT / "harvest" / "vlm" / "SmolVLM-500M-Instruct-Q8_0.gguf"
MMPROJ = ROOT / "harvest" / "vlm" / "mmproj-SmolVLM-500M-Instruct-Q8_0.gguf"
OUT = ROOT / "harvest" / "vlm_captions.json"
PROMPT = "Describe the main subject of this image in one sentence."
LOG = re.compile(r"^\d+\.\d+\.\d+ [IWEW] ")


def clean(text):
    lines = [ln for ln in text.splitlines() if ln.strip() and not LOG.match(ln)]
    return " ".join(lines).strip()


def caption(path):
    cmd = [str(CLI), "-m", str(MODEL), "--mmproj", str(MMPROJ),
           "--image", str(path), "-p", PROMPT, "-n", "64", "--temp", "0", "-t", "4"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    except subprocess.TimeoutExpired:
        return "TIMEOUT"
    return clean(r.stdout) or clean(r.stderr)[-300:]


def main():
    if len(sys.argv) > 1:
        paths = [Path(p) for p in sys.argv[1:]]
    else:
        cat = json.loads((ROOT / "docs" / "catalog.json").read_text())
        paths = [ROOT / "docs" / x["file"] for x in cat]
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    for i, p in enumerate(paths, 1):
        key = str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)
        if key in old:
            print(f"[{i}/{len(paths)}] cached {key}", flush=True)
            continue
        old[key] = caption(p)
        print(f"[{i}/{len(paths)}] {key}: {old[key][:120]}", flush=True)
        OUT.write_text(json.dumps(old, indent=1, ensure_ascii=False))
    print(f"wrote {OUT} ({len(old)} captions)")


if __name__ == "__main__":
    main()
