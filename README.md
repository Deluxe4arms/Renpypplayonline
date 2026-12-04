# Ren'Py Online — MVP

A local-development starter for a browser-based Ren'Py game platform. It currently provides a web UI, ZIP upload, safe archive extraction, static game detection, and a compatibility inventory.

## What works now
- FastAPI web server, game library UI, upload center, and player shell.
- ZIP uploads with a configurable size limit.
- ZIP path-traversal and symlink checks.
- Detects a `game/` directory.
- Inventories common Ren'Py scripts, archives, assets, and native library files.
- Game library listing and a dedicated browser player page for successful web builds.
- Attempts conservative engine-version detection.
- Automated tests for analyzer, health endpoint, and upload flow.

## What is not implemented yet
- It does not execute uploaded games.
- It does not unpack RPA archives.
- It does not decompile or modify RPY/RPYC scripts.
- It does not include Ren'Py SDK binaries.
- Web conversion is an adapter requiring a separately installed SDK.
- Remote runtime, WebRTC streaming, user accounts, cloud saves, and production isolation are not implemented.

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

## Optional Ren'Py SDK configuration
Copy `.env.example` to `.env`, then set `RENPY_SDK` to the absolute path of a trusted Ren'Py SDK directory. Export the variable in your shell before starting the server:

macOS/Linux:
```bash
export RENPY_SDK="/absolute/path/to/renpy-sdk"
uvicorn app.main:app --reload
```

Windows PowerShell:
```powershell
$env:RENPY_SDK="C:\\path\\to\\renpy-sdk"
uvicorn app.main:app --reload
```

The conversion endpoint is `POST /api/games/{game_id}/convert`. The SDK must have its web platform support installed. Check the exact CLI syntax for your SDK release before using this adapter.

## Security warning
This MVP is intended for local development with trusted test games. Do not expose it to the public internet. The conversion endpoint invokes an installed SDK and uploaded games are untrusted code. Production conversion must run in locked-down, disposable workers with no host secrets, restricted networking, strict CPU/RAM/disk/time limits, and per-user isolation.

## Roadmap
1. Direct folder upload and resumable uploads.
2. Versioned Ren'Py SDK registry and SDK-specific build adapters.
3. Web build validation and actual browser smoke tests.
4. Remote runtime worker with virtual display and WebRTC.
5. Account system, private game library, cloud saves.
6. Production-grade sandboxing, monitoring, quotas, and deployment.
