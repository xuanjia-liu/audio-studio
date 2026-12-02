"""Local studio UI for Audio Studio.

Serves a browser desk on 127.0.0.1 and calls the same generate, edit, and
process functions as the MCP server. One job runs at a time, because the
model backend is single-threaded.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
import webbrowser
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import numpy as np
import soundfile as sf
from mcp.server.mcpserver.exceptions import ToolError
from starlette.applications import Starlette
from starlette.datastructures import Headers
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import models, post, songs
from . import server as _server
from .backends import JobControl
from .prompts import DEFAULT_SECONDS, prepare_prompt
from .server import (
    OUTPUT_DIR,
    edit_audio,
    generate_audio,
    generate_song,
    job_control,
    process_audio,
    unload_models,
)

STATIC = Path(__file__).resolve().parent / "ui"
AUDIO_EXT = {".wav": "audio/wav", ".ogg": "audio/ogg", ".flac": "audio/flac", ".mp3": "audio/mpeg"}
META_KEYS = ("kind", "title", "prompt", "prompt_used", "audio_type", "seed", "seconds",
             "bpm", "model", "mode", "peak_dbfs", "format", "sample_rate", "batch",
             "candidate", "variations", "starred", "created", "loudnorm_mode", "output_lufs",
             "original_name", "instrumental", "vocal_language")
# What the composer needs to make a take again, read from a generate sidecar.
REMIX_KEYS = ("audio_type", "prompt", "sound_fields", "seconds", "bpm", "seed", "cfg", "steps",
              "negative_prompt", "title", "original_idea", "model", "lyrics", "instrumental", "vocal_language")
REEL_LIMIT = 400
IMPORT_LIMIT = 1024 ** 3   # 1 GB
LIBRARY_VERSION = 1
LIBRARY_LIMIT = 2000

_jobs: dict[str, dict] = {}
_busy = False
# Wall seconds per second of audio on a warm model, learned from finished jobs.
_pace: float | None = None
# Undo tokens for clips moved to the trash: token -> [(where it went, where it was)].
_trashed: dict[str, list[tuple[Path, Path]]] = {}
_open_browser = False
_url = "http://127.0.0.1:8787/"
# The port serve() bound. None (never served, as under TestClient) accepts any
# port on the loopback names below.
_port: int | None = None
_LOCAL_HOSTS = ("127.0.0.1", "localhost", "[::1]")


class StudioError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def _num(data: dict, key: str, *, type_=float, default=None, lo=None, hi=None):
    if key not in data or data[key] is None or data[key] == "":
        return default
    try:
        value = type_(data[key])
    except (TypeError, ValueError):
        raise StudioError(f"{key} must be a number.") from None
    if (lo is not None and value < lo) or (hi is not None and value > hi):
        raise StudioError(f"{key} must be between {lo} and {hi}.")
    return value


def _text(data: dict, key: str) -> str:
    value = data.get(key)
    return value.strip() if isinstance(value, str) else ""


def _short_title(text: str) -> str:
    """The first few words of a sentence, short enough for a take name."""
    return " ".join(text.split()[:6])[:80].strip(" .,;:")


def safe_output(name: str) -> Path:
    """A file that lives directly in the output folder."""
    if not name or name != Path(name).name or name.startswith("."):
        raise StudioError("Unknown file.", 404)
    path = (OUTPUT_DIR / name).resolve()
    if path.parent != OUTPUT_DIR.resolve() or not path.is_file():
        raise StudioError("Unknown file.", 404)
    return path


def generate_payload(data: dict) -> dict:
    audio_type = data.get("audio_type") or "music"
    if audio_type not in ("music", "instrument", "sfx", "raw"):
        raise StudioError("Unknown audio type.")
    prompt = _text(data, "prompt")
    fields = {
        "sound_source": _text(data, "sound_source"),
        "sound_action": _text(data, "sound_action"),
        "sound_material": _text(data, "sound_material"),
        "sound_space": _text(data, "sound_space"),
    }
    if audio_type != "sfx":
        fields = dict.fromkeys(fields, "")
    if not prompt and not any(fields.values()):
        raise StudioError("Write a prompt, or describe the sound.")
    # The model hears one description. Structured fields already say what the
    # sound is, so a sentence in the prompt box becomes the take's title
    # instead of being joined onto those fields.
    idea = prompt or ", ".join(value for value in fields.values() if value)
    title = _text(data, "title")
    if prompt and any(fields.values()):
        if not title:
            title = _short_title(prompt)
        prompt = ""
    payload: dict = {
        "prompt": prompt,
        "audio_type": audio_type,
        "variations": int(_num(data, "variations", type_=int, default=1, lo=1, hi=4)),
        "cfg": _num(data, "cfg", default=1.0, lo=0, hi=15),
        "steps": int(_num(data, "steps", type_=int, default=8, lo=1, hi=50)),
        "original_idea": idea,
        "peak_ceiling_db": -1.0,
        **fields,
    }
    duration = _num(data, "duration_seconds", lo=0.5, hi=380)
    if duration is not None:
        payload["duration_seconds"] = duration
    bpm = _num(data, "bpm", type_=int, lo=30, hi=300)
    if bpm is not None:
        payload["bpm"] = bpm
    seed = _num(data, "seed", type_=int, lo=-1, hi=2**31 - 5)
    if seed is not None:
        payload["seed"] = seed
    if title:
        payload["title"] = title
    negative = _text(data, "negative_prompt")
    if negative:
        payload["negative_prompt"] = negative
    model = _text(data, "model")
    if model:
        payload["model"] = model
    return payload


LANGUAGES = {"unknown", "en", "zh", "ja", "ko", "es", "fr", "de", "it", "pt", "ru", "ar", "hi", "id",
             "th", "vi", "tr", "nl", "pl", "sv", "yue"}


def song_payload(data: dict) -> dict:
    prompt = _text(data, "prompt")
    lyrics = data.get("lyrics") if isinstance(data.get("lyrics"), str) else ""
    if not prompt and not lyrics.strip():
        raise StudioError("Describe the song, or write some lyrics.")
    language = _text(data, "vocal_language") or "unknown"
    if language not in LANGUAGES:
        raise StudioError("Unknown language.")
    payload: dict = {
        "prompt": prompt[:512],
        "lyrics": lyrics.strip()[:4096],
        "instrumental": bool(data.get("instrumental")),
        "vocal_language": language,
        "variations": int(_num(data, "variations", type_=int, default=1, lo=1, hi=4)),
        "original_idea": prompt,
        "peak_ceiling_db": -1.0,
    }
    duration = _num(data, "duration_seconds", lo=10, hi=600)
    payload["duration_seconds"] = duration
    bpm = _num(data, "bpm", type_=int, lo=30, hi=300)
    if bpm is not None:
        payload["bpm"] = bpm
    seed = _num(data, "seed", type_=int, lo=-1, hi=2**31 - 5)
    if seed is not None:
        payload["seed"] = seed
    title = _text(data, "title")
    if title:
        payload["title"] = title
    return payload


def edit_payload(data: dict) -> dict:
    path = safe_output(str(data.get("name") or ""))
    mode = data.get("mode")
    if mode not in ("variation", "inpaint", "continue"):
        raise StudioError("Unknown edit.")
    audio_type = data.get("audio_type") or "music"
    if audio_type not in ("music", "instrument", "sfx", "raw"):
        raise StudioError("Unknown audio type.")
    prompt = _text(data, "prompt")
    payload: dict = {
        "input_audio": str(path),
        "mode": mode,
        "prompt": prompt,
        "audio_type": audio_type,
        "variations": int(_num(data, "variations", type_=int, default=1, lo=1, hi=4)),
        "cfg": _num(data, "cfg", default=1.0, lo=0, hi=15),
        "steps": int(_num(data, "steps", type_=int, default=8, lo=1, hi=50)),
        "original_idea": prompt,
        "peak_ceiling_db": -1.0,
    }
    if mode == "variation":
        payload["strength"] = _num(data, "strength", default=0.6, lo=0.05, hi=1)
    elif mode == "inpaint":
        start = _num(data, "start_seconds", lo=0)
        end = _num(data, "end_seconds", lo=0)
        if start is None or end is None or end <= start:
            raise StudioError("Repaint needs a start before the end.")
        payload["start_seconds"] = start
        payload["end_seconds"] = end
    else:
        duration = _num(data, "duration_seconds", lo=0.5, hi=380)
        if duration is None:
            raise StudioError("Extend needs a new length.")
        payload["duration_seconds"] = duration
        payload["overlap_seconds"] = _num(data, "overlap_seconds", default=1.0, lo=0, hi=10)
    title = _text(data, "title")
    if title:
        payload["title"] = title
    model = _text(data, "model")
    if model:
        payload["model"] = model
    return payload


def process_payload(data: dict) -> dict:
    path = safe_output(str(data.get("name") or ""))
    fmt = data.get("format") or "wav"
    if fmt not in ("wav", "ogg", "flac", "mp3"):
        raise StudioError("Unknown format.")
    rate = int(_num(data, "sample_rate", type_=int, default=48000))
    if rate not in (44100, 48000):
        raise StudioError("Sample rate must be 44100 or 48000.")
    normalize = data.get("normalize") or "none"
    if normalize not in ("none", "peak", "loudness"):
        raise StudioError("Unknown loudness mode.")
    payload: dict = {
        "input_audio": str(path),
        "start_seconds": _num(data, "start_seconds", default=0.0, lo=0),
        "trim_silence": bool(data.get("trim_silence")),
        "mono": bool(data.get("mono")),
        "normalize": normalize,
        "target_lufs": _num(data, "target_lufs", default=-16.0, lo=-40, hi=-5),
        "peak_ceiling_db": _num(data, "peak_ceiling_db", default=-1.0, lo=-24, hi=0),
        "loop": bool(data.get("loop")),
        "loop_crossfade_ms": _num(data, "loop_crossfade_ms", default=200.0, lo=1, hi=5000),
        "fade_in_ms": _num(data, "fade_in_ms", default=0.0, lo=0, hi=10000),
        "fade_out_ms": _num(data, "fade_out_ms", default=0.0, lo=0, hi=10000),
        "format": fmt,
        "sample_rate": rate,
    }
    end = _num(data, "end_seconds", lo=0)
    if end is not None:
        payload["end_seconds"] = end
    title = _text(data, "title")
    if title:
        payload["title"] = title
    return payload


_info_cache: dict[tuple[str, int, float], tuple[float | None, int | None, int | None]] = {}


def _audio_info(path: Path, stat: os.stat_result) -> tuple[float | None, int | None, int | None]:
    """Length, channels and rate of a reel file, read once per version of the file."""
    key = (path.name, stat.st_size, stat.st_mtime)
    found = _info_cache.get(key)
    if found is not None:
        return found
    try:
        info = sf.info(str(path))
        found = (round(float(info.duration), 3), int(info.channels), int(info.samplerate))
    except Exception:  # noqa: BLE001 - an unreadable file still lists, without numbers
        found = (None, None, None)
    if len(_info_cache) > 500:
        _info_cache.clear()
    _info_cache[key] = found
    return found


def list_clips() -> list[dict]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    clips = []
    for path in OUTPUT_DIR.iterdir():
        if not path.is_file() or path.suffix.lower() not in AUDIO_EXT:
            continue
        stat = path.stat()
        seconds, channels, sample_rate = _audio_info(path, stat)
        meta, remix = {}, None
        side = path.with_suffix(path.suffix + ".json")
        if side.is_file():
            try:
                raw = json.loads(side.read_text(encoding="utf-8"))
                meta = {key: raw.get(key) for key in META_KEYS if key in raw}
                remix = remix_recipe(raw)
            except Exception:  # noqa: BLE001 - a broken sidecar is treated as none
                meta = {}
        clips.append({
            "name": path.name,
            "seconds": meta.get("seconds") or seconds,
            "channels": channels,
            "sample_rate": sample_rate,
            "bytes": stat.st_size,
            "mtime": stat.st_mtime,
            "meta": meta,
            "remix": remix,
        })
    clips.sort(key=lambda item: item["mtime"], reverse=True)
    return clips[:REEL_LIMIT]


def remix_recipe(raw: dict) -> dict | None:
    """The settings that made a generated take, or None when it was not generated.

    An export keeps the take it came from under `source`."""
    for meta in (raw, raw.get("source") if isinstance(raw.get("source"), dict) else None):
        if meta and meta.get("kind") in ("generate", "song"):
            return {key: meta.get(key) for key in REMIX_KEYS}
    return None


def peaks_for(path: Path, buckets: int = 168) -> dict:
    info = sf.info(str(path))
    frames = int(info.frames)
    rate = int(info.samplerate) or 1
    if frames <= 0:
        return {"peaks": [], "seconds": 0, "sample_rate": rate}
    edges = np.linspace(0, frames, buckets + 1, dtype=np.int64)
    peaks = np.zeros(buckets, dtype=np.float32)
    with sf.SoundFile(str(path)) as handle:
        for index in range(buckets):
            start, end = int(edges[index]), int(edges[index + 1])
            if end <= start:
                continue
            handle.seek(start)
            block = handle.read(end - start, dtype="float32", always_2d=True)
            if block.size:
                peaks[index] = float(np.max(np.abs(block)))
    scale = float(peaks.max()) or 1.0
    return {
        "peaks": [round(float(value) / scale, 4) for value in peaks],
        "seconds": round(frames / rate, 3),
        "sample_rate": rate,
    }


async def _body(request: Request) -> dict:
    try:
        data = await request.json()
    except ValueError:
        raise StudioError("The request was not valid JSON.") from None
    if not isinstance(data, dict):
        raise StudioError("Expected an object.")
    return data


async def _enqueue(kind: str, factory, audio_seconds: float = 0.0):
    """Start one job. `audio_seconds` is the audio one candidate will hold, for the estimate."""
    global _busy
    if _busy:
        return JSONResponse({"error": "Another job is running. Wait for it, or stop it."}, status_code=409)
    _busy = True
    job_id = uuid.uuid4().hex[:12]
    control = JobControl()
    job = {
        "id": job_id,
        "kind": kind,
        "status": "running",
        "started": time.time(),
        "result": None,
        "error": None,
        "audio_seconds": audio_seconds,
        "control": control,
    }
    _jobs[job_id] = job
    while len(_jobs) > 40:
        oldest = min(_jobs, key=lambda key: _jobs[key]["started"])
        if oldest == job_id:
            break
        _jobs.pop(oldest, None)

    async def run() -> None:
        global _busy
        job_control.set(control)
        try:
            job["result"] = await factory()
            job["status"] = "done"
            _learn_pace(job["result"])
        except (ToolError, ValueError) as exc:
            job["status"] = "error"
            job["error"] = str(exc)
        except Exception as exc:  # noqa: BLE001 - a job records any failure instead of crashing the desk
            job["status"] = "error"
            job["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            job["finished"] = time.time()
            _busy = False

    job["task"] = asyncio.create_task(run())
    return JSONResponse({"id": job_id})


def _learn_pace(result: dict | None) -> None:
    """Remember how fast a warm model runs, to estimate the next job."""
    global _pace
    if not result or result.get("included_model_load") or not result.get("wall_seconds"):
        return
    audio = float(result.get("seconds") or 0) * max(1, len(result.get("candidates") or []))
    if audio <= 0:
        return
    sample = float(result["wall_seconds"]) / audio
    _pace = sample if _pace is None else 0.6 * _pace + 0.4 * sample


def job_view(found: dict, now: float | None = None) -> dict:
    """The public state of a job: status, result, and progress for the desk."""
    now = now or time.time()
    public = {key: value for key, value in found.items() if key not in ("task", "control")}
    public["elapsed"] = round((found.get("finished") or now) - found["started"], 1)
    control: JobControl | None = found.get("control")
    if control is not None:
        if not control.loading and control.total and "work_started" not in found:
            found["work_started"] = now
        public.pop("work_started", None)
        public["done"] = control.done
        public["total"] = control.total
        public["loading"] = control.loading
        public["fraction"] = control.fraction
        public["phase"] = control.phase
        public["stopping"] = control.cancel.is_set() and found["status"] == "running"
        audio = float(found.get("audio_seconds") or 0)
        if _pace is not None and audio and control.total:
            public["expected"] = round(_pace * audio * control.total, 1)
            public["working"] = round(now - found.get("work_started", now), 1)
    return public


def _guard(fn):
    async def wrapper(request: Request):
        try:
            return await fn(request)
        except StudioError as exc:
            return JSONResponse({"error": str(exc)}, status_code=exc.status)
    return wrapper


async def index(_request: Request):
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})


def model_list(backend) -> list[dict]:
    """Models a request can pick, with their limits and whether the weights are on disk."""
    out = []
    for name in backend.model_names():
        label, longest = backend.model_info(name)
        out.append({"name": name, "label": label, "max_seconds": longest,
                    "downloaded": backend.downloaded(name)})
    return out


@_guard
async def status(_request: Request):
    from .server import get_backend
    backend = get_backend()
    return JSONResponse({
        "model": backend.model_label,
        "backend": backend.name,
        "loaded": backend.loaded(),
        "max_seconds": backend.max_seconds,
        "busy": _busy,
        "output_dir": str(OUTPUT_DIR),
        "ffmpeg": post._ffmpeg_bin() is not None,
        "default_model": backend.default_model or None,
        "songs": songs.engine.installed(),
        "models": await asyncio.to_thread(model_list, backend),
        "platform": sys.platform,
        "running": next((key for key, value in _jobs.items() if value["status"] == "running"), None),
    })


@_guard
async def library(_request: Request):
    return JSONResponse({"clips": list_clips()})


@_guard
async def peaks(request: Request):
    path = safe_output(request.path_params["name"])
    if path.suffix.lower() not in AUDIO_EXT:
        raise StudioError("Unknown file.", 404)
    return JSONResponse(await asyncio.to_thread(peaks_for, path))


@_guard
async def media(request: Request):
    path = safe_output(request.path_params["name"])
    media_type = AUDIO_EXT.get(path.suffix.lower())
    if media_type is None:
        raise StudioError("Unknown file.", 404)
    return FileResponse(path, media_type=media_type)


def require_model(model: str | None) -> None:
    """Refuse a Stable Audio job whose weights the desk knows are missing."""
    from .server import get_backend
    name = model or get_backend().default_model
    pack = models.PACKS.get(name)
    if pack is None or not models._sa3_managed():
        return
    if not pack.installed():
        raise StudioError(f"{pack.label} is not installed. Download it in Settings > Models.", 409)


@_guard
async def song(request: Request):
    payload = song_payload(await _body(request))
    if not songs.engine.installed():
        raise StudioError("ACE-Step 1.5 is not installed. Download it in Settings > Models.", 409)
    seconds = payload.get("duration_seconds") or 60
    return await _enqueue("song", lambda: generate_song(**payload), float(seconds))


@_guard
async def song_lyrics(request: Request):
    data = await _body(request)
    idea = _text(data, "idea")
    if not idea:
        raise StudioError("Describe the song first; the lyrics are written from that.")
    language = _text(data, "vocal_language") or "unknown"
    if language not in LANGUAGES:
        raise StudioError("Unknown language.")
    if not songs.engine.installed():
        raise StudioError("ACE-Step 1.5 is not installed. Download it in Settings > Models.", 409)

    async def run():
        return await asyncio.to_thread(songs.engine.write, idea[:512], language, job_control.get())

    return await _enqueue("lyrics", run)


@_guard
async def generate(request: Request):
    payload = generate_payload(await _body(request))
    await asyncio.to_thread(require_model, payload.get("model"))
    seconds = payload.get("duration_seconds") or DEFAULT_SECONDS[payload["audio_type"]]
    return await _enqueue("generate", lambda: generate_audio(**payload), float(seconds))


@_guard
async def edit(request: Request):
    payload = edit_payload(await _body(request))
    await asyncio.to_thread(require_model, payload.get("model"))
    seconds = payload.get("duration_seconds")
    if not seconds:
        source = Path(payload["input_audio"])
        seconds = (await asyncio.to_thread(lambda: _audio_info(source, source.stat())))[0]
    return await _enqueue("edit", lambda: edit_audio(**payload), float(seconds or 0))


_EXPORT_EXT = {"wav": ".wav", "ogg": ".ogg", "flac": ".flac", "mp3": ".mp3"}


def export_destination(raw, fmt: str) -> Path | None:
    """A user-chosen file path. None keeps the reel's outputs folder."""
    if raw is None or str(raw).strip() == "":
        return None
    path = Path(str(raw)).expanduser()
    if not path.is_absolute():
        raise StudioError("Choose a folder on this Mac.")
    path = path.resolve()
    if not path.parent.is_dir():
        raise StudioError("That folder is not available.")
    ext = _EXPORT_EXT[fmt]
    if path.suffix.lower() != ext:
        path = path.with_suffix(ext)
    if path.is_dir():
        raise StudioError("Choose a file name in that folder.")
    return path


def deliver_export(result: dict, destination: Path) -> dict:
    """Move a finished export out of the reel folder to the chosen path."""
    src = Path(result["path"])
    sidecar = Path(result["metadata"]) if result.get("metadata") else src.with_suffix(src.suffix + ".json")
    if destination.exists():
        destination.unlink()
    shutil.move(src, destination)
    side_dest = destination.with_suffix(destination.suffix + ".json")
    if sidecar.is_file():
        if side_dest.exists() and side_dest != sidecar:
            side_dest.unlink()
        if sidecar != side_dest:
            shutil.move(sidecar, side_dest)
        result["metadata"] = str(side_dest)
    result["path"] = str(destination)
    return result


@_guard
async def process(request: Request):
    data = await _body(request)
    payload = process_payload(data)
    destination = export_destination(data.get("destination"), payload["format"])

    async def run():
        result = await process_audio(**payload)
        if destination is not None:
            result = await asyncio.to_thread(deliver_export, result, destination)
        return result

    return await _enqueue("process", run)


@_guard
async def unload(_request: Request):
    if _busy:
        return JSONResponse({"error": "Wait for the current job to finish."}, status_code=409)
    return JSONResponse(await unload_models())


@_guard
async def job(request: Request):
    found = _jobs.get(request.path_params["job_id"])
    if found is None:
        raise StudioError("That job is no longer on the desk.", 404)
    return JSONResponse(job_view(found))


@_guard
async def stop_job(request: Request):
    found = _jobs.get(request.path_params["job_id"])
    if found is None:
        raise StudioError("That job is no longer on the desk.", 404)
    if found["status"] == "running" and found.get("control") is not None:
        found["control"].cancel.set()
    return JSONResponse(job_view(found))


def _read_sidecar(path: Path) -> dict:
    side = path.with_suffix(path.suffix + ".json")
    if side.is_file():
        try:
            data = json.loads(side.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except ValueError:
            pass
    return {}


def update_clip(name: str, data: dict) -> dict:
    """Set a take's display title and star. The audio file keeps its name."""
    path = safe_output(name)
    meta = _read_sidecar(path)
    if "title" in data:
        title = data["title"]
        if title is not None and not isinstance(title, str):
            raise StudioError("A title is text.")
        title = (title or "").strip()[:80]
        meta["title"] = title or None
    if "starred" in data:
        meta["starred"] = bool(data["starred"])
    post.write_sidecar(path, meta)
    return {key: meta.get(key) for key in META_KEYS if key in meta}


def _trash_dir() -> Path:
    """The system trash on macOS; a .trash folder in the reel elsewhere."""
    home_trash = Path.home() / ".Trash"
    if sys.platform == "darwin" and home_trash.is_dir():
        return home_trash
    folder = OUTPUT_DIR / ".trash"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _free_name(folder: Path, name: str) -> Path:
    """A name in `folder` that neither the take nor its sidecar would overwrite."""
    stem, suffix = Path(name).stem, Path(name).suffix
    target, n = folder / name, 2
    while target.exists() or target.with_suffix(target.suffix + ".json").exists():
        target = folder / f"{stem} {n}{suffix}"
        n += 1
    return target


def trash_clips(names: list[str]) -> str:
    """Move takes and their sidecars to the trash. Returns an undo token."""
    paths = [safe_output(name) for name in names]
    folder = _trash_dir()
    moved: list[tuple[Path, Path]] = []
    for path in paths:
        target = _free_name(folder, path.name)
        side = path.with_suffix(path.suffix + ".json")
        shutil.move(str(path), str(target))
        moved.append((target, path))
        if side.is_file():
            side_target = target.with_suffix(target.suffix + ".json")
            shutil.move(str(side), str(side_target))
            moved.append((side_target, side))
    token = uuid.uuid4().hex[:12]
    _trashed[token] = moved
    while len(_trashed) > 20:
        _trashed.pop(next(iter(_trashed)))
    return token


def restore_clips(token: str) -> int:
    """Put back what one trash call moved. Returns how many takes came back."""
    moved = _trashed.pop(token, None)
    if moved is None:
        raise StudioError("Nothing to put back.", 404)
    count = 0
    for target, original in moved:
        if target.exists() and not original.exists():
            shutil.move(str(target), str(original))
            count += original.suffix.lower() in AUDIO_EXT
    return count


@_guard
async def clip_meta(request: Request):
    data = await _body(request)
    meta = await asyncio.to_thread(update_clip, request.path_params["name"], data)
    return JSONResponse({"meta": meta})


@_guard
async def trash(request: Request):
    data = await _body(request)
    names = data.get("names")
    if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names):
        raise StudioError("Name the takes to remove.")
    if _busy:
        return JSONResponse({"error": "Wait for the current job to finish."}, status_code=409)
    token = await asyncio.to_thread(trash_clips, names)
    return JSONResponse({"token": token, "count": len(names)})


@_guard
async def restore(request: Request):
    token = str((await _body(request)).get("token") or "")
    count = await asyncio.to_thread(restore_clips, token)
    return JSONResponse({"count": count})


def preview_prompt(data: dict) -> dict:
    """What the model will read for a generate request, without running it."""
    payload = generate_payload(data)
    fields = tuple(payload.get(key, "") for key in ("sound_source", "sound_action", "sound_material", "sound_space"))
    try:
        text, seconds = prepare_prompt(payload["prompt"], payload["audio_type"],
                                       payload.get("duration_seconds"), payload.get("bpm"), fields)
    except ValueError as exc:
        raise StudioError(str(exc)) from None
    words = len(" ".join(part for part in (payload["prompt"], *fields) if part).split())
    return {"prompt_used": text, "seconds": seconds or DEFAULT_SECONDS[payload["audio_type"]],
            "words": words, "title": payload.get("title")}


@_guard
async def prompt_preview(request: Request):
    return JSONResponse(preview_prompt(await _body(request)))


# ── import ───────────────────────────────────────────────────────────────────
def import_audio(incoming: Path, original_name: str) -> dict:
    """Put an uploaded file on the reel with an "import" sidecar.

    Formats the desk plays (WAV, FLAC, OGG, MP3) are kept byte for byte; others
    (AIFF, CAF, M4A, AAC, Opus…) become 24-bit WAV. Anything that does not
    decode as audio is refused."""
    name = Path(original_name.replace("\\", "/")).name or "imported"
    stem = Path(name).stem.strip() or "imported"
    ext = Path(name).suffix.lower()
    try:
        info = sf.info(str(incoming))
        seconds, channels, rate = float(info.duration), int(info.channels), int(info.samplerate)
        readable = True
    except (sf.LibsndfileError, RuntimeError, TypeError):
        readable = False
    if readable and ext in AUDIO_EXT:
        dest = _server._out_path(stem, ext)
        shutil.move(str(incoming), str(dest))
    else:
        try:
            audio, rate = post.decode(incoming)
        except RuntimeError as exc:
            if "ffmpeg not found" in str(exc):
                raise StudioError("This format needs ffmpeg. On a Mac: brew install ffmpeg") from None
            raise StudioError("That file is not audio the studio can read.") from None
        if audio.size == 0:
            raise StudioError("That file has no audio in it.")
        seconds, channels = audio.shape[-1] / rate, int(audio.shape[0])
        dest = _server._out_path(stem, ".wav")
        post.write(dest, audio, rate, "wav")
        incoming.unlink(missing_ok=True)
    meta = {"kind": "import", "title": stem.replace("_", " "), "original_name": name,
            "created": datetime.now().isoformat(timespec="seconds"), "seconds": round(seconds, 3),
            "sample_rate": rate, "channels": channels}
    post.write_sidecar(dest, meta)
    return {"name": dest.name, "seconds": round(seconds, 3)}


@_guard
async def import_clip(request: Request):
    original = request.query_params.get("name") or "imported.wav"
    declared = int(request.headers.get("content-length") or 0)
    if declared > IMPORT_LIMIT:
        raise StudioError("That file is larger than 1 GB.", 413)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    incoming = OUTPUT_DIR / f".incoming-{uuid.uuid4().hex[:10]}"
    size = 0
    try:
        with incoming.open("wb") as handle:
            async for chunk in request.stream():
                size += len(chunk)
                if size > IMPORT_LIMIT:
                    raise StudioError("That file is larger than 1 GB.", 413)
                handle.write(chunk)
        if size == 0:
            raise StudioError("The file was empty.")
        result = await asyncio.to_thread(import_audio, incoming, original)
    finally:
        incoming.unlink(missing_ok=True)
    return JSONResponse(result)


# ── prompt library ───────────────────────────────────────────────────────────
def library_path() -> Path:
    """One library per user, shared by every project and output folder."""
    chosen = os.environ.get("AUDIO_STUDIO_LIBRARY")
    if chosen:
        return Path(chosen).expanduser()
    return models.app_dir() / "prompts.json"


def load_library() -> list[dict]:
    path = library_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        raise StudioError(f"The prompt library at {path} could not be read.", 500) from None
    items = data.get("prompts") if isinstance(data, dict) else data
    return [clean_prompt(item, keep_id=True) for item in items or [] if isinstance(item, dict)]


def save_library(items: list[dict]) -> None:
    path = library_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"version": LIBRARY_VERSION, "prompts": items}, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    os.replace(tmp, path)


def _short(value, limit: int) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""


def _number(value, lo: float, hi: float, kind=float):
    try:
        number = kind(value)
    except (TypeError, ValueError):
        return None
    return number if lo <= number <= hi else None


def clean_prompt(data: dict, keep_id: bool = False) -> dict:
    """A library entry with only known fields, each within the tools' limits."""
    audio_type = data.get("audio_type") if data.get("audio_type") in ("music", "instrument", "sfx", "raw", "song") else "music"
    fields = data.get("sound_fields") if isinstance(data.get("sound_fields"), dict) else {}
    tags = data.get("tags") if isinstance(data.get("tags"), list) else str(data.get("tags") or "").split(",")
    clean_tags = []
    for tag in tags:
        tag = _short(tag, 32).lower()
        if tag and tag not in clean_tags:
            clean_tags.append(tag)
    now = datetime.now().isoformat(timespec="seconds")
    entry = {
        "id": _short(data.get("id"), 24) if keep_id and data.get("id") else uuid.uuid4().hex[:12],
        "title": _short(data.get("title"), 80),
        "tags": clean_tags[:12],
        "audio_type": audio_type,
        "prompt": _short(data.get("prompt"), 2000),
        "sound_fields": {key: _short(fields.get(key), 400) for key in ("source", "action", "material", "space")},
        "seconds": _number(data.get("seconds"), 0.5, 380),
        "bpm": _number(data.get("bpm"), 30, 300, int),
        "seed": _number(data.get("seed"), 0, 2**31 - 5, int),
        "cfg": _number(data.get("cfg"), 0, 15),
        "steps": _number(data.get("steps"), 1, 50, int),
        "negative_prompt": _short(data.get("negative_prompt"), 2000),
        "lyrics": _short(data.get("lyrics"), 4096),
        "instrumental": bool(data.get("instrumental")),
        "vocal_language": _short(data.get("vocal_language"), 8) or None,
        "created": _short(data.get("created"), 32) or now,
        "used": _short(data.get("used"), 32) or None,
        "uses": int(_number(data.get("uses"), 0, 10**9, int) or 0),
    }
    if not entry["prompt"] and not entry["lyrics"] and not any(entry["sound_fields"].values()):
        raise StudioError("A saved prompt needs some text.")
    if not entry["title"]:
        words = (entry["prompt"] or ", ".join(v for v in entry["sound_fields"].values() if v)).split()
        entry["title"] = " ".join(words[:6]).rstrip(" .,")[:80]
    return entry


def upsert_prompt(data: dict) -> dict:
    items = load_library()
    entry = clean_prompt(data, keep_id=bool(data.get("id")))
    for index, item in enumerate(items):
        if item["id"] == entry["id"]:
            entry["created"], entry["uses"], entry["used"] = item["created"], item["uses"], item["used"]
            items[index] = entry
            break
    else:
        if len(items) >= LIBRARY_LIMIT:
            raise StudioError(f"The library holds up to {LIBRARY_LIMIT} prompts.")
        items.insert(0, entry)
    save_library(items)
    return entry


def _same_prompt(a: dict, b: dict) -> bool:
    return (a["audio_type"], a["prompt"], a["sound_fields"], a["seed"], a.get("lyrics")) == \
        (b["audio_type"], b["prompt"], b["sound_fields"], b["seed"], b.get("lyrics"))


def import_prompts(entries) -> int:
    """Merge prompts from an exported file. Known ids and identical prompts are skipped."""
    if isinstance(entries, dict):
        entries = entries.get("prompts")
    if not isinstance(entries, list):
        raise StudioError("That is not an Audio Studio prompt file.")
    items = load_library()
    added = 0
    for raw in entries:
        if not isinstance(raw, dict):
            continue
        try:
            entry = clean_prompt(raw, keep_id=True)
        except StudioError:
            continue
        if any(item["id"] == entry["id"] or _same_prompt(item, entry) for item in items):
            continue
        if len(items) >= LIBRARY_LIMIT:
            break
        items.append(entry)
        added += 1
    save_library(items)
    return added


def delete_prompt(prompt_id: str) -> None:
    items = load_library()
    kept = [item for item in items if item["id"] != prompt_id]
    if len(kept) == len(items):
        raise StudioError("That prompt is not in the library.", 404)
    save_library(kept)


def mark_used(prompt_id: str) -> dict:
    items = load_library()
    for item in items:
        if item["id"] == prompt_id:
            item["uses"] += 1
            item["used"] = datetime.now().isoformat(timespec="seconds")
            save_library(items)
            return item
    raise StudioError("That prompt is not in the library.", 404)


@_guard
async def prompts(_request: Request):
    items = await asyncio.to_thread(load_library)
    return JSONResponse({"prompts": items, "path": str(library_path())})


@_guard
async def save_prompt(request: Request):
    data = await _body(request)
    return JSONResponse({"prompt": await asyncio.to_thread(upsert_prompt, data)})


@_guard
async def remove_prompt(request: Request):
    await asyncio.to_thread(delete_prompt, request.path_params["prompt_id"])
    return JSONResponse({"ok": True})


@_guard
async def use_prompt(request: Request):
    return JSONResponse({"prompt": await asyncio.to_thread(mark_used, request.path_params["prompt_id"])})


@_guard
async def import_library(request: Request):
    try:
        data = await request.json()
    except ValueError:
        raise StudioError("That is not an Audio Studio prompt file.") from None
    return JSONResponse({"added": await asyncio.to_thread(import_prompts, data)})


@_guard
async def export_library(_request: Request):
    items = await asyncio.to_thread(load_library)
    body = json.dumps({"version": LIBRARY_VERSION, "prompts": items}, ensure_ascii=False, indent=2)
    return Response(body, media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="audio-studio-prompts.json"'})


# ── models ───────────────────────────────────────────────────────────────────
def models_view() -> dict:
    job = models.current_job()
    return {"packs": models.status(), "job": job.view() if job else None,
            "songs": {"installed": songs.engine.installed(), "loaded": songs.engine.loaded()}}


@_guard
async def models_list(_request: Request):
    return JSONResponse(await asyncio.to_thread(models_view))


@_guard
async def model_download(request: Request):
    pack = request.path_params["pack"]
    try:
        models.start_download(pack)
    except ValueError as exc:
        raise StudioError(str(exc), 404) from None
    except RuntimeError as exc:
        raise StudioError(str(exc), 409) from None
    return JSONResponse(await asyncio.to_thread(models_view))


@_guard
async def model_cancel(request: Request):
    models.cancel(request.path_params["pack"])
    return JSONResponse(await asyncio.to_thread(models_view))


@_guard
async def model_use(request: Request):
    """Pick the planner or renderer songs use. The worker switches before the next song."""
    try:
        await asyncio.to_thread(models.choose, request.path_params["pack"])
    except ValueError as exc:
        raise StudioError(str(exc), 404) from None
    except RuntimeError as exc:
        raise StudioError(str(exc), 409) from None
    return JSONResponse(await asyncio.to_thread(models_view))


@_guard
async def model_delete(request: Request):
    pack = request.path_params["pack"]
    if pack not in models.PACKS:
        raise StudioError("Unknown model.", 404)
    if _busy:
        return JSONResponse({"error": "Wait for the current job to finish."}, status_code=409)
    # Nothing may hold the files open while they go.
    if pack == "ace-step" or models.PACKS[pack].part:
        await asyncio.to_thread(songs.engine.stop)
    else:
        await unload_models()
    try:
        freed = await asyncio.to_thread(models.delete, pack)
    except RuntimeError as exc:
        raise StudioError(str(exc), 409) from None
    return JSONResponse({"freed": freed, **(await asyncio.to_thread(models_view))})


def show_in_file_manager(path: Path, select: bool) -> None:
    """Open a folder, or a folder with one file selected, in the system file manager."""
    if sys.platform == "darwin":
        subprocess.run(["open", "-R", str(path)] if select else ["open", str(path)], check=False)
    elif sys.platform == "win32":
        if select:
            subprocess.run(["explorer", f"/select,{path}"], check=False)
        else:
            os.startfile(str(path))
    else:
        subprocess.run(["xdg-open", str(path.parent if select else path)], check=False)


@_guard
async def reveal(request: Request):
    name = str((await _body(request)).get("name") or "")
    if not name:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(show_in_file_manager, OUTPUT_DIR, False)
        return JSONResponse({"ok": True})
    path = safe_output(name)
    await asyncio.to_thread(show_in_file_manager, path, True)
    return JSONResponse({"ok": True})


def _split_host(host: str) -> tuple[str, str]:
    """'localhost:8787' -> ('localhost', '8787'); '[::1]' -> ('[::1]', '')."""
    host = host.strip().lower()
    if host.startswith("["):
        name, _, rest = host.partition("]")
        return name + "]", rest.removeprefix(":")
    name, _, port = host.partition(":")
    return name, port


def local_host(host: str) -> bool:
    """True when a Host header names this desk on the loopback interface."""
    name, port = _split_host(host)
    if name not in _LOCAL_HOSTS:
        return False
    return _port is None or (port or "80") == str(_port)


def local_origin(origin: str) -> bool:
    """True when an Origin header is the desk's own page."""
    scheme, sep, host = origin.strip().lower().partition("://")
    return sep == "://" and scheme == "http" and local_host(host)


def request_problem(method: str, host: str, origin: str | None) -> str | None:
    """Why a request must not reach the desk, or None when it may.

    The Host check stops DNS rebinding, where a foreign name resolves to this
    machine and a browser then treats the desk as that site. The Origin check
    stops cross-site POSTs: a page on any site can send a text/plain POST to
    127.0.0.1 without a preflight, but the browser always stamps it with the
    page's Origin. Same-origin fetches from the desk's own page carry the
    desk's origin, and non-browser clients (curl, the Mac app's first load)
    send none, so both pass.
    """
    if not local_host(host):
        return "The studio desk only answers to this machine."
    if method not in ("GET", "HEAD") and origin is not None and not local_origin(origin):
        return "The studio desk only takes requests from its own page."
    return None


class LocalOnly:
    """ASGI middleware that turns request_problem() into a 403."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http":
            headers = Headers(scope=scope)
            problem = request_problem(scope["method"], headers.get("host", ""), headers.get("origin"))
            if problem is not None:
                await JSONResponse({"error": problem}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


@asynccontextmanager
async def _lifespan(_app):
    if _open_browser:
        asyncio.get_running_loop().call_later(0.35, lambda: webbrowser.open(_url))
    yield


app = Starlette(
    routes=[
        Route("/", index),
        Route("/api/status", status),
        Route("/api/library", library),
        Route("/api/peaks/{name}", peaks),
        Route("/api/generate", generate, methods=["POST"]),
        Route("/api/edit", edit, methods=["POST"]),
        Route("/api/process", process, methods=["POST"]),
        Route("/api/unload", unload, methods=["POST"]),
        Route("/api/reveal", reveal, methods=["POST"]),
        Route("/api/jobs/{job_id}", job),
        Route("/api/jobs/{job_id}/stop", stop_job, methods=["POST"]),
        Route("/api/clips/{name}", clip_meta, methods=["POST"]),
        Route("/api/trash", trash, methods=["POST"]),
        Route("/api/restore", restore, methods=["POST"]),
        Route("/api/prompt", prompt_preview, methods=["POST"]),
        Route("/api/import", import_clip, methods=["POST"]),
        Route("/api/song", song, methods=["POST"]),
        Route("/api/song/lyrics", song_lyrics, methods=["POST"]),
        Route("/api/models", models_list),
        Route("/api/models/{pack}/download", model_download, methods=["POST"]),
        Route("/api/models/{pack}/cancel", model_cancel, methods=["POST"]),
        Route("/api/models/{pack}/delete", model_delete, methods=["POST"]),
        Route("/api/models/{pack}/use", model_use, methods=["POST"]),
        Route("/api/prompts", prompts),
        Route("/api/prompts", save_prompt, methods=["POST"]),
        Route("/api/prompts/export", export_library),
        Route("/api/prompts/import", import_library, methods=["POST"]),
        Route("/api/prompts/{prompt_id}/delete", remove_prompt, methods=["POST"]),
        Route("/api/prompts/{prompt_id}/used", use_prompt, methods=["POST"]),
        Route("/media/{name}", media),
        Mount("/static", app=StaticFiles(directory=STATIC)),
    ],
    middleware=[Middleware(LocalOnly)],
    lifespan=_lifespan,
)


def serve(port: int, open_browser: bool = True) -> None:
    """Run the studio until the process is stopped."""
    global _open_browser, _url, _port
    if not (1 <= int(port) <= 65535):
        raise SystemExit(f"audio-studio: port {port} is out of range")
    _port = int(port)
    _url = f"http://127.0.0.1:{_port}/"
    _open_browser = open_browser
    print(f"Audio Studio  {_url}", flush=True)
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(port), log_level="info", access_log=False)
