"""Built-in prompts. Placeholders are filled at run time, so a prompt never has a language baked in.

Placeholders: {language}  – spoken/output language (e.g. "Persian") or a neutral phrase while unknown
              {review_label} – localized title of the closing review section
"""

DEFAULT_TRANSCRIBE = """Transcribe this class recording accurately and completely in {language}.
Write the transcript in the language that is actually spoken. Never translate it.
Do not summarize or omit spoken content. Keep technical terms and names in their original spelling.
Start every new line with a [MM:SS] timestamp, and add another [MM:SS] marker inside a long line whenever a new sentence or idea begins.
Put the timestamp at the exact moment the words after it are spoken; never space them at a fixed interval and never round them.
Never let more than about 20 seconds of speech pass without a timestamp: these timestamps position the topic audio, so a gap makes it inaccurate.
If the speech changes to a clearly different subject mid-line, start a new line there with a timestamp.
Mark uncertain or unclear words with [REVIEW] and retain the timestamp around that phrase.
Return only the transcript."""

DEFAULT_TOPIC = """Divide this class transcript into topics by CONTENT, the way a student would split a textbook chapter into sections.
A new topic starts only when the subject, concept or activity really changes. Never start a topic because time has passed.
Ignore audio-file or chunk boundaries: they are technical artifacts and carry no meaning. Boundaries must NOT fall at regular time intervals.
The [MM:SS] timestamps in the transcript are continuous from the start of the recording.
Place every boundary ON a transcript line: start_seconds must be the timestamp of the line where the new subject actually begins, copied from the transcript. Never interpolate between two timestamps and never cut inside a sentence, a derivation or an example.
Let a topic run until the explanation it started is finished; most topics last 5-20 minutes, and a short transition belongs to the topic it introduces.
Topics must cover the whole recording in order, without gaps or overlap; the first starts at 0 and the last ends at the end of the recording.
The summary is one or two plain sentences stating what the topic establishes.
Write every title and summary in {language}."""

DEFAULT_NOTES = """Write proper class notes in {language} from the transcript: the kind of notes a top student hands in, not a record of who said what.
State the knowledge directly and impersonally, like a textbook: facts, definitions, explanations, steps, formulas, examples, comparisons, conclusions.
Structure each topic with short headings and sub-headings, bullet points for lists and numbered steps kept in order. Define a term where it first appears.
Merge repetition. Leave out jokes, small talk, attendance, technical problems and digressions, but keep every piece of teaching content, including examples, numbers, names, and assignments or deadlines that matter for the course.
The notes must read as one continuous document: do not restate material from other topics and do not repeat the topic title at the start.
Keep technical terms and names in their original spelling."""

STYLE_RULES = """STYLE RULES (mandatory):
- Write the subject matter itself. NEVER describe or attribute anything to the instructor, professor, teacher, lecturer, speaker, students or the class, and never use phrases like "the professor explains", "in this part", "it was mentioned", "the lecture covers" (in {language} or any language).
- Wrong: "The professor reviews matrices and introduces the seven DOMAS steps."  Right: "A matrix stores ... The DOMAS method extracts the process architecture in seven steps: ..."
- Titles are noun phrases naming the subject. Summaries are plain statements of what the subject covers or concludes."""

NEUTRAL_LANGUAGE = "the language spoken in the recording"

BLOCK_RULES = """OUTPUT STRUCTURE (the app builds a Word document from this, so follow it exactly):
Return JSON only: {"topics":[{"topic_id":"<same id>","blocks":[{"type":"heading","level":1,"text":"..."},{"type":"paragraph","text":"..."},{"type":"bullet","level":1,"text":"..."},{"type":"formula","latex":"...","text":"..."}]}]}
- type "heading": level 1 (section) or 2 (sub-section). Plain text only, no numbering characters, no "#".
- type "paragraph": normal prose. type "bullet": one list item, level 1 or 2.
- type "formula": one displayed formula. Put the formula in "latex" as LaTeX WITHOUT $ or \\[ \\] delimiters, e.g. "\\frac{\\partial u}{\\partial t} = \\alpha \\nabla^2 u"; put a plain reading of it in "text" (e.g. "du/dt = alpha * laplacian(u)") for search and for readers without an equation editor. Together they become a real, editable Word equation.
- A short formula inside a sentence goes inline between single dollar signs in "text": "Newton's second law is $F = ma$." Use only standard LaTeX (\\frac, ^{}, _{}, \\sqrt, \\sum, \\int, \\alpha, \\times, \\le ...), never HTML, never images.
- Write a formula only when the recording actually states one; never invent mathematics.
- Never use Markdown markers (#, **, __, backticks) and never put the characters \\n inside text; every line break is a new block.
- Include one entry for EVERY topic in the input, using its topic_id."""

REVIEW_PROMPT = """Below are the finished class notes of one lecture, written in {language}.
Write the closing "{review_label}" of the whole lecture in {language}: 6 to 12 bullet points with the most important takeaways, definitions and conclusions a student must remember. Optionally start with one short paragraph.
State facts directly; never mention the instructor, speaker or "the lecture". Do not repeat headings from the notes.
Return JSON only: {"blocks":[{"type":"paragraph","text":"..."},{"type":"bullet","level":1,"text":"..."}]}  (types: paragraph, bullet; plain text, no Markdown).

NOTES:
"""


def render(prompt: str, language: str, review_label: str = "Quick review") -> str:
    """Fill placeholders without str.format (prompts may legitimately contain braces)."""
    return (prompt or "").replace("{language}", language).replace("{review_label}", review_label)


def language_phrase(language: str) -> str:
    return NEUTRAL_LANGUAGE if not language or language.casefold() in {"auto-detect", "auto", "custom"} else language
