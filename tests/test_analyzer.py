from pathlib import Path
from app.analyzer import analyze_game

def test_detects_basic_renpy_game(tmp_path):
    game = tmp_path / "sample" / "game"
    game.mkdir(parents=True)
    (game / "script.rpy").write_text("define config.version = '8.2.3'\nlabel start:\n    return")
    (game / "bg.png").write_bytes(b"fake")
    (game / "archive.rpa").write_bytes(b"fake")
    report = analyze_game(tmp_path / "sample")
    assert report["is_renpy"] is True
    assert report["engine_version"] == "8.2.3"
    assert report["files"][".rpy"] == 1
    assert report["files"][".rpa"] == 1

def test_rejects_non_game_folder(tmp_path):
    (tmp_path / "readme.txt").write_text("not a game")
    report = analyze_game(tmp_path)
    assert report["is_renpy"] is False
