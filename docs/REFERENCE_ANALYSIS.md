# Reference Analysis (persistent, update as examples are added)

Method so far: frames sampled at 1 per second and viewed as contact sheets, ffmpeg scene-cut detection (threshold 0.25), ffmpeg EBU R128 loudness, YouTube metadata. Timestamps are therefore accurate to about one second. References were downloaded at 608 x 1080 into `references/` (git-ignored, personal analysis only).

**Not yet done:** speech transcript, sound-effect and music identification (only loudness measured), exact typeface identification, animation easing and timing at frame level. Those need the transcription benchmark (backlog item 5) and a higher-resolution pass.

## Sources

| ID | Reference (target look) | Raw footage supplied by the user | Result |
|---|---|---|---|
| A | `3K9jKZyMYgg` PyroNord, "Lautester Singelshot Deutschland / Gaoo Hammer F2", 26.0 s, 24 fps, 21k views | `Downloads/shorts/lautester-single-shot-short.MP4`, 87.2 s | 26 s from 87 s |
| B | `fCI85TZlyWE` PyroNord, "F1 Jugendfeuerwerk bei Aldi Süd 2026", 17.7 s, 30 fps, 31k views | `Downloads/shorts/f1-feuerwerk-aldi-short.MP4`, 52.0 s | 18 s from 52 s |

Both raw files are the same kind: 1920 x 1080, HEVC, 29.97 fps, stereo AAC, loudness about -11.8 LUFS (LRA about 8.8 LU, peak about -0.4 dBFS). A single young speaker in a grey hoodie sits centred in a dark room with a blue star-cloud projector and warm lamp light. Gestures are frequent. The raw files are talking-head only.

## Key finding: the references are not talking-head videos

The finished Shorts **never show the speaker**. The raw footage supplies the **voice**; the picture is a designed sequence of cut-out assets on a textured background. Pyro Studio therefore needs an "audio-led, asset-led" editing mode as its core, with the talking head as an optional layer, not the default.

The Hammer reference (A) ends with real firework footage of the product being fired (daytime forest launch, then night burst). That footage is **not** in the supplied raw files. It must come from the user, or the Short has no payoff shot.

## Short A: Gaoo Hammer F2 (26 s)

Scene cuts at about 1.2, 1.5, 1.6, 2.9, 3.3, 4.0, 5.3, 7.4, 9.3, 16.4, 19.1 s. Roughly 12 visual changes in the first 9 s.

| Time (s) | What is on screen | Technique |
|---|---|---|
| 0 | Minecraft villager holding the product on a sand-coloured paper texture | meme hook, product held by a character; instant, no fade-in |
| 1 | pixel explosion behind a map of Germany | "Deutschland" keyword illustration |
| 2 | Roll Safe "thinking" meme | reaction meme on the argument beat |
| 3 | Passierschein A38 form with a large red X | bureaucracy joke ("no licence needed"), red cross overlay |
| 4-5 | product box plus single tube, slight reposition | product reveal, small move between cuts |
| 6 | "F2" in large red gothic type with the product range around the tube | category call-out |
| 7 | partial dark shop UI screenshot with "Vergleichen +" | price or spec source shown as evidence |
| 8 | real vertical photo/video of the product with sparks | proof footage inset |
| 9 | product cut-out on the paper background | clean product isolation |
| 10-13 | "30-mm-Kaliber", then "25 g NEM" added below, in the same gothic hand font, product stays | specification text stacks line by line, no panel or box |
| 14 | four tubes fanned | quantity or pack idea |
| 15 | "16 €" in yellow hand lettering at top | price reveal |
| 16-25 | real footage: daylight forest launch, then night bursts | payoff shot, audio peak (this is where the loud bang is) |

Audio: integrated -17.0 LUFS, loudness range 5.2 LU, **true peak +0.5 dBFS (clipped)**. The reference is loud and slightly clipped; Pyro Studio should target a clean level instead of copying this.

## Short B: Aldi F1 Jugendfeuerwerk (17.7 s)

Scene cuts at about 5.3, 8.9, 13.2, 16.6 s: one block per product, about 3.6 to 4.3 s each.

| Time (s) | What is on screen | Technique |
|---|---|---|
| 0-1 | calendar page "Dezember 3", blurred, scaling in | date hook, motion-blur entrance, glossy icon |
| 2-4 | Aldi flyer "ab Do. 3.12." with the Aldi Süd logo sticker | source proof: the real flyer, logo stuck on the corner |
| 5-6 | pink glowing label "Pyro-Superstars", product image fades in small then grows | label first, product second |
| 7-8 | same product, price "8,99€" in green glow at the bottom | price as a coloured glow, bottom third |
| 9-12 | "Pyro Kiste", product on a blue panel with a "165 Einzelteile" yellow tag, "4,99€" | tag on product, price repeated each block |
| 13-16 | "Dicke Brummer XXL", product, "1,99€" | same template, third product |
| 17 | two-person "?" icon | question-style CTA / comment prompt at the end |

Audio: integrated -18.6 LUFS, loudness range 0.7 LU (voice heavily compressed, almost no dynamics), true peak -2.0 dBFS.

## General techniques (reusable)

1. **Asset-led editing.** The talking head becomes a voice track; pictures carry the story.
2. **Fast opening.** About 1 to 2 visual changes per second in the first 9 s (A), slower repeating blocks later (B).
3. **One template per item.** Label (coloured glow), cut-out product, price (colour-coded glow), optional tag. Repeats for each product so viewers learn the pattern.
4. **Textured, quiet backgrounds** (sand paper, crumpled white paper) so cut-outs and text carry the contrast.
5. **Proof assets.** Flyer, shop screenshot, real product photo; logo stickers placed on the corner.
6. **Memes and icons as punctuation** on the argument beat (Roll Safe, Minecraft villager, A38 form, question icon).
7. **Text as lines that stack**, not boxed captions. Numbers and prices get colour and glow.
8. **Payoff last** (A): the actual bang footage after the explanation.
9. **No captions** seen in either Short; the text on screen is graphics, not subtitles.
10. **Date and price as hooks** (B).

## Creator-specific identity (do not copy)

- Exact gothic hand font and the red "F2" treatment.
- PyroNord's footage, channel branding and call-to-action wording.
- Exact asset choices, layouts and the specific memes in the same sequence.
- Third-party marks: Aldi logo and flyer, Weco, Minecraft, the Roll Safe image, the A38 form image. These belong to others; see the licensing note below.

## Assets used, and what else would help

Used in A and B: sand and paper textures; product cut-outs on transparent background; product box and single-tube variants; Germany map with pixel explosion; reaction memes; a Minecraft character; an official-looking form with a red X; shop screenshot; real product photos; retailer flyer and logo; calendar icon; glowing label styles (pink and green); price tags; a question-mark people icon; real firing footage.

Useful additions (not seen here):

- Safety and legal pictograms (category F1, F2, minimum age, safe distance).
- Size comparisons (hand, can, coin) and a shot-count counter.
- Slow-motion and freeze-frame inserts of the burst, with a spark or glow overlay.
- Sound meter or "dB" gauge for the loudness claims.
- Price-per-shot comparison bar and ranking list.
- Shop and retailer logo bar, rating stars, "Top 3" number badges.
- Particle, ember and smoke overlays; light leaks; film grain on paper textures.
- Arrow, circle and underline hand-drawn call-outs.
- Chapter title cards and a branded end card.

## Licensing note for assets

Fetching these assets from the internet is possible, but the status differs: textures and icons can come from CC0 or licensed libraries; meme images, retailer logos, flyers, and manufacturer product photos are third-party material. For a published video the creator, not the software, takes the risk. Pyro Studio therefore stores `origin`, `license`, `source_url` and `retrieved_at` for every asset (see `PROJECT_SCHEMA.md`) and flags any asset without a clear licence in the quality report.
