from pathlib import Path
import json, os
from storage import APP_ROOT, get_data_dir

BASE = Path(__file__).resolve().parent
ROOT = APP_ROOT
DATA = get_data_dir()
PROJECTS = DATA / "projects"
CONFIG = DATA / "settings.json"

DEFAULTS = {
    "chunk_seconds": 600,
    "language": "Auto-detect",
    "transcribe_model": "gemini-flash-latest",
    "language_model": "gemini-flash-latest",
    "topic_model": "gemini-flash-latest",
    "notes_model": "gemini-flash-latest",
    # Empty prompt = use the built-in default (kept up to date by the app).
    "transcribe_prompt": "", "topic_prompt": "", "notes_prompt": "",
    "theme": "light", "accounts": {}, "active_account": "",
}


# Fragments of earlier built-in prompts: a saved prompt containing one is an old default, not a user edit.
_OLD_DEFAULT_FRAGMENTS = ("Use the supplied audio time ranges to estimate accurate topic boundaries",
                          "End every topic with a brief review section titled")


def settings():
    DATA.mkdir(parents=True, exist_ok=True)
    try:
        saved = json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:
        saved = {}
    saved = saved if isinstance(saved, dict) else {}
    for key in ("transcribe_prompt", "topic_prompt", "notes_prompt"):
        if any(f in str(saved.get(key, "")) for f in _OLD_DEFAULT_FRAGMENTS):
            saved[key] = ""
    return {**DEFAULTS, **saved}


def save_settings(value):
    current = settings()
    current.update(value)
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, CONFIG)
    return current
