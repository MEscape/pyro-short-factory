"""Write docs/evidence/README.md from the per-round metrics and reviews."""

import json
from pathlib import Path

root = Path("docs/evidence")
BEFORE = {
    "aldi": "0.67 graphics/s, one background, no cuts between visuals, no transitions, no B-roll (earlier build, `docs/BACKLOG.md`)",
    "hammer": "0.27 graphics/s, longest still 8.6 s, no transitions, no B-roll (earlier build)",
    "aldi_final": "same recording, one more round with the final code (music levels, payoff, fixes)",
    "aldi_rules_fallback": "rules director only (the language-model answer was invalid in that run; fixed afterwards)",
    "hammer_crashed_run": "an earlier Hammer loop that crashed in round 3 on an unreadable stock clip (fixed); rounds 1 and 2 kept",
}
lines = [
    "# Evidence: rounds on the two real recordings",
    "",
    "Written by `scripts_dev/evidence_table.py` from `docs/evidence/<clip>/round_N/{metrics,review}.json`. Each round folder also holds `plan.json` and `contact_sheet.jpg` (24 frames of the finished Short).",
    "Targets (`docs/REFERENCE_ANALYSIS.md`): shot changes at least 0.7 per second, visual events at least 1.2 per second, longest still at most 2.5 s, at least 4 transition kinds, speaker at most 40 %, footage at least 20 %, loudness -15 to -10.5 LUFS.",
    "The review is by a vision model of another family than the director; its scores are 1 to 10. Sound was not heard; loudness is measured.",
    "",
]
for clip in ("aldi", "hammer", "aldi_final", "aldi_rules_fallback", "hammer_crashed_run"):
    folder = root / clip
    if not folder.exists():
        continue
    lines += [f"## {clip}", "", f"Before: {BEFORE[clip]}", "", "| Round | Plan | Shots | Cuts/s | Events/s | Longest still | Transition kinds | Speaker | Footage | LUFS | Review | Failures |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(folder.glob("round_*")):
        m = json.loads((r / "metrics.json").read_text(encoding="utf-8"))
        rv = json.loads((r / "review.json").read_text(encoding="utf-8")) if (r / "review.json").exists() else None
        scores = "-" if rv is None else f"{rv['verdict']}, avg {sum(rv['scores'].values()) / len(rv['scores']):.1f}"
        lines.append(
            f"| {r.name.split('_')[1]} | {m.get('plan_source')} | {m['shots']} | {m['shot_changes_per_s']} | {m['visual_events_per_s']} | {m['longest_still_s']} s | {m['transition_kinds']} | {m['speaker_share']:.0%} | {m['footage_share']:.0%} | {m.get('lufs')} | {scores} | {'; '.join(m['failures']) or 'none'} |"
        )
    lines.append("")
    for r in sorted(folder.glob("round_*")):
        lines.append(f"![{clip} {r.name}]({clip}/{r.name}/contact_sheet.jpg)")
    lines.append("")
(root / "README.md").write_text("\n".join(lines), encoding="utf-8")
print("written")
