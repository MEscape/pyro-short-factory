"""Catalogue of sound effects by category, all synthesized (our own audio, no third-party licence).

Categories: whoosh, swipe, wipe, impact, riser, build, reveal, shine, sparkle, emphasis, ambience,
click, tick, pop. Several variants per category let the director avoid repeating the same sound
back to back. `ensure` writes the WAV files once; `pick` rotates through the variants.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from pyro_studio.audio import synth
from pyro_studio.audio.synth import SR, Array, _fade, _lowpass, _noise, _norm, _t, tone


def _swish(
    duration: float, seed: int, lo: float, hi: float, power: float = 1.3, up: bool = True
) -> Array:
    n = int(duration * SR)
    sweep = np.linspace(lo, hi, n) ** power
    if not up:
        sweep = sweep[::-1]
    body = _lowpass(_noise(duration, seed), np.clip(sweep, 0.005, 0.9))
    return _norm(body * np.sin(np.linspace(0, np.pi, n)) ** 1.4, 0.7)


def _swipe(duration: float = 0.26, seed: int = 5) -> Array:
    n = int(duration * SR)
    bright = np.diff(_noise(duration, seed), prepend=0.0)
    env = np.sin(np.linspace(0, np.pi, n)) ** 2.2
    return _norm(bright * env, 0.55)


def _punch(duration: float = 0.5) -> Array:
    t = _t(duration)
    thud = np.sin(2 * np.pi * (55 * t + 70 * (1 - np.exp(-30 * t)) / 30)) * np.exp(-t * 9)
    return _norm(thud + 0.4 * _lowpass(_noise(duration, 8), 0.3) * np.exp(-t * 30), 0.9)


def _boom(duration: float = 1.5) -> Array:
    t = _t(duration)
    low = np.sin(2 * np.pi * (30 * t + 60 * (1 - np.exp(-10 * t)) / 10)) * np.exp(-t * 2.2)
    return _norm(low + 0.5 * _lowpass(_noise(duration, 9), 0.04) * np.exp(-t * 2.6), 0.95)


def _build(duration: float = 2.4) -> Array:
    n = int(duration * SR)
    out = np.zeros(n)
    t, beat = 0.0, 0.5
    while t < duration - 0.1:
        k = synth.tick(0.06)
        i = int(t * SR)
        out[i : i + k.size] += k[: n - i] * (0.4 + 0.6 * t / duration)
        beat = max(0.09, beat * 0.82)
        t += beat
    return _norm(out + 0.7 * synth.riser(duration)[:n], 0.7)


def _reveal(duration: float = 0.9) -> Array:
    out = np.zeros(int(duration * SR))
    for k, hz in enumerate((523, 659, 784, 1047, 1319)):
        note = tone(float(hz), 0.5, harmonics=(1.0, 0.3, 0.1), decay=6.0)
        i = int(k * 0.07 * SR)
        out[i : i + note.size] += note[: out.size - i] * (0.5 + 0.1 * k)
    return _norm(_fade(out, 0.0, 0.2), 0.6)


def _shine(duration: float = 0.9) -> Array:
    out = np.zeros(int(duration * SR))
    for hz, g in ((1976, 1.0), (2960, 0.55), (3951, 0.35), (5920, 0.2)):
        note = tone(float(hz), duration, harmonics=(1.0,), decay=5.5)
        out += note[: out.size] * g
    return _norm(out, 0.55)


def _sparkle2(duration: float = 0.6) -> Array:
    rng = np.random.default_rng(77)
    out = np.zeros(int(duration * SR))
    for _ in range(18):
        i = int(rng.uniform(0, duration * 0.7) * SR)
        note = tone(
            float(rng.choice([2349, 2794, 3520, 4186])), 0.18, harmonics=(1.0, 0.1), decay=22.0
        )
        out[i : i + note.size] += note[: out.size - i] * rng.uniform(0.2, 0.7)
    return _norm(out, 0.5)


def _boop(duration: float = 0.2) -> Array:
    t = _t(duration)
    f = 420 + 380 * np.exp(-t * 18)
    return _norm(np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 14), 0.8)


def _ambience(duration: float = 4.0) -> Array:
    t = _t(duration)
    pad = sum(np.sin(2 * np.pi * hz * t + k) for k, hz in enumerate((55.0, 82.4, 110.0, 164.8))) / 4
    air = _lowpass(_noise(duration, 12), 0.02) * 0.6
    return _norm(
        _fade((pad * 0.6 + air) * (0.8 + 0.2 * np.sin(2 * np.pi * 0.35 * t)), 0.5, 0.5), 0.35
    )


def _click(duration: float = 0.03) -> Array:
    t = _t(duration)
    return _norm(np.diff(_noise(duration, 6), prepend=0.0) * np.exp(-t * 160), 0.6)


@dataclass(frozen=True)
class Sfx:
    name: str
    category: str
    make: Callable[[], Array]
    note: str


CATALOG: tuple[Sfx, ...] = (
    Sfx(
        "whoosh_short", "whoosh", lambda: _swish(0.35, 11, 0.02, 0.5), "short whoosh for fast cuts"
    ),
    Sfx("whoosh_mid", "whoosh", synth.whoosh, "standard whoosh for whips and slides"),
    Sfx(
        "whoosh_long",
        "whoosh",
        lambda: _swish(0.85, 13, 0.01, 0.4, 1.6),
        "long whoosh for big moves",
    ),
    Sfx("swipe_a", "swipe", _swipe, "airy swipe"),
    Sfx("swipe_b", "swipe", lambda: _swipe(0.18, 9), "quick swipe"),
    Sfx("wipe_down", "wipe", lambda: _swish(0.5, 15, 0.03, 0.4, 1.2, up=False), "falling wipe"),
    Sfx("impact_a", "impact", synth.impact, "standard impact with tail"),
    Sfx("impact_punch", "impact", _punch, "short punch for hard cuts and stamps"),
    Sfx("impact_boom", "impact", _boom, "deep boom for big reveals"),
    Sfx("riser_a", "riser", synth.riser, "1.4 s riser"),
    Sfx("riser_long", "riser", lambda: synth.riser(2.2), "2.2 s riser"),
    Sfx("build_a", "build", _build, "accelerating ticks into a riser"),
    Sfx("reveal_a", "reveal", _reveal, "rising arpeggio for a reveal"),
    Sfx("shine_a", "shine", _shine, "bell shine for prices and highlights"),
    Sfx("sparkle_a", "sparkle", synth.sparkle, "sparkle"),
    Sfx("sparkle_b", "sparkle", _sparkle2, "high sparkle"),
    Sfx("emphasis_stamp", "emphasis", synth.stamp, "stamp for emphasis"),
    Sfx("emphasis_boop", "emphasis", _boop, "boop for small emphasis"),
    Sfx("ambience_dark", "ambience", _ambience, "dark pad, 4 s"),
    Sfx("click_a", "click", _click, "short click"),
    Sfx("tick_a", "tick", synth.tick, "tick for counting numbers"),
    Sfx("pop_a", "pop", synth.pop, "pop for graphics entering"),
    Sfx("pop_b", "pop", lambda: synth.pop(0.1)[::1] * 0.9, "second pop"),
)
BY_NAME = {s.name: s for s in CATALOG}
CATEGORIES = tuple(dict.fromkeys(s.category for s in CATALOG))


def ensure(directory: Path) -> dict[str, Path]:
    """Write every effect that is missing; returns name -> WAV path."""
    paths = {}
    for sfx in CATALOG:
        path = directory / f"{sfx.name}.wav"
        if not path.exists():
            synth.write_wav(path, sfx.make())
        paths[sfx.name] = path
    return paths


class Picker:
    """Rotates through the variants of a category so the same sound never repeats back to back."""

    def __init__(self, directory: Path) -> None:
        self.paths = ensure(directory)
        self.count: dict[str, int] = {}

    def pick(self, category_or_name: str) -> tuple[str, Path]:
        if category_or_name in BY_NAME:
            return category_or_name, self.paths[category_or_name]
        names = [s.name for s in CATALOG if s.category == category_or_name]
        if not names:
            raise KeyError(f"unknown sound effect or category {category_or_name!r}")
        i = self.count.get(category_or_name, 0)
        self.count[category_or_name] = i + 1
        name = names[i % len(names)]
        return name, self.paths[name]
