import wave
from pathlib import Path

import numpy as np
import pytest

from pyro_studio.audio import synth


@pytest.mark.parametrize("name", sorted(synth.EFFECTS))
def test_effect_is_audible_bounded_and_deterministic(name: str) -> None:
    a, b = synth.EFFECTS[name](), synth.EFFECTS[name]()
    assert np.array_equal(a, b)
    assert 0.02 < np.max(np.abs(a)) <= 1.0
    assert 0.03 < a.size / synth.SR < 2.0
    assert np.all(np.isfinite(a))


def test_music_bed_length_stereo_and_headroom() -> None:
    bed = synth.music_bed(6.0)
    assert bed.shape == (6 * synth.SR, 2)
    assert 0.3 < np.max(np.abs(bed)) <= 0.71
    assert np.abs(bed[: synth.SR // 20]).max() < 0.1  # faded in
    assert not np.array_equal(bed[:, 0], bed[:, 1])  # stereo width


def test_wav_roundtrip(tmp_path: Path) -> None:
    path = synth.write_wav(tmp_path / "a" / "x.wav", synth.pop())
    with wave.open(str(path)) as handle:
        assert (handle.getnchannels(), handle.getframerate(), handle.getsampwidth()) == (
            1,
            synth.SR,
            2,
        )


def test_unknown_effect_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(KeyError, match="unknown sound effect"):
        synth.render_effect("laser", tmp_path / "x.wav")
