"""Model packs the studio can download, show and delete.

A pack is everything one feature needs: the Stable Audio 3 medium model, the
two small draft models, ACE-Step 1.5 for songs (its runtime and weights), and
and ACE-Step's interchangeable parts: two song planners (1.7B, or 0.6B for
speed) and two renderers (turbo, or the larger XL turbo).
Files come straight from Hugging Face over HTTPS with byte progress, resume
and cancel. Deleting a pack keeps any file another installed pack still uses.

Only the Apple Silicon (MLX) layout is managed here. On the PyTorch backend the
Stable Audio weights live in the Hugging Face cache and are left to the
installer; ACE-Step works the same everywhere.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parents[2]
HF = "https://huggingface.co"
SA3_REPO = "stabilityai/stable-audio-3-optimized"
ACE_REPO = "ACE-Step/Ace-Step1.5"
ACE_LM_REPO = "ACE-Step/acestep-5Hz-lm-0.6B"
ACE_GIT = "https://github.com/ace-step/ACE-Step-1.5.git"
# Tested ACE-Step commit; bump only after generating a song with the new one.
ACE_COMMIT = "ca1e85fe9430179831e6bc6be790c332190a3866"
CHUNK = 1 << 20
RUNTIME_BYTES = 1_300_000_000   # ACE-Step's Python environment, roughly


def sa3_dir() -> Path:
    base = os.environ.get("AUDIO_STUDIO_SA3_DIR") or REPO_DIR / "vendor" / "stable-audio-3"
    return Path(base).expanduser().resolve() / "optimized" / "mlx"


def ace_dir() -> Path:
    return Path(os.environ.get("AUDIO_STUDIO_ACE_DIR") or REPO_DIR / "vendor" / "ace-step").expanduser().resolve()


def ace_python() -> Path:
    folder = "Scripts" if sys.platform == "win32" else "bin"
    name = "python.exe" if sys.platform == "win32" else "python"
    return ace_dir() / ".venv" / folder / name


def ace_checkpoints() -> Path:
    return ace_dir() / "checkpoints"


def app_dir() -> Path:
    """Where the studio keeps per-user files (prompt library, settings)."""
    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "Audio Studio"
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or home) / "Audio Studio"
    return Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "audio-studio"


def settings_path() -> Path:
    chosen = os.environ.get("AUDIO_STUDIO_SETTINGS")
    return Path(chosen).expanduser() if chosen else app_dir() / "settings.json"


def _settings() -> dict:
    try:
        data = json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_settings(data: dict) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


@dataclass
class Remote:
    """One file to fetch: where it lives on Hugging Face and where it goes."""
    repo: str
    path: str
    dest: Path
    size: int = 0


@dataclass
class Pack:
    id: str
    label: str
    purpose: str
    estimate: int            # bytes, before the exact sizes are known
    required: bool = False   # the studio does not work without it
    runtime: bool = False    # needs its own Python environment (ACE-Step)
    part: str = ""           # "planner" or "renderer": an interchangeable part of ACE-Step

    def files(self) -> list[Remote]:
        return PACK_FILES[self.id]()

    def installed(self) -> bool:
        # ACE-Step packs are judged by their weight files alone, so this never needs the network.
        if self.runtime:
            return (ace_python().is_file() and all(_present(item.dest) for item in _ace_core_key_files())
                    and all(any(PACKS[pid].installed() for pid in PARTS[part]) for part in PARTS))
        if self.part:
            return _present(_part_key_file(self.id).dest)
        return all(_present(item.dest) for item in self.files())

    def disk_bytes(self) -> int:
        total = sum(_size_on_disk(item.dest) for item in self.files())
        if self.runtime:
            total += _tree_size(ace_dir() / ".venv")
        return total


def _present(path: Path) -> bool:
    return path.exists() and (path.is_dir() or path.stat().st_size > 0)


def _size_on_disk(path: Path) -> int:
    try:
        return path.resolve().stat().st_size if path.exists() else 0
    except OSError:
        return 0


def _tree_size(path: Path) -> int:
    total = 0
    if path.is_dir():
        for root, _dirs, names in os.walk(path):
            for name in names:
                try:
                    total += os.lstat(os.path.join(root, name)).st_size
                except OSError:
                    pass
    return total


def _sa3_files(*names: str) -> list[Remote]:
    base = sa3_dir() / "models" / "mlx"
    exact = dict(_listing_cache.get((SA3_REPO, "MLX"), []))
    return [Remote(SA3_REPO, f"MLX/{name}", base / name, exact.get(f"MLX/{name}") or SA3_SIZES.get(name, 0))
            for name in names]


# Sizes as published on Hugging Face (bytes), used until the live listing answers.
SA3_SIZES = {
    "dit_medium_f16.npz": 2_907_300_000,
    "same_l_decoder_f32.npz": 1_704_300_000,
    "same_l_encoder_f32.npz": 1_704_300_000,
    "dit_sm-music_f16.npz": 919_200_000,
    "dit_sm-sfx_f16.npz": 919_200_000,
    "same_s_decoder_f32.npz": 218_100_000,
    "same_s_encoder_f32.npz": 214_900_000,
    "t5gemma_f16.npz": 567_400_000,
}
ACE_DIRS = ("vae", "Qwen3-Embedding-0.6B")
# ACE-Step's interchangeable parts, by pack id: the checkpoint folder, the Hugging Face
# repo, the folder inside it, and the file that shows it is there. A song needs one of
# each: a planner (5 Hz language model) composes it, a renderer (DiT) makes the audio.
PARTS = {
    "planner": {
        "ace-planner": ("acestep-5Hz-lm-1.7B", ACE_REPO, "acestep-5Hz-lm-1.7B", "model.safetensors"),
        "ace-planner-fast": ("acestep-5Hz-lm-0.6B", ACE_LM_REPO, "", "model.safetensors"),
    },
    "renderer": {
        "ace-renderer": ("acestep-v15-turbo", ACE_REPO, "acestep-v15-turbo", "model.safetensors"),
        "ace-renderer-xl": ("acestep-v15-xl-turbo", "ACE-Step/acestep-v15-xl-turbo", "",
                            "silence_latent.pt"),     # the last file a download writes
    },
}
DEFAULTS = {"planner": "ace-planner", "renderer": "ace-renderer"}
_PART_OF = {pid: part for part, packs in PARTS.items() for pid in packs}
_listing_cache: dict[tuple[str, str], list[tuple[str, int]]] = {}
_listing_failed = 0.0


def hf_listing(repo: str, folder: str = "") -> list[tuple[str, int]]:
    """(path, size) of every file in a Hugging Face repo folder."""
    global _listing_failed
    key = (repo, folder)
    if key not in _listing_cache and time.time() - _listing_failed < 120:
        raise OSError("Hugging Face listing failed recently")
    if key not in _listing_cache:
        url = f"{HF}/api/models/{repo}/tree/main{'/' + folder if folder else ''}?recursive=true"
        try:
            with _open(url, timeout=20) as response:
                items = json.load(response)
        except (OSError, ValueError):
            _listing_failed = time.time()
            raise
        _listing_cache[key] = [
            (item["path"], int((item.get("lfs") or {}).get("size") or item.get("size") or 0))
            for item in items if item.get("type") == "file"
        ]
    return _listing_cache[key]


def _ace_files() -> list[Remote]:
    """ACE-Step itself, plus the default planner and renderer while none of that kind is installed."""
    root = ace_checkpoints()
    try:
        files = [Remote(ACE_REPO, path, root / path, size)
                 for folder in ACE_DIRS for path, size in hf_listing(ACE_REPO, folder)]
    except (OSError, ValueError):
        files = _ace_core_key_files()
    for part, default in DEFAULTS.items():
        if not any(PACKS[pid].installed() for pid in PARTS[part]):
            files += _part_files(default)
    return files


def _part_files(pack_id: str) -> list[Remote]:
    folder, repo, inside, _key = PARTS[_PART_OF[pack_id]][pack_id]
    prefix = f"{inside}/" if inside else ""
    try:
        return [Remote(repo, path, ace_checkpoints() / folder / path[len(prefix):], size)
                for path, size in hf_listing(repo, inside)
                if not path[len(prefix):].startswith(".") and path[len(prefix):] != "README.md"]
    except (OSError, ValueError):
        return [_part_key_file(pack_id)]


def _part_key_file(pack_id: str) -> Remote:
    folder, repo, inside, key = PARTS[_PART_OF[pack_id]][pack_id]
    return Remote(repo, f"{inside}/{key}" if inside else key, ace_checkpoints() / folder / key)


def _ace_core_key_files() -> list[Remote]:
    """The weight files ACE-Step cannot run without, apart from its planner and renderer."""
    root = ace_checkpoints()
    return [Remote(ACE_REPO, f"{folder}/{name}", root / folder / name)
            for folder, name in (("vae", "diffusion_pytorch_model.safetensors"),
                                 ("Qwen3-Embedding-0.6B", "model.safetensors"))]


def _ace_key_files() -> list[Remote]:
    """The weight files of ACE-Step with its default planner and renderer."""
    return _ace_core_key_files() + [_part_key_file(pid) for pid in DEFAULTS.values()]


def chosen(part: str) -> str:
    """The planner or renderer pack songs use: the one picked in Settings > Models
    if it is installed, else whichever of its kind is."""
    picked = _settings().get(part)
    order = [picked] if picked in PARTS[part] else []
    order += [pid for pid in PARTS[part] if pid not in order]
    return next((pid for pid in order if PACKS[pid].installed()), DEFAULTS[part])


def choose(pack_id: str) -> None:
    """Make songs use this planner or renderer."""
    part = _PART_OF.get(pack_id)
    if part is None:
        raise ValueError("Only a planner or a renderer can be chosen.")
    if not PACKS[pack_id].installed():
        raise RuntimeError(f"{PACKS[pack_id].label} is not downloaded.")
    _save_settings({**_settings(), part: pack_id})


def part_folder(pack_id: str) -> str:
    """The checkpoint folder of a planner or renderer pack."""
    return PARTS[_PART_OF[pack_id]][pack_id][0]


PACK_FILES = {
    "medium": lambda: _sa3_files("dit_medium_f16.npz", "same_l_decoder_f32.npz",
                                 "same_l_encoder_f32.npz", "t5gemma_f16.npz"),
    "sm-music": lambda: _sa3_files("dit_sm-music_f16.npz", "same_s_decoder_f32.npz",
                                   "same_s_encoder_f32.npz", "t5gemma_f16.npz"),
    "sm-sfx": lambda: _sa3_files("dit_sm-sfx_f16.npz", "same_s_decoder_f32.npz",
                                 "same_s_encoder_f32.npz", "t5gemma_f16.npz"),
    "ace-step": _ace_files,
    **{pid: (lambda pid=pid: _part_files(pid)) for pid in _PART_OF},
}

PACKS = {
    "medium": Pack("medium", "Stable Audio 3 medium",
                   "The main model: music, instruments and effects up to 380 s. Generating and editing need it.",
                   6_883_300_000, required=True),
    "sm-music": Pack("sm-music", "Stable Audio 3 small music",
                     "Fast music drafts, up to 120 s.", 1_919_600_000),
    "sm-sfx": Pack("sm-sfx", "Stable Audio 3 small effects",
                   "Fast effect drafts, up to 120 s.", 1_919_600_000),
    "ace-step": Pack("ace-step", "ACE-Step 1.5",
                     "Songs with vocals and lyrics in 50+ languages, up to 10 minutes. "
                     "Comes with the turbo renderer and the 1.7B song planner. MIT license.",
                     1_550_000_000 + 4_790_000_000 + 3_760_000_000 + RUNTIME_BYTES, runtime=True),
    "ace-planner": Pack("ace-planner", "Song planner 1.7B",
                        "Composes each song before it is rendered: structure, key and where "
                        "the lyrics fall. Recommended.", 3_760_000_000, part="planner"),
    "ace-planner-fast": Pack("ace-planner-fast", "Song planner 0.6B · fast",
                             "Plans a song in about half the time, with looser structure and lyric timing.",
                             1_370_000_000, part="planner"),
    "ace-renderer": Pack("ace-renderer", "Song renderer turbo",
                         "Turns the planned song into audio in 8 steps. Recommended.",
                         4_790_000_000, part="renderer"),
    "ace-renderer-xl": Pack("ace-renderer-xl", "Song renderer XL turbo",
                            "The 4B renderer. More detail in some songs, but about 10× slower.",
                            19_950_000_000, part="renderer"),
}


def _open(url: str, timeout: float = 60, start: int = 0):
    headers = {"User-Agent": "audio-studio-mcp"}
    if start:
        headers["Range"] = f"bytes={start}-"
    token = os.environ.get("HF_TOKEN")
    if not token:
        try:
            from huggingface_hub import get_token
            token = get_token()
        except Exception:  # noqa: BLE001 - no hub or no login: anonymous download
            token = None
    if token and url.startswith(HF):
        headers["Authorization"] = f"Bearer {token}"
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout)


# ── jobs ─────────────────────────────────────────────────────────────────────
class Cancelled(Exception):
    pass


@dataclass
class Job:
    pack: str
    phase: str = "starting"        # starting | runtime | download | done | error | cancelled
    message: str = ""
    done: int = 0
    total: int = 0
    file: str = ""
    speed: float = 0.0             # bytes per second, smoothed
    started: float = field(default_factory=time.time)
    finished: float | None = None
    error: str = ""
    cancel: threading.Event = field(default_factory=threading.Event, repr=False)

    def view(self) -> dict:
        left = (self.total - self.done) / self.speed if self.speed > 0 and self.total else None
        return {"pack": self.pack, "phase": self.phase, "message": self.message, "done": self.done,
                "total": self.total, "file": self.file, "speed": round(self.speed),
                "eta": round(left) if left is not None else None, "error": self.error,
                "running": self.phase in ("starting", "runtime", "download")}


_lock = threading.Lock()
_job: Job | None = None


def current_job() -> Job | None:
    return _job


def status() -> list[dict]:
    """Every pack with what is on disk and what a download would fetch."""
    out = []
    in_use = {chosen(part) for part in PARTS}
    for pack in PACKS.values():
        try:
            installed = pack.installed()
            files = pack.files()
            missing = sum(item.size for item in files if not _present(item.dest))
            known = all(item.size for item in files)
            if pack.runtime and not ace_python().is_file():
                missing += RUNTIME_BYTES
        except OSError:
            installed, missing, known = False, 0, False
        out.append({
            "id": pack.id, "label": pack.label, "purpose": pack.purpose, "required": pack.required,
            "installed": installed, "disk_bytes": pack.disk_bytes(),
            "download_bytes": missing if known and missing else (0 if installed else pack.estimate),
            "runtime": pack.runtime,
            "part": pack.part,
            "in_use": bool(pack.part) and installed and pack.id in in_use,
            "supported": pack.runtime or bool(pack.part) or _sa3_managed(),
        })
    return out


def _sa3_managed() -> bool:
    return platform.system() == "Darwin" and platform.machine() == "arm64" and sa3_dir().is_dir()


def start_download(pack_id: str, on_done=None) -> Job:
    """Fetch a pack in the background. One download at a time."""
    global _job
    if pack_id not in PACKS:
        raise ValueError("Unknown model.")
    with _lock:
        if _job is not None and _job.view()["running"]:
            raise RuntimeError(f"{PACKS[_job.pack].label} is still downloading.")
        _job = Job(pack_id)
        job = _job

    def run():
        try:
            pack = PACKS[pack_id]
            if pack.part and not PACKS["ace-step"].installed():
                raise RuntimeError("Download ACE-Step 1.5 first; it comes with a planner and a renderer.")
            if not pack.runtime and not pack.part and not _sa3_managed():
                raise RuntimeError("On this computer the installer manages these weights.")
            if pack.runtime:
                _install_ace_runtime(job)
            _download(job, pack)
            job.phase = "done"
            job.message = f"{pack.label} is ready."
        except Cancelled:
            job.phase = "cancelled"
            job.message = "Download stopped. It resumes where it left off next time."
        except Exception as exc:  # noqa: BLE001 - the desk shows the reason
            job.phase = "error"
            job.error = f"{type(exc).__name__}: {exc}" if not isinstance(exc, RuntimeError) else str(exc)
        finally:
            job.finished = time.time()
            if on_done:
                on_done(job)

    threading.Thread(target=run, daemon=True, name=f"download-{pack_id}").start()
    return job


def cancel(pack_id: str) -> None:
    if _job is not None and _job.pack == pack_id:
        _job.cancel.set()


def _download(job: Job, pack: Pack) -> None:
    job.phase = "download"
    job.message = "Checking files…"
    if not pack.runtime and not pack.part:
        try:
            hf_listing(SA3_REPO, "MLX")   # exact sizes for the progress total
        except (OSError, ValueError):
            pass
    files = [item for item in pack.files() if not _present(item.dest)]
    job.total = sum(item.size for item in files)
    job.done = sum(_part(item.dest).stat().st_size for item in files if _part(item.dest).exists())
    last_t, last_b = time.time(), job.done
    for item in files:
        if job.cancel.is_set():
            raise Cancelled
        item.dest.parent.mkdir(parents=True, exist_ok=True)
        if item.dest.is_symlink():          # a dangling link left by an old install
            item.dest.unlink()
        part = _part(item.dest)
        have = part.stat().st_size if part.exists() else 0
        if item.size and have >= item.size:
            os.replace(part, item.dest)
            continue
        job.file = item.path.split("/")[-1]
        job.message = f"Downloading {job.file}"
        url = f"{HF}/{item.repo}/resolve/main/{item.path}"
        try:
            response = _open(url, start=have)
        except urllib.error.HTTPError as exc:
            if exc.code == 416:             # already complete
                os.replace(part, item.dest)
                continue
            if exc.code in (401, 403):
                raise RuntimeError(f"Hugging Face refused {item.path} ({exc.code}). Log in with hf auth login.") from None
            raise
        resumed = bool(have) and response.status == 206
        length = response.headers.get("Content-Length") if hasattr(response, "headers") else None
        expected = (have if resumed else 0) + int(length) if length and length.isdigit() else item.size
        with response, part.open("ab" if resumed else "wb") as handle:
            if have and not resumed:
                job.done -= have
            while True:
                if job.cancel.is_set():
                    raise Cancelled
                chunk = response.read(CHUNK)
                if not chunk:
                    break
                handle.write(chunk)
                job.done += len(chunk)
                now = time.time()
                if now - last_t >= 0.5:
                    rate = (job.done - last_b) / (now - last_t)
                    job.speed = rate if not job.speed else 0.7 * job.speed + 0.3 * rate
                    last_t, last_b = now, job.done
        if expected and part.stat().st_size != expected:
            raise RuntimeError(f"{item.path} arrived incomplete; try again to resume.")
        os.replace(part, item.dest)
    job.file = ""


def _part(dest: Path) -> Path:
    return dest.with_name(dest.name + ".part")


# ── ACE-Step runtime ─────────────────────────────────────────────────────────
def _tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for guess in (Path.home() / ".local" / "bin" / name, Path("/opt/homebrew/bin") / name, Path("/usr/local/bin") / name):
        if guess.is_file():
            return str(guess)
    raise RuntimeError(f"{name} is needed to install ACE-Step. On a Mac: brew install {name}")


def _run(job: Job, args: list[str], cwd: Path | None = None, env: dict | None = None) -> None:
    proc = subprocess.Popen(args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1)
    try:
        for line in proc.stdout:
            line = line.strip()
            if line:
                job.message = line[-160:]
            if job.cancel.is_set():
                proc.terminate()
                raise Cancelled
        if proc.wait() != 0:
            raise RuntimeError(f"{Path(args[0]).name} failed: {job.message}")
    finally:
        if proc.poll() is None:
            proc.kill()


def _install_ace_runtime(job: Job) -> None:
    if ace_python().is_file():
        return
    job.phase = "runtime"
    root = ace_dir()
    git, uv = _tool("git"), _tool("uv")
    if not (root / "pyproject.toml").is_file():
        job.message = "Fetching ACE-Step…"
        root.parent.mkdir(parents=True, exist_ok=True)
        _run(job, [git, "clone", "--filter=blob:none", "--no-checkout", ACE_GIT, str(root)])
    job.message = "Checking out the tested version…"
    _run(job, [git, "-C", str(root), "fetch", "--quiet", "--depth", "1", "origin", ACE_COMMIT])
    _run(job, [git, "-C", str(root), "-c", "advice.detachedHead=false", "checkout", "--force", ACE_COMMIT])
    job.message = "Installing ACE-Step's Python packages (about 1.3 GB)…"
    env = {**os.environ}
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        env.setdefault("UV_PYTHON", "cpython-3.11-macos-aarch64")
    _run(job, [uv, "sync"], cwd=root, env=env)


# ── delete ───────────────────────────────────────────────────────────────────
def delete(pack_id: str) -> int:
    """Remove a pack's files that no other installed pack needs. Returns bytes freed."""
    if pack_id not in PACKS:
        raise ValueError("Unknown model.")
    if _job is not None and _job.pack == pack_id and _job.view()["running"]:
        raise RuntimeError("Stop the download first.")
    pack = PACKS[pack_id]
    if pack.part and PACKS["ace-step"].installed() and not any(
            PACKS[pid].installed() for pid in PARTS[pack.part] if pid != pack_id):
        raise RuntimeError(f"Songs need a {pack.part}. Download the other {pack.part} first, "
                           "or delete ACE-Step 1.5.")
    keep = {item.dest for other in PACKS.values() if other.id != pack_id and other.installed()
            for item in other.files()}
    freed = 0
    for item in pack.files():
        if item.dest in keep:
            continue
        freed += _remove(item.dest)
        part = _part(item.dest)
        if part.exists():
            freed += part.stat().st_size
            part.unlink()
    if pack.part:
        shutil.rmtree(ace_checkpoints() / part_folder(pack_id), ignore_errors=True)
    if pack.runtime:
        freed += _tree_size(ace_dir() / ".venv") + _tree_size(ace_checkpoints())   # its parts go too
        shutil.rmtree(ace_dir() / ".venv", ignore_errors=True)
        shutil.rmtree(ace_checkpoints(), ignore_errors=True)
    return freed


def _remove(path: Path) -> int:
    """Delete a weight file; for a link into the Hugging Face cache, the cached blob too."""
    if not path.exists() and not path.is_symlink():
        return 0
    freed = 0
    if path.is_symlink():
        snapshot = Path(os.path.realpath(os.path.join(path.parent, os.readlink(path))))
        link_in_cache = Path(os.path.join(path.parent, os.readlink(path)))
        if snapshot.is_file():
            freed = snapshot.stat().st_size
            if "huggingface" in str(snapshot):
                snapshot.unlink()
                if link_in_cache.is_symlink():
                    link_in_cache.unlink()
        path.unlink()
        return freed
    freed = path.stat().st_size if path.is_file() else _tree_size(path)
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()
    return freed
