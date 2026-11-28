# Rendering

How a director plan becomes a finished 1080 x 1920 Short. Code: `director/execute.py`, `render/`, `graphics/overlay.py`, `orchestrator.py`, `director/scene.py`.

## Layers

1. **Picture track** (ffmpeg). Every shot is rendered alone by `render/shots.py` into `shots/<kind>_<hash>.mp4`: a face-aware 9:16 crop of the recording (OpenCV Haar finds the speaker once, `render/face.py`), a still card (the MESC grid ground of `render/background.py` with the picture and a glow behind it), or a video clip scaled and cropped to cover. The camera move (push in, pull out, punch, drift) is a per-frame scale and crop. Grading (`speaker`, `footage`) is part of the shot filter: light denoise, contrast and colour, light sharpening. The cache key is the whole shot description plus the source file's size and time, so only changed shots render again.
2. **Joined with transitions** (`render/assemble.py`). `join` chains hard cuts (concat) and ffmpeg `xfade` transitions (whip, zoom, flash, pixelize, iris, slice, blur, wipe, fade, dip, radial, squeeze). A transition of length d lies in the last d seconds of the previous shot; the new shot is rendered d longer at its start, so **cut positions never move** and words, captions and sound effects stay in sync. Speaker shots are split where the recording jumps (removed pauses), so lip sync holds.
3. **Graphics layer** (HyperFrames, one render). All graphics, captions, retailer logos and credit pills of a Short are skins (`graphics/skins/*.js`) placed in one transparent composition (`graphics/overlay.py`): each cue has its own kit copy, its own sub-timeline at its start time and is hidden outside its window. Output is a WebM with alpha, laid over the picture by ffmpeg (`libvpx-vp9` decodes the alpha). The file is cached by the digest of its cues.
4. **Sound** (`audio/mix.py`). Enhanced voice, music bed (curated track from its start point, faded), sound effects at transitions and entrances, footage sound for a payoff; speech ducks the music (sidechain), then loudness normalisation to -14 LUFS and a limiter.
5. **Final**: overlay and sound on the picture, H.264 CRF 17, AAC 192 k, 29.97 fps (the frame rate of the supplied recordings; `RenderSettings.fps`).

## Job graph, cache and recovery

`render_plan` builds a graph for `orchestrator.py`: one job per shot, the graphics layer and the soundtrack run **in parallel**, then `join`, then `final`. Job ids contain the content digest. State is written to `<work>/jobs.json` after every change: a repeated run (or one resumed after a crash) skips jobs whose result still exists, runs interrupted ones again and marks dependents of a failed job `blocked`. `Orchestrator.cancel()` stops pending jobs. Failed shots retry once.

## Preview tiers and scene-level rendering (`director/scene.py`)

| Tier | What | Cost |
|---|---|---|
| `stills` | one frame per shot as a contact sheet, no video render | seconds |
| scene | `render_scene(plan, ctx, shot_id, out)`: one shot with its graphics and captions, no sound | about 15 s (graphics layer at draft quality) |
| `proxy` | `make_proxy`: the finished Short at 540 x 960, low bitrate | seconds after a full render |
| final | the full graph | 2 to 5 minutes on this machine |

`source_proxy` makes an edit-friendly H.264 copy of a recording with a short GOP (the originals are never touched).

## Limits

- The graphics layer renders every frame in headless Chrome without GPU (about 0.2 s per frame with 8 workers); it is the longest step. Static frames are not de-duplicated because the fx skins use canvas.
- The proxy tier is derived from a final render; there is no separate fast path for graphics yet.
- Frame rate follows the recording only in `RenderSettings`; the overlay renders at 30 fps and ffmpeg conforms it.
