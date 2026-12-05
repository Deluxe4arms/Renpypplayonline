from pathlib import Path
from uuid import UUID, uuid4
from ipaddress import ip_address
from threading import Lock
import json
import os
import shutil
import zipfile
import subprocess
from fastapi import FastAPI, UploadFile, File, HTTPException, Request
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from app.analyzer import analyze_game

BASE = Path(__file__).resolve().parent.parent
UPLOADS = BASE / "data" / "uploads"
BUILDS = BASE / "data" / "builds"
BUNDLED_BUILDS = BASE / "app" / "static" / "games"
UPLOADS.mkdir(parents=True, exist_ok=True)
BUILDS.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "5201"))
MAX_EXTRACTED_MB = int(os.getenv("MAX_EXTRACTED_MB", "2048"))
MAX_ARCHIVE_FILES = 100_000
CONVERSION_LOCK = Lock()
BUILT_IN_GAME_REPORTS = {
    "expanded-steinsgate": {
        "is_renpy": True,
        "title": "Expanded Steins Gate",
        "engine_version": "Built with Ren'Py 8.5.3",
        "python_generation": "Python 3",
        "files": {".rpy": 5, ".rpyc": 5},
        "warnings": [],
        "web_readiness": "Browser-tested local build",
        "recommended_runtime": "Modern browser with WebAssembly",
    },
}
app = FastAPI(title="Universal Ren'Py Emulator MVP", version="0.1.0")
app.mount("/static", StaticFiles(directory=BASE / "app" / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "app" / "templates")


def build_directory(game_id: str) -> Path | None:
    if game_id in BUILT_IN_GAME_REPORTS:
        return BUNDLED_BUILDS / game_id
    try:
        normalized_id = str(UUID(game_id))
    except ValueError:
        return None
    if normalized_id != game_id.lower():
        return None
    return BUILDS / normalized_id


def is_local_request(request: Request) -> bool:
    if request.client is None:
        return False
    try:
        if not ip_address(request.client.host).is_loopback:
            return False
    except ValueError:
        return False
    return True


def conversion_enabled(request: Request) -> bool:
    if os.getenv("ENABLE_LOCAL_GAME_CONVERSION") != "1" or not is_local_request(request):
        return False
    sdk_value = os.getenv("RENPY_SDK", "").strip()
    if not sdk_value:
        return False
    launcher = Path(sdk_value).expanduser() / ("renpy.exe" if os.name == "nt" else "renpy.sh")
    return launcher.is_file()


def safe_extract_zip(zip_path: Path, destination: Path):
    destination_resolved = destination.resolve()
    with zipfile.ZipFile(zip_path) as archive:
        members = archive.infolist()
        if len(members) > MAX_ARCHIVE_FILES:
            raise HTTPException(413, f"Archive contains more than {MAX_ARCHIVE_FILES} files.")
        expanded_size = sum(member.file_size for member in members)
        if expanded_size > MAX_EXTRACTED_MB * 1024 * 1024:
            raise HTTPException(413, f"Archive expands beyond the {MAX_EXTRACTED_MB} MB limit.")
        for member in members:
            target = (destination / member.filename).resolve()
            if target != destination_resolved and destination_resolved not in target.parents:
                raise HTTPException(400, "Unsafe archive path detected; upload rejected.")
            # Reject symlink entries.
            mode = member.external_attr >> 16
            if (mode & 0o170000) == 0o120000:
                raise HTTPException(400, "Symbolic links are not accepted in uploaded ZIP files.")
        archive.extractall(destination)

def locate_game_root(root: Path) -> Path:
    if (root / "game").is_dir():
        return root
    if root.name.lower() == "game":
        return root.parent
    for game_dir in root.rglob("game"):
        if game_dir.is_dir():
            return game_dir.parent
    return root


def normalize_android_game_archive(root: Path) -> None:
    for game_dir in root.rglob("x-game"):
        if not game_dir.is_dir() or not (game_dir.parent / "x-renpy").is_dir():
            continue
        if (game_dir.parent / "game").exists():
            continue
        if not any(
            path.is_file() and path.suffix.lower() in {".rpy", ".rpyc", ".rpa"}
            for path in game_dir.rglob("*")
        ):
            continue
        game_dir.rename(game_dir.parent / "game")
        return


def uploaded_game_report(extracted_root: Path) -> dict:
    report = analyze_game(locate_game_root(extracted_root))
    for metadata_path in (
        extracted_root / "assets" / "x-android.json",
        extracted_root / "assets" / "game" / "x-cache" / "x-build_info.json",
    ):
        try:
            with metadata_path.open(encoding="utf-8") as metadata_file:
                metadata = json.loads(metadata_file.read(100_000))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if not isinstance(metadata, dict):
            continue
        title_found = False
        for key in ("name", "icon_name"):
            title = metadata.get(key)
            if isinstance(title, str) and title.strip():
                report["title"] = title.strip()
                title_found = True
                break
        if title_found:
            break
    report.pop("game_directory", None)
    return report


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse(
        request,
        "index.html",
        {"max_upload_mb": MAX_UPLOAD_MB},
    )

@app.get("/health")
async def health():
    return {"status": "ok", "service": "universal-renpy-emulator", "version": "0.1.0"}

@app.post("/api/uploads")
async def upload_game(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(400, "A filename is required.")
    suffix = Path(file.filename).suffix.lower()
    if suffix not in {".zip", ".apk"}:
        raise HTTPException(400, "Upload a Ren'Py game ZIP or Android APK.")
    game_id = str(uuid4())
    game_root = UPLOADS / game_id
    game_root.mkdir(parents=True)
    archive_path = game_root / "upload.zip"
    size = 0
    try:
        with archive_path.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_MB * 1024 * 1024:
                    raise HTTPException(413, f"Upload exceeds the {MAX_UPLOAD_MB} MB limit.")
                out.write(chunk)
        extract_dir = game_root / "extracted"
        extract_dir.mkdir()
        try:
            safe_extract_zip(archive_path, extract_dir)
        except zipfile.BadZipFile:
            raise HTTPException(400, "The uploaded file is not a valid ZIP or APK archive.")
        normalize_android_game_archive(extract_dir)
        report = uploaded_game_report(extract_dir)
        if not report["is_renpy"]:
            shutil.rmtree(game_root, ignore_errors=True)
            raise HTTPException(400, "No Ren'Py game files were found in this ZIP or APK.")
        return {"game_id": game_id, "filename": file.filename, "size_bytes": size, "report": report}
    except Exception:
        if game_root.exists():
            shutil.rmtree(game_root, ignore_errors=True)
        raise
    finally:
        await file.close()


@app.get("/api/games")
async def list_games(request: Request):
    can_convert = conversion_enabled(request)
    items = []
    for game_id, report in BUILT_IN_GAME_REPORTS.items():
        if (BUNDLED_BUILDS / game_id / "index.html").is_file():
            items.append({
                "game_id": game_id,
                "report": report,
                "has_web_build": True,
                "can_convert": False,
            })
    for game_root in UPLOADS.iterdir():
        extracted = game_root / "extracted"
        if not game_root.is_dir() or not extracted.is_dir():
            continue
        try:
            report = uploaded_game_report(extracted)
            if report["is_renpy"]:
                items.append({
                    "game_id": game_root.name,
                    "report": report,
                    "has_web_build": (BUILDS / game_root.name / "index.html").is_file(),
                    "can_convert": can_convert,
                })
        except Exception:
            continue
    return {"games": items}

@app.get("/api/games/{game_id}")
async def get_game(game_id: str):
    if game_id in BUILT_IN_GAME_REPORTS and (BUNDLED_BUILDS / game_id / "index.html").is_file():
        return {"game_id": game_id, "report": BUILT_IN_GAME_REPORTS[game_id]}
    root = UPLOADS / game_id / "extracted"
    if not root.is_dir():
        raise HTTPException(404, "Game not found.")
    report = uploaded_game_report(root)
    return {"game_id": game_id, "report": report}

@app.post("/api/games/{game_id}/convert")
def convert_game(game_id: str, request: Request):
    """Build a trusted local upload using an explicitly enabled Ren'Py SDK."""
    if os.getenv("ENABLE_LOCAL_GAME_CONVERSION") != "1":
        raise HTTPException(503, "Local game conversion is disabled.")
    if not is_local_request(request):
        raise HTTPException(403, "Conversion is available only from this computer.")
    origin = request.headers.get("origin")
    if not origin or origin.rstrip("/") != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Conversion requests must come from this site.")
    sdk_value = os.getenv("RENPY_SDK", "").strip()
    if not sdk_value:
        raise HTTPException(503, "Ren'Py SDK is not configured. Set RENPY_SDK to a trusted, installed SDK directory.")
    try:
        normalized_id = str(UUID(game_id))
    except ValueError:
        raise HTTPException(404, "Game not found.")
    if normalized_id != game_id.lower():
        raise HTTPException(404, "Game not found.")
    game_root = UPLOADS / normalized_id / "extracted"
    if not game_root.is_dir():
        raise HTTPException(404, "Game not found.")
    sdk = Path(sdk_value).expanduser().resolve()
    if not sdk.is_dir():
        raise HTTPException(503, "Configured RENPY_SDK directory does not exist.")
    # Only accept the SDK launcher from the configured SDK directory.
    launcher = sdk / ("renpy.exe" if os.name == "nt" else "renpy.sh")
    if not launcher.is_file():
        raise HTTPException(503, f"SDK launcher not found: {launcher.name}")
    project = locate_game_root(game_root)
    output = BUILDS / normalized_id
    if not CONVERSION_LOCK.acquire(blocking=False):
        raise HTTPException(409, "Another game is currently being converted. Try again shortly.")
    try:
        if output.exists():
            shutil.rmtree(output)
        output.mkdir(parents=True)
        command = [str(launcher), "launcher", "web_build", str(project), "--destination", str(output)]
        result = subprocess.run(command, cwd=str(sdk), capture_output=True, text=True, timeout=1800)
    except subprocess.TimeoutExpired:
        shutil.rmtree(output, ignore_errors=True)
        raise HTTPException(504, "Web conversion timed out after 30 minutes.")
    except OSError as exc:
        shutil.rmtree(output, ignore_errors=True)
        raise HTTPException(503, f"Could not start the configured Ren'Py SDK: {exc}") from exc
    finally:
        CONVERSION_LOCK.release()
    if result.returncode != 0:
        shutil.rmtree(output, ignore_errors=True)
        details = (result.stderr or result.stdout)[-4000:]
        raise HTTPException(422, f"Ren'Py web conversion failed.\n{details}")
    if not (output / "index.html").is_file():
        shutil.rmtree(output, ignore_errors=True)
        raise HTTPException(422, "Ren'Py finished without creating a web player. This game may not support web builds.")
    return {"status": "completed", "build_id": normalized_id}


@app.get("/play/{game_id}", response_class=HTMLResponse)
async def play_page(game_id: str):
    build = build_directory(game_id)
    if build is None or not build.is_dir():
        raise HTTPException(404, "No web build exists for this game yet.")
    index = build / "index.html"
    if not index.is_file():
        raise HTTPException(404, "Build has no index.html. The web build may have failed or used a different output layout.")
    return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Playing Ren'Py Game</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#090e1b;color:#eef4ff;font:15px system-ui}}
header{{height:58px;display:flex;align-items:center;justify-content:space-between;padding:0 18px;border-bottom:1px solid #26334b}}
a,button{{color:#b9f4df}}a{{text-decoration:none}}button{{background:#1d2b42;border:1px solid #344764;padding:9px 13px;border-radius:9px;cursor:pointer}}
main{{height:calc(100vh - 58px);display:grid;place-items:center;padding:12px}}
.player{{width:min(100%,1200px);height:min(100%,820px);display:flex;flex-direction:column;background:#111a2b;border:1px solid #293852;border-radius:14px;overflow:hidden}}
.toolbar{{display:flex;justify-content:space-between;align-items:center;padding:9px 12px;color:#b9c6d9;font-size:13px}}
iframe{{width:100%;height:100%;border:0;background:#000}}.screen{{flex:1;min-height:0;background:#000}}
</style></head><body>
<header><a href="/">← Game Library</a><strong>REN'PY ONLINE</strong><button onclick="document.querySelector('iframe').requestFullscreen()">Fullscreen</button></header>
<main><section class="player"><div class="toolbar"><span>Game session</span><span>Browser runtime</span></div>
<div class="screen"><iframe src="/builds/{game_id}/index.html" allow="fullscreen; autoplay; gamepad"></iframe></div></section></main>
<script>
const gameFrame = document.querySelector("iframe");
window.addEventListener("message", event => {{
    if (event.origin !== window.location.origin || event.source !== gameFrame.contentWindow) return;
    if (event.data && event.data.type === "renpy-game-quit") window.location.href = "/";
}});
</script>
</body></html>""")

@app.get("/builds/{game_id}/{asset_path:path}")
async def build_asset(game_id: str, asset_path: str):
    build = build_directory(game_id)
    if build is None or not build.is_dir():
        raise HTTPException(404, "Build not found.")
    base = build.resolve()
    target = (base / asset_path).resolve()
    if base not in target.parents and target != base:
        raise HTTPException(400, "Invalid path.")
    if not target.is_file():
        raise HTTPException(404, "Build asset not found.")
    return FileResponse(target)
