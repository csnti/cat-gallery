#!/usr/bin/env python3
"""Publish approved catalog changes to GitHub Pages.

This is the ONLY script that pushes anything. Run it after reviewing candidates
in review.py. It commits docs/ and pushes, which triggers the Pages rebuild.

    python3 publish.py --dry-run    # show what would be committed
    python3 publish.py              # commit + push
    python3 publish.py -m "msg"
"""
import argparse, os, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C


def git(*args, check=True):
    r = subprocess.run(["git", *args], cwd=C.ROOT, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if check and r.returncode:
        raise SystemExit(f"git {' '.join(args)} failed:\n{r.stdout}")
    return r.stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("-m", "--message")
    args = ap.parse_args()

    cat = C.load_catalog()
    status = git("status", "--porcelain", "docs")
    if not status:
        print(f"Nothing to publish. Catalog has {len(cat)} photos; working tree clean.")
        return

    print(f"Catalog: {len(cat)} approved photos")
    print("Changes to publish:")
    print(status)
    if args.dry_run:
        print("\n(dry run — nothing committed or pushed)")
        return

    msg = args.message or f"Add approved domestic cat photos ({len(cat)} total)"
    git("add", "docs")
    git("commit", "-m", msg)
    print("committed:", git("rev-parse", "--short", "HEAD"))
    try:
        print(git("push"))
    except SystemExit:
        print("\nPush failed (auth/network). Changes are committed locally; "
              "run `git push` from the repo root when ready.")
        raise
    print("\nPushed. GitHub Pages rebuilds in ~30-60 s:")
    print("  https://csnti.github.io/cat-gallery/")


if __name__ == "__main__":
    main()
