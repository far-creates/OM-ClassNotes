import json, time, threading, re, os, shutil, hashlib
from pathlib import Path
from google import genai
from google.genai import types
from config import settings, PROJECTS
from storage import read_json, write_json
from gemini_accounts import active_account
from audio_service import split_audio, clip_audio, duration
import prompts, language_profile as LP
from notes_schema import clean_blocks, text_to_blocks, blocks_to_text, topic_blocks, display_blocks

LOCK = threading.Lock(); JOBS = {}; CANCEL = {}; RUNNING = set()
ACTIVE = {"splitting", "transcribing", "detecting_language", "making_notes", "segmenting", "stopping"}
DEFAULT_TRANSCRIBE, DEFAULT_NOTES, DEFAULT_TOPIC = prompts.DEFAULT_TRANSCRIBE, prompts.DEFAULT_NOTES, prompts.DEFAULT_TOPIC


# ───────────────────────── job bookkeeping ─────────────────────────
def _persist(pid, job):
    try:
        p = PROJECTS / pid
        if p.exists():
            tmp = p / "job_status.json.tmp"; tmp.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8"); os.replace(tmp, p / "job_status.json")
    except Exception:
        pass


def _set(pid, **kw):
    with LOCK:
        job = JOBS.setdefault(pid, {"status": "idle", "progress": 0, "message": "Ready", "logs": []})
        job.update(kw)
        if "message" in kw:
            logs = job.setdefault("logs", []); logs.append({"time": time.strftime("%H:%M:%S"), "message": kw["message"]}); job["logs"] = logs[-100:]
        snap = dict(job); snap["logs"] = list(job.get("logs", []))
    _persist(pid, snap)


def _job(pid):
    with LOCK:
        if pid in JOBS:
            return dict(JOBS[pid])
    f = PROJECTS / pid / "job_status.json"
    try: j = json.loads(f.read_text(encoding="utf-8"))
    except Exception: j = {"status": "idle", "progress": 0, "message": "Ready", "logs": []}
    if j.get("status") in ACTIVE:
        j.update(status="paused", message="Processing was interrupted. Completed work is saved; resume to continue.")
    with LOCK: JOBS[pid] = j
    return dict(j)


def start_job(pid, fn, *args):
    """Run a stage in a background thread; refuses to start a second job for the same project."""
    with LOCK:
        if pid in RUNNING:
            return False
        RUNNING.add(pid)
    CANCEL.setdefault(pid, threading.Event()).clear()

    def runner():
        try: fn(pid, *args)
        finally:
            with LOCK: RUNNING.discard(pid)
    threading.Thread(target=runner, daemon=True).start()
    return True


def request_stop(pid):
    if pid not in RUNNING:
        return
    CANCEL.setdefault(pid, threading.Event()).set()
    _set(pid, status="stopping", message="Stop requested. Saving completed work…")


def _check_stop(pid):
    if CANCEL.setdefault(pid, threading.Event()).is_set():
        raise InterruptedError("Stopped by user. Completed work has been saved; resume to continue.")


def _finish_stop(pid):
    CANCEL.setdefault(pid, threading.Event()).clear()
    _set(pid, status="paused", message="Stopped. Completed work is saved; resume to continue.")


# ───────────────────────── Gemini helpers ─────────────────────────
def _client():
    _, account = active_account(); key = account.get("api_key", "")
    if not key: raise RuntimeError("Add and activate a Gemini API account in Settings.")
    return genai.Client(api_key=key)


def call_with_retry(fn, pid=None):
    for attempt in range(1, 7):
        if pid: _check_stop(pid)
        try:
            return fn()
        except InterruptedError: raise
        except Exception as e:
            code = getattr(e, "code", None); message = str(e)
            if code == 429 or "RESOURCE_EXHAUSTED" in message:
                if "PerDay" in message: raise RuntimeError("The selected Gemini model's daily quota is exhausted.") from e
                wait = 30 * attempt
            elif code in (500, 503, 504): wait = 20 * attempt
            else: raise
            for _ in range(wait):
                if pid: _check_stop(pid)
                time.sleep(1)
    raise RuntimeError("Gemini did not return a result after six attempts.")


def generate(client, model, contents, pid=None, schema=None):
    """generate_content with optional JSON schema; falls back to prompt-only JSON if the model rejects the schema."""
    def run(cfg):
        return call_with_retry(lambda: client.models.generate_content(model=model, contents=contents, **({"config": cfg} if cfg else {})), pid)
    if schema:
        cfg = types.GenerateContentConfig(response_mime_type="application/json", response_schema=schema)
        try:
            return (run(cfg).text or "")
        except InterruptedError: raise
        except Exception as e:
            if getattr(e, "code", None) != 400: raise
    return (run(None).text or "")


# ───────────────────────── project helpers ─────────────────────────
def _read_json(path, default): return read_json(path, default)


def _write_json(path, data): return write_json(path, data)


def _project_meta(p): return _read_json(Path(p) / "project.json", {})
def _stage_settings(p):
    st = dict(_project_meta(p).get("stage_settings", {}))
    from config import _OLD_DEFAULT_FRAGMENTS
    for k in ("transcribe_prompt", "topic_prompt", "notes_prompt"):
        if any(f in str(st.get(k, "")) for f in _OLD_DEFAULT_FRAGMENTS): st[k] = ""
    return st
def _effective_model(p, key, cfg):
    v = (_project_meta(p).get("model_overrides") or {}).get(key)
    return v.strip() if isinstance(v, str) and v.strip() else cfg.get(key) or cfg["transcribe_model"]
def _unlink(p, *names):
    for n in names:
        try: (Path(p) / n).unlink()
        except FileNotFoundError: pass


def _chunks(p): return sorted((Path(p) / "chunks").glob("chunk_*.mp3"))


def chunk_ranges(p, cfg=None):
    """[(start, end)] seconds for each chunk on the original timeline.

    Uses the measured length of every chunk written at split time: mp3 segmentation cuts on frame
    boundaries, so chunk N does not start at exactly N x split_seconds. Falls back to the nominal
    grid for projects split before those lengths were recorded."""
    meta = _project_meta(p); cfg = cfg or settings()
    chunks = _chunks(p); n = len(chunks)
    stored = meta.get("chunk_ranges")
    if isinstance(stored, list) and len(stored) == n:
        try:
            return [(float(a), float(b)) for a, b in stored]
        except (TypeError, ValueError):
            pass
    sec = int(meta.get("split_seconds") or _stage_settings(p).get("chunk_seconds") or cfg["chunk_seconds"])
    dur = int(meta.get("duration") or 0)
    return [(i * sec, min((i + 1) * sec, dur) if dur else (i + 1) * sec) for i in range(n)]


def _selected_language(p, cfg):
    return _stage_settings(p).get("language") or cfg.get("language") or "Auto-detect"


# ───────────────────────── snapshot for the UI ─────────────────────────
def snapshot(pid, p):
    j = _job(pid); p = Path(p)
    tx, part = p / "transcript.txt", p / "transcript_partial.txt"
    j["has_transcript"] = tx.exists(); j["has_notes"] = (p / "notes.txt").exists()
    j["transcript"] = tx.read_text(encoding="utf-8") if tx.exists() else (part.read_text(encoding="utf-8") if part.exists() else "")
    ranges = chunk_ranges(p)
    j["transcript_parts"] = [{"start": a, "end": b, "text": (p / "transcripts" / f"{c.stem}.txt").read_text(encoding="utf-8")}
                             for (a, b), c in zip(ranges, _chunks(p)) if (p / "transcripts" / f"{c.stem}.txt").exists()]
    j["duration"] = int(_project_meta(p).get("duration") or 0)
    j["completed_transcript_chunks"] = len(list((p / "transcripts").glob("chunk_*.txt"))) if (p / "transcripts").exists() else 0
    j["total_transcript_chunks"] = len(_chunks(p))
    j["notes"] = (p / "notes.txt").read_text(encoding="utf-8") if j["has_notes"] else ""
    j["topics"] = _read_json(p / "topics.json", {"topics": []})
    tn = _read_json(p / "topic_notes.json", {"topics": []}); items = [i for i in tn.get("topics", []) if isinstance(i, dict)]
    for item in items:
        item["blocks"] = display_blocks(topic_blocks(item))
    j["topic_notes"] = {"topics": items}
    j["review_blocks"] = display_blocks(clean_blocks(tn.get("review", []), ""))
    j["has_topics"] = bool(j["topics"].get("topics"))
    expected = len(j["topics"].get("topics", [])); done = len(items)
    j["has_topic_notes"] = bool(expected and done >= expected)
    j["completed_note_topics"] = done; j["total_note_topics"] = expected
    j["split_ready"] = bool(_chunks(p))
    prof = _read_json(p / "language_profile.json", None)
    j["language_profile"] = LP.profile_with_layout(prof) if prof and "labels" in prof else None
    out = p / "output"
    j["output_files"] = sorted(x.name for x in out.iterdir() if x.is_file() and x.suffix in (".docx", ".txt", ".md", ".json")) if out.exists() else []
    return j


# ───────────────────────── stage 2: split ─────────────────────────
def split_job(pid, p, source, seconds, force=False):
    try:
        _check_stop(pid); _set(pid, status="splitting", progress=2, message="Preparing audio for splitting…")
        sig = hashlib.sha256(f"{Path(source).stat().st_size}:{Path(source).stat().st_mtime_ns}:{seconds}".encode()).hexdigest()
        meta = _project_meta(p)
        if not force and meta.get("split_signature") == sig and _chunks(p):
            chunks = _chunks(p)
        else:
            shutil.rmtree(p / "chunks", ignore_errors=True)
            chunks = split_audio(source, p / "chunks", seconds)
            _check_stop(pid)
            for name in ("transcripts", "topic_clips"): shutil.rmtree(p / name, ignore_errors=True)
            _unlink(p, "transcript.txt", "transcript_partial.txt", "topics.json", "topic_notes.json", "notes.txt", "transcription_signature.json",
                    "notes_batches.json", "language_profile.json", "transcription_language.json")
            starts, clock = [], 0.0
            for c in chunks:
                starts.append([round(clock, 3), round(clock + duration(c), 3)]); clock = starts[-1][1]
            meta["chunk_ranges"] = starts
            meta["split_signature"] = sig; meta["split_seconds"] = int(seconds); _write_json(p / "project.json", meta)
        _set(pid, status="split_ready", progress=100, message=f"Splitting complete — {len(chunks)} audio chunks ready.")
    except InterruptedError: _finish_stop(pid)
    except Exception as e: _set(pid, status="error", message=f"Splitting failed: {e}")


# ───────────────────────── stage 3: transcribe ─────────────────────────
def _write_partial_transcript(p, chunks):
    parts = [(p / "transcripts" / f"{c.stem}.txt").read_text(encoding="utf-8") for c in chunks if (p / "transcripts" / f"{c.stem}.txt").exists()]
    if parts:
        tmp = p / "transcript_partial.txt.tmp"; tmp.write_text("\n\n".join(parts), encoding="utf-8"); os.replace(tmp, p / "transcript_partial.txt")


def _write_transcript(p, chunks):
    parts = []
    for c in chunks:
        fp = p / "transcripts" / f"{c.stem}.txt"
        if not fp.exists(): return
        parts.append(fp.read_text(encoding="utf-8"))
    tmp = p / "transcript.txt.tmp"; tmp.write_text("\n\n".join(parts), encoding="utf-8"); os.replace(tmp, p / "transcript.txt")
    _unlink(p, "transcript_partial.txt")


def _detector(client, model, pid):
    return lambda prompt, schema: generate(client, model, prompt, pid, schema)


def transcribe_job(pid, p, force=False):
    cfg = settings()
    try:
        model = _effective_model(p, "transcribe_model", cfg); lang_model = _effective_model(p, "language_model", cfg)
        opts = _stage_settings(p); client = _client(); chunks = _chunks(p)
        if not chunks: raise RuntimeError("Split the recording before transcription.")
        language = _selected_language(p, cfg); auto = LP.is_auto(language)
        base_prompt = (opts.get("transcribe_prompt") or cfg.get("transcribe_prompt") or DEFAULT_TRANSCRIBE).strip()
        filler = bool(opts.get("filler_detection"))
        signature = hashlib.sha256(json.dumps({"model": model, "prompt": base_prompt, "language": language, "filler": filler}, sort_keys=True).encode()).hexdigest()
        old = _read_json(p / "transcription_signature.json", {}).get("signature")
        if force or old != signature:
            shutil.rmtree(p / "transcripts", ignore_errors=True); shutil.rmtree(p / "topic_clips", ignore_errors=True)
            _unlink(p, "transcript.txt", "transcript_partial.txt", "topics.json", "topic_notes.json", "notes.txt", "notes_batches.json", "transcription_language.json", "language_profile.json")
        _write_json(p / "transcription_signature.json", {"signature": signature})
        td = p / "transcripts"; td.mkdir(exist_ok=True); total = len(chunks)
        # Known language: user's choice, or one detected from an earlier chunk (kept across resumes).
        known = None if auto else LP.canonical_language(language)
        if auto: known = _read_json(p / "transcription_language.json", {}).get("language_name")
        _set(pid, status="transcribing", progress=0, message=f"Transcription · {total} chunks · {model}")
        for i, ch in enumerate(chunks):
            _check_stop(pid); out = td / f"{ch.stem}.txt"
            if out.exists() and out.stat().st_size:
                _set(pid, status="transcribing", progress=int((i + 1) / total * 78), message=f"Chunk {i+1}/{total}: using saved transcript"); continue
            prompt = prompts.render(base_prompt, prompts.language_phrase(known or ""))
            if known:
                prompt += f"\nThe speech in this recording is {known}. Write the transcript in {known}; do not translate it."
            else:
                prompt += "\nDetect the spoken language yourself and write the transcript in that same language. Never translate it to English."
            if filler:
                prompt += "\n\nNON-INFORMATIVE PASSAGE DETECTION: Preserve all words and mark non-informative speech with [NON-INFORMATIVE] and [/NON-INFORMATIVE]. Do not mark useful explanations, examples, questions, or context."
            base = int(i / total * 78)
            _set(pid, status="transcribing", progress=base, message=f"Chunk {i+1}/{total}: uploading audio")
            uploaded = client.files.upload(file=str(ch))
            try:
                while uploaded.state and uploaded.state.name == "PROCESSING":
                    _check_stop(pid); _set(pid, status="transcribing", progress=base + 2, message=f"Chunk {i+1}/{total}: Gemini processing audio")
                    time.sleep(2); uploaded = client.files.get(name=uploaded.name)
                _check_stop(pid); _set(pid, status="transcribing", progress=base + 4, message=f"Chunk {i+1}/{total}: generating transcript")
                text = generate(client, model, [prompt, uploaded], pid)
                if not text.strip(): raise RuntimeError(f"Chunk {i+1} returned an empty transcript.")
                tmp = out.with_suffix(".txt.tmp"); tmp.write_text(text, encoding="utf-8"); os.replace(tmp, out)
                _write_partial_transcript(p, chunks)
                _set(pid, status="transcribing", progress=int((i + 1) / total * 78), message=f"Chunk {i+1}/{total} saved")
            finally:
                try: client.files.delete(name=uploaded.name)
                except Exception: pass
            if auto and not known:   # lock the language after the first chunk so later chunks cannot drift into translation
                try: prof = LP.detect_profile(_detector(client, lang_model, pid), text)
                except InterruptedError: raise
                except Exception: prof = LP.heuristic_profile(text)
                known = prof["language_name"]; _write_json(p / "transcription_language.json", {"language_name": known})
                _set(pid, message=f"Spoken language detected: {known}")
        _write_transcript(p, chunks)
        _set(pid, status="transcript_ready", progress=80, message=f"Transcription complete · {total}/{total} chunks saved · Model: {model}")
    except InterruptedError: _finish_stop(pid)
    except Exception as e:
        try: _write_partial_transcript(p, _chunks(p))
        except Exception: pass
        _set(pid, status="error", message=f"Transcription failed: {e}. Saved chunks will be reused when you resume.")


# ───────────────────────── language profile (before topics/notes) ─────────────────────────
def ensure_profile(pid, p, client, cfg, force=False):
    """Detect language + Word layout once per transcript. Never blocks the pipeline: falls back to script heuristics."""
    transcript = (p / "transcript.txt").read_text(encoding="utf-8") if (p / "transcript.txt").exists() else ""
    hint = _selected_language(p, cfg); hint = None if LP.is_auto(hint) else LP.canonical_language(hint)
    key = {"hash": LP.transcript_hash(transcript), "hint": hint or ""}
    saved = _read_json(p / "language_profile.json", None)
    if saved and not force and saved.get("_key") == key and "labels" in saved:
        return saved
    model = _effective_model(p, "language_model", cfg)
    _set(pid, status="detecting_language", progress=86, message=f"Detecting language and document layout with {model}…")
    try:
        prof = LP.detect_profile(_detector(client, model, pid), transcript, hint)
    except InterruptedError: raise
    except Exception as e:
        prof = LP.heuristic_profile(transcript) if not hint else LP.normalize_profile({}, hint=hint, source="heuristic", confidence=0.5)
        _set(pid, message=f"Language model unavailable ({str(e)[:120]}); used offline detection instead.")
    if saved and saved.get("direction_override") in ("ltr", "rtl") and saved.get("language_name") == prof["language_name"]:
        prof["direction"] = saved["direction_override"]; prof["direction_override"] = saved["direction_override"]
    prof["_key"] = key
    _write_json(p / "language_profile.json", prof)
    _set(pid, message=f"Language: {prof['language_name']} · {prof['direction'].upper()} · {int(prof['confidence']*100)}% confidence")
    return prof


def language_job(pid, p, force=True):
    cfg = settings()
    try:
        client = _client(); ensure_profile(pid, p, client, cfg, force)
        _set(pid, status="language_ready", progress=100, message="Language and document layout are ready.")
    except InterruptedError: _finish_stop(pid)
    except Exception as e: _set(pid, status="error", message=f"Language detection failed: {e}")


# ───────────────────────── JSON helpers ─────────────────────────
def _json_candidate(raw):
    raw = (raw or "").strip(); raw = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw, flags=re.I).strip()
    for start, ch in enumerate(raw):
        if ch not in "{[": continue
        stack = []; in_string = False; escaped = False
        for i in range(start, len(raw)):
            c = raw[i]
            if in_string:
                if escaped: escaped = False
                elif c == "\\": escaped = True
                elif c == '"': in_string = False
                continue
            if c == '"': in_string = True
            elif c in "{[": stack.append(c)
            elif c in "}]":
                if not stack: break
                opening = stack.pop()
                if (opening, c) not in (("{", "}"), ("[", "]")): break
                if not stack: return raw[start:i + 1]
    raise ValueError("The model response did not contain a complete JSON object or array.")


def _parse_json_response(raw):
    candidate = _json_candidate(raw)
    try: return json.loads(candidate)
    except json.JSONDecodeError:
        cleaned = []; in_string = False; escaped = False; i = 0
        while i < len(candidate):
            c = candidate[i]
            if in_string:
                cleaned.append(c)
                if escaped: escaped = False
                elif c == "\\": escaped = True
                elif c == '"': in_string = False
                i += 1; continue
            if c == '"': in_string = True; cleaned.append(c); i += 1; continue
            if c == ",":
                j = i + 1
                while j < len(candidate) and candidate[j].isspace(): j += 1
                if j < len(candidate) and candidate[j] in "}]": i += 1; continue
            cleaned.append(c); i += 1
        return json.loads("".join(cleaned))


# ───────────────────────── continuous timeline (absolute time) ─────────────────────────
_TS = re.compile(r"\[(\d{1,2}):(\d{2})(?::(\d{2}))?\]")


def _ts_seconds(m):
    a, b, c = m.groups()
    return int(a) * 3600 + int(b) * 60 + int(c) if c else int(a) * 60 + int(b)


def _fmt_ts(sec):
    sec = max(0, int(sec)); h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def timeline(p, cfg=None):
    """Whole lecture as [(absolute_seconds, text)]. Per-chunk [MM:SS] stamps restart at 0 in every chunk;
    here they are shifted by the real chunk start (measured at split time), so the transcript is one
    continuous piece with no chunk seams and timestamps that match the original audio.

    A chunk whose transcript carries no timestamps at all has its lines spread across the chunk's
    length by text size; otherwise every line of that chunk would sit at the chunk start and the
    topic that covers it could never be cut correctly."""
    segs = []
    for (a, b), c in zip(chunk_ranges(p, cfg), _chunks(p)):
        f = Path(p) / "transcripts" / f"{c.stem}.txt"
        if not f.exists(): continue
        limit = b if b > a else a + 10 ** 6
        lines = [raw for raw in f.read_text(encoding="utf-8").splitlines() if raw.strip()]
        stamped = any(_TS.search(x) for x in lines)
        part, cur = [], a
        for raw in lines:
            pos = 0
            for m in _TS.finditer(raw):
                piece = raw[pos:m.start()].strip()
                if piece: part.append((cur, piece))
                cur = max(a, min(limit, a + _ts_seconds(m))); pos = m.end()
            tail = raw[pos:].strip()
            if tail: part.append((cur, tail))
        if not stamped and len(part) > 1:
            span = max(1.0, limit - a); total = sum(len(x) for _, x in part) or 1
            acc, spread = 0, []
            for _, x in part:
                spread.append((a + span * acc / total, x)); acc += len(x)
            part = spread
        segs.extend(part)
    out, prev = [], 0.0
    for t, x in segs:
        prev = max(prev, t)
        out.append((prev, x))
    return out


def timeline_text(segs):
    return "\n".join(f"[{_fmt_ts(t)}] {x}" for t, x in segs)


def slice_text(segs, start, end, last=False):
    return "\n".join(x for t, x in segs if start <= t < end or (last and t == end)).strip()


# ───────────────────────── stage 4: topics ─────────────────────────
TOPIC_SCHEMA = {"type": "OBJECT", "properties": {"topics": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
    "title": {"type": "STRING"}, "start_seconds": {"type": "INTEGER"}, "end_seconds": {"type": "INTEGER"}, "summary": {"type": "STRING"}},
    "required": ["title", "start_seconds", "end_seconds", "summary"]}}}, "required": ["topics"]}


def _chunk_aligned(topics, sec, tol=10):
    """True when most boundaries sit on multiples of the split length, i.e. the model followed the audio chunks, not the content."""
    starts = [t["start_seconds"] for t in topics if t["start_seconds"] > 0]
    if len(starts) < 2 or not sec: return False
    near = sum(1 for x in starts if min(x % sec, sec - x % sec) <= tol)
    return near / len(starts) >= 0.7


SNAP_SECONDS = 20        # a model boundary this close to a transcript line start moves onto that line
MIN_TOPIC_SECONDS = 75   # a shorter "topic" is folded into the topic before it
CLIP_LOCK = threading.Lock()


def _snap(value, starts):
    near = min(starts, key=lambda s: abs(s - value), default=None)
    return near if near is not None and abs(near - value) <= SNAP_SECONDS else value


def source_audio(p):
    """The audio file that was imported for this project."""
    meta = _project_meta(p); d = Path(p) / "source_audio"
    name = meta.get("processing_audio"); f = d / name if name else None
    if f and f.is_file(): return f
    files = sorted(x for x in d.iterdir() if x.is_file()) if d.exists() else []
    if not files: raise FileNotFoundError("The recording file is missing.")
    return files[0]


def topic_clip_path(p, topic):
    """File holding the cropped audio of one topic. Its name carries the bounds, so a re-split with
    new bounds simply produces a new file and the stale clip of that topic is dropped."""
    p = Path(p); n = int(topic["id"]); start = int(topic["start_seconds"]); end = int(topic["end_seconds"])
    d = p / "topic_clips"; d.mkdir(parents=True, exist_ok=True)
    name = f"topic_{n:02d}_{start:06d}-{end:06d}.mp3"
    for old in d.glob(f"topic_{n:02d}_*.mp3"):
        if old.name != name:
            try: old.unlink()
            except OSError: pass  # still open in the player
    return d / name


def ensure_topic_clip(p, topic):
    """The exact audio of one topic: cut from the recording on first request, reused afterwards.
    None when the recording cannot be read, so the caller can fall back to seeking the full file."""
    path = topic_clip_path(p, topic)
    if path.exists() and path.stat().st_size > 0: return path
    with CLIP_LOCK:
        if path.exists() and path.stat().st_size > 0: return path
        try: clip_audio(source_audio(p), path, topic["start_seconds"], topic["end_seconds"])
        except Exception:
            path.unlink(missing_ok=True); return None
    return path


def _clean_topics(topics, dur, segs=None):
    """Normalize model output into ordered, gap-free topics that start on a real transcript line.

    A model boundary is kept when it is within SNAP_SECONDS of a transcript line start and moved onto
    that line otherwise; the audio crop and the note text then begin at the same spoken sentence."""
    topics = [t for t in topics if isinstance(t, dict)]
    for t in topics:
        try: t["start_seconds"] = max(0, int(float(t.get("start_seconds", 0))))
        except (TypeError, ValueError): t["start_seconds"] = 0
        try: t["end_seconds"] = int(float(t.get("end_seconds", t["start_seconds"] + 60)))
        except (TypeError, ValueError): t["end_seconds"] = t["start_seconds"] + 60
    topics.sort(key=lambda t: t["start_seconds"])
    line_starts = sorted({int(round(s)) for s, _ in segs}) if segs else []
    kept = []
    for t in topics:
        if kept:
            if segs: t["start_seconds"] = _snap(t["start_seconds"], line_starts)
            if t["start_seconds"] <= kept[-1]["start_seconds"]: continue
            if dur and t["start_seconds"] >= dur: continue
            if t["start_seconds"] - kept[-1]["start_seconds"] < MIN_TOPIC_SECONDS: continue
        kept.append(t)
    topics = kept
    for i, t in enumerate(topics):
        nxt = topics[i + 1]["start_seconds"] if i + 1 < len(topics) else None
        end = nxt if nxt is not None and nxt > t["start_seconds"] else t["end_seconds"]
        if i + 1 == len(topics) and dur: end = dur
        if dur: end = min(end, dur)
        t.update(id=str(i + 1), end_seconds=max(t["start_seconds"] + 1, end), title=str(t.get("title") or f"Topic {i+1}").strip(), summary=str(t.get("summary") or "").strip())
    if topics: topics[0]["start_seconds"] = 0
    return topics


def resegment(pid, p, force=False):
    cfg = settings()
    try:
        model = _effective_model(p, "topic_model", cfg); opts = _stage_settings(p); client = _client(); chunks = _chunks(p)
        if not chunks: raise RuntimeError("Split and transcribe the recording first.")
        profile = ensure_profile(pid, p, client, cfg)
        segs = timeline(p, cfg)
        if not segs: raise RuntimeError("The transcript is empty.")
        meta = _project_meta(p); dur = int(meta.get("duration") or 0); split_sec = int(meta.get("split_seconds") or 0)
        base = prompts.render((opts.get("topic_prompt") or cfg.get("topic_prompt") or DEFAULT_TOPIC).strip(), profile["language_name"], profile["labels"]["review"])
        base += ("\n\n" + prompts.render(prompts.STYLE_RULES, profile["language_name"]) +
                 f"\n\nOUTPUT LANGUAGE: every title and summary must be written in {profile['language_name']}."
                 f"\nRecording length: {_fmt_ts(dur)} ({dur} seconds). Return JSON only: " + '{"topics":[{"title":"","start_seconds":0,"end_seconds":120,"summary":""}]}')
        body = "\n\nTRANSCRIPT (continuous, timestamps = [MM:SS] from the start of the recording):\n" + timeline_text(segs)
        _set(pid, status="segmenting", progress=90, message=f"Finding topic changes in the content with {model}…")
        extra = ""
        for attempt in (1, 2):
            data = _parse_json_response(generate(client, model, base + extra + body, pid, TOPIC_SCHEMA))
            topics = _clean_topics(data if isinstance(data, list) else data.get("topics", []) if isinstance(data, dict) else [], dur, segs)
            if not topics: raise ValueError("No valid topics were returned. Try again or adjust the topic prompt.")
            if attempt == 1 and _chunk_aligned(topics, split_sec):
                _set(pid, message="Topic boundaries matched the audio chunks instead of the content — asking again…")
                extra = (f"\n\nWARNING: your previous answer placed boundaries at multiples of {split_sec} seconds, which is only how the audio file was cut. "
                         "Ignore that. Re-read the transcript and place every boundary where the subject truly changes, at the timestamp where it happens.")
                continue
            break
        shutil.rmtree(p / "topic_clips", ignore_errors=True)
        _unlink(p, "topic_notes.json", "notes.txt", "notes_signature.json")
        data_s = json.dumps({"topics": topics}, ensure_ascii=False, indent=2)
        (p / "topics.json").write_text(data_s, encoding="utf-8")
        td = p / "topic_transcriptions"; td.mkdir(exist_ok=True); (td / "topics.json").write_text(data_s, encoding="utf-8")
        _set(pid, status="topics_ready", progress=100, message=f"Topic analysis complete — {len(topics)} topics found in {profile['language_name']}.")
    except InterruptedError: _finish_stop(pid)
    except Exception as e: _set(pid, status="error", message=f"Topic analysis failed: {e}")


# ───────────────────────── stage 5: notes ─────────────────────────
NOTES_SCHEMA = {"type": "OBJECT", "properties": {"topics": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
    "topic_id": {"type": "STRING"},
    "blocks": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
        "type": {"type": "STRING", "enum": ["heading", "paragraph", "bullet", "formula"]},
        "level": {"type": "INTEGER"}, "text": {"type": "STRING"}}, "required": ["type", "text"]}}},
    "required": ["topic_id", "blocks"]}}}, "required": ["topics"]}
REVIEW_SCHEMA = {"type": "OBJECT", "properties": {"blocks": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
    "type": {"type": "STRING", "enum": ["paragraph", "bullet"]}, "level": {"type": "INTEGER"}, "text": {"type": "STRING"}}, "required": ["type", "text"]}}},
    "required": ["blocks"]}


def _parse_notes(raw, expected_ids, titles):
    parsed = _parse_json_response(raw)
    returned = parsed if isinstance(parsed, list) else parsed.get("topics", []) if isinstance(parsed, dict) else None
    if not isinstance(returned, list): raise ValueError("The notes response must contain a 'topics' array.")
    mapped = {}
    for item in returned:
        if not isinstance(item, dict) or "topic_id" not in item: continue
        tid = str(item["topic_id"])
        blocks = item["blocks"] if isinstance(item.get("blocks"), list) else text_to_blocks(item.get("notes", "")) if isinstance(item.get("notes"), str) else []
        blocks = clean_blocks(blocks, titles.get(tid, ""))
        if blocks: mapped[tid] = blocks
    missing = [str(x) for x in expected_ids if str(x) not in mapped]
    if missing: raise ValueError("The notes response omitted topic IDs: " + ", ".join(missing))
    return mapped


def _notes_for(items, client, model, pid, prompt, outline=""):
    """One request for a batch; if the answer is unusable, split the batch and retry (a truncated reply never loses everything)."""
    payload = [{k: x[k] for k in ("topic_id", "title", "summary", "transcript")} for x in items]
    request = prompt + ("\n\nFULL LECTURE OUTLINE (context only, so material is not repeated; write notes ONLY for the topics below):\n" + outline if outline else "") \
        + "\n\nTOPICS (JSON):\n" + json.dumps(payload, ensure_ascii=False)
    try:
        return _parse_notes(generate(client, model, request, pid, NOTES_SCHEMA), [i["topic_id"] for i in items], {i["topic_id"]: i["title"] for i in items})
    except InterruptedError: raise
    except ValueError:
        if len(items) == 1: raise
        mid = len(items) // 2; _set(pid, message="Notes reply was incomplete — retrying in smaller parts…")
        return {**_notes_for(items[:mid], client, model, pid, prompt, outline), **_notes_for(items[mid:], client, model, pid, prompt, outline)}


def _closing_review(ordered, client, model, pid, lang, review_label):
    """One extra call: the whole-lecture takeaways that close the document."""
    notes_text = "\n\n".join(x["title"] + "\n" + blocks_to_text(x.get("blocks") or text_to_blocks(x.get("notes", ""))) for x in ordered)
    prompt = prompts.render(prompts.REVIEW_PROMPT, lang, review_label) + notes_text[:120000]
    data = _parse_json_response(generate(client, model, prompt, pid, REVIEW_SCHEMA))
    blocks = data.get("blocks", []) if isinstance(data, dict) else data if isinstance(data, list) else []
    return clean_blocks(blocks, "")


def make_notes(pid, p, force=False):
    cfg = settings()
    try:
        model = _effective_model(p, "notes_model", cfg); opts = _stage_settings(p); client = _client()
        transcript = (p / "transcript.txt").read_text(encoding="utf-8")
        if not transcript.strip(): raise RuntimeError("No transcript found.")
        profile = ensure_profile(pid, p, client, cfg)
        lang, review = profile["language_name"], profile["labels"]["review"]
        prompt = prompts.render((opts.get("notes_prompt") or cfg.get("notes_prompt") or DEFAULT_NOTES).strip(), lang, review)
        prompt += ("\n\n" + prompts.render(prompts.STYLE_RULES, lang) +
                   f"\n\nOUTPUT LANGUAGE: write ALL text, including headings and bullets, in {lang} ({profile['native_name']}). "
                   f"Do not use English headings unless {lang} is English. Technical terms may stay in their original spelling."
                   "\nPassages wrapped in [NON-INFORMATIVE]…[/NON-INFORMATIVE] carry no study value: leave them out. [REVIEW] marks uncertain words: use context and never print the marker."
                   "\nThe topic text has no timestamps; never mention time or recording position.\n\n" + prompts.BLOCK_RULES)
        data = _read_json(p / "topics.json", {"topics": []})
        segs = timeline(p, cfg); dur = int(_project_meta(p).get("duration", 0))
        topics = data.get("topics") or [{"id": "1", "title": "Full recording", "start_seconds": 0, "end_seconds": dur, "summary": ""}]
        sig = hashlib.sha256(json.dumps({"m": model, "p": prompt, "t": topics, "v": 2}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if force or _read_json(p / "notes_signature.json", {}).get("signature") != sig:
            _unlink(p, "topic_notes.json", "notes.txt")
        _write_json(p / "notes_signature.json", {"signature": sig})
        stored = {} if force else _read_json(p / "topic_notes.json", {})
        saved = {str(x.get("topic_id")): x for x in stored.get("topics", []) if isinstance(x, dict)}
        review_blocks = [] if force else stored.get("review", [])
        outline = "\n".join(f"{i+1}. {t.get('title', '')}" for i, t in enumerate(topics))
        batches, batch, size, limit = [], [], 0, 14000
        for i, t in enumerate(topics):
            tid = str(t.get("id", i + 1)); start = int(t.get("start_seconds", 0)); end = int(t.get("end_seconds", start + 600))
            if tid in saved and (saved[tid].get("blocks") or saved[tid].get("notes")): continue
            source = slice_text(segs, start, end, last=(i == len(topics) - 1)) or transcript
            item = {"topic_id": tid, "title": t.get("title", "Topic"), "summary": t.get("summary", ""), "start_seconds": start, "end_seconds": end, "transcript": source}
            if batch and (size + len(source) > limit or len(batch) >= 3): batches.append(batch); batch = []; size = 0
            batch.append(item); size += len(source)
        if batch: batches.append(batch)
        total = len(batches)
        order = [str(t.get("id", i + 1)) for i, t in enumerate(topics)]

        def persist():
            _write_json(p / "topic_notes.json", {"topics": [saved[t] for t in order if t in saved], "review": review_blocks})
            td = p / "topic_transcriptions"; td.mkdir(exist_ok=True); shutil.copy2(p / "topic_notes.json", td / "topic_notes.json")
        for bi, items in enumerate(batches):
            _check_stop(pid)
            _set(pid, status="making_notes", progress=88 + int(bi / max(1, total + 1) * 11), message=f"Writing notes in {lang} · batch {bi+1}/{total} · {len(items)} topics · {model}")
            mapped = _notes_for(items, client, model, pid, prompt, outline)
            for it in items:
                blocks = mapped[it["topic_id"]]
                saved[it["topic_id"]] = {"topic_id": it["topic_id"], "title": it["title"], "start_seconds": it["start_seconds"], "end_seconds": it["end_seconds"],
                                         "blocks": blocks, "notes": blocks_to_text(blocks)}
            persist()
        ordered = [saved[t] for t in order if t in saved]
        if len(ordered) != len(topics): raise RuntimeError("Some topic notes are still missing. Resume to continue the remaining batches.")
        if not review_blocks:
            _check_stop(pid); _set(pid, status="making_notes", progress=97, message=f"Writing the closing review in {lang}…")
            try: review_blocks = _closing_review(ordered, client, model, pid, lang, review); persist()
            except InterruptedError: raise
            except Exception as e: _set(pid, message=f"Closing review skipped ({str(e)[:100]}).")
        (p / "notes.txt").write_text("\n\n".join(x["title"] + "\n" + x["notes"] for x in ordered) + (f"\n\n{review}\n{blocks_to_text(review_blocks)}" if review_blocks else ""), encoding="utf-8")
        _set(pid, status="done", progress=100, message=f"Class notes are ready · {len(ordered)} sections written in {lang}.")
    except InterruptedError: _finish_stop(pid)
    except Exception as e: _set(pid, status="error", message=f"Notes generation failed: {e}. Completed topic batches are saved; resume to continue.")
