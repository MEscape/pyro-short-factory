"""Reusable animated components. Each one turns a Cue plus validated parameters into HTML and
GSAP tweens on the shared paused timeline `tl` (HyperFrames drives it frame by frame).

Design language: warm paper, dark ink, ember orange and signal yellow stickers, soft shadows,
springy entrances and quick exits. Text is large and sits inside the Shorts safe area.
"""

import html
import json
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from pyro_studio.creative.plan import Cue

W, H = 1080, 1920
INK, EMBER, YELLOW, RED, WHITE, GREEN = (
    "#15151a",
    "#ff5a1f",
    "#ffd21f",
    "#d7261e",
    "#ffffff",
    "#19a85a",
)


class P(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


@dataclass
class Fragment:
    html: str
    js: str = ""
    assets: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Ctx:
    sizes: dict[str, tuple[int, int]]  # asset key -> (width, height) in pixels


def _q(value: str) -> str:
    return json.dumps(value)


def _attrs(cue: Cue, suffix: str = "") -> tuple[str, str]:
    node = f"{cue.id}{suffix}"
    return (
        node,
        f'id="{node}" class="clip" data-start="{cue.start_s:.3f}" data-duration="{cue.end_s - cue.start_s:.3f}"',
    )


def _exit(node: str, cue: Cue, *, scale: float = 0.92) -> str:
    start = max(cue.start_s, cue.end_s - 0.22)
    return (
        f'tl.to("#{node}",{{opacity:0,scale:{scale},duration:0.2,ease:"power2.in"}},{start:.3f});'
    )


# ---------------------------------------------------------------- product


class Move(P):
    t: float = Field(ge=0)
    cx: float
    cy: float
    scale: float = 1.0
    rot: float = 0.0


class ProductParams(P):
    image: str
    cx: float = W / 2
    cy: float = 880
    width: float = 860
    moves: tuple[Move, ...] = ()


def product(cue: Cue, p: ProductParams, ctx: Ctx) -> Fragment:
    node, attrs = _attrs(cue)
    iw, ih = ctx.sizes[p.image]
    h = p.width * ih / iw
    x0, y0 = p.cx - p.width / 2, p.cy - h / 2
    markup = (
        f'<img {attrs} src="{{{p.image}}}" style="position:absolute;left:0;top:0;width:{p.width:.0f}px;'
        f'height:{h:.0f}px;transform-origin:50% 50%;filter:drop-shadow(0 30px 34px rgba(30,20,10,.38))">'
    )
    js = [
        f'gsap.set("#{node}",{{x:{x0:.1f},y:{y0:.1f},scale:0.5,opacity:0,rotation:-9}});',
        f'tl.to("#{node}",{{scale:1,opacity:1,rotation:0,duration:0.6,ease:"back.out(1.7)"}},{cue.start_s:.3f});',
    ]
    for m in p.moves:
        js.append(
            f'tl.to("#{node}",{{x:{m.cx - p.width / 2:.1f},y:{m.cy - h / 2:.1f},scale:{m.scale},'
            f'rotation:{m.rot},duration:0.55,ease:"power3.inOut"}},{m.t:.3f});'
        )
    js.append(_exit(node, cue, scale=0.85))
    return Fragment(markup, "\n".join(js), [p.image])


# ---------------------------------------------------------------- text


class KickerParams(P):
    text: str
    y: float = 250
    color: str = EMBER


def kicker(cue: Cue, p: KickerParams, ctx: Ctx) -> Fragment:
    node, attrs = _attrs(cue)
    markup = (
        f'<div {attrs} style="position:absolute;left:0;width:{W}px;top:{p.y:.0f}px;text-align:center">'
        f'<span class="pill" style="background:{p.color}">{html.escape(p.text)}</span></div>'
    )
    js = (
        f'tl.fromTo("#{node}",{{opacity:0,y:-60,scale:0.9}},{{opacity:1,y:0,scale:1,duration:0.45,'
        f'ease:"back.out(1.6)"}},{cue.start_s:.3f});\n{_exit(node, cue)}'
    )
    return Fragment(markup, js)


class SpecParams(P):
    text: str
    y: float = 1330
    size: float = 120


def spec_line(cue: Cue, p: SpecParams, ctx: Ctx) -> Fragment:
    node, attrs = _attrs(cue)
    markup = (
        f'<div {attrs} style="position:absolute;left:0;width:{W}px;top:{p.y:.0f}px;text-align:center">'
        f'<span class="hl"><span id="{node}_bar" class="bar"></span>'
        f'<span class="txt" style="font-size:{p.size:.0f}px">{html.escape(p.text)}</span></span></div>'
    )
    js = (
        f'tl.fromTo("#{node}",{{opacity:0,y:46}},{{opacity:1,y:0,duration:0.36,ease:"power3.out"}},{cue.start_s:.3f});\n'
        f'tl.fromTo("#{node}_bar",{{scaleX:0}},{{scaleX:1,duration:0.42,ease:"power3.out"}},{cue.start_s + 0.08:.3f});\n'
        f"{_exit(node, cue)}"
    )
    return Fragment(markup, js)


class CtaParams(P):
    text: str
    y: float = 1180


def cta(cue: Cue, p: CtaParams, ctx: Ctx) -> Fragment:
    node, attrs = _attrs(cue)
    markup = (
        f'<div {attrs} style="position:absolute;left:0;width:{W}px;top:{p.y:.0f}px;text-align:center">'
        f'<span class="pill big" style="background:{INK}">{html.escape(p.text)}</span></div>'
    )
    js = (
        f'tl.fromTo("#{node}",{{opacity:0,scale:0.6,y:40}},{{opacity:1,scale:1,y:0,duration:0.5,'
        f'ease:"back.out(2)"}},{cue.start_s:.3f});'
    )
    return Fragment(markup, js)


class CaptionParams(P):
    words: tuple[str, ...] = Field(min_length=1)
    emphasis: tuple[int, ...] = ()
    y: float = 1500
    size: float = 76


def caption(cue: Cue, p: CaptionParams, ctx: Ctx) -> Fragment:
    node, attrs = _attrs(cue)
    spans = " ".join(
        f'<span class="{"em" if i in p.emphasis else "w"}">{html.escape(word)}</span>'
        for i, word in enumerate(p.words)
    )
    markup = (
        f'<div {attrs} style="position:absolute;left:0;width:{W}px;top:{p.y:.0f}px;text-align:center">'
        f'<div class="cap" style="font-size:{p.size:.0f}px">{spans}</div></div>'
    )
    end = cue.end_s - 0.07
    js = (
        f'tl.fromTo("#{node}",{{opacity:0,y:22,scale:0.94}},{{opacity:1,y:0,scale:1,duration:0.15,'
        f'ease:"power2.out"}},{cue.start_s:.3f});\n'
        f'tl.to("#{node}",{{opacity:0,duration:0.06}},{max(cue.start_s + 0.16, end):.3f});'
    )
    return Fragment(markup, js)


# ---------------------------------------------------------------- stickers


class BadgeParams(P):
    text: str
    cx: float
    cy: float
    size: float = 300
    color: str = RED
    text_color: str = WHITE


def badge(cue: Cue, p: BadgeParams, ctx: Ctx) -> Fragment:
    node, attrs = _attrs(cue)
    markup = (
        f'<div {attrs} style="position:absolute;left:0;top:0;width:{p.size:.0f}px;height:{p.size:.0f}px;'
        f"border-radius:50%;background:{p.color};color:{p.text_color};border:10px solid {WHITE};"
        f"box-sizing:border-box;display:flex;align-items:center;justify-content:center;"
        f'box-shadow:0 18px 30px rgba(0,0,0,.3);font-size:{p.size * (0.42 if len(p.text) <= 2 else 0.29):.0f}px" '
        f'><span class="txt" style="font-size:inherit;color:{p.text_color}">{html.escape(p.text)}</span></div>'
    )
    x, y = p.cx - p.size / 2, p.cy - p.size / 2
    js = (
        f'gsap.set("#{node}",{{x:{x:.1f},y:{y:.1f},scale:0,opacity:0,rotation:-40}});\n'
        f'tl.to("#{node}",{{scale:1,opacity:1,rotation:-6,duration:0.5,ease:"back.out(2.2)"}},{cue.start_s:.3f});\n'
        f"{_exit(node, cue, scale=0.6)}"
    )
    return Fragment(markup, js)


def _burst(points: int = 18, inner: float = 0.86) -> str:
    coords = []
    for i in range(points * 2):
        r = 50 if i % 2 == 0 else 50 * inner
        a = math.pi * i / points - math.pi / 2
        coords.append(f"{50 + r * math.cos(a):.1f}% {50 + r * math.sin(a):.1f}%")
    return "polygon(" + ",".join(coords) + ")"


class PriceParams(P):
    text: str
    sub: str = ""
    cx: float = 540
    cy: float = 1400
    size: float = 470


def price_tag(cue: Cue, p: PriceParams, ctx: Ctx) -> Fragment:
    node, attrs = _attrs(cue)
    sub = f'<span class="sub">{html.escape(p.sub)}</span>' if p.sub else ""
    markup = (
        f'<div {attrs} style="position:absolute;left:0;top:0;width:{p.size:.0f}px;height:{p.size:.0f}px;'
        f"background:{YELLOW};clip-path:{_burst()};display:flex;flex-direction:column;"
        f'align-items:center;justify-content:center;color:{INK}">'
        f'<span class="txt" style="font-size:{p.size * 0.30:.0f}px;line-height:1">{html.escape(p.text)}</span>{sub}</div>'
    )
    x, y = p.cx - p.size / 2, p.cy - p.size / 2
    js = (
        f'gsap.set("#{node}",{{x:{x:.1f},y:{y:.1f},scale:0,opacity:0,rotation:-25}});\n'
        f'tl.to("#{node}",{{scale:1,opacity:1,rotation:-7,duration:0.55,ease:"back.out(2.4)"}},{cue.start_s:.3f});\n'
        f'tl.to("#{node}",{{rotation:-3,duration:0.5,ease:"sine.inOut"}},{cue.start_s + 0.7:.3f});\n'
        f"{_exit(node, cue, scale=0.7)}"
    )
    return Fragment(markup, js)


_PICTOS = {
    "no_license": (
        '<svg viewBox="0 0 200 200" width="100%" height="100%">'
        '<path d="M45 20h80l35 35v125H45z" fill="#fff" stroke="#15151a" stroke-width="7" stroke-linejoin="round"/>'
        '<path d="M125 20v35h35" fill="#e6e1d4" stroke="#15151a" stroke-width="7" stroke-linejoin="round"/>'
        '<path d="M65 80h70M65 102h70M65 124h45" stroke="#9a968a" stroke-width="7" stroke-linecap="round"/>'
        '<path d="M30 30l140 140M170 30L30 170" stroke="#d7261e" stroke-width="20" stroke-linecap="round"/></svg>'
    ),
    "question": (
        '<svg viewBox="0 0 200 200" width="100%" height="100%"><circle cx="100" cy="100" r="86" fill="#ffd21f" '
        'stroke="#15151a" stroke-width="7"/><text x="100" y="140" font-size="130" text-anchor="middle" '
        'font-weight="900" fill="#15151a" font-family="Segoe UI Black, Arial Black">?</text></svg>'
    ),
}


class PictoParams(P):
    kind: str
    label: str = ""
    cx: float = 540
    cy: float = 900
    size: float = 520


def pictogram(cue: Cue, p: PictoParams, ctx: Ctx) -> Fragment:
    if p.kind not in _PICTOS:
        raise ValueError(f"unknown pictogram {p.kind!r}; choose from {sorted(_PICTOS)}")
    node, attrs = _attrs(cue)
    label = (
        f'<span class="pill" style="background:{INK};margin-top:26px">{html.escape(p.label)}</span>'
        if p.label
        else ""
    )
    markup = (
        f'<div {attrs} style="position:absolute;left:0;top:0;width:{p.size:.0f}px;display:flex;flex-direction:column;'
        f'align-items:center;filter:drop-shadow(0 22px 26px rgba(30,20,10,.32))">'
        f'<div style="width:{p.size:.0f}px;height:{p.size:.0f}px">{_PICTOS[p.kind]}</div>{label}</div>'
    )
    x, y = p.cx - p.size / 2, p.cy - p.size / 2
    t = cue.start_s
    js = (
        f'gsap.set("#{node}",{{x:{x:.1f},y:{y:.1f},scale:0.3,opacity:0}});\n'
        f'tl.to("#{node}",{{scale:1,opacity:1,duration:0.5,ease:"back.out(2)"}},{t:.3f});\n'
        f'tl.to("#{node}",{{rotation:5,duration:0.07}},{t + 0.55:.3f});'
        f'tl.to("#{node}",{{rotation:-5,duration:0.1}},{t + 0.62:.3f});'
        f'tl.to("#{node}",{{rotation:0,duration:0.1}},{t + 0.72:.3f});\n'
        f"{_exit(node, cue, scale=0.8)}"
    )
    return Fragment(markup, js)


class CalendarParams(P):
    month: str
    day: str
    cx: float = 540
    cy: float = 880
    size: float = 560


def calendar(cue: Cue, p: CalendarParams, ctx: Ctx) -> Fragment:
    node, attrs = _attrs(cue)
    s = p.size
    markup = (
        f'<div {attrs} style="position:absolute;left:0;top:0;width:{s:.0f}px;height:{s * 1.0:.0f}px;background:#fff;'
        f"border-radius:{s * 0.07:.0f}px;overflow:hidden;box-shadow:0 30px 44px rgba(30,20,10,.35);"
        f'border:6px solid {INK}">'
        f'<div style="height:{s * 0.27:.0f}px;background:#1e6fff;color:#fff;display:flex;align-items:center;'
        f'justify-content:center;font-weight:900;font-size:{s * 0.13:.0f}px;letter-spacing:2px">'
        f"{html.escape(p.month.upper())}</div>"
        f'<div style="display:flex;align-items:center;justify-content:center;height:{s * 0.73:.0f}px;'
        f'font-weight:900;font-size:{s * 0.5:.0f}px;color:{INK};line-height:1">{html.escape(p.day)}</div></div>'
    )
    x, y = p.cx - s / 2, p.cy - s / 2
    t = cue.start_s
    js = (
        f'gsap.set("#{node}",{{x:{x:.1f},y:{y - 140:.1f},scale:0.5,opacity:0,rotation:-12}});\n'
        f'tl.to("#{node}",{{y:{y:.1f},scale:1,opacity:1,rotation:-3,duration:0.55,ease:"back.out(1.9)"}},{t:.3f});\n'
        f'tl.to("#{node}",{{rotation:2,duration:0.9,ease:"sine.inOut"}},{t + 0.8:.3f});\n'
        f"{_exit(node, cue, scale=0.85)}"
    )
    return Fragment(markup, js)


# ---------------------------------------------------------------- footage


class FootageParams(P):
    video: str
    media_start: float = 0.0


def footage(cue: Cue, p: FootageParams, ctx: Ctx) -> Fragment:
    node, attrs = _attrs(cue)
    dur = cue.end_s - cue.start_s
    markup = (
        f'<div {attrs} style="position:absolute;left:0;top:0;width:{W}px;height:{H}px;overflow:hidden;background:#000">'
        f'<video id="{node}_v" src="{{{p.video}}}" muted playsinline data-start="{cue.start_s:.3f}" '
        f'data-duration="{dur:.3f}" data-media-start="{p.media_start:.3f}" '
        f'style="position:absolute;left:0;top:0;width:{W}px;height:{H}px;object-fit:cover"></video></div>'
    )
    js = f'tl.fromTo("#{node}",{{opacity:0,scale:1.08}},{{opacity:1,scale:1,duration:0.25,ease:"power2.out"}},{cue.start_s:.3f});'
    return Fragment(markup, js, [p.video])


# ---------------------------------------------------------------- registry


@dataclass(frozen=True)
class Component:
    name: str
    description: str
    params: type[P]
    render: Callable[[Cue, Any, Ctx], Fragment]


CATALOG: dict[str, Component] = {
    c.name: c
    for c in (
        Component(
            "product",
            "Product cut-out that springs in and can move between beats",
            ProductParams,
            product,
        ),
        Component("kicker", "Orange pill headline that drops in from above", KickerParams, kicker),
        Component("spec_line", "Large spec text with a yellow marker swipe", SpecParams, spec_line),
        Component(
            "badge", "Round sticker, for example the F2 category or age limit", BadgeParams, badge
        ),
        Component(
            "price_tag",
            "Yellow starburst price sticker with optional sub line",
            PriceParams,
            price_tag,
        ),
        Component(
            "pictogram",
            "Illustration with optional label: no_license, question",
            PictoParams,
            pictogram,
        ),
        Component(
            "caption", "Spoken words in short chunks, one emphasised word", CaptionParams, caption
        ),
        Component(
            "calendar",
            "Calendar page for a date, for example the sale start",
            CalendarParams,
            calendar,
        ),
        Component("cta", "Closing question pill for the comment prompt", CtaParams, cta),
        Component(
            "footage", "Full-screen video clip (credited when third-party)", FootageParams, footage
        ),
    )
}


# components created from templates (graphics/templates.py) register their renderer here
LIBRARY_RENDERERS: dict[str, Callable[[Cue, Ctx], Fragment]] = {}


def render_cue(cue: Cue, ctx: Ctx) -> Fragment:
    if cue.component in LIBRARY_RENDERERS:
        return LIBRARY_RENDERERS[cue.component](cue, ctx)
    component = CATALOG.get(cue.component)
    if component is None:
        raise ValueError(f"unknown component {cue.component!r}; available: {sorted(CATALOG)}")
    return component.render(cue, component.params.model_validate(cue.params), ctx)
