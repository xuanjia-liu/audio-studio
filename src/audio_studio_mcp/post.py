"""Post-processing and export for generated clips (numpy + ffmpeg + soundfile).

Audio arrays are (channels, samples) float32, the layout every backend returns.
ffmpeg is used only for resampling and EBU R128 loudness normalization; OGG
Vorbis is written by soundfile's bundled libsndfile (Homebrew ffmpeg ships
without libvorbis).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf


def db_to_lin(db: float) -> float:
    return float(10 ** (db / 20))


def lin_to_db(x: float) -> float:
    return float(20 * np.log10(max(x, 1e-12)))


def stats(audio: np.ndarray) -> dict:
    peak = float(np.abs(audio).max()) if audio.size else 0.0
    rms = float(np.sqrt((audio ** 2).mean())) if audio.size else 0.0
    return {"peak": round(peak, 3), "peak_dbfs": round(lin_to_db(peak), 2),
            "rms": round(rms, 4)}


def peak_ceiling(audio: np.ndarray, ceiling_db: float) -> tuple[np.ndarray, float]:
    """Attenuate the whole clip if its peak exceeds the ceiling. Never boosts.
    Returns (audio, applied gain in dB)."""
    peak = float(np.abs(audio).max()) if audio.size else 0.0
    limit = db_to_lin(ceiling_db)
    if peak <= limit:
        return audio, 0.0
    return audio * (limit / peak), lin_to_db(limit / peak)


def peak_normalize(audio: np.ndarray, target_db: float) -> tuple[np.ndarray, float]:
    peak = float(np.abs(audio).max()) if audio.size else 0.0
    if peak <= 0:
        return audio, 0.0
    gain = db_to_lin(target_db) / peak
    return audio * gain, lin_to_db(gain)


def read(path: str | Path) -> tuple[np.ndarray, int]:
    data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    return np.ascontiguousarray(data.T), int(sr)


# Tags libsndfile writes into the file itself: LIST/INFO in WAV, Vorbis comments
# in FLAC and OGG, ID3 in MP3 (where it drops "comment"; ffmpeg adds it, see below).
TAG_KEYS = ("title", "artist", "album", "comment", "date", "genre", "copyright")

_FORMATS = {
    "wav": {"format": "WAV", "subtype": "PCM_24"},
    "wav16": {"format": "WAV", "subtype": "PCM_16"},
    "flac": {"format": "FLAC", "subtype": "PCM_24"},
    "ogg": {"format": "OGG", "subtype": "VORBIS"},
    # 0.0 is the highest VBR setting libsndfile accepts for LAME.
    "mp3": {"format": "MP3", "subtype": "MPEG_LAYER_III", "bitrate_mode": "VARIABLE", "compression_level": 0.0},
}


def write(path: Path, audio: np.ndarray, sr: int, fmt: str, ogg_quality: float = 0.6,
          tags: dict | None = None) -> None:
    """Write (channels, samples) audio, with `tags` embedded in the file where the format allows."""
    if fmt not in _FORMATS:
        raise ValueError(f"unknown format {fmt}")
    options = dict(_FORMATS[fmt])
    if fmt == "ogg":
        options["compression_level"] = float(np.clip(1.0 - ogg_quality, 0.0, 1.0))
    data = np.clip(audio, -1.0, 1.0).T
    clean = {key: str(value)[:2000] for key, value in (tags or {}).items()
             if key in TAG_KEYS and value not in (None, "")}
    with sf.SoundFile(str(path), "w", sr, data.shape[1], **options) as handle:
        # Tags go in before the first frame; FLAC and OGG write them in the header.
        for key, value in clean.items():
            try:
                setattr(handle, key, value)
            except (RuntimeError, sf.SoundFileError, ValueError):
                pass
        handle.write(data)
    if fmt == "mp3" and clean.get("comment"):
        _mp3_comment(path, clean["comment"])


def _mp3_comment(path: Path, comment: str) -> None:
    """libsndfile drops an MP3's comment; ffmpeg can add it without re-encoding."""
    exe = _ffmpeg_bin()
    if not exe:
        return
    tmp = path.with_name(f".{path.stem}.tagging{path.suffix}")
    r = subprocess.run([exe, "-hide_banner", "-nostdin", "-y", "-i", str(path), "-map", "0",
                        "-c", "copy", "-map_metadata", "0", "-metadata", f"comment={comment}",
                        "-id3v2_version", "3", str(tmp)], capture_output=True, text=True, check=False)
    if r.returncode == 0 and tmp.is_file():
        os.replace(tmp, path)
    else:
        tmp.unlink(missing_ok=True)


def read_tags(path: str | Path) -> dict:
    """The embedded tags libsndfile can read back."""
    with sf.SoundFile(str(path)) as handle:
        return {key: getattr(handle, key) for key in TAG_KEYS if getattr(handle, key, "")}


def write_sidecar(audio_path: Path, meta: dict) -> Path:
    p = audio_path.with_suffix(audio_path.suffix + ".json")
    p.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


# ── edits ────────────────────────────────────────────────────────────────────
def trim(audio: np.ndarray, sr: int, start: float, end: float | None) -> np.ndarray:
    s = max(0, round(start * sr))
    e = audio.shape[-1] if end is None else min(audio.shape[-1], round(end * sr))
    if e <= s:
        raise ValueError(f"empty trim range {start}–{end}s")
    return audio[:, s:e]


def audible_end(audio: np.ndarray, sr: int, threshold_db: float = -60.0) -> float:
    """Seconds up to the end of the last 5 ms window louder than threshold.

    Generated tracks often end in a fade or in digital silence; continuing
    from the file end would carry that gap into the middle of the result."""
    win = max(1, int(sr * 0.005))
    mono = np.abs(audio).max(axis=0)
    n = len(mono) // win
    if n == 0:
        return audio.shape[-1] / sr
    env = np.sqrt((mono[: n * win].reshape(n, win) ** 2).mean(axis=1))
    loud = np.nonzero(env > db_to_lin(threshold_db))[0]
    return 0.0 if loud.size == 0 else min(audio.shape[-1], (loud[-1] + 1) * win) / sr


def trim_silence(audio: np.ndarray, sr: int, threshold_db: float = -50.0,
                 pad_ms: float = 10.0) -> np.ndarray:
    """Cut leading/trailing audio quieter than threshold (5 ms RMS windows)."""
    win = max(1, int(sr * 0.005))
    mono = np.abs(audio).max(axis=0)
    n = len(mono) // win
    if n == 0:
        return audio
    env = np.sqrt((mono[: n * win].reshape(n, win) ** 2).mean(axis=1))
    loud = np.nonzero(env > db_to_lin(threshold_db))[0]
    if loud.size == 0:
        return audio
    pad = int(sr * pad_ms / 1000)
    s = max(0, loud[0] * win - pad)
    e = min(audio.shape[-1], (loud[-1] + 1) * win + pad)
    return audio[:, s:e]


def fade(audio: np.ndarray, sr: int, fade_in_ms: float, fade_out_ms: float) -> np.ndarray:
    out = audio.copy()
    n_in = min(out.shape[-1], int(sr * fade_in_ms / 1000))
    n_out = min(out.shape[-1], int(sr * fade_out_ms / 1000))
    if n_in > 0:
        out[:, :n_in] *= np.sin(np.linspace(0, np.pi / 2, n_in)) ** 2
    if n_out > 0:
        out[:, -n_out:] *= np.cos(np.linspace(0, np.pi / 2, n_out)) ** 2
    return out


def make_loop(audio: np.ndarray, sr: int, crossfade_ms: float) -> np.ndarray:
    """Seamless loop: fold the last `crossfade` into the start with an
    equal-power crossfade, so out[-1] → out[0] continues the original audio.
    Output is shorter than the input by the crossfade length."""
    n = int(sr * crossfade_ms / 1000)
    L = audio.shape[-1]
    if n <= 0:
        return audio
    if 2 * n >= L:
        raise ValueError(f"crossfade {crossfade_ms} ms is too long for a {L / sr:.2f}s clip")
    t = np.linspace(0, np.pi / 2, n, dtype=np.float32)
    head, tail = audio[:, :n], audio[:, L - n:]
    blended = head * np.sin(t) + tail * np.cos(t)
    return np.concatenate([blended, audio[:, n: L - n]], axis=1)


def to_mono(audio: np.ndarray) -> np.ndarray:
    return audio.mean(axis=0, keepdims=True)


# ── ffmpeg: resample + loudness ──────────────────────────────────────────────
# The Mac app's process path is only /usr/bin:/bin, so Homebrew ffmpeg is missed.
_FFMPEG_GUESSES = ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg")


def _ffmpeg_bin() -> str | None:
    chosen = os.environ.get("AUDIO_STUDIO_FFMPEG")
    if chosen:
        return chosen
    found = shutil.which("ffmpeg")
    if found:
        return found
    for candidate in _FFMPEG_GUESSES:
        if os.access(candidate, os.X_OK):
            return candidate
    return None


def _ffmpeg(args: list[str]) -> str:
    exe = _ffmpeg_bin()
    if not exe:
        raise RuntimeError("ffmpeg not found: install it (macOS: brew install ffmpeg, "
                           "Windows: winget install ffmpeg) or set AUDIO_STUDIO_FFMPEG. "
                           "Needed for resampling and loudness.")
    r = subprocess.run([exe, "-hide_banner", "-nostdin", "-y", *args],
                       capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {r.stderr[-800:]}")
    return r.stderr


def decode(path: str | Path) -> tuple[np.ndarray, int]:
    """Read any audio soundfile reads, or else anything ffmpeg decodes (m4a, aac, opus…)."""
    try:
        return read(path)
    except (sf.LibsndfileError, RuntimeError, TypeError):
        pass
    with tempfile.TemporaryDirectory() as td:
        dst = Path(td) / "decoded.wav"
        _ffmpeg(["-i", str(path), "-vn", "-c:a", "pcm_f32le", str(dst)])
        return read(dst)


def ffmpeg_process(audio: np.ndarray, sr: int, out_sr: int,
                   target_lufs: float | None, true_peak_db: float) -> tuple[np.ndarray, dict]:
    """Resample to out_sr and optionally loudness-normalize (two-pass loudnorm,
    linear when possible). Returns (audio, info)."""
    info: dict = {}
    with tempfile.TemporaryDirectory() as td:
        src, dst = Path(td) / "in.wav", Path(td) / "out.wav"
        sf.write(str(src), audio.T, sr, format="WAV", subtype="FLOAT")
        resample = f"aresample={out_sr}:filter_size=64:phase_shift=10:cutoff=0.97"
        chain = [resample]
        if target_lufs is not None:
            # loudnorm accepts TP in [-9, 0]; a lower ceiling is applied afterwards
            # by the caller's peak_ceiling step.
            base = f"loudnorm=I={target_lufs}:TP={max(-9.0, true_peak_db)}:LRA=20"
            err = _ffmpeg(["-i", str(src), "-af", base + ":print_format=json", "-f", "null", "-"])
            m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", err, re.DOTALL)
            if not m:
                raise RuntimeError("loudnorm analysis produced no stats")
            st = json.loads(m.group(0))
            info["input_lufs"] = round(float(st["input_i"]), 2)
            info["input_true_peak_db"] = round(float(st["input_tp"]), 2)
            chain = [base + (f":measured_I={st['input_i']}:measured_TP={st['input_tp']}"
                             f":measured_LRA={st['input_lra']}:measured_thresh={st['input_thresh']}"
                             f":offset={st['target_offset']}:linear=true:print_format=json"),
                     resample]
        err = _ffmpeg(["-i", str(src), "-af", ",".join(chain), "-c:a", "pcm_f32le", str(dst)])
        if target_lufs is not None:
            m = re.search(r"\{[^{}]*\"output_i\"[^{}]*\}", err, re.DOTALL)
            if m:
                st = json.loads(m.group(0))
                info["output_lufs"] = round(float(st["output_i"]), 2)
                info["loudnorm_mode"] = st.get("normalization_type", "")
        out, _ = read(dst)
    return out, info
