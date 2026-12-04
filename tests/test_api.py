from fastapi.testclient import TestClient
import app.main as main

client = TestClient(main.app)


def test_bundled_game_is_listed_and_playable(tmp_path, monkeypatch):
    build = tmp_path / "expanded-steinsgate"
    build.mkdir()
    (build / "index.html").write_text("<html>Playable</html>")
    monkeypatch.setattr(main, "BUNDLED_BUILDS", tmp_path)

    games = client.get("/api/games").json()["games"]
    bundled = next(game for game in games if game["game_id"] == "expanded-steinsgate")
    assert bundled["has_web_build"] is True
    assert bundled["report"]["title"] == "Expanded Steins Gate"

    assert client.get("/api/games/expanded-steinsgate").status_code == 200
    assert "/builds/expanded-steinsgate/index.html" in client.get(
        "/play/expanded-steinsgate"
    ).text
    assert client.get("/builds/expanded-steinsgate/index.html").text == "<html>Playable</html>"


def test_unknown_build_ids_are_not_served():
    assert client.get("/builds/not-a-game/index.html").status_code == 404

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

def test_upload_valid_game_zip(tmp_path, monkeypatch):
    import io, zipfile
    monkeypatch.setattr(main, "UPLOADS", tmp_path / "uploads")
    memory = io.BytesIO()
    with zipfile.ZipFile(memory, "w") as z:
        z.writestr("Demo/game/script.rpy", "define config.version = '8.1.0'\nlabel start:\n    return")
    memory.seek(0)
    response = client.post("/api/uploads", files={"file": ("demo.zip", memory, "application/zip")})
    assert response.status_code == 200
    body = response.json()
    assert body["report"]["is_renpy"] is True
    assert body["report"]["engine_version"] == "8.1.0"

def test_rejects_non_zip():
    response = client.post("/api/uploads", files={"file": ("demo.txt", b"hello", "text/plain")})
    assert response.status_code == 400


def test_list_games_after_upload():
    response = client.get("/api/games")
    assert response.status_code == 200
    assert "games" in response.json()
