"""Songs with vocals through ACE-Step 1.5, run in its own process.

ACE-Step needs PyTorch and its own pinned packages, so it lives in a separate
virtual environment (see models.py). This module starts its worker
(backends/ace_worker.py) once, keeps it loaded between songs, and frees it
after the same idle time as the Stable Audio models.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from . import models

WORKER = Path(__file__).resolve().parent / "backends" / "ace_worker.py"
MODEL_LABEL = "ace-step-1.5 {renderer} + lm-{size}"
MAX_SECONDS = 600.0
SAMPLE_RATE = 48000


_SECTION = re.compile(r"^\s*\[[^\]]+\]\s*$", re.MULTILINE)


def with_sections(lyrics: str) -> str:
    """Lyrics with at least one section tag. ACE-Step sings tagged lyrics far more reliably."""
    text = lyrics.strip()
    if not text or text == "[Instrumental]" or _SECTION.search(text):
        return text
    return f"[verse]\n{text}"


_SCRIPTS = (("ja", r"[\u3040-\u30ff]"), ("ko", r"[\uac00-\ud7af]"), ("zh", r"[\u4e00-\u9fff]"),
            ("ru", r"[\u0400-\u04ff]"), ("ar", r"[\u0600-\u06ff]"), ("th", r"[\u0e00-\u0e7f]"),
            ("hi", r"[\u0900-\u097f]"))
_ENGLISH = re.compile(r"\b(the|and|you|your|my|me|i|is|to|in|of|on|we|our|love|night|home)\b", re.IGNORECASE)


def guess_language(text: str) -> str:
    """The lyrics' language from its script, or English for plain English words; else unknown.

    ACE-Step's planner often turns a song into an instrumental when it is left
    to guess the language, so a likely guess beats none."""
    for code, pattern in _SCRIPTS:
        if re.search(pattern, text):
            return code
    words = re.findall(r"[^\W\d_]+", text)
    if words and all(word.isascii() for word in words) and len(_ENGLISH.findall(text)) >= 2:
        return "en"
    return "unknown"


def sung_lines(lyrics: str) -> int:
    """Lines with words to sing (not section tags or blanks)."""
    return sum(1 for line in lyrics.splitlines() if line.strip() and not _SECTION.match(line))


class SongEngine:
    def __init__(self) -> None:
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._last_used = 0.0
        self.planner = False
        self.parts: tuple[str, str] = ("", "")   # (planner, renderer) packs the running worker loaded

    @staticmethod
    def wanted() -> tuple[str, str]:
        return models.chosen("planner"), models.chosen("renderer")

    @property
    def label(self) -> str:
        planner, renderer = self.parts if self.parts[0] else self.wanted()
        return MODEL_LABEL.format(renderer=models.part_folder(renderer).removeprefix("acestep-v15-"),
                                  size=models.part_folder(planner).rsplit("-", 1)[-1])

    def installed(self) -> bool:
        return models.PACKS["ace-step"].installed()

    def loaded(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _start(self, control=None) -> None:
        wanted = self.wanted()
        if self.loaded() and self.parts == wanted:
            return
        self.stop()                 # a different planner or renderer was picked in Settings > Models
        if not self.installed():
            raise RuntimeError("ACE-Step 1.5 is not installed. Download it in the studio's Settings > Models, "
                               "or run: audio-studio-mcp --download ace-step")
        if control is not None:
            control.loading = True
            control.phase = "Loading ACE-Step"
        self._proc = subprocess.Popen(
            [str(models.ace_python()), str(WORKER), str(models.ace_dir()),
             models.part_folder(wanted[0]), models.part_folder(wanted[1])],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=sys.stderr,
            text=True, encoding="utf-8", bufsize=1)
        for message in self._messages():
            if message.get("event") == "ready":
                self.planner = bool(message.get("planner"))
                self.parts = wanted
                return
            if message.get("event") == "fatal":
                self.stop()
                raise RuntimeError(message.get("message") or "ACE-Step could not start")
        self.stop()
        raise RuntimeError("ACE-Step stopped while loading; see the server log")

    def _messages(self):
        assert self._proc is not None and self._proc.stdout is not None
        for line in self._proc.stdout:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                yield json.loads(line)
            except ValueError:
                continue

    def generate(self, request: dict, out_dir: Path, control=None) -> tuple[list[dict], bool]:
        """Run one request on the worker. Blocking; returns (audios, included_model_load)."""
        with self._lock:
            started_cold = not self.loaded() or self.parts != self.wanted()
            self._start(control)
            rid = uuid.uuid4().hex[:8]
            payload = {**request, "id": rid, "cmd": "generate", "out_dir": str(out_dir)}
            assert self._proc is not None and self._proc.stdin is not None
            self._proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            self._proc.stdin.flush()
            if control is not None:
                control.loading = False
                control.phase = "Writing the song"
            for message in self._messages():
                if message.get("id") != rid:
                    continue
                event = message.get("event")
                if event == "progress" and control is not None:
                    control.fraction = max(0.0, min(1.0, float(message.get("value") or 0)))
                    control.phase = message.get("desc") or control.phase
                elif event == "result":
                    self._last_used = time.time()
                    return message.get("audios") or [], started_cold
                elif event == "error":
                    self._last_used = time.time()
                    raise RuntimeError(message.get("message") or "ACE-Step failed")
            self.stop()
            raise RuntimeError("ACE-Step stopped while writing the song; see the server log")

    def write(self, idea: str, vocal_language: str = "unknown", control=None) -> dict:
        """Lyrics and a fuller style from a plain idea. Blocking.

        Asked for a bare idea ("Xmas"), the planner often plans an instrumental
        and returns only section tags, so the request asks for sung vocals in a
        set language and is retried once if no singable line comes back."""
        language = vocal_language if vocal_language and vocal_language != "unknown" else guess_language(idea)
        if language == "unknown":
            language = "en"
        query = f"{idea.strip().rstrip('.')}. A song with sung vocals and lyrics."
        with self._lock:
            self._start(control)
            if control is not None:
                control.loading = False
                control.phase = "Writing lyrics"
            for _attempt in range(2):
                written = self._write_once(query, language)
                if sung_lines(written.get("lyrics") or ""):
                    return written
                query = f"{idea.strip().rstrip('.')}. A vocal song with a singer and full lyrics: verses and a chorus."
            raise RuntimeError("ACE-Step wrote no lines to sing. Describe the song with its voice, "
                               "for example: Christmas pop song with a warm female vocal.")

    def _write_once(self, query: str, language: str) -> dict:
        rid = uuid.uuid4().hex[:8]
        assert self._proc is not None and self._proc.stdin is not None
        self._proc.stdin.write(json.dumps({"id": rid, "cmd": "write", "idea": query,
                                           "vocal_language": language}, ensure_ascii=False) + "\n")
        self._proc.stdin.flush()
        for message in self._messages():
            if message.get("id") != rid:
                continue
            self._last_used = time.time()
            if message.get("event") == "lyrics":
                written = {key: message.get(key) for key in ("caption", "lyrics", "bpm", "duration", "keyscale", "language")}
                if not written.get("language") or written["language"] == "unknown":
                    written["language"] = language
                return written
            if message.get("event") == "error":
                raise RuntimeError(message.get("message") or "ACE-Step could not write lyrics")
        self.stop()
        raise RuntimeError("ACE-Step stopped while writing lyrics; see the server log")

    def stop(self) -> bool:
        proc, self._proc = self._proc, None
        if proc is None or proc.poll() is not None:
            return False
        try:
            if proc.stdin:
                proc.stdin.write('{"cmd": "quit"}\n')
                proc.stdin.flush()
            proc.wait(timeout=8)
        except (OSError, subprocess.TimeoutExpired):
            proc.kill()
        return True

    def start_idle_reaper(self, minutes: float) -> None:
        if minutes <= 0:
            return

        def loop():
            while True:
                time.sleep(30)
                if self.loaded() and not self._lock.locked() and time.time() - self._last_used > minutes * 60:
                    self.stop()
                    print(f"[audio-studio] idle {minutes:g} min → ACE-Step unloaded", file=sys.stderr)

        threading.Thread(target=loop, daemon=True, name="song-reaper").start()


engine = SongEngine()
