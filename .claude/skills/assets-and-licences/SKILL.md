---
name: assets-and-licences
description: Fetch stock footage, logos, memes, product videos and music with the right records. Use whenever third-party material enters a Short.
---

# Assets and licences (TD-12)

- Stock: `assets/providers.py` (Wikimedia Commons, archive.org, YouTube CC BY through yt-dlp; Pexels and Pixabay when `PEXELS_API_KEY` / `PIXABAY_API_KEY` exist). Every clip is stored in the shared library (`assets/library.py`, SQLite FTS5, `library/assets/`, git-ignored) with provider, source page, creator and licence. A credit is not a licence: only clips whose licence the source states are taken.
- A vision check (`assets/recognise.py`, route `asset_check`) rejects clips that are off-topic, carry text or watermarks. A person's correction (`Library.set_manual`) is never overwritten by recognition.
- On-screen credit: the `mesc_credit` pill shows source and creator while third-party material is visible (`Resolved.credit`).
- Memes and product videos of others: `assets/fetch.py` (yt-dlp as a Python module, creator and licence recorded).
- Music: only the curated YungBrooke set (owner states permission, recorded) or user uploads (`audio/music_library.py`). The synthesized bed is the fallback only. Never commit audio or video files.
