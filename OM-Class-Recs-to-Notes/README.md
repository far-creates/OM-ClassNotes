# OM Class Recs to Notes

Windows desktop companion to OM PDF Reader. The interface is English; recordings can be in any language — the spoken language is detected automatically.

## Launch
- Double-click **Start Class Recs to Notes.vbs** for a silent launch (no command window).
- The first launch creates a local Python environment and installs dependencies. Python 3.10+ and Microsoft Edge WebView2 Runtime are required.
- Formula support (`latex2mathml`, `mathml2omml`) is installed separately and is optional: if it cannot be installed, the app still starts and formulas export as LaTeX text.
- You can also use the `.bat` launcher for visible setup diagnostics.

## Gemini setup
Open **Settings → Gemini API**, add one or more API keys, mark one active, then pick default models under **Settings → Models** (transcription, language detection, topics, notes). Each recording can override models and prompts on its own stages (changes save automatically). Keys are stored locally in `Data/settings.json`.

## Workflow
1. **Recording** – import audio (drag & drop, or right-click a folder → *Add recording here*).
2. **Split** – chunk length and spoken language (or Auto-detect).
3. **Transcribe** – resumable, chunk by chunk. With Auto-detect the language is locked after the first chunk so later chunks never drift into translation.
4. **Language & topics** – an AI step detects the language, script, text direction and localized section labels *before* anything is written, then finds topics. The result is shown as a language card and can be corrected (direction) or re-detected.
5. **Notes** – written per topic in the detected language as structured blocks (heading / paragraph / bullet / formula).
6. **Overview** – read the notes, play topic audio, export Word / Text / Markdown.

## Word documents
Exports are built from a JSON document schema (`output/notes_document.json`): project info + language profile + a derived layout (direction, fonts, language tags, spacing) + topics with blocks. Right-to-left languages (Persian, Arabic, Urdu, Hebrew, Pashto, Kurdish…) get true RTL paragraphs, right-edge alignment, RTL bullets, complex-script fonts and left-to-right formula lines.

Formulas are real Word equations, not pictures or code lines. The notes model writes LaTeX; the exporter turns it into an Office Math object you can click, edit and retype in Word's equation editor (`latex2mathml` + `mathml2omml`, installed automatically on first launch). Short formulas inside a sentence are written as `$...$` and become inline equations in the same way; the app previews them with native MathML. If the equation libraries are missing, the LaTeX text is written instead so nothing is lost.

## Prompts
Prompts contain placeholders (`{language}`, `{review_label}`) that are filled per recording, so no language is baked into a saved prompt. A prompt you did not change keeps following the built-in default.

## Taskbar pinning, data and privacy
Same as before: AppUserModelID/relaunch support, data in `Data/projects/<id>`, audio and transcript content go to Google Gemini only when you start the matching stage.

## v1.7.1
- **First launch no longer fails.** `requirements.txt` asked for `mathml2omml>=0.9`, but the newest release on PyPI is 0.0.2, so pip refused the whole file and the launcher showed *"could not start"* with nothing installed. The pin is fixed and split: `requirements.txt` holds the app's own packages, `requirements-math.txt` holds the two optional formula libraries.
- The launcher installs the app packages first and the formula libraries in a second, non-fatal step — a failure there prints one line and the app opens anyway, exporting formulas as LaTeX text.

## v1.7.0
- **Topic audio is the topic.** Each topic's *Listen* now plays a clip the app cuts from the recording at that topic's exact start and end (`-ss`/`-t` re-encode, frame accurate), instead of seeking the full file in the browser. Clips are cached per topic and rebuilt when a boundary changes.
- **Fixed why topic audio played the wrong part.** The player route ignored the topic number and streamed the whole recording, and the status poll deleted the clip folder every few seconds, so a crop could never be kept. Seeking the full file also raced playback. All three are gone; if a crop cannot be built the app falls back to seeking the recording.
- **Cleaner boundaries.** Transcripts now carry a timestamp at each line start and at least every ~20 s (was every ~30 s); chunk offsets are measured from the real chunk lengths instead of assuming exact grid positions; topic boundaries snap onto the nearest spoken line, gaps are closed and fragments under 75 s are folded into the previous topic, so the audio and the notes start at the same sentence.
- **Formulas as formulas.** Formula blocks carry LaTeX and export as editable Word equations; inline `$...$` math becomes inline equations. See *Word documents* above. The app window now shows inline formulas as real equations too (it used to print the `$` signs), and a math-font fallback keeps Greek letters and symbols from turning into empty boxes on machines without Cambria Math.
- Code cleanup: one JSON read/write pair for app and processor, dead helpers and imports removed, a sub-second sliver chunk at the end of a split is dropped.
- After updating an existing recording: run **Detect topics** (and **Generate notes** if you want the new formula format) to apply the new boundary and formula rules. Clips are rebuilt automatically.

## v1.6.1
- **Topics follow the content, not the audio chunks.** The topic model now reads one continuous transcript with absolute timestamps (no per-chunk headers); if its boundaries line up with the chunk grid the app rejects them and asks again. Each topic's notes are built from the transcript between that topic's real start and end.
- **Real class notes.** Notes and topic summaries are written as direct, impersonal study material, never "the professor explains…" (enforced in code, so custom prompts cannot undo it). The model also sees the full lecture outline so sections don't repeat each other.
- **Word document reads as one document**: title, topic outline, sections, one closing review. Time ranges are gone unless you tick *Include time stamps* when exporting.
- After updating, open an existing recording and run **Detect language & topics** and **Generate notes** again to get the new result.

## v1.6.0
- New language/layout detection step with JSON schema; notes and topics now follow the spoken language (headings, labels, review section).
- Notes are generated as structured blocks, ending the literal `\n` / garbled paragraphs in Word; the Word exporter was rewritten (valid RTL XML, formulas LTR, page numbers, topic index).
- Redesigned interface; removed the per-recording “Model defaults” footer card (settings autosave, with a per-stage reset).
- Folder right-click menu: **Add recording here**; import screen lets you choose the destination folder.
- Fixes: Unicode (Persian) file names no longer become `01_mp3`; saved model not in the list is no longer silently replaced; transcript timestamps seek to the correct chunk offset; double-start of a running stage is refused; Stop can no longer pre-cancel the next job; multi-file import no longer flashes console windows.
