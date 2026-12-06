from flask import Flask, request, jsonify, send_file, abort
from pathlib import Path
from werkzeug.utils import secure_filename
import uuid, os, subprocess, sys, shutil, time
from config import PROJECTS, settings, save_settings
from storage import read_json, write_json
from audio_service import duration, normalize_to_mp3, concat_audio
import processor as P
from processor import DEFAULT_TRANSCRIBE, DEFAULT_NOTES, DEFAULT_TOPIC
from gemini_accounts import public_accounts, save_account, set_active, delete_account, model_list
import language_profile as LP
from notes_schema import build_document, blocks_to_text, blocks_to_markdown, safe_filename
from docx_builder import write_docx

BASE = Path(__file__).resolve().parent
AUDIO_EXT = {".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac", ".wma", ".opus", ".mp4", ".webm"}


def _open_path(path):
    path = str(Path(path).resolve())
    if sys.platform.startswith("win"): os.startfile(path)
    elif sys.platform == "darwin": subprocess.Popen(["open", path])
    else: subprocess.Popen(["xdg-open", path])


def _read(path, default):
    return read_json(path, default)


def _write(path, data):
    return write_json(path, data)


def _stage_of(p):
    if (p / "topic_notes.json").exists() and (p / "notes.txt").exists(): return "notes"
    if (p / "topics.json").exists(): return "topics"
    if (p / "transcript.txt").exists(): return "transcribed"
    if (p / "chunks").exists() and any((p / "chunks").glob("chunk_*.mp3")): return "split"
    return "uploaded"


def create_app():
    app = Flask(__name__, static_folder="static")
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024 * 1024
    FOLDERS = lambda: PROJECTS / "folders.json"

    def project_path(pid):
        p = (PROJECTS / pid).resolve()
        if p.parent != PROJECTS.resolve() or not (p / "project.json").exists(): abort(404)
        return p

    def meta_of(p): return _read(p / "project.json", {})
    def folders(): return _read(FOLDERS(), []) if FOLDERS().exists() else []
    def source_audio(p, meta): return P.source_audio(p)
    def busy(pid): return pid in P.RUNNING
    def start(pid, fn, *a):
        if not P.start_job(pid, fn, *a): return jsonify(error="This recording is already being processed."), 409
        return jsonify(ok=True)

    @app.get("/")
    def index(): return app.send_static_file("index.html")

    # ── settings ──
    @app.get("/api/settings")
    def get_settings():
        s = settings()
        for key, default in (("transcribe_prompt", DEFAULT_TRANSCRIBE), ("notes_prompt", DEFAULT_NOTES), ("topic_prompt", DEFAULT_TOPIC)):
            s[key + "_default"] = default
            s[key] = s.get(key) or default          # placeholders ({language}) stay intact
        s["languages"] = [{"name": n, "native": v[2], "rtl": v[0] in LP.RTL_CODES} for n, v in LP.LANGUAGES.items()]
        return jsonify({k: v for k, v in s.items() if k != "accounts"})

    @app.put("/api/settings")
    def put_settings():
        data = request.get_json(silent=True) or {}
        allowed = {"chunk_seconds", "language", "transcribe_model", "language_model", "notes_model", "topic_model", "transcribe_prompt", "notes_prompt", "topic_prompt", "theme"}
        clean = {k: v for k, v in data.items() if k in allowed}
        if "chunk_seconds" in clean: clean["chunk_seconds"] = max(60, min(3600, int(clean["chunk_seconds"])))
        for key, default in (("transcribe_prompt", DEFAULT_TRANSCRIBE), ("notes_prompt", DEFAULT_NOTES), ("topic_prompt", DEFAULT_TOPIC)):
            if key in clean and (not str(clean[key]).strip() or str(clean[key]).strip() == default.strip()): clean[key] = ""
        save_settings(clean)
        return jsonify(ok=True, settings=get_settings().get_json())

    # ── gemini accounts ──
    @app.get("/api/gemini/accounts")
    def get_accounts(): return jsonify(accounts=public_accounts(), active_account=settings().get("active_account", ""))

    @app.post("/api/gemini/accounts")
    def add_account():
        b = request.get_json(silent=True) or {}
        try: return jsonify(ok=True, accounts=save_account(b.get("name"), b.get("api_key")))
        except ValueError as e: return jsonify(error=str(e)), 400

    @app.put("/api/gemini/accounts/active")
    def activate_account():
        try: return jsonify(ok=True, accounts=set_active((request.get_json(silent=True) or {}).get("name")))
        except ValueError as e: return jsonify(error=str(e)), 400

    @app.delete("/api/gemini/accounts/<path:name>")
    def remove_account(name): return jsonify(ok=True, accounts=delete_account(name))

    @app.get("/api/gemini/models")
    def models():
        items, fallback, error = model_list(request.args.get("account"))
        return jsonify(models=items, fallback=fallback, error=error)

    # ── projects ──
    @app.post("/api/project")
    def new_project():
        files = [f for f in request.files.getlist("files") or ([request.files["file"]] if request.files.get("file") else []) if f and f.filename]
        if not files: return jsonify(error="Choose at least one audio file."), 400
        pid = uuid.uuid4().hex[:12]; p = PROJECTS / pid; srcdir = p / "source_audio"; srcdir.mkdir(parents=True)
        try:
            saved, display = [], []
            for i, f in enumerate(files):
                stem, ext = os.path.splitext(f.filename.replace("\\", "/").split("/")[-1])
                ext = ext.lower() if ext.lower() in AUDIO_EXT else ".audio"
                target = srcdir / f"{i+1:02d}_{secure_filename(stem) or 'recording'}{ext}"   # ASCII-safe on disk; Unicode names kept for display
                f.save(target); saved.append(target); display.append(stem.strip() or f"Recording {i+1}")
            if len(saved) == 1: mixed = saved[0]
            else:
                norm = []
                for i, src in enumerate(saved):
                    dst = p / f"normalized_{i:03d}.mp3"; normalize_to_mp3(src, dst); norm.append(dst)
                mixed = srcdir / "combined_recording.mp3"; concat_audio(norm, p / "concat.txt", mixed)
                for x in norm: x.unlink(missing_ok=True)
            name = display[0] if len(saved) == 1 else f"Combined recording ({len(saved)} files)"
            fid = request.form.get("folder_id", "")
            if fid and not any(x.get("id") == fid for x in folders()): fid = ""
            dur = duration(mixed)
            _write(p / "project.json", {"id": pid, "name": name[:120], "duration": dur, "source_files": [x.name for x in saved],
                                        "processing_audio": mixed.name, "folder_id": fid, "created": time.strftime("%Y-%m-%d %H:%M")})
        except Exception as e:
            shutil.rmtree(p, ignore_errors=True); return jsonify(error=f"Could not import the audio: {e}"), 500
        P._set(pid, status="uploaded", progress=0, message="Recording added. Ready to split.")
        return jsonify(id=pid, name=name, duration=dur, folder_id=fid)

    @app.get("/api/projects")
    def projects():
        PROJECTS.mkdir(parents=True, exist_ok=True); out = []
        for p in sorted((x for x in PROJECTS.iterdir() if x.is_dir()), key=lambda x: x.stat().st_mtime, reverse=True):
            m = _read(p / "project.json", None)
            if isinstance(m, dict) and m.get("id"):
                m["stage"] = _stage_of(p); m["busy"] = busy(m["id"])
                out.append(m)
        return jsonify(projects=out)

    @app.put("/api/project/<pid>/name")
    def rename_project(pid):
        p = project_path(pid); name = str((request.get_json(silent=True) or {}).get("name", "")).strip()
        if not name or len(name) > 120: return jsonify(error="Project name must be 1–120 characters."), 400
        m = meta_of(p); m["name"] = name; _write(p / "project.json", m)
        return jsonify(ok=True, name=name)

    @app.post("/api/project/<pid>/open-location")
    def open_project_location(pid): _open_path(project_path(pid)); return jsonify(ok=True)

    @app.delete("/api/project/<pid>")
    def delete_project(pid):
        p = project_path(pid)
        if busy(pid): return jsonify(error="Stop processing before deleting this project."), 409
        shutil.rmtree(p); return jsonify(ok=True)

    @app.put("/api/project/<pid>/folder")
    def move_project(pid):
        p = project_path(pid); fid = str((request.get_json(silent=True) or {}).get("folder_id", ""))
        if fid and not any(x.get("id") == fid for x in folders()): return jsonify(error="Folder not found."), 404
        m = meta_of(p); m["folder_id"] = fid; _write(p / "project.json", m)
        return jsonify(ok=True)

    # ── folders ──
    @app.get("/api/folders")
    def list_folders(): PROJECTS.mkdir(parents=True, exist_ok=True); return jsonify(folders=folders())

    @app.post("/api/folders")
    def create_folder():
        name = str((request.get_json(silent=True) or {}).get("name", "")).strip()
        if not name or len(name) > 80: return jsonify(error="Folder name must be 1–80 characters."), 400
        PROJECTS.mkdir(parents=True, exist_ok=True); items = folders(); item = {"id": uuid.uuid4().hex[:10], "name": name}
        items.append(item); _write(FOLDERS(), items); return jsonify(ok=True, folder=item)

    @app.put("/api/folder/<fid>/name")
    def rename_folder(fid):
        name = str((request.get_json(silent=True) or {}).get("name", "")).strip()
        if not name or len(name) > 80: return jsonify(error="Folder name must be 1–80 characters."), 400
        items = folders(); f = next((x for x in items if x.get("id") == fid), None)
        if not f: return jsonify(error="Folder not found."), 404
        f["name"] = name; _write(FOLDERS(), items); return jsonify(ok=True, name=name)

    @app.post("/api/folder/<fid>/open-location")
    def open_folder_location(fid):
        if not any(x.get("id") == fid for x in folders()): return jsonify(error="Folder not found."), 404
        _open_path(PROJECTS); return jsonify(ok=True)

    @app.delete("/api/folder/<fid>")
    def delete_folder(fid):
        items = folders()
        if not any(x.get("id") == fid for x in items): return jsonify(error="Folder not found."), 404
        for d in PROJECTS.iterdir():
            m = _read(d / "project.json", None) if d.is_dir() else None
            if isinstance(m, dict) and m.get("folder_id") == fid: m["folder_id"] = ""; _write(d / "project.json", m)
        _write(FOLDERS(), [x for x in items if x.get("id") != fid]); return jsonify(ok=True)

    # ── pipeline ──
    @app.post("/api/project/<pid>/split")
    def split(pid):
        p = project_path(pid); cfg = settings(); m = meta_of(p)
        sec = int(m.get("stage_settings", {}).get("chunk_seconds", cfg["chunk_seconds"]))
        force = bool((request.get_json(silent=True) or {}).get("force"))
        return start(pid, P.split_job, p, source_audio(p, m), sec, force)

    def _force(): return bool((request.get_json(silent=True) or {}).get("force"))
    @app.post("/api/project/<pid>/transcribe")
    def transcribe(pid): return start(pid, P.transcribe_job, project_path(pid), _force())
    @app.post("/api/project/<pid>/language")
    def detect_language(pid): return start(pid, P.language_job, project_path(pid), True)
    @app.post("/api/project/<pid>/resegment")
    def topics(pid): return start(pid, P.resegment, project_path(pid), _force())
    @app.post("/api/project/<pid>/notes")
    def notes(pid): return start(pid, P.make_notes, project_path(pid), _force())
    @app.post("/api/project/<pid>/stop")
    def stop_job(pid): project_path(pid); P.request_stop(pid); return jsonify(ok=True)

    @app.put("/api/project/<pid>/language-profile")
    def edit_language_profile(pid):
        """Manual correction of text direction (language changes go through a re-detect with a hint)."""
        p = project_path(pid); body = request.get_json(silent=True) or {}
        prof = _read(p / "language_profile.json", None)
        if not prof: return jsonify(error="Detect the language first."), 400
        if body.get("direction") in ("ltr", "rtl"): prof["direction"] = prof["direction_override"] = body["direction"]
        _write(p / "language_profile.json", prof)
        for n in ("notes_signature.json",): (p / n).unlink(missing_ok=True)
        return jsonify(ok=True, language_profile=LP.profile_with_layout(prof))

    @app.get("/api/project/<pid>/settings")
    def get_project_settings(pid):
        m = meta_of(project_path(pid)); return jsonify(model_overrides=m.get("model_overrides", {}), stage_settings=m.get("stage_settings", {}))

    @app.put("/api/project/<pid>/settings")
    def put_project_settings(pid):
        p = project_path(pid); body = request.get_json(silent=True) or {}
        allowed = {"transcribe_model", "language_model", "topic_model", "notes_model"}
        overrides = body.get("model_overrides", {}); stage = body.get("stage_settings")
        if not isinstance(overrides, dict) or any(k not in allowed or not isinstance(v, str) for k, v in overrides.items()):
            return jsonify(error="Invalid project model settings."), 400
        if stage is not None:
            valid = {"chunk_seconds", "language", "transcribe_prompt", "topic_prompt", "notes_prompt", "filler_detection"}
            if not isinstance(stage, dict) or any(k not in valid for k in stage): return jsonify(error="Invalid project stage settings."), 400
            if "chunk_seconds" in stage: stage["chunk_seconds"] = max(60, min(3600, int(stage["chunk_seconds"])))
            if any(k in stage and not isinstance(stage[k], str) for k in ("language", "transcribe_prompt", "topic_prompt", "notes_prompt")): return jsonify(error="Invalid project stage settings."), 400
            if "filler_detection" in stage: stage["filler_detection"] = bool(stage["filler_detection"])
        m = meta_of(p)
        if "model_overrides" in body or body.get("reset_stage_settings"): m["model_overrides"] = {k: v.strip() for k, v in overrides.items() if v.strip()}
        if body.get("reset_stage_settings"): m["stage_settings"] = {}
        elif stage is not None: m["stage_settings"] = {**m.get("stage_settings", {}), **stage}
        _write(p / "project.json", m)
        return jsonify(ok=True, model_overrides=m.get("model_overrides", {}), stage_settings=m.get("stage_settings", {}))

    @app.get("/api/project/<pid>/status")
    def project_status(pid):
        p = project_path(pid)
        return jsonify(P.snapshot(pid, p))

    @app.get("/api/project/<pid>/audio")
    def audio(pid):
        p = project_path(pid); return send_file(P.source_audio(p), conditional=True)

    @app.get("/api/project/<pid>/topic-audio/<int:n>")
    def topic_audio(pid, n):
        p = project_path(pid)
        topics = _read(p / "topics.json", {}).get("topics") or []
        topic = next((t for t in topics if str(t.get("id")) == str(n)), None)
        if not topic: return jsonify(error="Topic not found."), 404
        f = P.ensure_topic_clip(p, topic)
        if not f: return jsonify(error="The topic audio could not be cut from the recording."), 500
        return send_file(f, conditional=True, mimetype="audio/mpeg", download_name=f"topic_{n:02d}.mp3")

    @app.get("/api/project/<pid>/transcript")
    def transcript(pid):
        f = project_path(pid) / "transcript.txt"
        if not f.exists(): return jsonify(error="No transcript yet."), 404
        return send_file(f, as_attachment=True, download_name="transcript.txt")

    # ── export ──
    def build_notes_export(p, fmt, times=False):
        fmt = "md" if fmt == "markdown" else fmt
        if fmt not in ("docx", "txt", "md"): raise ValueError("Unsupported notes format. Choose DOCX, TXT or Markdown.")
        doc = build_document(p, include_times=times)
        outdir = p / "output"; outdir.mkdir(parents=True, exist_ok=True)
        base = safe_filename(doc["title"]) + " - notes"
        _write(outdir / "notes_document.json", doc)           # the schema the exporters consume, kept for inspection/re-use
        out = outdir / f"{base}.{fmt}"
        if fmt == "docx": write_docx(doc, out)
        else:
            md = fmt == "md"; lab = doc["language"]["labels"]; parts = [("# " if md else "") + doc["title"]]
            for t in doc["topics"]:
                head = ("## " if md else "") + t["title"]
                parts.append(head + "\n" + (blocks_to_markdown(t["blocks"]) if md else blocks_to_text(t["blocks"])))
            if doc.get("review"):
                parts.append(("## " if md else "") + lab["review"] + "\n" + (blocks_to_markdown(doc["review"]) if md else blocks_to_text(doc["review"])))
            text = "\n\n".join(parts) + "\n"
            if doc["language"]["direction"] == "rtl" and md: text = '<div dir="rtl">\n\n' + text + "\n</div>\n"
            out.write_text(text, encoding="utf-8-sig" if doc["language"]["direction"] == "rtl" else "utf-8")  # BOM keeps Persian/Arabic intact in Windows Notepad
        return out

    @app.get("/api/project/<pid>/notes")
    def notes_file(pid):
        p = project_path(pid)
        try: out = build_notes_export(p, (request.args.get("format") or "txt").lower(), request.args.get("timestamps") == "1")
        except (ValueError, FileNotFoundError) as e: return jsonify(error=str(e)), 400
        return send_file(out, as_attachment=True, download_name=out.name)

    @app.post("/api/project/<pid>/export")
    def export_notes(pid):
        p = project_path(pid); body = request.get_json(silent=True) or {}; fmt = str(body.get("format") or "docx").lower()
        try: out = build_notes_export(p, fmt, bool(body.get("timestamps")))
        except FileNotFoundError: return jsonify(error="Generate notes before exporting."), 400
        except ValueError as e: return jsonify(error=str(e)), 400
        except ImportError: return jsonify(error="Word export requires python-docx. Install the app requirements and try again."), 500
        return jsonify(ok=True, filename=out.name, folder=str(out.parent))

    def _open_dir(p, sub):
        folder = p / sub; folder.mkdir(parents=True, exist_ok=True)
        try: _open_path(folder)
        except Exception as e: return jsonify(error=f"Could not open folder: {e}"), 500
        return jsonify(ok=True)

    @app.post("/api/project/<pid>/open-stage-folder")
    def open_stage_folder(pid):
        name = str((request.get_json(silent=True) or {}).get("folder", ""))
        if name not in ("chunks", "topic_transcriptions"): return jsonify(error="Unknown stage folder."), 400
        return _open_dir(project_path(pid), name)

    @app.post("/api/project/<pid>/open-output")
    def open_output(pid): return _open_dir(project_path(pid), "output")

    @app.post("/api/project/<pid>/open-output-file")
    def open_output_file(pid):
        p = project_path(pid); name = Path(str((request.get_json(silent=True) or {}).get("name", ""))).name
        f = p / "output" / name
        if not name or not f.is_file(): return jsonify(error="File not found."), 404
        try: _open_path(f)
        except Exception as e: return jsonify(error=f"Could not open the file: {e}"), 500
        return jsonify(ok=True)

    return app


app = create_app()
if __name__ == "__main__": app.run("127.0.0.1", 8766, threaded=True)
