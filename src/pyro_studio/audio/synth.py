"""Synthesized sound effects and a music bed. Generated from math, so they are our own audio and
carry no third-party licence. Deterministic: the same arguments always give the same samples.
"""

import wave
from collections.abc import Callable
from pathlib import Path

import numpy as np

SR = 48_000
Array = np.ndarray


def _t(duration: float) -> Array:
    return np.arange(int(duration * SR), dtype=np.float64) / SR


def _noise(duration: float, seed: int) -> Array:
    return np.random.default_rng(seed).uniform(-1.0, 1.0, int(duration * SR))


def _lowpass(x: Array, alpha: Array | float) -> Array:
    """One-pole low-pass; `alpha` may vary per sample (0..1, higher = brighter)."""
    if np.isscalar(alpha):  # constant cutoff: convolve with the filter's impulse response
        coeff = float(alpha)  # type: ignore[arg-type]
        taps = min(x.size, int(9.0 / coeff) + 1)
        kernel = coeff * (1.0 - coeff) ** np.arange(taps)
        return np.convolve(x, kernel)[: x.size]
    out = np.empty_like(x)
    a = np.broadcast_to(np.asarray(alpha, dtype=np.float64), x.shape)
    acc = 0.0
    for i in range(x.size):
        acc += a[i] * (x[i] - acc)
        out[i] = acc
    return out


def _fade(x: Array, fade_in: float = 0.0, fade_out: float = 0.0) -> Array:
    x = x.copy()
    n_in, n_out = int(fade_in * SR), int(fade_out * SR)
    if n_in:
        x[:n_in] *= np.linspace(0.0, 1.0, n_in)
    if n_out:
        x[-n_out:] *= np.linspace(1.0, 0.0, n_out)
    return x


def _norm(x: Array, peak: float) -> Array:
    top = float(np.max(np.abs(x))) or 1.0
    return x * (peak / top)


# ------------------------------------------------------------------ drums and notes


def kick(duration: float = 0.36) -> Array:
    t = _t(duration)
    phase = 2 * np.pi * (46 * t + 120 * (1 - np.exp(-28 * t)) / 28)
    return np.sin(phase) * np.exp(-t * 9)


def clap(duration: float = 0.25, seed: int = 3) -> Array:
    t = _t(duration)
    n = np.diff(_noise(duration, seed), prepend=0.0)
    bursts = sum(np.exp(-np.clip(t - d, 0, None) * 55) * (t >= d) for d in (0.0, 0.012, 0.024))
    return n * bursts * 0.5


def hat(duration: float = 0.07, seed: int = 5) -> Array:
    t = _t(duration)
    return np.diff(_noise(duration, seed), prepend=0.0) * np.exp(-t * 70) * 0.5


def tone(
    freq: float,
    duration: float,
    *,
    harmonics: tuple[float, ...] = (1.0, 0.4, 0.15),
    decay: float = 5.0,
) -> Array:
    t = _t(duration)
    wave_ = sum(w * np.sin(2 * np.pi * freq * (i + 1) * t) for i, w in enumerate(harmonics))
    return wave_ * np.exp(-t * decay) * _fade(np.ones_like(t), 0.004, 0.01)


# ------------------------------------------------------------------ sound effects


def whoosh(duration: float = 0.55) -> Array:
    n = int(duration * SR)
    sweep = np.linspace(0.015, 0.45, n) ** 1.3
    body = _lowpass(_noise(duration, 11), sweep)
    envelope = np.sin(np.linspace(0, np.pi, n)) ** 1.6
    return _norm(body * envelope, 0.7)


def pop(duration: float = 0.12) -> Array:
    t = _t(duration)
    f = 900 * np.exp(-t * 24) + 180
    return _norm(np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 32), 0.8)


def tick(duration: float = 0.05) -> Array:
    t = _t(duration)
    return _norm(
        np.sin(2 * np.pi * 2200 * t) * np.exp(-t * 90)
        + 0.3 * np.diff(_noise(duration, 2), prepend=0) * np.exp(-t * 120),
        0.6,
    )


def impact(duration: float = 1.1) -> Array:
    t = _t(duration)
    thud = np.sin(2 * np.pi * (38 * t + 90 * (1 - np.exp(-18 * t)) / 18)) * np.exp(-t * 3.2)
    crack = _lowpass(_noise(duration, 21), 0.35) * np.exp(-t * 14)
    tail = _lowpass(_noise(duration, 22), 0.03) * np.exp(-t * 4.0) * 0.5
    return _norm(thud * 0.95 + crack * 0.6 + tail, 0.95)


def riser(duration: float = 1.4) -> Array:
    n = int(duration * SR)
    t = _t(duration)
    grow = np.linspace(0, 1, n) ** 2.2
    hiss = _lowpass(_noise(duration, 31), 0.02 + 0.5 * grow) * grow
    sweep = np.sin(2 * np.pi * np.cumsum(180 + 1500 * grow) / SR) * grow * 0.35
    del t
    return _norm(hiss + sweep, 0.7)


def sparkle(duration: float = 0.7) -> Array:
    rng = np.random.default_rng(41)
    out = np.zeros(int(duration * SR))
    for _ in range(14):
        start = int(rng.uniform(0, duration * 0.55) * SR)
        note = tone(
            float(rng.choice([1568, 2093, 2637, 3136])), 0.25, harmonics=(1.0, 0.2), decay=14.0
        )
        out[start : start + note.size] += note[: out.size - start] * rng.uniform(0.3, 0.8)
    return _norm(out, 0.55)


def stamp(duration: float = 0.45) -> Array:
    return _norm(0.8 * pop(duration)[: int(duration * SR)] + 0.6 * kick(duration), 0.85)


EFFECTS: dict[str, Callable[[], Array]] = {
    "whoosh": whoosh,
    "pop": pop,
    "tick": tick,
    "impact": impact,
    "riser": riser,
    "sparkle": sparkle,
    "stamp": stamp,
}


# ------------------------------------------------------------------ music bed

CHORDS = ((57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62))  # Am F C G (MIDI)


def _hz(midi: int) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def music_bed(duration: float, *, bpm: float = 104.0, seed: int = 4) -> Array:
    """Stereo (n, 2) loop: pad, bass, soft drums and a pluck arpeggio, faded at both ends."""
    beat = 60.0 / bpm
    bar = 4 * beat
    total = int(duration * SR)
    left, right = np.zeros(total), np.zeros(total)
    rng = np.random.default_rng(seed)

    def put(buf: Array, sample: Array, at_s: float, gain: float) -> None:
        i = int(at_s * SR)
        if i >= total:
            return
        chunk = sample[: total - i]
        buf[i : i + chunk.size] += chunk * gain

    k, c, h = kick(), clap(), hat()
    bars = int(duration / bar) + 1
    for b in range(bars):
        t0, chord = b * bar, CHORDS[b % 4]
        for note in chord:  # pad: two slightly detuned voices, one per channel
            tt = _t(bar + 0.4)
            for buf, detune in ((left, 0.996), (right, 1.004)):
                f = _hz(note) * detune
                saw = 2 * ((tt * f) % 1.0) - 1
                voice = (
                    _lowpass(saw, 0.025)
                    * np.minimum(1.0, tt * 6)
                    * np.minimum(1.0, (bar + 0.4 - tt) * 3)
                )
                put(buf, voice, t0, 0.07)
        for i in range(8):
            put(
                left,
                tone(_hz(chord[0] - 12), beat * 0.48, harmonics=(1.0, 0.35), decay=4),
                t0 + i * beat / 2,
                0.20,
            )
            put(
                right,
                tone(_hz(chord[0] - 12), beat * 0.48, harmonics=(1.0, 0.35), decay=4),
                t0 + i * beat / 2,
                0.20,
            )
        for i in range(16):
            note = chord[int(rng.integers(0, 3))] + 12
            pluck = tone(_hz(note), beat * 0.4, harmonics=(1.0, 0.5, 0.2), decay=9)
            put(left if i % 2 else right, pluck, t0 + i * beat / 4, 0.045)
        for beat_i in range(4):
            if beat_i in (0, 2):
                put(left, k, t0 + beat_i * beat, 0.55)
                put(right, k, t0 + beat_i * beat, 0.55)
            if beat_i in (1, 3):
                put(left, c, t0 + beat_i * beat, 0.35)
                put(right, c, t0 + beat_i * beat, 0.35)
            for half in (0, 0.5):
                put(left, h, t0 + (beat_i + half) * beat, 0.16 if half else 0.22)
                put(right, h, t0 + (beat_i + half) * beat, 0.16 if half else 0.22)
    stereo = np.stack([_fade(left, 0.4, 0.8), _fade(right, 0.4, 0.8)], axis=1)
    return stereo * (0.7 / (float(np.max(np.abs(stereo))) or 1.0))


# ------------------------------------------------------------------ files


def write_wav(path: Path, samples: Array) -> Path:
    """16-bit PCM WAV, mono (n,) or stereo (n, 2)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = np.clip(samples, -1.0, 1.0)
    pcm = (data * 32767).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1 if pcm.ndim == 1 else pcm.shape[1])
        handle.setsampwidth(2)
        handle.setframerate(SR)
        handle.writeframes(pcm.tobytes())
    return path


def render_effect(name: str, path: Path) -> Path:
    if name not in EFFECTS:
        raise KeyError(f"unknown sound effect {name!r}; available: {sorted(EFFECTS)}")
    return write_wav(path, EFFECTS[name]())
