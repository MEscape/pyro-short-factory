import pytest

from pyro_studio.cli import _parser, main


def test_parser_builds_and_every_command_parses() -> None:
    parser = _parser()
    for argv in (
        ["new", "t"],
        ["add-source", "v.mp4"],
        ["transcribe"],
        ["plan"],
        ["show"],
        ["remove", "seg_1"],
        ["move", "seg_1", "0"],
        ["undo"],
        ["redo"],
        ["fetch-footage", "https://x"],
        ["fetch-image", "https://x", "--creator", "Shop"],
        ["build-short", "o.mp4", "--product", "ast_1", "--voice-speed", "1.1"],
        ["render", "o.mp4"],
    ):
        assert parser.parse_args(["--project", "p", *argv]).cmd == argv[0]


def test_unknown_command_is_rejected() -> None:
    with pytest.raises(SystemExit):
        _parser().parse_args(["--project", "p", "explode"])


def test_new_then_show_roundtrip(tmp_path, capsys) -> None:
    folder = str(tmp_path / "proj")
    assert main(["--project", folder, "new", "Test"]) == 0
    assert main(["--project", folder, "show"]) == 0
    assert "created" in capsys.readouterr().out


def test_missing_project_is_a_clean_error(tmp_path, capsys) -> None:
    assert main(["--project", str(tmp_path / "nope"), "show"]) == 1
    assert "error" in capsys.readouterr().err


def test_item_pairs_are_parsed_and_malformed_ones_rejected() -> None:
    from pyro_studio.cli import _parse_items
    from pyro_studio.creative.build import BuildError

    assert _parse_items(["Pyro Kiste=ast_1", " Dicke Brummer XXL = ast_2 "]) == {
        "Pyro Kiste": "ast_1",
        "Dicke Brummer XXL": "ast_2",
    }
    for bad in ("nope", "=ast_1", "name="):
        with pytest.raises(BuildError):
            _parse_items([bad])


def test_chat_and_review_commands_parse() -> None:
    parser = _parser()
    assert parser.parse_args(["--project", "p", "chat", "mach es schneller", "--dry-run"]).dry_run
    assert parser.parse_args(["--project", "p", "make", "r.mp4", "o.mp4"]).voice_speed is None
