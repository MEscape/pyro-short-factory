from pathlib import Path

from pyro_studio.resolve_export import export_fcpxml, validate_fcpxml


def _fixture(tmp_path: Path):  # type: ignore[no-untyped-def]
    files = {n: tmp_path / n for n in ("raw.mp4", "stock.mp4", "card.png", "ov.webm", "mix.wav")}
    for f in files.values():
        f.write_bytes(b"x")
    plan = {"duration_s": 6.0, "shots": [
        {"id": "s0", "start_s": 0.0, "end_s": 2.0, "visual": {"kind": "speaker"}, "reason": "hook"},
        {"id": "s1", "start_s": 2.0, "end_s": 4.0, "visual": {"kind": "stock_video"}, "reason": "b-roll"},
        {"id": "s2", "start_s": 4.0, "end_s": 6.0, "visual": {"kind": "product_image"}, "reason": "product"},
    ]}  # fmt: skip
    record = {"shots": [{"intent": "hook"}, {"intent": "b-roll"}, {"intent": "product"}]}
    media = {"s0": files["raw.mp4"], "s1": files["stock.mp4"], "s2": files["card.png"], "overlay": files["ov.webm"], "soundtrack": files["mix.wav"], "s0#in": 7.5}
    return plan, record, media


def test_fcpxml_is_written_and_validates(tmp_path: Path) -> None:
    plan, record, media = _fixture(tmp_path)
    out = export_fcpxml(plan, record, media, tmp_path / "short.fcpxml")
    text = out.read_text(encoding="utf-8")
    assert 'version="1.9"' in text and text.count("<asset-clip") == 5  # 3 shots + graphics + sound
    assert 'lane="1"' in text and 'lane="-1"' in text and 'start="7507/1000s"' not in text
    assert validate_fcpxml(out, 3, 6.0) == []


def test_validation_reports_missing_files_and_wrong_length(tmp_path: Path) -> None:
    plan, record, media = _fixture(tmp_path)
    out = export_fcpxml(plan, record, media, tmp_path / "short.fcpxml")
    media["s1"].unlink()
    problems = validate_fcpxml(out, 4, 9.0)
    assert any("missing file" in p for p in problems) and any("4" in p for p in problems) and any("ends at" in p for p in problems)
    out.write_text("<fcpxml>", encoding="utf-8")
    assert "not well-formed" in validate_fcpxml(out, 3, 6.0)[0]
