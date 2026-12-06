from pathlib import Path
import os, re, shutil, subprocess


def _quiet_kwargs():
    return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}


def ffmpeg():
    p = shutil.which("ffmpeg")
    if p:
        return p
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _run(cmd):
    return subprocess.run([ffmpeg(), "-hide_banner", *cmd], check=True, capture_output=True, **_quiet_kwargs())


def duration(path) -> float:
    """Length in seconds as ffmpeg reports it, 0 when the file cannot be read."""
    p = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path), "-f", "null", "-"],
                       capture_output=True, text=True, **_quiet_kwargs())
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", p.stderr)
    if not m:
        return 0.0
    h, mi, se = map(float, m.groups())
    return h * 3600 + mi * 60 + se


def split_audio(source, outdir, seconds):
    outdir = Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    for old in outdir.glob("chunk_*.mp3"):
        old.unlink()
    pattern = str(outdir / "chunk_%03d.mp3")
    _run(["-y", "-i", str(source), "-vn", "-ac", "1", "-ar", "16000",
          "-f", "segment", "-segment_time", str(int(seconds)), "-reset_timestamps", "1",
          "-c:a", "libmp3lame", "-b:a", "48k", pattern])
    files = sorted(outdir.glob("chunk_*.mp3"))
    # Segmentation cuts on mp3 frame boundaries, so an exact multiple of the length can leave a
    # sliver at the end; a fraction of a second of audio is not a chunk.
    if len(files) > 1 and duration(files[-1]) < 1.0:
        files.pop().unlink(missing_ok=True)
    return files


def normalize_to_mp3(src, dst, bitrate="96k"):
    _run(["-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "libmp3lame", "-b:a", bitrate, str(dst)])


def concat_audio(files, listing, dst):
    listing = Path(listing)
    listing.write_text("\n".join("file '" + Path(x).as_posix().replace("'", "'\\''") + "'" for x in files), encoding="utf-8")
    _run(["-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(dst)])
    listing.unlink(missing_ok=True)


def clip_audio(source, dst, start, end, bitrate="64k"):
    """Cut [start, end) out of source into an mp3 that plays on its own.

    ffmpeg re-encodes, so input seeking is frame accurate: the clip starts exactly at `start`,
    whatever container the source uses (WAV, M4A, WMA, VBR MP3)."""
    start = max(0.0, float(start)); length = max(0.2, float(end) - start)
    dst = Path(dst); dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(".tmp-" + dst.name)
    _run(["-y", "-ss", f"{start:.3f}", "-i", str(source), "-t", f"{length:.3f}", "-vn",
          "-ac", "1", "-ar", "16000", "-c:a", "libmp3lame", "-b:a", bitrate, "-map_metadata", "-1", "-f", "mp3", str(tmp)])
    os.replace(tmp, dst)
    return dst
