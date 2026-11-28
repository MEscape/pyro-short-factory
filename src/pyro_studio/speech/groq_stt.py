"""Speech to text through Groq's hosted Whisper. Cloud service: the audio leaves this machine.

The API key is read from the environment (`GROQ_API_KEY` or `MEDIA_HOUSE_SECRET_GROQ_API_KEY`)
and is never logged or stored in the project.
"""

import json
import os
import subprocess
import urllib.request
import uuid
from pathlib import Path
from typing import Any

import truststore

from pyro_studio.project.models import Transcript, Word

ENDPOINT = "https://api.groq.com/openai/v1/audio/transcriptions"
MODEL = "whisper-large-v3-turbo"
KEY_VARIABLES = ("GROQ_API_KEY", "MEDIA_HOUSE_SECRET_GROQ_API_KEY")


class SpeechError(RuntimeError):
    pass


def extract_audio(video: Path, out: Path) -> Path:
    """16 kHz mono speech audio, small enough for the upload limit."""
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(video),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-b:a",
        "48k",
        str(out),
    ]
    done = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise SpeechError(f"ffmpeg audio extraction failed: {done.stderr.strip()[:300]}")
    return out


def api_key() -> str:
    for name in KEY_VARIABLES:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    raise SpeechError(f"set one of {', '.join(KEY_VARIABLES)}")


def words_from_response(payload: dict[str, Any]) -> tuple[Word, ...]:
    words = []
    for i, w in enumerate(payload.get("words", [])):
        start, end = round(w["start"] * 1_000_000), round(w["end"] * 1_000_000)
        words.append(
            Word(
                id=f"w{i:05d}",
                text=str(w["word"]).strip(),
                start_us=start,
                end_us=max(end, start + 1),
            )
        )
    if not words:
        raise SpeechError("transcription returned no words")
    return tuple(words)


def transcribe(audio: Path, source_id: str, *, language: str = "de") -> Transcript:
    truststore.inject_into_ssl()
    boundary = uuid.uuid4().hex
    fields = [
        ("model", MODEL),
        ("language", language),
        ("response_format", "verbose_json"),
        ("temperature", "0"),
        ("timestamp_granularities[]", "word"),
    ]
    body = b"".join(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, v in fields
    )
    body += (
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{audio.name}"\r\n'
            "Content-Type: audio/mpeg\r\n\r\n"
        ).encode()
        + audio.read_bytes()
        + f"\r\n--{boundary}--\r\n".encode()
    )
    request = urllib.request.Request(
        ENDPOINT,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key()}",
            "User-Agent": "pyro-studio/0.1",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:  # noqa: S310
            payload = json.loads(response.read())
    except OSError as error:
        raise SpeechError(f"Groq request failed: {type(error).__name__}") from error
    return Transcript(
        source_id=source_id,
        language=language,
        engine=f"groq/{MODEL}",
        ran_on="groq-cloud",
        words=words_from_response(payload),
    )
