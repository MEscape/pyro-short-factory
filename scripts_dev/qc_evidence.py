"""Pixel/mix QC and music evidence of a finished Short: python scripts_dev/qc_evidence.py video workdir out.json"""
import json, sys
from pathlib import Path
from pyro_studio.quality import pixel_qc

video, work, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
record = video.with_suffix(".render.json")
rec = json.loads(record.read_text(encoding="utf-8"))
findings = pixel_qc.analyse(video, record, work)
bed, voice = work / "music_bed.wav", work / "voice.wav"
result = {
    "music": rec.get("music"),
    "voice_minus_ducked_music_db": round(pixel_qc.speech_masking_db(voice, bed), 1) if bed.exists() else None,
    "music_gaps": pixel_qc.music_gaps(bed) if bed.exists() else None,
    "sfx_count": len(rec["sfx"]), "sfx_per_second": round(len(rec["sfx"]) / rec["duration_s"], 2),
    "sfx_categories": sorted({e["category"] for e in rec["sfx"]}),
    "cuts_aligned_to_beats": [n for n in rec["plan"]["notes"] if "beat" in n],
    "findings": [f.__dict__ for f in findings],
}
out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in result.items() if k != "findings"}, ensure_ascii=False)); print([f"{f.severity}:{f.kind}" for f in findings])
