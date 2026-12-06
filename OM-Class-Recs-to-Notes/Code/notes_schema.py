"""Structured notes: blocks <-> text, and the consolidated document schema used by every export."""
from __future__ import annotations
import json, re, time
from pathlib import Path
import formulas

BLOCK_TYPES = {"heading", "paragraph", "bullet", "formula"}
_LATEX_N = r"(?:eq|abla|ot|otin|i|u|ewline|earrow|warrow|mid|cong|leq|geq|less|gtr|exists|subseteq|rightarrow|leftarrow|atural|e)"
_ESC_N = re.compile(r"\\r\\n|\\n(?!" + _LATEX_N + r"(?![A-Za-z]))|\\r")


def unescape_newlines(value, repl="\n"):
    """Models sometimes emit the two characters backslash+n. Turn them into real breaks, but keep LaTeX like \\neq."""
    return _ESC_N.sub(repl, str(value or "")).replace("\\t", " ")


def strip_markup(text: str) -> str:
    text = re.sub(r"\*\*|__|`", "", text)
    text = re.sub(r"^\s*#{1,6}\s*", "", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def _num_heading(line: str):
    m = re.match(r"^([0-9۰-۹٠-٩]+(?:[.\-][0-9۰-۹٠-٩]+)*)[.)]?\s+(.{1,90})$", line)
    if m and not re.search(r"[.!?؟。:]$", m.group(2)):
        return m.group(1).count(".") + 1, m.group(2)
    return None


def text_to_blocks(text: str) -> list[dict]:
    """Legacy/plain-text path: headings via '#' or numbered short lines, bullets via - • *."""
    text = str(text or "")
    if "\n" not in text.strip():
        text = unescape_newlines(text)
    blocks = []
    for raw in text.replace("\r", "").split("\n"):
        line = raw.strip()
        if not line or re.fullmatch(r"[=_\-–—*]{3,}", line):
            continue
        m = re.match(r"^(#{1,6})\s*(.+)$", line)
        if m:
            blocks.append({"type": "heading", "level": min(2, len(m.group(1))), "text": strip_markup(m.group(2))}); continue
        b = re.match(r"^(\s*)[-•*+]\s+(.+)$", raw)
        if b:
            blocks.append({"type": "bullet", "level": 2 if len(b.group(1)) >= 2 else 1, "text": strip_markup(b.group(2))}); continue
        h = _num_heading(line)
        if h:
            blocks.append({"type": "heading", "level": min(2, h[0]), "text": strip_markup(line)}); continue
        blocks.append({"type": "paragraph", "text": strip_markup(line)})
    return blocks


def clean_blocks(blocks, topic_title: str = "") -> list[dict]:
    out = []
    for b in blocks if isinstance(blocks, list) else []:
        if not isinstance(b, dict):
            continue
        typ = str(b.get("type", "paragraph")).lower()
        typ = typ if typ in BLOCK_TYPES else "paragraph"
        if typ == "formula":
            tex = formulas.clean(b.get("latex") or "") or formulas.latex_of(b.get("text", ""))
            plain = strip_markup(unescape_newlines(b.get("text", ""))) if b.get("text") else ""
            if tex or plain:
                out.append({"type": "formula", "latex": tex or plain, "text": plain or tex})
            continue
        pieces = [strip_markup(x) for x in unescape_newlines(b.get("text", "")).split("\n")]
        for piece in pieces:
            if not piece or re.fullmatch(r"[=_\-–—]{3,}", piece):
                continue
            if piece.casefold().startswith("title:") and topic_title and piece.split(":", 1)[1].strip().casefold() == topic_title.strip().casefold():
                continue
            try:
                level = max(1, min(2, int(b.get("level") or 1)))
            except (TypeError, ValueError):
                level = 1
            item = {"type": typ, "text": piece}
            if typ in ("heading", "bullet"):
                item["level"] = level
            out.append(item)
    while out and out[0]["type"] == "heading" and topic_title and out[0]["text"].strip().casefold() == topic_title.strip().casefold():
        out.pop(0)
    return out


def blocks_to_text(blocks) -> str:
    lines = []
    for b in blocks:
        if b["type"] == "heading":
            lines += ["", b["text"]]
        elif b["type"] == "bullet":
            lines.append(("    " if b.get("level", 1) > 1 else "") + "- " + b["text"])
        else:
            lines.append(b["text"])
    return "\n".join(lines).strip()


def blocks_to_markdown(blocks) -> str:
    lines = []
    for b in blocks:
        if b["type"] == "heading":
            lines += ["", "#" * (2 + b.get("level", 1)) + " " + b["text"], ""]
        elif b["type"] == "bullet":
            lines.append(("  " if b.get("level", 1) > 1 else "") + "- " + b["text"])
        elif b["type"] == "formula":
            lines += ["", "$$ " + str(b.get("latex") or b["text"]) + " $$", ""]
        else:
            lines += ["", b["text"], ""]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def display_blocks(blocks) -> list[dict]:
    """Blocks for the app view: a formula block carries its MathML preview, which the browser renders
    natively, instead of raw LaTeX; a text block with an inline $...$ formula gets `segments`, the
    same text split into plain runs and MathML runs, so the page shows the equation, not the dollars."""
    for b in blocks:
        if b.get("type") == "formula":
            b["mathml"] = formulas.mathml(b.get("latex") or b.get("text", ""))
            continue
        text = b.get("text") or ""
        if not formulas.has_inline_math(text):
            continue
        segments = []
        for kind, value in formulas.split_inline(text):
            if kind == "text":
                if value:
                    segments.append({"type": "text", "text": value})
            else:
                segments.append({"type": "math", "latex": value, "mathml": formulas.mathml(value)})
        if any(s["type"] == "math" and s["mathml"] for s in segments):
            b["segments"] = segments
    return blocks


def topic_blocks(item: dict) -> list[dict]:
    """Blocks for a saved topic-notes record, upgrading legacy text-only records."""
    title = item.get("title", "")
    if isinstance(item.get("blocks"), list) and item["blocks"]:
        return clean_blocks(item["blocks"], title)
    return clean_blocks(text_to_blocks(item.get("notes", "")), title)


def fmt_time(s) -> str:
    s = max(0, int(s or 0))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def safe_filename(name: str, fallback="notes") -> str:
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", str(name or "")).strip(" .")
    return re.sub(r"\s{2,}", " ", name)[:80] or fallback


def build_document(p: Path, include_times: bool = False) -> dict:
    """The JSON schema for notes documents: project info + language profile/layout + topics with blocks."""
    from language_profile import profile_with_layout, heuristic_profile
    p = Path(p)
    meta = _read(p / "project.json", {})
    stored = _read(p / "topic_notes.json", {})
    items = stored.get("topics", [])
    if not items:
        raise FileNotFoundError("No notes yet.")
    profile = _read(p / "language_profile.json", None)
    if not profile or "labels" not in profile:
        profile = heuristic_profile((p / "transcript.txt").read_text(encoding="utf-8") if (p / "transcript.txt").exists() else " ".join(i.get("notes", "") for i in items))
    topics = [{"id": str(i.get("topic_id", n + 1)), "title": str(i.get("title", "")).strip(), "start_seconds": int(i.get("start_seconds", 0)),
               "end_seconds": int(i.get("end_seconds", 0)), "blocks": topic_blocks(i)} for n, i in enumerate(items)]
    return {"schema_version": 1, "title": meta.get("name", "Class notes"), "duration_seconds": int(meta.get("duration") or 0),
            "generated_at": time.strftime("%Y-%m-%d"), "language": profile_with_layout(profile), "options": {"show_times": bool(include_times)},
            "topics": topics, "review": clean_blocks(stored.get("review", []), "")}


def _read(path: Path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default
