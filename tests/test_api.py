from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

def test_upload_valid_game_zip(tmp_path):
    import io, zipfile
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
