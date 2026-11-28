"""Cut-rhythm and loudness metrics of reference Shorts: python scripts_dev/ref_metrics.py a.mp4 ..."""

import json
import re
import statistics
import subprocess
import sys


def probe(path: str) -> dict:
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,r_frame_rate,duration",
            "-of",
            "json",
            path,
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    s = json.loads(out)["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    return {
        "w": s["width"],
        "h": s["height"],
        "fps": round(int(num) / int(den), 2),
        "dur": float(s["duration"]),
    }


def cuts(path: str, threshold: float = 0.28) -> list[float]:
    err = subprocess.run(
        [
            "ffmpeg",
            "-i",
            path,
            "-vf",
            f"select='gt(scene,{threshold})',showinfo",
            "-an",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    ).stderr
    return [float(m) for m in re.findall(r"pts_time:([\d.]+)", err)]


def loudness(path: str) -> str:
    err = subprocess.run(
        ["ffmpeg", "-i", path, "-af", "ebur128=peak=true", "-vn", "-f", "null", "-"],
        capture_output=True,
        text=True,
    ).stderr
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    return i[-1] if i else "?"


def metrics(path: str, threshold: float = 0.28) -> dict:
    p = probe(path)
    c = cuts(path, threshold)
    pts = [0.0, *c, p["dur"]]
    shots = [b - a for a, b in zip(pts, pts[1:], strict=False)]
    return {
        "file": path.split("/")[-1].split("\\")[-1],
        **p,
        "cuts": len(c),
        "cuts_per_s": round(len(c) / p["dur"], 2),
        "median_shot_s": round(statistics.median(shots), 2),
        "longest_shot_s": round(max(shots), 2),
        "first_cut_s": round(c[0], 2) if c else None,
        "lufs": loudness(path),
        "cut_times": [round(x, 1) for x in c],
    }


if __name__ == "__main__":
    for f in sys.argv[1:]:
        m = metrics(f)
        print({k: v for k, v in m.items() if k != "cut_times"})
        print("  cuts at", m["cut_times"][:60])
