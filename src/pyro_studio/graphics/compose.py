"""Assemble a HyperFrames project folder (index.html plus assets) from a ScenePlan."""

import html
import re
import shutil
from pathlib import Path

from PIL import Image

from pyro_studio.creative.plan import ScenePlan
from pyro_studio.graphics.components import EMBER, INK, YELLOW, Ctx, H, W, render_cue

FONT_SOURCE = Path("C:/Windows/Fonts/seguibl.ttf")  # used at render time, never redistributed

CSS = f"""
@font-face{{font-family:'PyroDisplay';src:url('fonts/display.ttf');font-weight:900}}
html,body{{margin:0;background:#000}}
#root{{position:relative;width:{W}px;height:{H}px;overflow:hidden;font-family:'PyroDisplay','Arial Black',Arial,sans-serif}}
.clip{{position:absolute}}
.pill{{display:inline-block;padding:16px 46px;border-radius:999px;color:#fff;font-weight:900;font-size:60px;
letter-spacing:1px;text-transform:uppercase;box-shadow:0 12px 24px rgba(0,0,0,.28);white-space:nowrap}}
.pill.big{{font-size:72px;padding:26px 64px}}
.hl{{position:relative;display:inline-block;padding:0 36px}}
.bar{{position:absolute;left:0;right:0;bottom:7%;height:46%;background:{YELLOW};transform-origin:0 50%;
z-index:0;border-radius:8px}}
.txt{{position:relative;z-index:1;font-weight:900;color:{INK};line-height:1.05;white-space:nowrap}}
.cap{{font-weight:900;color:{INK};line-height:1.12;padding:0 70px;text-shadow:0 3px 0 rgba(255,255,255,.75)}}
.cap .em{{color:{EMBER}}}
.sub{{font-weight:900;font-size:58px;color:{INK};margin-top:6px}}
.credit{{position:absolute;left:54px;top:128px;padding:8px 20px;border-radius:999px;background:rgba(0,0,0,.58);
color:#fff;font-weight:900;font-size:30px;letter-spacing:.5px;white-space:nowrap}}
#flash{{position:absolute;left:0;top:0;width:{W}px;height:{H}px;background:#fff;opacity:0}}
"""


# Paint order, lowest first: the product sits under every sticker and text, footage covers all.
LAYER = {
    "product": 10,
    "pictogram": 30,
    "calendar": 32,
    "spec_line": 35,
    "badge": 40,
    "price_tag": 45,
    "kicker": 50,
    "cta": 55,
    "footage": 100,
}


def _suffix(path: str) -> str:
    return Path(path).suffix.lower() or ".bin"


def build_project(plan: ScenePlan, out_dir: Path, *, gsap_js: Path) -> Path:
    """Write `out_dir/index.html` and copy every asset beside it. Returns the project folder."""
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "fonts").mkdir(exist_ok=True)
    if FONT_SOURCE.exists():
        shutil.copyfile(FONT_SOURCE, out_dir / "fonts" / "display.ttf")
    shutil.copyfile(gsap_js, out_dir / "gsap.min.js")

    paths: dict[str, str] = {}
    sizes: dict[str, tuple[int, int]] = {}
    for key, ref in plan.assets.items():
        target = assets_dir / f"{key}{_suffix(ref.path)}"
        shutil.copyfile(ref.path, target)
        paths[key] = f"assets/{target.name}"
        if ref.kind == "image":
            with Image.open(target) as image:
                sizes[key] = image.size
    ctx = Ctx(sizes=sizes)

    body, script, credit_tags = [], [], []
    for cue in sorted(plan.cues, key=lambda c: (LAYER.get(c.component, 40), c.start_s)):
        fragment = render_cue(cue, ctx)
        markup = fragment.html
        for key in fragment.assets:
            markup = markup.replace(f'src="{{{key}}}"', f'src="{paths[key]}"')
        if re.search(r'src="\{[^}]+\}"', markup):
            raise ValueError(f"cue {cue.id} references an asset that is not in the plan")
        body.append(markup)
        script.append(fragment.js)
        for key in fragment.assets:
            credit = plan.assets[key].credit_text
            if credit:
                credit_tags.append(
                    f'<div class="credit clip" data-start="{cue.start_s:.3f}" '
                    f'data-duration="{cue.end_s - cue.start_s:.3f}">{html.escape(credit)}</div>'
                )

    punches = "\n".join(
        f'tl.to("#stage",{{scale:1.035,duration:0.06,ease:"power2.out"}},{t:.3f});'
        f'tl.to("#stage",{{scale:1,duration:0.35,ease:"elastic.out(1,0.5)"}},{t + 0.06:.3f});'
        f'tl.set("#flash",{{opacity:0.55}},{t:.3f});'
        f'tl.to("#flash",{{opacity:0,duration:0.22,ease:"power2.out"}},{t:.3f});'
        for t in plan.punches
    )
    drift = f'tl.fromTo("#bg",{{scale:1.0}},{{scale:1.07,duration:{plan.duration_s:.3f},ease:"none"}},0);'
    index = f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><title>Pyro Studio scene</title><style>{CSS}</style></head><body>
<div id="root" data-composition-id="root" data-width="{W}" data-height="{H}" data-fps="30" data-start="0" data-duration="{plan.duration_s:.3f}">
<div id="stage" style="position:absolute;left:0;top:0;width:{W}px;height:{H}px;transform-origin:50% 50%">
<img id="bg" src="{paths[plan.background]}" style="position:absolute;left:0;top:0;width:{W}px;height:{H}px;transform-origin:50% 50%">
{chr(10).join(body)}
</div>
<div id="flash"></div>
{chr(10).join(credit_tags)}
</div>
<script src="gsap.min.js"></script>
<script>
const tl = gsap.timeline({{paused: true}});
{drift}
{chr(10).join(script)}
{punches}
window.__timelines = window.__timelines || {{}};
window.__timelines["root"] = tl;
</script></body></html>
"""
    (out_dir / "index.html").write_text(index, encoding="utf-8")
    return out_dir


__all__ = ["EMBER", "build_project"]
