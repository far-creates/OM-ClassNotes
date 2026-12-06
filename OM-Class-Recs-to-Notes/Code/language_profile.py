"""Language detection + Word-document layout schema.

Step that runs *before* notes are written. An AI model reads samples of the transcript and returns
a small JSON profile (language, script, text direction, localized section labels). Python then
validates it (a model can never turn Persian into left-to-right) and derives a deterministic
`layout` object that the Word exporter consumes.
"""
from __future__ import annotations
import hashlib, json, re, time
from collections import Counter

LABEL_KEYS = ("review", "summary", "key_points", "definitions", "examples", "topics_index", "time_range", "duration")

RTL_CODES = {"fa", "ar", "ur", "he", "ps", "ku", "ckb", "sd", "yi", "dv", "ug", "prs", "arz", "apc"}
RTL_SCRIPTS = {"arab", "hebr", "thaa", "syrc", "nkoo", "adlm", "rohg"}

BUILTIN_LABELS = {
    "en": ["Quick review", "Summary", "Key points", "Definitions", "Examples", "Topics", "Time range", "Duration"],
    "fa": ["مرور سریع", "خلاصه", "نکات کلیدی", "تعریف‌ها", "مثال‌ها", "فهرست موضوعات", "بازه زمانی", "مدت"],
    "ar": ["مراجعة سريعة", "ملخص", "النقاط الرئيسية", "التعريفات", "أمثلة", "فهرس المواضيع", "النطاق الزمني", "المدة"],
    "ur": ["فوری جائزہ", "خلاصہ", "اہم نکات", "تعریفات", "مثالیں", "موضوعات کی فہرست", "وقت کی حد", "دورانیہ"],
    "he": ["סקירה מהירה", "סיכום", "נקודות מפתח", "הגדרות", "דוגמאות", "תוכן עניינים", "טווח זמן", "משך"],
    "de": ["Kurzwiederholung", "Zusammenfassung", "Kernpunkte", "Definitionen", "Beispiele", "Themenübersicht", "Zeitraum", "Dauer"],
    "fr": ["Révision rapide", "Résumé", "Points clés", "Définitions", "Exemples", "Sommaire des thèmes", "Plage horaire", "Durée"],
    "es": ["Repaso rápido", "Resumen", "Puntos clave", "Definiciones", "Ejemplos", "Índice de temas", "Intervalo de tiempo", "Duración"],
    "tr": ["Hızlı tekrar", "Özet", "Önemli noktalar", "Tanımlar", "Örnekler", "Konu dizini", "Zaman aralığı", "Süre"],
    "it": ["Ripasso rapido", "Riepilogo", "Punti chiave", "Definizioni", "Esempi", "Indice degli argomenti", "Intervallo di tempo", "Durata"],
    "pt": ["Revisão rápida", "Resumo", "Pontos-chave", "Definições", "Exemplos", "Índice de tópicos", "Intervalo de tempo", "Duração"],
    "ru": ["Краткое повторение", "Резюме", "Ключевые моменты", "Определения", "Примеры", "Список тем", "Временной интервал", "Длительность"],
    "nl": ["Snelle herhaling", "Samenvatting", "Kernpunten", "Definities", "Voorbeelden", "Onderwerpenlijst", "Tijdsbereik", "Duur"],
}

# Name → (ISO code, script, native name). Used for the dropdown, hints and the offline fallback.
LANGUAGES = {
    "English": ("en", "Latn", "English"), "Persian": ("fa", "Arab", "فارسی"), "Arabic": ("ar", "Arab", "العربية"),
    "Urdu": ("ur", "Arab", "اردو"), "Hebrew": ("he", "Hebr", "עברית"), "German": ("de", "Latn", "Deutsch"),
    "French": ("fr", "Latn", "Français"), "Spanish": ("es", "Latn", "Español"), "Turkish": ("tr", "Latn", "Türkçe"),
    "Italian": ("it", "Latn", "Italiano"), "Portuguese": ("pt", "Latn", "Português"), "Russian": ("ru", "Cyrl", "Русский"),
    "Dutch": ("nl", "Latn", "Nederlands"), "Chinese": ("zh", "Hans", "中文"), "Japanese": ("ja", "Jpan", "日本語"),
    "Korean": ("ko", "Kore", "한국어"), "Hindi": ("hi", "Deva", "हिन्दी"),
}
CODE_TO_NAME = {v[0]: k for k, v in LANGUAGES.items()}
ALIASES = {"farsi": "Persian", "فارسی": "Persian", "persian": "Persian", "fa": "Persian", "arabic": "Arabic", "العربية": "Arabic",
           "urdu": "Urdu", "اردو": "Urdu", "hebrew": "Hebrew", "עברית": "Hebrew", "deutsch": "German", "français": "French"}

# Fonts that ship with Windows/Office, so the .docx looks right without embedding anything.
FONT_BY_SCRIPT = {
    "arab": {"complex": "Tahoma"}, "hebr": {"complex": "Arial"}, "thaa": {"complex": "MV Boli"},
    "deva": {"complex": "Mangal"}, "hans": {"east_asian": "Microsoft YaHei"}, "hant": {"east_asian": "Microsoft JhengHei"},
    "jpan": {"east_asian": "Yu Gothic"}, "kore": {"east_asian": "Malgun Gothic"}, "thai": {"complex": "Leelawadee UI"},
}
DOCX_LANG = {"fa": "fa-IR", "ar": "ar-SA", "ur": "ur-PK", "he": "he-IL", "de": "de-DE", "fr": "fr-FR", "es": "es-ES", "tr": "tr-TR",
             "it": "it-IT", "pt": "pt-PT", "ru": "ru-RU", "nl": "nl-NL", "en": "en-US", "zh": "zh-CN", "ja": "ja-JP", "ko": "ko-KR", "hi": "hi-IN"}

PROFILE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "language_name": {"type": "STRING", "description": "English name of the main spoken language, e.g. Persian"},
        "native_name": {"type": "STRING", "description": "The language's name written in itself"},
        "code": {"type": "STRING", "description": "ISO 639-1 code (639-3 if there is no two-letter code)"},
        "script": {"type": "STRING", "description": "ISO 15924 script code such as Latn, Arab, Cyrl, Hebr, Deva, Hans"},
        "direction": {"type": "STRING", "enum": ["ltr", "rtl"]},
        "confidence": {"type": "NUMBER", "description": "0 to 1"},
        "secondary_languages": {"type": "ARRAY", "items": {"type": "STRING"}},
        "labels": {"type": "OBJECT", "properties": {k: {"type": "STRING"} for k in LABEL_KEYS}, "required": list(LABEL_KEYS)},
    },
    "required": ["language_name", "code", "script", "direction", "labels"],
}

DETECT_PROMPT = """You are a language and document-layout analyst for a class-notes app.
Below are samples taken from the beginning, middle and end of a class transcript.

1. Identify the MAIN spoken language. Ignore timestamps and markers such as [MM:SS], [REVIEW], [NON-INFORMATIVE]. Ignore isolated technical terms or names in other languages; list real secondary languages separately.
2. Give the script (ISO 15924) and the writing direction of that language (rtl for Persian, Arabic, Urdu, Hebrew, Pashto, Kurdish Sorani, etc.; ltr otherwise).
3. Provide the following section labels for a study-notes document, written naturally in that language (not transliterated):
   review = "Quick review" (closing review section), summary = "Summary", key_points = "Key points", definitions = "Definitions",
   examples = "Examples", topics_index = "Topics" (title of a list of topics), time_range = "Time range", duration = "Duration".
{hint}
Return JSON only.

TRANSCRIPT SAMPLES:
{samples}"""

_MARKER = re.compile(r"\[(?:\d{1,2}:\d{2}(?::\d{2})?|REVIEW|UNCLEAR|/?NON-INFORMATIVE)\]", re.I)


def clean_sample(text: str) -> str:
    return re.sub(r"[ \t]+", " ", _MARKER.sub(" ", text or "")).strip()


def transcript_hash(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16]


def build_samples(transcript: str, size: int = 1500) -> str:
    t = clean_sample(transcript)
    if len(t) <= size * 3:
        return t
    mid = len(t) // 2
    return "\n---\n".join([t[:size], t[mid - size // 2: mid + size // 2], t[-size:]])


def canonical_language(name: str) -> str:
    n = (name or "").strip()
    return ALIASES.get(n.casefold(), next((k for k in LANGUAGES if k.casefold() == n.casefold()), n))


def is_auto(language) -> bool:
    return not language or str(language).strip().casefold() in {"auto-detect", "auto", ""}


def heuristic_profile(transcript: str) -> dict:
    """Offline fallback: script statistics. Cannot tell Latin-script languages apart (defaults to English)."""
    text = clean_sample(transcript)
    c = Counter()
    for ch in text:
        o = ord(ch)
        if 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F or 0xFB50 <= o <= 0xFDFF or 0xFE70 <= o <= 0xFEFF: c["arab"] += 1
        elif 0x0590 <= o <= 0x05FF: c["hebr"] += 1
        elif 0x0400 <= o <= 0x04FF: c["cyrl"] += 1
        elif 0x0900 <= o <= 0x097F: c["deva"] += 1
        elif 0x3040 <= o <= 0x30FF: c["jpan"] += 1
        elif 0xAC00 <= o <= 0xD7AF: c["kore"] += 1
        elif 0x4E00 <= o <= 0x9FFF: c["hans"] += 1
        elif ch.isalpha(): c["latn"] += 1
    script = c.most_common(1)[0][0] if c else "latn"
    name = "English"
    if script == "arab":
        if re.search(r"[ٹڈڑںےھ]", text): name = "Urdu"
        elif re.search(r"[پچژگکی]", text): name = "Persian"
        else: name = "Arabic"
    else:
        name = {"hebr": "Hebrew", "cyrl": "Russian", "deva": "Hindi", "jpan": "Japanese", "kore": "Korean", "hans": "Chinese"}.get(script, "English")
    return normalize_profile({"language_name": name}, source="heuristic", confidence=0.5)


def normalize_profile(raw: dict | None, hint: str | None = None, source: str = "ai", confidence=None) -> dict:
    """Validate/repair a model answer. Direction is derived from facts, never trusted blindly."""
    raw = raw if isinstance(raw, dict) else {}
    name = canonical_language(hint) if (hint and not is_auto(hint)) else canonical_language(str(raw.get("language_name") or ""))
    code = str(raw.get("code") or "").strip().lower()[:8]
    if name in LANGUAGES:
        code, script_default, native = LANGUAGES[name][0], LANGUAGES[name][1], LANGUAGES[name][2]
    else:
        script_default, native = "", str(raw.get("native_name") or name or "")
        if not name and code in CODE_TO_NAME:
            name = CODE_TO_NAME[code]
    name = name or "English"
    code = code or "en"
    script = str(raw.get("script") or script_default or "Latn").strip().title()[:4]
    if name in LANGUAGES:
        script = LANGUAGES[name][1]
    direction = "rtl" if (code in RTL_CODES or script.lower() in RTL_SCRIPTS) else "ltr"
    if code not in RTL_CODES and script.lower() not in RTL_SCRIPTS and str(raw.get("direction")).lower() == "rtl" and name not in LANGUAGES:
        direction = "rtl"  # unknown language the model says is RTL
    base = dict(zip(LABEL_KEYS, BUILTIN_LABELS.get(code, BUILTIN_LABELS["en"])))
    ai_labels = raw.get("labels") if isinstance(raw.get("labels"), dict) else {}
    labels = {k: (base[k] if code in BUILTIN_LABELS else (str(ai_labels.get(k) or "").strip() or base[k])) for k in LABEL_KEYS}
    try:
        conf = float(confidence if confidence is not None else raw.get("confidence", 0.8))
    except (TypeError, ValueError):
        conf = 0.8
    sec = [str(x) for x in (raw.get("secondary_languages") or []) if isinstance(x, str)][:4]
    return {"language_name": name, "native_name": native, "code": code, "script": script, "direction": direction,
            "confidence": max(0.0, min(1.0, conf)), "secondary_languages": sec, "labels": labels,
            "source": source, "detected_at": time.strftime("%Y-%m-%d %H:%M:%S")}


def build_layout(profile: dict) -> dict:
    """Deterministic Word-document schema derived from the profile (what the .docx exporter reads)."""
    p = normalize_profile(profile, source=profile.get("source", "ai"), confidence=profile.get("confidence")) if "labels" not in profile else profile
    rtl = p["direction"] == "rtl"
    script = str(p.get("script", "Latn")).lower()
    fonts = {"latin": "Calibri", "complex": "Arial" if rtl else "Calibri", "east_asian": "Calibri", "monospace": "Consolas"}
    fonts.update(FONT_BY_SCRIPT.get(script, {}))
    lang = DOCX_LANG.get(p["code"], p["code"])
    return {
        "direction": p["direction"],
        "paragraph": {"bidi": rtl, "alignment": "start", "line_spacing": 1.25 if rtl else 1.15, "space_after_pt": 6},
        "page": {"size": "A4", "margin_cm": 2.2, "mirror_section_bidi": rtl},
        "fonts": fonts,
        "font_size_pt": {"body": 11.5 if rtl else 11, "h1": 20, "h2": 15, "h3": 13, "meta": 9.5},
        "lang": {"primary": lang, "bidi": lang if rtl else "ar-SA", "east_asian": lang if script in ("hans", "hant", "jpan", "kore") else "zh-CN"},
        "formula": {"direction": "ltr", "alignment": "center", "font": fonts["monospace"]},
        "bullets": {"style": "List Bullet", "level2_style": "List Bullet 2"},
    }


def profile_with_layout(profile: dict) -> dict:
    out = dict(profile)
    out["layout"] = build_layout(profile)
    return out


def detect_profile(generate, transcript: str, hint: str | None = None) -> dict:
    """`generate(prompt, schema) -> text` is injected by the processor (retry/stop handling lives there)."""
    samples = build_samples(transcript)
    if len(samples) < 20:
        return heuristic_profile(transcript)
    hint_line = ("The user states the language is %s. Treat that as the language and fill the labels accordingly.\n" % hint
                 if hint and not is_auto(hint) else "")
    text = generate(DETECT_PROMPT.replace("{hint}", hint_line).replace("{samples}", samples), PROFILE_SCHEMA)
    raw = json.loads(re.sub(r"^```(?:json)?|```$", "", (text or "").strip(), flags=re.M).strip())
    return normalize_profile(raw, hint=hint, source="ai")
