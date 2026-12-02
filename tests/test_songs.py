"""generate_song through a stub ACE-Step worker that speaks the real protocol. No model."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from audio_studio_mcp import models, post, server, songs
from audio_studio_mcp.backends import JobControl

pytestmark = pytest.mark.anyio

STUB = r'''
import json, os, sys
import numpy as np, soundfile as sf
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "argv.json"), "w") as fh:
    json.dump(sys.argv[2:], fh)                                    # the planner and renderer it loaded
proto = os.fdopen(os.dup(1), "w", buffering=1)
os.dup2(2, 1)
print("library noise on stdout")
proto.write(json.dumps({"event": "ready", "planner": True}) + "\n")
for line in sys.stdin:
    req = json.loads(line)
    if req.get("cmd") == "quit":
        break
    rid = req["id"]
    if req.get("cmd") == "write":
        if "full lyrics" not in req["idea"] and "Xmas" in req["idea"]:
            lyrics = "[Intro]\n[Verse 1 - Instrumental]"     # what the planner did for a bare idea
        elif "nothing" in req["idea"]:
            lyrics = "[Intro]"
        else:
            lyrics = "[verse]\nSnow on the street\n[chorus]\nStay tonight"
        proto.write(json.dumps({"id": rid, "event": "lyrics", "caption": "Cozy Christmas pop, warm female vocal",
                                "lyrics": lyrics, "bpm": 100, "duration": 95.0, "keyscale": "D major",
                                "language": "unknown", "query": req["idea"], "asked": req["vocal_language"]}) + "\n")
        continue
    if req["caption"] == "explode":
        proto.write(json.dumps({"id": rid, "event": "error", "message": "RuntimeError: boom"}) + "\n")
        continue
    proto.write(json.dumps({"id": rid, "event": "progress", "value": 0.5, "desc": "Decoding audio..."}) + "\n")
    out = []
    for i, seed in enumerate(req["seeds"]):
        path = os.path.join(req["out_dir"], f"song_{i}.wav")
        n = int(48000 * float(req["duration"] if req["duration"] > 0 else 2))
        sf.write(path, np.full((n, 2), 0.9, np.float32), 48000, subtype="FLOAT")
        out.append({"path": path, "sample_rate": 48000, "seed": seed, "meta": {"cot_bpm": 96, "keyscale": "C major"}})
    with open(os.path.join(os.path.dirname(req["out_dir"]), "requests.jsonl"), "a") as fh:
        fh.write(json.dumps(req) + "\n")
    proto.write(json.dumps({"id": rid, "event": "result", "audios": out}) + "\n")
'''


@pytest.fixture
def engine(fake, tmp_path, monkeypatch):
    worker = tmp_path / "stub_worker.py"
    worker.write_text(STUB)
    monkeypatch.setattr(songs, "WORKER", worker)
    monkeypatch.setattr(models, "ace_python", lambda: Path(sys.executable))
    monkeypatch.setattr(models, "ace_dir", lambda: tmp_path)
    fresh = songs.SongEngine()
    monkeypatch.setattr(fresh, "installed", lambda: True)
    monkeypatch.setattr(songs, "engine", fresh)
    yield fresh
    fresh.stop()


async def test_a_song_is_written_with_its_lyrics(engine, tmp_path):
    control = JobControl()
    token = server.job_control.set(control)
    try:
        r = await server.generate_song(prompt="indie pop, female vocal", lyrics="[verse]\nla la la",
                                       vocal_language="en", duration_seconds=12, variations=2, seed=40,
                                       title="Song test")
    finally:
        server.job_control.reset(token)
    assert r["model"] == "ace-step-1.5 turbo + lm-1.7B" and r["included_model_load"] is True
    assert [c["seed"] for c in r["candidates"]] == [40, 41]
    path = Path(r["candidates"][0]["path"])
    assert path.name == "Song_test_v1.wav"
    audio, rate = post.read(path)
    assert rate == 48000 and audio.shape == (2, 48000 * 12)
    assert r["candidates"][0]["peak_dbfs"] == pytest.approx(-1.0, abs=0.01), "safety ceiling applied"
    meta = json.loads(Path(r["candidates"][0]["metadata"]).read_text(encoding="utf-8"))
    assert meta["kind"] == "song" and meta["audio_type"] == "song" and meta["lyrics"] == "[verse]\nla la la"
    assert meta["bpm"] == 96 and meta["detected"]["keyscale"] == "C major"
    assert meta["batch"] and meta["model"] == "ace-step-1.5 turbo + lm-1.7B"
    assert post.read_tags(path)["genre"] == "Song"
    assert control.fraction == 0.5 and control.done == 2
    request = json.loads((server.OUTPUT_DIR / "requests.jsonl").read_text().splitlines()[-1])
    assert request["instrumental"] is False and request["vocal_language"] == "en" and request["seeds"] == [40, 41]
    assert not list(server.OUTPUT_DIR.glob(".song-*")), "work folder removed"


async def test_the_worker_stays_loaded_between_songs(engine):
    await server.generate_song(prompt="a", instrumental=True, duration_seconds=10, seed=1)
    second = await server.generate_song(prompt="b", instrumental=True, duration_seconds=10, seed=2)
    assert second["included_model_load"] is False and engine.loaded()
    assert (await server.unload_models())["unloaded"] is True
    assert not engine.loaded()


def _install_parts(*pack_ids):
    for pack_id in pack_ids:
        key = models._part_key_file(pack_id).dest
        key.parent.mkdir(parents=True, exist_ok=True)
        key.write_bytes(b"x")


async def test_songs_follow_the_chosen_planner_and_renderer(engine, tmp_path):
    first = await server.generate_song(prompt="a", instrumental=True, duration_seconds=10, seed=1)
    assert json.loads((tmp_path / "argv.json").read_text()) == ["acestep-5Hz-lm-1.7B", "acestep-v15-turbo"]
    assert first["model"] == "ace-step-1.5 turbo + lm-1.7B"
    _install_parts("ace-planner", "ace-planner-fast", "ace-renderer", "ace-renderer-xl")
    models.choose("ace-planner-fast")
    models.choose("ace-renderer-xl")
    second = await server.generate_song(prompt="b", instrumental=True, duration_seconds=10, seed=2)
    assert json.loads((tmp_path / "argv.json").read_text()) == ["acestep-5Hz-lm-0.6B", "acestep-v15-xl-turbo"]
    assert second["included_model_load"] is True, "the worker restarts with the new parts"
    assert second["model"] == "ace-step-1.5 xl-turbo + lm-0.6B"


async def test_a_failed_song_reports_and_keeps_the_worker(engine):
    from mcp.server.mcpserver.exceptions import ToolError
    with pytest.raises(ToolError, match="boom"):
        await server.generate_song(prompt="explode", duration_seconds=10)
    assert engine.loaded()


async def test_songs_need_ace_step(fake, monkeypatch):
    from mcp.server.mcpserver.exceptions import ToolError
    monkeypatch.setattr(songs.engine, "installed", lambda: False)
    with pytest.raises(ToolError, match="--download ace-step"):
        await server.generate_song(prompt="pop")


def test_untagged_lyrics_get_a_verse_tag():
    assert songs.with_sections("Walking home beneath the city lights") == "[verse]\nWalking home beneath the city lights"
    assert songs.with_sections("[chorus]\nla la") == "[chorus]\nla la"
    assert songs.with_sections("  ") == ""
    assert songs.with_sections("[Instrumental]") == "[Instrumental]"


async def test_the_worker_receives_tagged_lyrics(engine):
    await server.generate_song(prompt="pop", lyrics="One line only", duration_seconds=10, seed=1)
    request = json.loads((server.OUTPUT_DIR / "requests.jsonl").read_text().splitlines()[-1])
    assert request["lyrics"] == "[verse]\nOne line only"


def test_lyrics_are_written_from_an_idea(engine):
    written = engine.write("Xmas", "unknown")
    assert written["lyrics"].startswith("[verse]"), "retried after a tags-only answer"
    assert written["language"] == "en", "a Latin-script idea defaults to English"
    assert written["caption"].startswith("Cozy") and written["duration"] == 95.0


def test_lyrics_without_a_line_to_sing_are_an_error(engine):
    with pytest.raises(RuntimeError, match="no lines to sing"):
        engine.write("nothing", "en")


def test_the_desk_writes_lyrics_as_a_job(engine, tmp_path, monkeypatch):
    import time

    from starlette.testclient import TestClient

    from audio_studio_mcp import studio
    monkeypatch.setattr(studio, "OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(studio, "_busy", False)
    monkeypatch.setattr(studio, "_jobs", {})
    monkeypatch.setattr(studio, "_port", None)
    with TestClient(studio.app, base_url="http://127.0.0.1") as desk:
        assert desk.post("/api/song/lyrics", json={"idea": " "}).status_code == 400
        job_id = desk.post("/api/song/lyrics", json={"idea": "Xmas", "vocal_language": "en"}).json()["id"]
        deadline = time.time() + 10
        while (job := desk.get(f"/api/jobs/{job_id}").json())["status"] == "running":
            assert time.time() < deadline
            time.sleep(0.02)
    assert job["status"] == "done", job
    assert job["result"]["lyrics"].startswith("[verse]") and job["result"]["bpm"] == 100


def test_the_language_is_guessed_from_the_lyrics():
    assert songs.guess_language("Walking home beneath the city lights, you and me") == "en"
    assert songs.guess_language("雪が降る夜に") == "ja"
    assert songs.guess_language("下雪的夜晚") == "zh"
    assert songs.guess_language("눈 오는 밤") == "ko"
    assert songs.guess_language("Es el momento de cambiar") == "unknown"
    assert songs.sung_lines("[verse]\nOne\n\n[chorus - Instrumental]\nTwo") == 2
    assert songs.sung_lines("[Intro]\n[Verse 1 - Instrumental]") == 0


async def test_sung_songs_keep_the_style_and_get_a_language(engine):
    await server.generate_song(prompt="Xmas", lyrics="Walking home beneath the city lights with you",
                               duration_seconds=10, seed=1)
    request = json.loads((server.OUTPUT_DIR / "requests.jsonl").read_text().splitlines()[-1])
    assert request["vocal_language"] == "en" and request["use_cot_caption"] is False
    await server.generate_song(prompt="lo-fi", instrumental=True, duration_seconds=10, seed=1)
    request = json.loads((server.OUTPUT_DIR / "requests.jsonl").read_text().splitlines()[-1])
    assert "use_cot_caption" not in request and request["vocal_language"] == "unknown"
