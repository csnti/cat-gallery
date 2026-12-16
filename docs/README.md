# Cat (*Felis catus*) — photo gallery

**Live site:** https://csnti.github.io/cat-gallery/

40 real cat photographs, selected by source favorites from
Flickr and iNaturalist. The gallery keeps the same review-friendly structure as
the original gallery project: candidates are staged locally, reviewed, and only
then published.

## Features

- Favorites-first grid with top favorites / newest / curated sorting
- Filter chips for portrait, kitten, in a tree/climbing, sleeping/loafing, play/hunt
- Search across titles, captions, photographers, sources and review flags
- Lightbox with photographer, caption, licence, source link, dimensions and source favorites
- Keyboard: `←` `→` navigate, `Esc` close, `f` favorite, `/` search
- Favorites stored in `localStorage` (per browser, no accounts or tracking)

## Files

- `index.html` — self-contained gallery (no CDNs, works offline)
- `catalog.json` / `catalog.js` — approved photos (source of truth)
- `images/` — approved photos, max 1400 px
- `attribution.json` — per-image TASL credit, licence, source and favorites
- `CREDITS.md` — the same, human-readable

## Licences

22 of 40 photos carry a non-commercial licence and are flagged in
the catalogue and lightbox. No NoDerivatives or all-rights-reserved photos are
included. The code may be licensed separately (MIT) if desired; the photos
remain under their own licences.

## Notes

- Hosted with GitHub Pages (branch `main`, `/docs` folder).
- Source favorites were read from Flickr photo pages and iNaturalist
  observation `faves_count`.
- Images were screened with local vision models (CLIP + SmolVLM/Qwen2.5-VL) for
  statues, drawings, toys, other animals and dead cats; rejected frames were not
  published.
- Wikimedia Commons has no public favorites count, so this initial set is
  Flickr + iNaturalist only.
