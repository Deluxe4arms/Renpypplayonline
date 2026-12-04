from pathlib import Path
import re

VERSION_PATTERNS = [
    re.compile(r"Ren'Py\s+([0-9]+\.[0-9]+(?:\.[0-9]+)?)", re.I),
    re.compile(r"renpy_version\s*=\s*['\"]([^'\"]+)['\"]", re.I),
    re.compile(r"define\s+config\.version\s*=\s*['\"]([^'\"]+)['\"]", re.I),
]

def analyze_game(game_dir: Path) -> dict:
    """Static, non-executing inspection of a Ren'Py game directory."""
    game_dir = Path(game_dir)
    game_folder = game_dir / "game"
    if not game_folder.is_dir():
        # Permit an upload that is itself the game directory.
        if game_dir.name.lower() == "game":
            game_folder = game_dir
        else:
            candidates = list(game_dir.rglob("game"))
            game_folder = next((p for p in candidates if p.is_dir()), None)

    if not game_folder or not game_folder.is_dir():
        return {
            "is_renpy": False,
            "title": game_dir.name,
            "engine_version": "Unknown",
            "python_generation": "Unknown",
            "files": {},
            "warnings": ["No Ren'Py game directory named 'game' was found."],
            "web_readiness": "Not detected",
            "recommended_runtime": "Unknown",
        }

    counts = {".rpy": 0, ".rpyc": 0, ".rpa": 0, ".png": 0, ".jpg": 0,
              ".jpeg": 0, ".webp": 0, ".ogg": 0, ".mp3": 0, ".wav": 0,
              ".webm": 0, ".mp4": 0, ".dll": 0, ".so": 0, ".dylib": 0}
    for p in game_folder.rglob("*"):
        if p.is_file():
            ext = p.suffix.lower()
            if ext in counts:
                counts[ext] += 1

    version = "Unknown"
    text_candidates = list(game_folder.glob("*.rpy"))[:100]
    for candidate in text_candidates:
        try:
            content = candidate.read_text("utf-8", errors="ignore")[:200_000]
        except OSError:
            continue
        for pattern in VERSION_PATTERNS:
            match = pattern.search(content)
            if match:
                version = match.group(1)
                break
        if version != "Unknown":
            break

    # Also inspect adjacent distribution metadata, without executing any uploaded code.
    for metadata in [game_dir / "renpy" / "common" / "00library.rpy",
                     game_dir / "game" / "options.rpy"]:
        if version != "Unknown" or not metadata.is_file():
            continue
        try:
            content = metadata.read_text("utf-8", errors="ignore")[:200_000]
            for pattern in VERSION_PATTERNS:
                match = pattern.search(content)
                if match:
                    version = match.group(1)
                    break
        except OSError:
            pass

    warnings = []
    native_count = counts[".dll"] + counts[".so"] + counts[".dylib"]
    if native_count:
        warnings.append(f"Found {native_count} native library file(s); browser compatibility is uncertain.")
    if counts[".webm"] + counts[".mp4"]:
        warnings.append("Video assets found; browser codec and playback compatibility must be tested.")
    if counts[".rpyc"] and not counts[".rpy"]:
        warnings.append("Only compiled .rpyc scripts were detected; source-level analysis is limited.")
    if version == "Unknown":
        warnings.append("Engine version could not be confidently identified from available metadata.")
    if counts[".rpa"]:
        warnings.append("RPA archives were detected. This MVP inventories them but does not unpack or modify them.")

    # Conservative heuristic only. Static scanning cannot prove that a game runs.
    python_generation = "Python 2-era / unknown"
    major_match = re.match(r"(\d+)", version)
    if major_match and int(major_match.group(1)) >= 8:
        python_generation = "Python 3"
    elif major_match and int(major_match.group(1)) == 7:
        python_generation = "Python 2 or 3 (depends on exact release/game)"

    return {
        "is_renpy": True,
        "title": game_dir.name,
        "engine_version": version,
        "python_generation": python_generation,
        "files": counts,
        "warnings": warnings,
        "web_readiness": "Needs runtime build and execution tests",
        "recommended_runtime": "Try official Ren'Py Web build; use remote runtime if browser-incompatible",
        "game_directory": str(game_folder),
    }
