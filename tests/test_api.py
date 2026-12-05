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
    player_page = client.get("/play/expanded-steinsgate").text
    assert "/builds/expanded-steinsgate/index.html" in player_page
    assert 'event.data.type === "renpy-game-quit"' in player_page
    assert "event.source !== gameFrame.contentWindow" in player_page
    assert client.get("/builds/expanded-steinsgate/index.html").text == "<html>Playable</html>"


def test_unknown_build_ids_are_not_served():
    assert client.get("/builds/not-a-game/index.html").status_code == 404

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_homepage_displays_configured_upload_limit(monkeypatch):
    monkeypatch.setattr(main, "MAX_UPLOAD_MB", 123)
    response = client.get("/")
    assert response.status_code == 200
    assert "Maximum upload: 123 MB" in response.text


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


def test_upload_renpy_apk_archive(tmp_path, monkeypatch):
    import io, zipfile
    monkeypatch.setattr(main, "UPLOADS", tmp_path / "uploads")
    memory = io.BytesIO()
    with zipfile.ZipFile(memory, "w") as archive:
        archive.writestr("package/assets/game/script.rpy", "define config.version = '8.2.0'\nlabel start:\n    return")
    memory.seek(0)
    response = client.post("/api/uploads", files={"file": ("demo.apk", memory, "application/vnd.android.package-archive")})
    assert response.status_code == 200
    assert response.json()["report"]["engine_version"] == "8.2.0"


def test_upload_obfuscated_renpy_apk_layout(tmp_path, monkeypatch):
    import io, zipfile
    monkeypatch.setattr(main, "UPLOADS", tmp_path / "uploads")
    memory = io.BytesIO()
    with zipfile.ZipFile(memory, "w") as archive:
        archive.writestr("assets/x-android.json", '{"name":"Princess Protocol"}')
        archive.writestr("assets/x-renpy/x-common/x-start.rpyc", b"compiled engine")
        archive.writestr("assets/x-game/x-options.rpyc", b"compiled options")
    memory.seek(0)
    response = client.post("/api/uploads", files={"file": ("game.apk", memory, "application/vnd.android.package-archive")})
    assert response.status_code == 200
    game_id = response.json()["game_id"]
    assert response.json()["report"]["title"] == "Princess Protocol"
    assert (tmp_path / "uploads" / game_id / "extracted" / "assets" / "game" / "x-options.rpyc").is_file()


def test_local_conversion_builds_and_serves_web_game(tmp_path, monkeypatch):
    import io, zipfile
    from fastapi.testclient import TestClient

    uploads = tmp_path / "uploads"
    builds = tmp_path / "builds"
    sdk = tmp_path / "renpy-sdk"
    sdk.mkdir()
    launcher = sdk / "renpy.sh"
    launcher.write_text('#!/bin/sh\nmkdir -p "$5"\nprintf "<html>Playable</html>" > "$5/index.html"\n')
    launcher.chmod(0o755)
    monkeypatch.setattr(main, "UPLOADS", uploads)
    monkeypatch.setattr(main, "BUILDS", builds)
    monkeypatch.setenv("ENABLE_LOCAL_GAME_CONVERSION", "1")
    monkeypatch.setenv("RENPY_SDK", str(sdk))
    local_client = TestClient(main.app, client=("127.0.0.1", 12345))

    memory = io.BytesIO()
    with zipfile.ZipFile(memory, "w") as archive:
        archive.writestr("Demo/game/script.rpy", "define config.version = '8.1.0'\nlabel start:\n    return")
    memory.seek(0)
    upload = local_client.post("/api/uploads", files={"file": ("demo.zip", memory, "application/zip")})
    assert upload.status_code == 200
    game_id = upload.json()["game_id"]
    listed_game = next(game for game in local_client.get("/api/games").json()["games"] if game["game_id"] == game_id)
    assert listed_game["can_convert"] is True

    response = local_client.post(
        f"/api/games/{game_id}/convert",
        headers={"Origin": "http://testserver"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert local_client.get(f"/builds/{game_id}/index.html").text == "<html>Playable</html>"


def test_conversion_rejects_non_loopback_requests(monkeypatch):
    monkeypatch.setenv("ENABLE_LOCAL_GAME_CONVERSION", "1")
    response = client.post(
        "/api/games/00000000-0000-0000-0000-000000000001/convert",
        headers={"Origin": "http://testserver"},
    )
    assert response.status_code == 403


def test_conversion_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("ENABLE_LOCAL_GAME_CONVERSION", raising=False)
    response = client.post(
        "/api/games/00000000-0000-0000-0000-000000000001/convert",
        headers={"Origin": "http://testserver"},
    )
    assert response.status_code == 503


def test_rejects_non_game_archive():
    response = client.post("/api/uploads", files={"file": ("demo.txt", b"hello", "text/plain")})
    assert response.status_code == 400


def test_list_games_after_upload():
    response = client.get("/api/games")
    assert response.status_code == 200
    assert "games" in response.json()
