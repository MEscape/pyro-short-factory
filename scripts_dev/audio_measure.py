"""Measure the speech enhancement on a real recording: noise floor in a pause and level on speech,
before and after the chain. python scripts_dev/audio_measure.py raw.mp4 pause_start pause_end speech_start speech_end"""
import json, re, subprocess, sys
from pyro_studio.render.cut import SPEECH_CHAIN

raw = sys.argv[1]
ps, pe, ss, se = (float(x) for x in sys.argv[2:6])

def rms(af: str, a: float, b: float) -> float:
    err = subprocess.run(["ffmpeg", "-ss", str(a), "-t", str(b - a), "-i", raw, "-af", f"{af}astats=metadata=0", "-vn", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.findall(r"RMS level dB:\s+(-?[\d.]+)", err)[-1])

out = {}
for name, chain in (("raw", ""), ("enhanced", SPEECH_CHAIN + ",")):
    out[name] = {"pause_rms_db": rms(chain, ps, pe), "speech_rms_db": rms(chain, ss, se)}
out["noise_floor_change_db"] = round(out["enhanced"]["pause_rms_db"] - out["raw"]["pause_rms_db"], 1)
out["speech_level_change_db"] = round(out["enhanced"]["speech_rms_db"] - out["raw"]["speech_rms_db"], 1)
print(json.dumps(out, indent=1))
