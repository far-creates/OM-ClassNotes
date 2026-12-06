"""Portable data-folder management, aligned with OM PDF Reader."""
from __future__ import annotations
import json, os, shutil
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent


def read_json(path, default=None):
    """JSON from a file, or `default` when it is missing or unreadable."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, data) -> None:
    """Write JSON atomically, so a crash never leaves a half-written project file."""
    path = Path(path); tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
CONFIG_PATH = Path(__file__).resolve().parent / "data-location.json"
DEFAULT_DATA_DIR = APP_ROOT / "Data"

def get_data_dir() -> Path:
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        raw = cfg.get("data_dir") if isinstance(cfg, dict) else None
    except FileNotFoundError:
        raw = None
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Cannot read data-location.json: {exc}") from exc
    path = Path(raw).expanduser() if raw else DEFAULT_DATA_DIR
    path = (APP_ROOT / path).resolve() if not path.is_absolute() else path.resolve()
    if raw and not path.is_dir():
        raise RuntimeError(
            f"The configured Class Recs to Notes data folder is unavailable: {path}. "
            "Reconnect the drive or restore the folder; the app will not silently create a replacement."
        )
    path.mkdir(parents=True, exist_ok=True)
    return path

def set_data_dir(path: Path) -> None:
    path = path.expanduser().resolve()
    path.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps({"data_dir": str(path)}, indent=2), encoding="utf-8")
    os.replace(tmp, CONFIG_PATH)

def migrate_legacy_data() -> None:
    legacy = Path(__file__).resolve().parent / "data"
    if legacy.exists() and not DEFAULT_DATA_DIR.exists():
        shutil.move(str(legacy), str(DEFAULT_DATA_DIR))
    elif legacy.exists() and DEFAULT_DATA_DIR.exists():
        shutil.copytree(legacy, DEFAULT_DATA_DIR, dirs_exist_ok=True)
        shutil.rmtree(legacy)
