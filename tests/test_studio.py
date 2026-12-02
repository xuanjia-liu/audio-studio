"""Studio desk helpers and routes. No model, no network."""
from __future__ import annotations

import asyncio
import threading
import time

import numpy as np
import pytest
import soundfile as sf
from starlette.testclient import TestClient

from audio_studio_mcp import studio


def test_generate_payload_rejects_a_blank_session():
    try:
        studio.generate_payload({"audio_type": "music", "prompt": "  "})
    except studio.StudioError as exc:
        assert "prompt" in str(exc).lower()
    else:
        raise AssertionError("blank prompt was accepted")


def test_generate_payload_accepts_sfx_fields():
    payload = studio.generate_payload({
        "audio_type": "sfx",
        "sound_source": "glass bottle",
        "sound_action": "shattering",
        "duration_seconds": 3,
        "variations": "2",
    })
    assert payload["sound_source"] == "glass bottle"
    assert payload["prompt"] == ""
    assert payload["variations"] == 2
    assert payload["duration_seconds"] == 3
    assert "title" not in payload


def test_a_sentence_alone_is_the_effect_prompt():
    payload = studio.generate_payload({
        "audio_type": "sfx",
        "prompt": "A door slamming shut in a stone hallway.",
    })
    assert payload["prompt"] == "A door slamming shut in a stone hallway."
    assert payload["sound_source"] == ""
    assert "title" not in payload


def test_filled_sound_fields_keep_the_sentence_as_the_title():
    sentence = "A heavy wooden door slamming in a stone hallway"
    payload = studio.generate_payload({
        "audio_type": "sfx",
        "prompt": sentence,
        "sound_source": "old wooden door",
        "sound_action": "a single hard impact with a short decay",
        "sound_material": "dry aged oak, rusty iron hinges",
        "sound_space": "echoing empty hallway, close mic",
    })
    assert payload["prompt"] == ""
    assert payload["sound_source"] == "old wooden door"
    assert payload["sound_space"] == "echoing empty hallway, close mic"
    assert payload["title"] == "A heavy wooden door slamming in"
    assert payload["original_idea"] == sentence


def test_an_explicit_title_wins_when_sound_fields_are_filled():
    payload = studio.generate_payload({
        "audio_type": "sfx",
        "prompt": "A heavy wooden door slamming in a stone hallway",
        "title": "Hall door",
        "sound_source": "old wooden door",
    })
    assert payload["prompt"] == ""
    assert payload["title"] == "Hall door"
    assert payload["sound_source"] == "old wooden door"


def test_download_moves_the_file_out_of_the_reel(tmp_path):
    reel = tmp_path / "outputs"
    chosen = tmp_path / "Desktop"
    reel.mkdir()
    chosen.mkdir()
    src = reel / "take_export.wav"
    src.write_bytes(b"audio")
    side = reel / "take_export.wav.json"
    side.write_text("{}", encoding="utf-8")
    dest = studio.export_destination(str(chosen / "song.mp3"), "wav")
    assert dest == chosen / "song.wav"
    result = studio.deliver_export({"path": str(src), "metadata": str(side)}, dest)
    assert result["path"] == str(chosen / "song.wav")
    assert (chosen / "song.wav").read_bytes() == b"audio"
    assert (chosen / "song.wav.json").read_text(encoding="utf-8") == "{}"
    assert not src.exists()
    assert not side.exists()


def test_export_destination_uses_the_format_suffix(tmp_path):
    chosen = tmp_path / "Desktop"
    chosen.mkdir()
    dest = studio.export_destination(str(chosen / "song.wav"), "mp3")
    assert dest == chosen / "song.mp3"


def test_export_destination_rejects_a_relative_path():
    try:
        studio.export_destination("song.wav", "wav")
    except studio.StudioError as exc:
        assert "folder" in str(exc).lower()
    else:
        raise AssertionError("relative path accepted")


def test_safe_output_stays_inside_the_reel(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "OUTPUT_DIR", tmp_path)
    (tmp_path / "take.wav").write_bytes(b"RIFF")
    assert studio.safe_output("take.wav") == tmp_path / "take.wav"
    for name in ("../take.wav", "nested/take.wav", "", ".", ".."):
        try:
            studio.safe_output(name)
        except studio.StudioError as exc:
            assert exc.status == 404
        else:
            raise AssertionError(f"{name} escaped the reel")


def test_peaks_follow_the_waveform(tmp_path):
    rate = 8000
    quiet = np.zeros(rate // 10, dtype=np.float32)
    loud = np.full(rate // 10, 0.8, dtype=np.float32)
    audio = np.concatenate([quiet, loud])
    path = tmp_path / "pulse.wav"
    sf.write(path, audio, rate)
    peaks = studio.peaks_for(path, buckets=8)["peaks"]
    assert peaks[0] < peaks[-1]
    assert max(peaks) == 1.0


def test_list_clips_skips_sidecars(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "OUTPUT_DIR", tmp_path)
    sf.write(tmp_path / "door.wav", np.zeros(800, dtype=np.float32), 8000)
    (tmp_path / "door.wav.json").write_text('{"title": "Door", "seed": 7}', encoding="utf-8")
    clips = studio.list_clips()
    assert [clip["name"] for clip in clips] == ["door.wav"]
    assert clips[0]["meta"]["title"] == "Door"


# --- routes -----------------------------------------------------------------


@pytest.fixture
def desk(fake, tmp_path, monkeypatch):
    """A same-origin client on a desk with an empty reel and no job running."""
    monkeypatch.setattr(studio, "OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(studio, "_busy", False)
    monkeypatch.setattr(studio, "_jobs", {})
    monkeypatch.setattr(studio, "_port", None)
    with TestClient(studio.app, base_url="http://127.0.0.1") as client:
        yield client


def wait_for_job(client: TestClient, job_id: str, seconds: float = 10.0) -> dict:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] != "running":
            return job
        time.sleep(0.02)
    raise AssertionError(f"job {job_id} still running")


def test_same_origin_requests_reach_the_desk(desk, fake):
    status = desk.get("/api/status")
    assert status.status_code == 200
    assert status.json()["backend"] == "fake"
    started = desk.post(
        "/api/generate",
        json={"audio_type": "sfx", "prompt": "a single wood block hit", "duration_seconds": 1},
        headers={"Origin": "http://127.0.0.1"},
    )
    assert started.status_code == 200
    job = wait_for_job(desk, started.json()["id"])
    assert job["status"] == "done", job
    assert len(fake.requests) == 1


def test_a_foreign_host_is_refused(desk):
    for path in ("/api/status", "/api/library", "/media/take.wav", "/"):
        response = desk.get(path, headers={"Host": "evil.example.com"})
        assert response.status_code == 403, path
        assert "error" in response.json()
    response = desk.post("/api/generate", json={"prompt": "x"}, headers={"Host": "evil.example.com"})
    assert response.status_code == 403


def test_a_foreign_origin_cannot_post(desk, fake):
    for origin in ("https://evil.example.com", "http://evil.example.com", "null"):
        response = desk.post(
            "/api/generate",
            content='{"audio_type":"music","prompt":"x"}',
            headers={"Origin": origin, "Content-Type": "text/plain"},
        )
        assert response.status_code == 403, origin
        assert "error" in response.json()
    assert fake.requests == []
    # A foreign origin may still read the page: GET is harmless and the
    # browser's same-origin policy hides the body from that page.
    assert desk.get("/api/status", headers={"Origin": "https://evil.example.com"}).status_code == 200


def test_a_post_without_origin_passes(desk):
    response = desk.post("/api/generate", json={"audio_type": "music", "prompt": ""})
    assert response.status_code == 400
    assert "prompt" in response.json()["error"].lower()


def test_the_bound_port_is_part_of_the_host(monkeypatch):
    monkeypatch.setattr(studio, "_port", 8787)
    assert studio.request_problem("GET", "127.0.0.1:8787", None) is None
    assert studio.request_problem("GET", "localhost:8787", None) is None
    assert studio.request_problem("GET", "[::1]:8787", None) is None
    assert studio.request_problem("POST", "127.0.0.1:8787", "http://localhost:8787") is None
    for host in ("127.0.0.1:9999", "localhost", "[::1]", "evil.example.com:8787", ""):
        assert studio.request_problem("GET", host, None) is not None, host
    for origin in ("http://127.0.0.1:9999", "https://127.0.0.1:8787", "http://evil.example.com"):
        assert studio.request_problem("POST", "127.0.0.1:8787", origin) is not None, origin


def test_a_second_take_waits_for_the_first(desk, monkeypatch):
    release = threading.Event()

    async def slow_generate(**_kwargs):
        while not release.is_set():
            await asyncio.sleep(0.01)
        return {"paths": []}

    monkeypatch.setattr(studio, "generate_audio", slow_generate)
    body = {"audio_type": "music", "prompt": "a slow pad"}
    first = desk.post("/api/generate", json=body)
    assert first.status_code == 200
    second = desk.post("/api/generate", json=body)
    assert second.status_code == 409
    assert "Another job" in second.json()["error"]
    assert desk.get("/api/status").json()["busy"] is True
    release.set()
    assert wait_for_job(desk, first.json()["id"])["status"] == "done"
    assert desk.get("/api/status").json()["busy"] is False


def test_media_serves_a_reel_file_as_audio(desk):
    studio.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    sf.write(studio.OUTPUT_DIR / "door.wav", np.zeros(800, dtype=np.float32), 8000)
    response = desk.get("/media/door.wav")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/wav")
    assert response.content == (studio.OUTPUT_DIR / "door.wav").read_bytes()
    assert desk.get("/media/missing.wav").status_code == 404
    assert desk.get("/media/..%2Fdoor.wav").status_code == 404


def test_list_clips_rereads_a_changed_file(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(studio, "_info_cache", {})
    path = tmp_path / "pad.wav"
    sf.write(path, np.zeros(800, dtype=np.float32), 8000)
    assert studio.list_clips()[0]["seconds"] == 0.1
    assert studio.list_clips()[0]["seconds"] == 0.1
    assert len(studio._info_cache) == 1
    sf.write(path, np.zeros(1600, dtype=np.float32), 8000)
    assert studio.list_clips()[0]["seconds"] == 0.2


@pytest.mark.parametrize("platform,select,expected", [
    ("darwin", True, ["open", "-R", "{path}"]),
    ("darwin", False, ["open", "{path}"]),
    ("win32", True, ["explorer", "/select,{path}"]),
    ("linux", True, ["xdg-open", "{parent}"]),
    ("linux", False, ["xdg-open", "{path}"]),
])
def test_reveal_uses_the_platform_file_manager(tmp_path, monkeypatch, platform, select, expected):
    calls = []
    monkeypatch.setattr(studio.sys, "platform", platform)
    monkeypatch.setattr(studio.subprocess, "run", lambda cmd, **_kw: calls.append(cmd))
    target = tmp_path / "take.wav"
    studio.show_in_file_manager(target, select)
    assert calls == [[part.format(path=target, parent=tmp_path) for part in expected]]


# --- reel actions and jobs ---------------------------------------------------


def write_take(folder, name, meta=None, frames=800):
    folder.mkdir(parents=True, exist_ok=True)
    sf.write(folder / name, np.zeros(frames, dtype=np.float32), 8000)
    if meta is not None:
        import json
        (folder / f"{name}.json").write_text(json.dumps(meta), encoding="utf-8")
    return folder / name


def test_rename_and_star_write_the_sidecar(desk):
    write_take(studio.OUTPUT_DIR, "door.wav", {"kind": "generate", "seed": 3})
    response = desk.post("/api/clips/door.wav", json={"title": "  Hall door ", "starred": True})
    assert response.status_code == 200
    clip = desk.get("/api/library").json()["clips"][0]
    assert clip["meta"]["title"] == "Hall door" and clip["meta"]["starred"] is True
    assert clip["meta"]["seed"] == 3
    desk.post("/api/clips/door.wav", json={"title": ""})
    assert desk.get("/api/library").json()["clips"][0]["meta"]["title"] is None


def test_trash_and_put_back(desk, tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    monkeypatch.setattr(studio, "_trash_dir", lambda: bin_dir)
    write_take(studio.OUTPUT_DIR, "a.wav", {"title": "A"})
    write_take(studio.OUTPUT_DIR, "b.wav")
    (bin_dir / "a.wav").write_bytes(b"older")  # a file of the same name already in the trash
    token = desk.post("/api/trash", json={"names": ["a.wav", "b.wav"]}).json()["token"]
    assert desk.get("/api/library").json()["clips"] == []
    assert (bin_dir / "a 2.wav").is_file() and (bin_dir / "a 2.wav.json").is_file()
    assert (bin_dir / "a.wav").read_bytes() == b"older"
    assert desk.post("/api/restore", json={"token": token}).json()["count"] == 2
    names = sorted(clip["name"] for clip in desk.get("/api/library").json()["clips"])
    assert names == ["a.wav", "b.wav"]
    assert (studio.OUTPUT_DIR / "a.wav.json").is_file()
    assert desk.post("/api/restore", json={"token": token}).status_code == 404
    assert desk.post("/api/trash", json={"names": ["../x.wav"]}).status_code == 404


def test_remix_recipe_comes_from_the_generated_take():
    gen = {"kind": "generate", "audio_type": "sfx", "prompt": "", "seed": 9, "bpm": None,
           "sound_fields": {"source": "door"}, "seconds": 3.0, "cfg": 1.0, "steps": 8}
    assert studio.remix_recipe(gen)["seed"] == 9
    assert studio.remix_recipe({"kind": "process", "source": gen})["sound_fields"] == {"source": "door"}
    assert studio.remix_recipe({"kind": "edit:inpaint"}) is None
    assert studio.remix_recipe({"kind": "process", "source": None}) is None


def test_prompt_preview_matches_what_the_model_reads(desk):
    body = {"audio_type": "sfx", "sound_source": "glass bottle", "sound_space": "concrete floor",
            "duration_seconds": 2}
    preview = desk.post("/api/prompt", json=body).json()
    assert preview["prompt_used"] == "TrackType: SFX, glass bottle, concrete floor."
    assert preview["seconds"] == 2 and preview["words"] == 4
    music = desk.post("/api/prompt", json={"audio_type": "music", "prompt": "Jazz trio", "bpm": 90}).json()
    assert music["prompt_used"].endswith("Jazz trio. BPM: 90.") and music["seconds"] == 60
    assert desk.post("/api/prompt", json={"audio_type": "music"}).status_code == 400


def test_a_stopped_job_keeps_the_takes_that_finished(desk, fake, monkeypatch):
    gate = threading.Event()
    original = fake._generate

    def slow(seeds, req):
        gate.wait(5)
        return original(seeds, req)

    monkeypatch.setattr(fake, "_generate", slow)
    started = desk.post("/api/generate", json={"audio_type": "music", "prompt": "pad",
                                               "duration_seconds": 1, "variations": 3, "seed": 5})
    job_id = started.json()["id"]
    deadline = time.monotonic() + 5
    while desk.get(f"/api/jobs/{job_id}").json().get("total") != 3:
        assert time.monotonic() < deadline
        time.sleep(0.01)
    stopping = desk.post(f"/api/jobs/{job_id}/stop").json()
    assert stopping["stopping"] is True
    gate.set()
    job = wait_for_job(desk, job_id)
    assert job["status"] == "done", job
    assert [c["seed"] for c in job["result"]["candidates"]] == [5]
    assert job["done"] == 1 and job["total"] == 3


def test_a_job_stopped_before_any_take_reports_it(desk, fake, monkeypatch):
    from audio_studio_mcp.backends import JobControl

    control = JobControl()
    control.cancel.set()
    from audio_studio_mcp import server
    token = server.job_control.set(control)
    try:
        with pytest.raises(Exception, match="Stopped before the first take"):
            asyncio.run(server.generate_audio(prompt="x", duration_seconds=1))
    finally:
        server.job_control.reset(token)
    assert fake.requests == []


def test_takes_from_one_request_share_a_batch(desk, fake):
    started = desk.post("/api/generate", json={"audio_type": "music", "prompt": "pad",
                                               "duration_seconds": 1, "variations": 2})
    assert wait_for_job(desk, started.json()["id"])["status"] == "done"
    clips = desk.get("/api/library").json()["clips"]
    assert len(clips) == 2
    assert clips[0]["meta"]["batch"] and clips[0]["meta"]["batch"] == clips[1]["meta"]["batch"]
    assert sorted(c["meta"]["candidate"] for c in clips) == [1, 2]
    assert clips[0]["remix"]["prompt"] == "pad"


def test_status_reports_ffmpeg(desk, monkeypatch):
    from audio_studio_mcp import post
    monkeypatch.setattr(post, "_ffmpeg_bin", lambda: None)
    assert desk.get("/api/status").json()["ffmpeg"] is False
