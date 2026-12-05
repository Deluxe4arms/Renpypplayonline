# Ren'Py Online — MVP

A local-development starter for a browser-based Ren'Py game platform. It provides a web UI, Ren'Py ZIP/APK upload, safe archive extraction, game detection, compatibility inventory, and optional local web conversion.

## What works now
- Live site: [Ren'Py Online](https://renpypplayonline.onrender.com).
- FastAPI web server, game library UI, upload center, and player shell.
- Ren'Py ZIP and APK archive uploads with configurable upload and extraction limits.
- ZIP path-traversal and symlink checks.
- Detects a `game/` directory.
- Inventories common Ren'Py scripts, archives, assets, and native library files.
- Game library listing and a dedicated browser player page for successful web builds.
- Attempts conservative engine-version detection.
- Optional localhost-only web conversion using a separately installed Ren'Py SDK.
- Automated tests for analyzer, health endpoint, and upload flow.

## What is not implemented yet
- It does not run APKs as Android apps; APKs are unpacked only to look for Ren'Py game data.
- It does not unpack RPA archives.
- It does not decompile or modify RPY/RPYC scripts.
- It does not include Ren'Py SDK binaries.
- Conversion is opt-in and limited to localhost; it is not enabled on Render.
- Not every Ren'Py game can be converted: engine versions, native extensions, codecs, and game-specific code can prevent web builds.
- Remote runtime, WebRTC streaming, user accounts, cloud saves, and production isolation are not implemented.

The application-level upload limit defaults to 5201 MB (`MAX_UPLOAD_MB`); the extracted archive limit defaults to 2048 MB (`MAX_EXTRACTED_MB`). Hosting providers may impose additional request-size limits.

## Requirements
- Python 3.10+
- macOS, Linux, or Windows
- Optional: a trusted Ren'Py SDK installation for web conversion

## Run locally

### macOS / Linux
```bash
cd renpy-online
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### Windows PowerShell
```powershell
cd renpy-online
py -m venv .venv
.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000

## Run tests
```bash
pytest -q
```

## Enable local conversion

Install the Ren'Py SDK with its web platform support, then set `RENPY_SDK` to that SDK directory and explicitly enable conversion. Only convert games you trust: the build runs game scripts. The endpoint rejects requests from non-loopback clients and requires a same-origin request.

macOS/Linux:
```bash
export RENPY_SDK="/absolute/path/to/renpy-sdk"
export ENABLE_LOCAL_GAME_CONVERSION=1
uvicorn app.main:app --reload --host 127.0.0.1
```

Windows PowerShell:
```powershell
$env:RENPY_SDK="C:\\path\\to\\renpy-sdk"
$env:ENABLE_LOCAL_GAME_CONVERSION="1"
uvicorn app.main:app --reload --host 127.0.0.1
```

After importing a ZIP or APK that contains a Ren'Py `game/` folder, select **Convert & play** in the library. APKs are not executed; Android packages may omit files needed for a web build.

## Security warning
This MVP is intended for local development with trusted games. Do not expose it to the public internet. Conversion invokes an installed SDK on the host. Public conversion requires locked-down, disposable workers with no host secrets, restricted networking, strict CPU/RAM/disk/time limits, and per-user isolation.

## Roadmap
1. Direct folder upload and resumable uploads.
2. Versioned Ren'Py SDK registry and SDK-specific build adapters.
3. Web build validation and actual browser smoke tests.
4. Remote runtime worker with virtual display and WebRTC.
5. Account system, private game library, cloud saves.
6. Production-grade sandboxing, monitoring, quotas, and deployment.
