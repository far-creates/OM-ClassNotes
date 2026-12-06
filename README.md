# OM ClassNotes — Turn Class Recordings into Organized Notes with a Free Google AI Studio API Key

OM ClassNotes is a free Windows desktop app that turns long class recordings into structured, readable study notes. It splits a lecture recording into segments, transcribes every segment, reviews the transcript, re-splits it by topic, and writes organized notes you can read, listen back to, and export to Word — running on **Google AI Studio's free Gemini API tier**, with no subscription, no credit card and no monthly bill.

If you are searching for a way to **convert lecture recordings to notes for free**, this repository is the whole tool: the source code, the launchers, and a step-by-step guide to getting the free API key that powers it.

## What it does

- **Transcribes any lecture recording**, in any spoken language — the language is detected automatically, so a physics lecture in Persian, a seminar in Arabic or an English lecture all work the same way.
- **Re-splits the recording by topic**, not by fixed minute marks, so each note section starts at the sentence the topic actually starts.
- **Writes real class notes** — headings, paragraphs, bullets and formulas, in the language that was spoken — instead of a raw transcript dump.
- **Plays the audio for each topic**, cut from the recording at that topic's exact start and end, so you can check what you wrote against what was said.
- **Exports to Word, Text or Markdown**, with editable Word equations, not screenshots of math.

## Who it is for

Students, teachers and tutors who record lectures and do not want to re-listen to two hours of audio to find one definition. It is also used by anyone who records meetings, seminars or workshops and wants a clean written summary. Everything is stored on your own computer; the only outside service is the Gemini API you add yourself.

## Quick start

1. **Download** the latest release — [OM-ClassNotes v1.7.1 zip](https://github.com/far-creates/OM-ClassNotes/releases/latest) — and unzip it anywhere. (Cloning the repository or *Code → Download ZIP* works too.)
2. **Double-click** `OM-Class-Recs-to-Notes/Start Class Recs to Notes.vbs` for a silent launch. The first launch creates a local Python environment and installs the app's packages (Python 3.10+ and the Microsoft Edge WebView2 Runtime are required).
3. **Add your free key**: in the app, open **Settings → Gemini API**, paste a Google AI Studio key, name it, and mark it active. Then choose default models under **Settings → Models**.
4. **Import a recording** by drag and drop, then run the stages: *Split → Transcribe → Language & topics → Notes*.

## How to get a free Google AI Studio (Gemini) API key

A free Google AI Studio key is enough to run the whole pipeline. No billing account is needed.

1. Go to [Google AI Studio](https://aistudio.google.com/) and sign in with a normal Google account.
2. Open the **API keys** page ([aistudio.google.com/apikey](https://aistudio.google.com/apikey)) and accept the terms on first visit. Google creates a default project and a key for you automatically.
3. Copy the key — treat it like a password and never commit it to a repository.
4. In OM ClassNotes open **Settings → Gemini API**, paste the key, give the account a name such as *Personal*, and save it.
5. Pick your default models under **Settings → Models**: a fast Flash model for transcription, a stronger Pro model for notes if you want it.

The app stores keys locally in `OM-Class-Recs-to-Notes/Data/settings.json` and shows only the last four characters of each key in the interface. You can save several keys and switch the active one — useful when one project hits its daily quota.

### What the free tier actually gives you

The Gemini API free tier is charged at zero for input and output tokens, and it needs no billing account. The limits are not one number: each model has its own **requests per minute (RPM)**, **input tokens per minute (TPM)** and **requests per day (RPD)** quota, shared by every key in the same Google Cloud project, and the daily quota resets at midnight Pacific time.

Practical consequences for one long lecture:

- Transcription sends the audio in chunks, so one 90-minute class is a handful of requests — usually well inside a daily free quota.
- Topic detection and note writing are a few more requests, one of them potentially large (the full transcript).
- If you hit a per-day limit, either wait for the reset, switch to a Flash-Lite model which carries a higher daily allowance, or add a second key from a different project and mark it active.

The authoritative numbers are on Google's own pages: [Gemini API rate limits](https://aistudio.google.com/docs/rate-limits) and [Gemini Developer API pricing](https://aistudio.google.com/docs/pricing). They change with each model generation, so check the rate-limit page for your project rather than trusting a number in an article.

## Privacy: what the free tier means for class recordings

This matters more for a classroom than for a hobby project. On the **free tier**, Google states that submitted content may be used to improve its products; on the paid tier it is not. So if your recordings contain student voices, names or anything confidential, either use a paid key, or keep to recordings you are allowed to send to a free service. OM ClassNotes sends audio and transcript text to Google only when you start the matching stage; it keeps everything else — audio, transcripts, notes, settings — on your disk under `OM-Class-Recs-to-Notes/Data/projects/`.

## How the pipeline works

| Stage | What happens | Free-tier cost |
| --- | --- | --- |
| Import & split | Audio is chunked at sensible boundaries; language can be detected or fixed | none (local ffmpeg) |
| Transcribe | Each chunk is transcribed with timestamps, resumable chunk by chunk | one request per chunk |
| Language & topics | Language, script, text direction and section labels are detected, then the transcript is re-split by topic | one to two requests |
| Notes | Structured notes are written per topic in the spoken language | one request per topic |
| Review & export | Read, play the topic audio, export Word / Text / Markdown | none |

The topic boundaries are the part most transcription tools get wrong. OM ClassNotes gives the model the continuous transcript with absolute timestamps, rejects boundaries that merely follow the audio chunk grid, snaps each boundary onto the nearest spoken line, closes gaps and folds fragments shorter than 75 seconds into the previous topic. That is why a topic's audio and its notes start at the same sentence.

## Word documents and formulas

Notes export as a real `.docx` built from a JSON document schema: title, topic outline, sections, one closing review. Right-to-left languages (Persian, Arabic, Urdu, Hebrew, Pashto, Kurdish) get true RTL paragraphs, right-edge alignment, RTL bullets and complex-script fonts, while formula lines stay left-to-right.

Formulas are genuine Word equations, not pictures and not LaTeX code. The notes model writes LaTeX, the exporter converts it into an Office Math object you can click and edit in Word's equation editor, and a formula written inside a sentence as `$...$` becomes an inline equation. The two optional formula libraries (`latex2mathml`, `mathml2omml`) install on first launch; if they cannot be installed, the app still starts and writes the LaTeX text instead, so nothing is lost.

## FAQ

**Is it really free?**
Yes. The app costs nothing to run, and the Gemini API free tier costs nothing for input or output tokens. You pay only if you choose to link billing for higher limits.

**Do I need a credit card?**
No. A free AI Studio key works without a billing account.

**Which languages are supported?**
Any language the Gemini audio model supports. The app detects the spoken language, script and text direction before writing notes, and you can correct the direction by hand.

**Can I use it offline?**
No. Recording splitting, playback and export are local, but transcription and note writing are model calls, so they need the internet and a key.

**Does it send my audio anywhere else?**
No. Audio and transcript text go to Google's Gemini API only, and only for the stage you start.

**Where are my recordings kept?**
In `OM-Class-Recs-to-Notes/Data/projects/<id>` on your own machine. Nothing is uploaded to a server of ours; there is no server of ours.

**Windows only?**
The launchers and the WebView window target Windows 10 and 11. The Python server and the pipeline are plain Flask plus Python and can be started elsewhere with `python desktop.py` or the Flask app, but only Windows is packaged and tested.

## Repository layout

```
OM-Class-Recs-to-Notes/
├── Code/                     Flask server, pipeline, Word exporter, UI
│   ├── processor.py          split, transcribe, topics, notes
│   ├── prompts.py            per-stage prompts with {language} placeholders
│   ├── docx_builder.py       Word document from the notes schema
│   ├── formulas.py           LaTeX → OMML Word equations
│   └── static/               the app window (HTML, CSS, JS)
├── Data/                     your projects, settings and keys (local only)
├── README.md                 full technical documentation and changelog
├── Start Class Recs to Notes.vbs
└── Start Class Recs to Notes.bat
```

The detailed technical reference — every stage, the notes JSON schema, the prompt placeholders, taskbar pinning and the full changelog — is in [`OM-Class-Recs-to-Notes/README.md`](OM-Class-Recs-to-Notes/README.md).

## Requirements

- Windows 10 or 11
- Python 3.10 or newer (`py -3` on PATH)
- Microsoft Edge WebView2 Runtime (present on most Windows 11 installs)
- A free Google AI Studio API key
- Internet access for transcription and notes

Current version: see [`OM-Class-Recs-to-Notes/VERSION`](OM-Class-Recs-to-Notes/VERSION).

## License

No license file is included yet, so all rights are reserved by the author. Open an issue if you want to use the code in your own project.
