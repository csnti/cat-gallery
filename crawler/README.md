# Crawler + review queue

A lightweight, 24/7 background job that looks for **new** domestic cat photos and stages
them for your approval. It never publishes or pushes anything by itself.

```
crawler/
├── crawl.py             fetch new candidates -> crawler/inbox/  (systemd timer runs this)
├── review.py            local review UI at http://127.0.0.1:8767/  (approve / reject)
├── publish.py           the ONLY thing that commits + pushes to GitHub Pages
├── common.py            shared paths, licence allowlist, dhash duplicate detection
├── inbox/               candidates awaiting review (pending.json + JPEGs)
├── rejected/            rejected files (kept as a record)
├── state.json           ids already fetched / rejected, so nothing comes back
├── hashes.json          SHA-256 + 64-bit dHash of approved images (near-dup detection)
└── crawl.log            output from the systemd runs
```

## Daily flow

```bash
# 1. see what the timer found
cd ~/cat-gallery
python3 crawler/review.py --list

# 2. review with images, captions, licence and flags
python3 crawler/review.py            # http://127.0.0.1:8767/ (localhost only)

# 3. when you are happy with the approved set
python3 crawler/publish.py --dry-run # show the git diff
python3 crawler/publish.py           # commit + push -> Pages rebuilds
```

Review from a terminal instead of the browser:

```bash
python3 crawler/review.py --approve 'inat:774595144' --tier tree
python3 crawler/review.py --reject  'commons:File:Example.jpg'
```

Approving:
- re-encodes to max 1400 px JPEG q88,
- writes `docs/images/NN_<tier>_<slug>.jpg`,
- appends the entry to `docs/catalog.json`,
- regenerates `catalog.js`, `attribution.json`, `CREDITS.md`.

Nothing is pushed until you run `publish.py`.

## The background timer

Installed as a **systemd user** timer (no root, no cron):

```bash
systemctl --user list-timers cat-crawler.timer
systemctl --user status cat-crawler.service
journalctl --user -u cat-crawler.service -n 50
tail -f ~/cat-gallery/crawler/crawl.log

systemctl --user start cat-crawler.service   # run now
systemctl --user disable --now cat-crawler.timer
```

- Runs **every 6 hours** (`OnBootSec=5min`, `OnUnitActiveSec=6h`, ±10 min jitter).
- User lingering is enabled, so it runs while you are logged out and after reboot.
- Low impact: `Nice=10`, idle I/O class, `CPUQuota=25%`, `MemoryMax=512M`.
- Typical run: a handful of API requests and 0–8 downloads (~1–2 MB), a few seconds.
- `--limit 8` per run keeps the queue manageable; adjust in the service unit.

## Sources and filters

| Source | Auth | Notes |
|---|---|---|
| iNaturalist | none | research-grade taxon 118552, photos created in the last 120 days |
| Wikimedia Commons | none | `Category:Felis catus`, 1400 px thumbnails |
| Flickr | `FLICKR_API_KEY` env var | skipped automatically when unset |

Accepted licences: CC0, public domain, CC BY, CC BY-SA, CC BY-NC, CC BY-NC-SA.
Anything with NoDerivatives is rejected. NC images are published but carry a
`non-commercial licence` flag and `commercial_ok: false` in `attribution.json`.

Automatic filters: JPEG/PNG only, ≥600 px on the short side, deduplicated by
SHA-256 and a 64-bit dHash (Hamming distance ≤ 5), `< 1800` catalog entries.

Caption keywords such as *recipe, cooked, museum, specimen, illustration, captive,
aquarium, hand, logo* add a `check: …` flag so you know to look carefully. The crawler
has no vision model, so **your review is the real filter**.

## Files it writes

- `docs/` is the git repo that GitHub Pages serves. Approved photos only.
- `crawler/inbox/pending.json` — queue metadata (not published).
- `crawler/state.json`, `crawler/hashes.json` — dedupe history; safe to keep in git
  if you version the crawler, but they are not part of the website.
