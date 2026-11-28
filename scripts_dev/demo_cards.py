"""Developer demo: build a card sequence from the Hammer cut-out and snapshot key frames."""

import sys
from pathlib import Path

from pyro_studio.creative.plan import AssetRef, Cue, ScenePlan
from pyro_studio.graphics import hyperframes
from pyro_studio.graphics.compose import build_project

d = Path("references/derived")
plan = ScenePlan(
    duration_s=12.0,
    background="paper",
    assets={
        "paper": AssetRef(path=str(d / "paper.png")),
        "hammer": AssetRef(path=str(d / "hammer_cut.png"), credit_text="Bild: Röder Feuerwerk"),
    },
    cues=(
        Cue(
            id="c1",
            component="product",
            start_s=0.2,
            end_s=12.0,
            params={
                "image": "hammer",
                "cy": 800,
                "width": 900,
                "moves": [{"t": 4.0, "cx": 540, "cy": 700, "scale": 0.85, "rot": -3}],
            },
        ),
        Cue(
            id="c2",
            component="kicker",
            start_s=0.4,
            end_s=3.6,
            params={"text": "Lautester Singleshot"},
        ),
        Cue(
            id="c3",
            component="pictogram",
            start_s=2.0,
            end_s=3.8,
            params={"kind": "no_license", "label": "Kein Schein nötig", "cy": 1450, "size": 380},
        ),
        Cue(
            id="c4",
            component="badge",
            start_s=4.2,
            end_s=7.0,
            params={"text": "F2", "cx": 220, "cy": 330, "size": 280},
        ),
        Cue(
            id="c5",
            component="badge",
            start_s=4.6,
            end_s=7.0,
            params={"text": "ab 18", "cx": 860, "cy": 330, "size": 280, "color": "#15151a"},
        ),
        Cue(
            id="c6",
            component="spec_line",
            start_s=7.2,
            end_s=12.0,
            params={"text": "30 mm", "y": 1160},
        ),
        Cue(
            id="c7",
            component="spec_line",
            start_s=8.2,
            end_s=12.0,
            params={"text": "25 g NEM", "y": 1310},
        ),
        Cue(
            id="c8",
            component="price_tag",
            start_s=9.4,
            end_s=12.0,
            params={"text": "~16 €", "sub": "4er Pack", "cx": 540, "cy": 1640, "size": 380},
        ),
    ),
    punches=(4.2, 9.4),
)
out = Path(sys.argv[1])
build_project(plan, out, gsap_js=hyperframes.locate().gsap)
if len(sys.argv) > 2:
    for p in hyperframes.snapshot(out, [1.0, 3.0, 5.0, 8.5, 11.0], out / "snap"):
        print(p.name)
