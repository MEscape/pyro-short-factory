"""Curated music collection: download, analyse, catalogue, pick by content and pacing, cut a bed.

The owner states permission to use music of the YouTube creator YungBrooke (spelled "Yung Broke"
in the brief); every track keeps its source URL, creator and the licence note "owner states
permission". Tracks that are remakes of other artists' songs are left out on purpose. User-supplied
music goes through the same analysis (`add_user_track`). Mood tags of the curated tracks come from
the creator's own titles; tempo, key, loudness and the start point are measured. Sound is judged by
these measurements, not by ear.
"""

import json
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from scipy import signal

SR = 22_050
ROOT = Path(__file__).resolve().parents[3] / "library" / "assets" / "music"
CATALOGUE = ROOT / "catalogue.json"
NOTE = "owner states permission to use music of the YouTube creator YungBrooke (Yung Broke)"

# id -> (title as published, mood tags). Remakes and edits of other artists' songs are excluded.
CURATED: dict[str, tuple[str, tuple[str, ...]]] = {
    "6GUztSf_iT8": ("Sleepless", ("sleepless", "atmospheric", "night", "melodic")),
    "9qmCQlVb12I": (
        "Atmospheric Sentimental Choir Beat",
        ("atmospheric", "choir", "sentimental", "slow"),
    ),
    "rhiCg_Q75u8": ("Kontraband", ("atmospheric", "epic", "synth", "pad")),
    "BxfdI9JPo1I": (
        "Deep Emotional Synth/Pad Instrumental",
        ("atmospheric", "emotional", "pad", "slow"),
    ),
    "r-h6peoTj_0": ("Kingdom", ("atmospheric", "ambient", "epic")),
    "yI9lLHR2-rA": ("M4L", ("driving", "catchy", "hiphop")),
    "ej8oI8zzkvw": ("Look Ahead", ("driving", "motivational")),
    "b6qPB3e03kE": ("In The Sky", ("driving", "melodic")),
    "dn8kU4TtL24": ("Wake Up", ("hype", "banger", "808", "synth")),
    "nBEi5HCMqpY": ("No Worries", ("hype", "party", "drop")),
    "X9Hxv5OMyg4": ("Saturday", ("hype", "club", "808")),
    "YxVQjwKwCFY": ("Night Life", ("hype", "club", "night", "synth")),
    "yMeLg60y8iw": ("in love with the beach", ("chill", "lofi", "sad")),
    "WF8xE-gN0p4": ("Beautiful Lie", ("chill", "piano", "arp", "melodic")),
    "P8Y5X2qm6eU": ("R.O.S.E", ("chill", "thoughtful", "hiphop")),
    "PHjrf4qx4Pw": ("Dream Big", ("epic", "motivational", "driving")),
    "PXhARLpIqn8": ("Justice", ("epic", "dark", "orchestral")),
}


@dataclass
class Track:
    id: str
    title: str
    path: str
    moods: list[str]
    creator: str
    source_url: str
    license: str
    duration_s: float = 0.0
    bpm: float = 0.0
    beat_offset_s: float = 0.0  # first beat after the start point
    key: str = ""
    lufs: float = 0.0
    energy: float = 0.0  # 0 calm .. 1 intense, from loudness range and tempo
    brightness: float = 0.0  # spectral centroid in kHz
    start_s: float = (
        0.0  # a good place to enter: bar-aligned, where the track is already at its level
    )
    note: str = NOTE
    origin: str = "third_party"
    extra: dict[str, str] = field(default_factory=dict)


def download(ids: list[str] | None = None, dest: Path = ROOT / "files") -> list[Path]:
    import truststore
    import yt_dlp

    truststore.inject_into_ssl()
    dest.mkdir(parents=True, exist_ok=True)
    opts = {"outtmpl": str(dest / "%(id)s.%(ext)s"), "format": "ba[ext=m4a]/ba", "quiet": True, "noprogress": True, "no_warnings": True,
            "writeinfojson": True, "nopart": True}  # fmt: skip
    got = []
    with yt_dlp.YoutubeDL(opts) as ydl:
        for vid in ids or list(CURATED):
            try:
                info = ydl.extract_info(f"https://www.youtube.com/watch?v={vid}", download=True)
                got.append(Path(ydl.prepare_filename(info)))
            except Exception:  # noqa: BLE001 - one unavailable track does not stop the others
                continue
    return got


def _decode(path: Path, seconds: float = 120.0) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-t", str(seconds), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout  # fmt: skip
    return np.frombuffer(raw, dtype=np.float32)


def _loudness(path: Path) -> float:
    err = subprocess.run(
        ["ffmpeg", "-i", str(path), "-af", "ebur128", "-vn", "-f", "null", "-"],
        capture_output=True,
        text=True,
    ).stderr
    marks = [float(x) for x in err.split("I:")[-1].split()[:1]] if "I:" in err else [0.0]
    return marks[0]


MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def estimate_key(y: np.ndarray) -> str:
    spec = np.abs(np.fft.rfft(y[: SR * 60] * np.hanning(min(len(y), SR * 60))))
    freqs = np.fft.rfftfreq(min(len(y), SR * 60), 1 / SR)
    chroma = np.zeros(12)
    for f, m in zip(
        freqs[(freqs > 55) & (freqs < 2000)], spec[(freqs > 55) & (freqs < 2000)], strict=True
    ):
        chroma[int(round(12 * np.log2(f / 261.63))) % 12] += m
    best = max(
        (
            (np.corrcoef(np.roll(p, k), chroma)[0, 1], f"{NAMES[k]} {mode}")
            for k in range(12)
            for p, mode in ((MAJOR, "major"), (MINOR, "minor"))
        )
    )
    return best[1]


def estimate_tempo(y: np.ndarray) -> tuple[float, float]:
    """(BPM, time of the first beat) from the onset envelope's autocorrelation."""
    hop = 512
    _, _, z = signal.stft(y, SR, nperseg=1024, noverlap=1024 - hop)
    mag = np.abs(z)
    flux = np.maximum(np.diff(np.log1p(mag * 50), axis=1), 0).sum(axis=0)
    flux = flux - np.convolve(flux, np.ones(21) / 21, mode="same")
    flux = np.maximum(flux, 0)
    fps = SR / hop
    ac = np.correlate(flux, flux, mode="full")[len(flux) - 1 :]
    lo, hi = int(fps * 60 / 180), int(fps * 60 / 70)
    lag = lo + int(np.argmax(ac[lo:hi]))
    bpm = 60 * fps / lag
    while bpm < 80:
        bpm *= 2
    while bpm > 160:
        bpm /= 2
    period = fps * 60 / bpm
    scores = [flux[int(p) :: max(int(round(period)), 1)].sum() for p in range(int(round(period)))]
    return round(float(bpm), 1), round(float(np.argmax(scores)) / fps, 3)


def analyse(path: Path) -> dict[str, float | str]:
    y = _decode(path)
    bpm, offset = estimate_tempo(y)
    csum = np.cumsum(np.insert(y.astype(np.float64) ** 2, 0, 0.0))
    rms = np.sqrt((csum[SR:] - csum[:-SR]) / SR)[:: SR // 2]
    spec = np.abs(np.fft.rfft(y[SR * 10 : SR * 20] if len(y) > SR * 20 else y))
    freqs = np.fft.rfftfreq(len(y[SR * 10 : SR * 20]) if len(y) > SR * 20 else len(y), 1 / SR)
    centroid = float((freqs * spec).sum() / max(spec.sum(), 1e-9)) / 1000
    bar = 4 * 60 / bpm
    level = np.percentile(rms, 60)
    first_loud = next((i / 2 for i, v in enumerate(rms) if v >= level * 0.8), 0.0)
    start = offset + bar * np.ceil(max(first_loud - offset, 0) / bar)
    energy = float(np.clip((bpm - 70) / 90 * 0.5 + (np.mean(rms) / 0.2) * 0.5, 0, 1))
    return {"bpm": bpm, "beat_offset_s": round(offset, 3), "key": estimate_key(y), "lufs": _loudness(path), "energy": round(energy, 2),
            "brightness": round(centroid, 2), "start_s": round(float(start), 2), "duration_s": round(len(y) / SR, 1)}  # fmt: skip


def build_catalogue(files: Path = ROOT / "files") -> list[Track]:
    tracks = []
    for vid, (title, moods) in CURATED.items():
        found = next((f for f in files.glob(f"{vid}.*") if f.suffix != ".json"), None)
        if found is None:
            continue
        info = {}
        meta = files / f"{vid}.info.json"
        if meta.exists():
            info = json.loads(meta.read_text(encoding="utf-8"))
        t = Track(
            vid,
            title,
            str(found),
            list(moods),
            info.get("uploader", "YungBrooke"),
            f"https://www.youtube.com/watch?v={vid}",
            NOTE.split(" to ")[0],
        )
        for k, v in analyse(found).items():
            setattr(t, k, v)
        t.license = "owner states permission"
        tracks.append(t)
    ROOT.mkdir(parents=True, exist_ok=True)
    CATALOGUE.write_text(
        json.dumps([asdict(t) for t in tracks], ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return tracks


def load(catalogue: Path = CATALOGUE) -> list[Track]:
    if not catalogue.exists():
        return []
    return [Track(**t) for t in json.loads(catalogue.read_text(encoding="utf-8"))]


def auto_moods(t: Track) -> list[str]:
    out = []
    if t.bpm >= 120 and t.energy >= 0.55:
        out.append("hype")
    elif t.bpm >= 95:
        out.append("driving")
    if t.energy < 0.35:
        out.append("chill")
    if t.brightness < 1.2 or t.energy < 0.3:
        out.append("atmospheric")
    return out or ["driving"]


def add_user_track(path: Path, title: str, moods: list[str] | None = None) -> Track:
    """Analyse a user's own music and add it to the catalogue (licence: user supplied)."""
    t = Track(
        f"user_{path.stem}", title, str(path), moods or [], "user", str(path), "user supplied"
    )
    t.note, t.origin = "uploaded by the user", "user"
    for k, v in analyse(path).items():
        setattr(t, k, v)
    t.moods = moods or auto_moods(t)
    tracks = [x for x in load() if x.id != t.id] + [t]
    CATALOGUE.write_text(
        json.dumps([asdict(x) for x in tracks], ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return t


def pick(
    tracks: list[Track], mood: str, speech_wpm: float = 150.0, avoid: set[str] | None = None
) -> Track | None:
    """Best track for a mood and a speaking pace: mood match first, then tempo near the pace."""
    avoid = avoid or set()
    words = set(mood.lower().replace(",", " ").split())
    pace_bpm = 100 + (speech_wpm - 130) * 0.5  # brisk speech wants a driving tempo

    def score(t: Track) -> float:
        match = len(words & set(t.moods)) * 3
        return match - abs(t.bpm - pace_bpm) / 40 - (2 if t.id in avoid else 0)

    ranked = sorted((t for t in tracks if Path(t.path).exists()), key=score, reverse=True)
    return ranked[0] if ranked else None


def prepare_bed(
    track: Track, duration_s: float, out: Path, *, fade_in: float = 0.4, fade_out: float = 1.5
) -> Path:
    """The music for one Short: from the track's start point, faded in and out, mono-compatible stereo WAV."""
    fade_start = max(duration_s - fade_out, 0.0)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{track.start_s:.3f}", "-i", track.path, "-t", f"{duration_s + 0.5:.3f}",
                    "-af", f"afade=t=in:d={fade_in},afade=t=out:st={fade_start:.3f}:d={fade_out},aresample=48000", "-c:a", "pcm_s16le", str(out)],
                   check=True, capture_output=True)  # fmt: skip
    return out


def beat_times(track: Track, start_in_bed: float = 0.0, duration_s: float = 30.0) -> list[float]:
    """Beat times on the bed's timeline (bed starts at `track.start_s`, which lies on a bar)."""
    period = 60.0 / track.bpm
    return [round(start_in_bed + k * period, 3) for k in range(int(duration_s / period))]
