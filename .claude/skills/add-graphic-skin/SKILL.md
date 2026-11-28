---
name: add-graphic-skin
description: Add or change a motion graphic (a skin) in the MESC look and put it in the catalogue. Use when a new graphic type, animation or style is needed.
---

# Skins

A skin is a JS file `graphics/skins/<name>.js` that defines `SKINS.<name> = (P, K, tl) => {...}` (ported from media-house). `P.content` carries the parameters, `P.colors`, `P.fonts`, `P.duration`; `K` has helpers (`div`, `svg`, `font`, `rng`); `tl` is a paused GSAP timeline starting at 0.

- Look: dark blue grid ground (drawn by the base layer), white bold italic type with glow (Anton), yellow `#FFD500` for prices and key words, red `#E10613` marks, white arrows. Existing MESC skins start with `mesc_`.
- Deterministic: no `Math.random` (use `K.rng(P.seed)`), no clocks. Hidden before and after its window (the overlay does that).
- Register it in `graphics/catalogue.py` with example parameters and parameter descriptions; run `scripts_dev/catalogue_preview.py out_dir` and LOOK at the sheet.
- Do not copy Windows fonts into the repo; Anton, Bangers and Poppins (OFL) are in `graphics/fonts/`.
- Test: `tests/test_catalogue.py` checks every entry points to an existing skin.
