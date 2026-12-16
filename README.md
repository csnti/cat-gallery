# Cat gallery — *Felis catus*

A static photo gallery of 40 domestic cats, selected by source favorites from
Flickr and iNaturalist. The layout and review workflow are self-contained in
this repository.

- **Live site:** https://csnti.net/cat-gallery/index.html
- **Published site:** `docs/` (GitHub Pages: `main` / `docs`)
- **Review queue:** candidates are staged in `crawler/inbox/` and never published
  until you explicitly run `crawler/publish.py`

## Quick start

```bash
cd ~/cat-gallery
./serve.sh                 # http://localhost:8765/
python3 crawler/crawl.py   # find new candidate photos
python3 crawler/review.py  # local review UI: http://127.0.0.1:8767/
python3 crawler/publish.py --dry-run
python3 crawler/publish.py
```

## Layout

```text
cat-gallery/
├── docs/                  published site (GitHub Pages /docs)
│   ├── index.html
│   ├── catalog.json/.js
│   ├── images/            approved photos, max 1400 px
│   ├── attribution.json   TASL credit + licence + source favorites
│   ├── CREDITS.md
│   ├── README.md
│   └── .nojekyll
├── crawler/               crawler, review UI, publish script
├── harvest/               initial harvest + selection scripts
├── site_template.html     front-end template
├── build_initial.py       rebuild docs/catalog.* and attribution from selection
├── make_index.py          regenerate docs/index.html from the template
├── serve.sh
└── LICENSE                MIT for the code (photos keep their own licences)
```

## How the initial 40 were selected

1. `harvest/harvest_inat.py` — top *Felis catus* observations by `faves_count`.
2. `harvest/harvest_flickr.py` — Flickr search results with non-ND licences;
   favorite count read from each photo page.
3. `harvest/make_shortlist.py` — merge, rank, cap at 2 per photographer, add
   category/licence diversity.
4. `harvest/download_shortlist.py` — download and make contact sheets.
5. `harvest/select_final.py` — final 40: favorites-first with a 4-per-photographer
   cap, so no single account dominates the set.
6. `harvest/vision_filter.py` / `harvest/vlm_caption.py` — CLIP plus local
   SmolVLM/Qwen2.5-VL checks screen the shortlist for non-cat images, statues,
   drawings, toys and dead animals.
7. `build_initial.py` — resize, write the catalogue and attribution files.

The published set is favorites-ranked and licence-checked, then screened with a
local vision model. Three initial picks were removed after that screen: a
roadkill cat in Sonoma County, a photo of statues on a bench, and a dog in a
bamboo forest that iNaturalist users had identified as a domestic cat. They
were replaced with the next eligible favorites that the vision screen accepted.
The contact sheets in `harvest/` are still the best way to eyeball the result.

## Licences

The initial set mixes CC0 / public domain, CC BY, CC BY-SA, and
CC BY-NC / CC BY-NC-SA. No NoDerivatives or all-rights-reserved images are
included. Non-commercial images are marked **NC** in the grid and in the
lightbox, and are flagged in `attribution.json`. Each photo remains under its
own licence; see `docs/CREDITS.md`.
