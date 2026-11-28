"""Transparent graphics layer of a Short: many media-house skins in ONE HyperFrames render.

Ported from media-house `motion_graphics_engine` (skin_composer): a skin is a JS function
`(P, K, tl)` drawing on a stage. Each cue gets its own container, its own copy of the kits (so
the kits' `P` resolves to that cue's parameters), and its own sub-timeline placed at the cue's
start. A cue is hidden outside its window. Output is a WebM with alpha that ffmpeg lays over the
picture. Same cues give byte-identical HTML, so the render is cached by digest.
"""

import hashlib
import json
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SKIN_DIR = HERE / "skins"
FONT_DIR = HERE / "fonts"
W, H, FPS = 1080, 1920, 30
SHARED = {"kit", "scene_kit", "fx_kit"}

# Colours and faces of the MESC look (media-house skins.py defaults plus its channel palette).
COLORS = {
    "red": "#E10613",
    "yellow": "#FFD500",
    "black": "#05060A",
    "white": "#FFFFFF",
    "fire": "#FF7A1A",
    "charcoal": "#10131C",
}
FONTS = {
    "display": "bangers",
    "heavy": "anton",
    "body": "poppins-x",
    "text": "poppins-b",
    "regular": "poppins",
}
FONT_FILES = {
    "bangers": ("Bangers-Regular.ttf", 400),
    "anton": ("Anton-Regular.ttf", 400),
    "poppins-x": ("Poppins-ExtraBold.ttf", 800),
    "poppins-b": ("Poppins-Bold.ttf", 700),
    "poppins": ("Poppins-Regular.ttf", 400),
}

# Zones (left, top, width, height) a part draws in on the 1080 x 1920 canvas, by stage.
ZONES = {
    "full": (0, 0, W, H),
    "side": (40, 480, 1000, 900),
    "band": (40, 1120, 1000, 420),
    "price": (60, 840, 960, 460),
    "o": (0, 0, W, H),
}


@dataclass(frozen=True)
class SkinCue:
    id: str
    skin: str
    start_s: float
    duration_s: float
    content: dict[str, Any] = field(default_factory=dict)  # P.content (top-level skins)
    scene: dict[str, Any] = field(default_factory=dict)  # P.content.scene (sc_* parts)
    stage: str = "full"
    images: tuple[str, ...] = ()  # local image paths, drawn in order
    impact: float = 0.3
    full: bool = False
    extra: dict[str, Any] = field(default_factory=dict)  # top-level P additions (e.g. side)


def known_skins() -> set[str]:
    return {p.stem for p in SKIN_DIR.glob("*.js") if p.stem not in SHARED}


def _seed(cue_id: str) -> int:
    return int(hashlib.sha256(cue_id.encode()).hexdigest()[:8], 16)


def _params(cue: SkinCue, images: list[str]) -> dict[str, Any]:
    left, top, width, height = ZONES.get(cue.stage, ZONES["full"])
    content = {
        "headline": "", "body": [], "highlight": [], "eyebrow": "", "variant": "", "rank": None,
        "price": "", "specs": [], "data": [], "rows": [], "rank_label": "PLATZ", "scene": cue.scene,
        **cue.content,
    }  # fmt: skip
    return {
        "w": W, "h": H, "zone": {"left": left, "top": top, "width": width, "height": height},
        "full": cue.full or cue.stage == "full", "portrait": True,
        "duration": round(cue.duration_s, 4), "impact": cue.impact, "seed": _seed(cue.id),
        "colors": COLORS, "fonts": FONTS, "fontFamily": {k: f"pyro-{k}" for k in FONT_FILES},
        "images": images, "content": content, **cue.extra,
    }  # fmt: skip


def _function(skin: str) -> str:
    """JS function running one skin with its kits, closed over its own P and stage."""
    kit = (SKIN_DIR / "kit.js").read_text(encoding="utf-8")
    if 'document.getElementById("stage")' not in kit:
        raise ValueError("kit.js changed: update the stage lookup")
    kit = kit.replace('document.getElementById("stage")', "STAGE")
    if skin.startswith("sc_"):
        kit += "\n" + (SKIN_DIR / "scene_kit.js").read_text(encoding="utf-8")
    if skin.startswith("sc_fx_"):
        kit += "\n" + (SKIN_DIR / "fx_kit.js").read_text(encoding="utf-8")
    code = (SKIN_DIR / f"{skin}.js").read_text(encoding="utf-8")
    return (
        f"function run_{skin}(P, STAGE, tl) {{\n{kit}\nconst SKINS = {{}};\n{code}\n"
        f'SKINS["{skin}"](P, K, tl);\n}}\n'
    )


def build(cues: list[SkinCue], out_dir: Path, *, gsap_js: Path, total_s: float) -> Path:
    """Write the HyperFrames project for `cues` into `out_dir` and return it."""
    unknown = sorted({c.skin for c in cues} - known_skins())
    if unknown:
        raise ValueError(f"unknown skins: {unknown}")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "fonts").mkdir(exist_ok=True)
    (out_dir / "images").mkdir(exist_ok=True)
    for key, (name, _) in FONT_FILES.items():
        shutil.copyfile(FONT_DIR / name, out_dir / "fonts" / f"{key}.ttf")
    shutil.copyfile(gsap_js, out_dir / "gsap.min.js")
    faces = "\n".join(
        f"@font-face{{font-family:'pyro-{key}';src:url('fonts/{key}.ttf');font-weight:{weight};"
        f"font-display:block}}"
        for key, (_, weight) in FONT_FILES.items()
    )
    functions = "\n".join(_function(s) for s in sorted({c.skin for c in cues}))
    calls = []
    for cue in sorted(cues, key=lambda c: (c.start_s, c.id)):
        images = []
        for i, path in enumerate(cue.images):
            name = f"images/{hashlib.sha1(path.encode(), usedforsecurity=False).hexdigest()[:12]}{Path(path).suffix}"
            shutil.copyfile(path, out_dir / name)
            images.append(name)
        params = json.dumps(_params(cue, images), ensure_ascii=False).replace("</", "<\\/")
        end = cue.start_s + cue.duration_s
        cid = re.sub(r"\W", "_", cue.id)
        calls.append(
            f'{{const el=document.createElement("div");el.id="cue_{cid}";el.className="cue";'
            f"root.appendChild(el);const sub=gsap.timeline();run_{cue.skin}({params},el,sub);"
            f'tl.set(el,{{visibility:"visible"}},{cue.start_s:.3f});tl.add(sub,{cue.start_s:.3f});'
            f'tl.set(el,{{visibility:"hidden"}},{end:.3f});}}'
        )
    html = f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><title>Pyro Studio overlay</title>
<style>{faces}
html,body{{margin:0;background:transparent}}
#root{{position:relative;width:{W}px;height:{H}px;overflow:hidden;background:transparent}}
.cue{{position:absolute;left:0;top:0;width:{W}px;height:{H}px;visibility:hidden}}
.abs{{position:absolute;left:0;top:0}}
svg{{overflow:visible}}
</style></head><body>
<div id="root" data-composition-id="root" data-width="{W}" data-height="{H}" data-fps="{FPS}" data-start="0" data-duration="{total_s:.3f}"></div>
<script src="gsap.min.js"></script>
<script>
const root=document.getElementById("root");
{functions}
const tl=gsap.timeline({{paused:true}});
{chr(10).join(calls)}
tl.set({{}},{{}},{total_s:.3f});
tl.progress(1).progress(0);
window.__timelines=window.__timelines||{{}};window.__timelines["root"]=tl;
</script></body></html>
"""
    (out_dir / "index.html").write_text(html, encoding="utf-8")
    return out_dir
