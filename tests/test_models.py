"""Model packs: download with progress and resume, cancel, delete, and the desk endpoints. No network."""
from __future__ import annotations

import io
import os
import time
import urllib.error

import pytest
from starlette.testclient import TestClient

from audio_studio_mcp import models, studio


class FakeResponse(io.BytesIO):
    def __init__(self, data: bytes, status: int = 200):
        super().__init__(data)
        self.status = status


@pytest.fixture
def hub(tmp_path, monkeypatch):
    """A fake Hugging Face: every file is `size` bytes of its name's first letter."""
    sa3 = tmp_path / "sa3" / "optimized" / "mlx"
    (sa3 / "models" / "mlx").mkdir(parents=True)
    monkeypatch.setenv("AUDIO_STUDIO_SA3_DIR", str(tmp_path / "sa3"))
    monkeypatch.setenv("AUDIO_STUDIO_ACE_DIR", str(tmp_path / "ace"))
    sizes = {name: 1000 + i for i, name in enumerate(models.SA3_SIZES)}
    served = dict(sizes)   # what the fake server sends, apart from the estimates
    monkeypatch.setattr(models, "SA3_SIZES", sizes)
    monkeypatch.setattr(models, "_sa3_managed", lambda: True)
    monkeypatch.setattr(models, "CHUNK", 64)
    requests = []

    def fake_open(url, timeout=60, start=0):
        requests.append((url, start))
        name = url.rsplit("/", 1)[-1]
        data = bytes([ord(name[0])]) * served.get(name, 10)
        if start >= len(data):
            raise urllib.error.HTTPError(url, 416, "range", None, None)
        return FakeResponse(data[start:], 206 if start else 200)

    monkeypatch.setattr(models, "_open", fake_open)
    monkeypatch.setattr(models, "_job", None)

    def no_listing(repo, folder=""):
        raise OSError("offline")

    monkeypatch.setattr(models, "hf_listing", no_listing)
    return {"dir": sa3 / "models" / "mlx", "sizes": sizes, "requests": requests}


def wait(job, seconds=10):
    deadline = time.time() + seconds
    while job.view()["running"]:
        assert time.time() < deadline, job.view()
        time.sleep(0.01)
    return job.view()


def test_download_reports_progress_and_installs(hub):
    assert not models.PACKS["sm-sfx"].installed()
    before = {p["id"]: p for p in models.status()}["sm-sfx"]
    assert before["download_bytes"] == sum(hub["sizes"][n] for n in (
        "dit_sm-sfx_f16.npz", "same_s_decoder_f32.npz", "same_s_encoder_f32.npz", "t5gemma_f16.npz"))
    view = wait(models.start_download("sm-sfx"))
    assert view["phase"] == "done" and view["done"] == view["total"] == before["download_bytes"]
    assert models.PACKS["sm-sfx"].installed()
    assert (hub["dir"] / "dit_sm-sfx_f16.npz").read_bytes() == b"d" * hub["sizes"]["dit_sm-sfx_f16.npz"]
    assert not list(hub["dir"].glob("*.part"))
    # sm-music shares the codec and text encoder, so only its own DiT is left to fetch.
    music = {p["id"]: p for p in models.status()}["sm-music"]
    assert music["download_bytes"] == hub["sizes"]["dit_sm-music_f16.npz"]


def test_a_partial_file_resumes(hub):
    part = hub["dir"] / "t5gemma_f16.npz.part"
    part.write_bytes(b"t" * 500)
    wait(models.start_download("sm-music"))
    assert ("https://huggingface.co/stabilityai/stable-audio-3-optimized/resolve/main/MLX/t5gemma_f16.npz",
            500) in hub["requests"]
    assert (hub["dir"] / "t5gemma_f16.npz").stat().st_size == hub["sizes"]["t5gemma_f16.npz"]


def test_cancel_keeps_the_partial_file(hub, monkeypatch):
    real_open = models._open

    def slow_open(url, timeout=60, start=0):
        response = real_open(url, timeout, start)
        original = response.read

        def read(n=-1):
            time.sleep(0.005)
            return original(n)

        response.read = read
        return response

    monkeypatch.setattr(models, "_open", slow_open)
    job = models.start_download("medium")
    while job.view()["done"] < 100:
        time.sleep(0.005)
    models.cancel("medium")
    view = wait(job)
    assert view["phase"] == "cancelled"
    assert list(hub["dir"].glob("*.part"))
    assert not models.PACKS["medium"].installed()


def test_one_download_at_a_time(hub, monkeypatch):
    monkeypatch.setattr(models, "_job", models.Job("medium", phase="download"))
    with pytest.raises(RuntimeError, match="still downloading"):
        models.start_download("sm-sfx")


def test_delete_keeps_files_another_model_needs(hub):
    wait(models.start_download("sm-sfx"))
    wait(models.start_download("sm-music"))
    freed = models.delete("sm-sfx")
    assert freed == hub["sizes"]["dit_sm-sfx_f16.npz"]
    assert models.PACKS["sm-music"].installed() and not models.PACKS["sm-sfx"].installed()
    assert (hub["dir"] / "t5gemma_f16.npz").exists()
    models.delete("sm-music")
    assert not (hub["dir"] / "t5gemma_f16.npz").exists()


def test_delete_frees_the_hugging_face_cache_blob(hub, tmp_path):
    cache = tmp_path / "hf" / "huggingface" / "hub" / "models--x"
    blob = cache / "blobs" / "abc"
    snap = cache / "snapshots" / "rev" / "MLX" / "dit_medium_f16.npz"
    blob.parent.mkdir(parents=True)
    snap.parent.mkdir(parents=True)
    blob.write_bytes(b"w" * 300)
    os.symlink(os.path.relpath(blob, snap.parent), snap)
    os.symlink(snap, hub["dir"] / "dit_medium_f16.npz")
    assert models._remove(hub["dir"] / "dit_medium_f16.npz") == 300
    assert not blob.exists() and not snap.is_symlink()
    assert not (hub["dir"] / "dit_medium_f16.npz").is_symlink()


def test_ace_step_is_judged_by_its_weights(hub, tmp_path, monkeypatch):
    assert not models.PACKS["ace-step"].installed()
    python = models.ace_python()
    python.parent.mkdir(parents=True)
    python.write_text("")
    for item in models._ace_key_files():
        item.dest.parent.mkdir(parents=True, exist_ok=True)
        item.dest.write_bytes(b"x")
    assert models.PACKS["ace-step"].installed()


def _touch(*items):
    for item in items:
        item.dest.parent.mkdir(parents=True, exist_ok=True)
        item.dest.write_bytes(b"x")


def _ace_runtime():
    python = models.ace_python()
    python.parent.mkdir(parents=True, exist_ok=True)
    python.write_text("")
    _touch(*models._ace_core_key_files())


def test_ace_step_needs_a_planner_and_a_renderer(hub):
    _ace_runtime()
    assert not models.PACKS["ace-step"].installed()
    _touch(models._part_key_file("ace-planner-fast"))
    assert not models.PACKS["ace-step"].installed()
    _touch(models._part_key_file("ace-renderer-xl"))
    assert models.PACKS["ace-step"].installed()
    assert models.chosen("planner") == "ace-planner-fast" and models.chosen("renderer") == "ace-renderer-xl"


def test_a_fresh_ace_step_download_brings_the_default_parts(hub):
    fresh = {item.dest for item in models.PACKS["ace-step"].files()}
    assert models._part_key_file("ace-planner").dest in fresh
    assert models._part_key_file("ace-renderer").dest in fresh
    assert models._part_key_file("ace-planner-fast").dest not in fresh
    _touch(models._part_key_file("ace-planner-fast"))
    after = {item.dest for item in models.PACKS["ace-step"].files()}
    assert models._part_key_file("ace-planner").dest not in after, "a planner is already there"
    assert models._part_key_file("ace-renderer").dest in after


def test_the_choice_is_remembered_and_shown(hub):
    _ace_runtime()
    with pytest.raises(ValueError):
        models.choose("medium")
    with pytest.raises(RuntimeError, match="not downloaded"):
        models.choose("ace-planner-fast")
    _touch(*(models._part_key_file(pid) for pid in ("ace-planner", "ace-planner-fast", "ace-renderer")))
    assert models.chosen("planner") == "ace-planner", "the 1.7B planner is the default"
    models.choose("ace-planner-fast")
    assert models.chosen("planner") == "ace-planner-fast"
    in_use = {p["id"] for p in models.status() if p["in_use"]}
    assert in_use == {"ace-planner-fast", "ace-renderer"}


def test_the_last_planner_or_renderer_stays(hub):
    _ace_runtime()
    _touch(*(models._part_key_file(pid) for pid in ("ace-planner", "ace-renderer")))
    with pytest.raises(RuntimeError, match="Songs need a planner"):
        models.delete("ace-planner")
    with pytest.raises(RuntimeError, match="Songs need a renderer"):
        models.delete("ace-renderer")
    _touch(models._part_key_file("ace-planner-fast"))
    models.choose("ace-planner")
    models.delete("ace-planner")
    assert not (models.ace_checkpoints() / "acestep-5Hz-lm-1.7B").exists()
    assert models.chosen("planner") == "ace-planner-fast", "falls back to the planner that is left"


def test_parts_wait_for_ace_step(hub):
    view = wait(models.start_download("ace-renderer-xl"))
    assert view["phase"] == "error" and "ACE-Step 1.5 first" in view["error"]


# ── desk endpoints ───────────────────────────────────────────────────────────
@pytest.fixture
def desk(fake, hub, tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(studio, "_busy", False)
    monkeypatch.setattr(studio, "_jobs", {})
    monkeypatch.setattr(studio, "_port", None)
    monkeypatch.setattr(models, "_ace_files", models._ace_key_files)
    fake.default_model = "medium"
    with TestClient(studio.app, base_url="http://127.0.0.1") as client:
        yield client


def test_models_endpoint_downloads_and_deletes(desk, hub):
    packs = {p["id"]: p for p in desk.get("/api/models").json()["packs"]}
    assert set(packs) == {"medium", "sm-music", "sm-sfx", "ace-step", "ace-planner", "ace-planner-fast",
                          "ace-renderer", "ace-renderer-xl"}
    assert packs["medium"]["required"] and not packs["medium"]["installed"]
    started = desk.post("/api/models/sm-sfx/download").json()
    assert started["job"]["pack"] == "sm-sfx"
    wait(models.current_job())
    assert {p["id"]: p for p in desk.get("/api/models").json()["packs"]}["sm-sfx"]["installed"]
    gone = desk.post("/api/models/sm-sfx/delete").json()
    assert gone["freed"] > 0
    assert desk.post("/api/models/nope/download").status_code == 404


def test_generating_needs_the_model_on_disk(desk, hub):
    response = desk.post("/api/generate", json={"audio_type": "music", "prompt": "a pad"})
    assert response.status_code == 409 and "Settings > Models" in response.json()["error"]
    wait(models.start_download("medium"))
    assert desk.post("/api/generate", json={"audio_type": "music", "prompt": "a pad",
                                            "duration_seconds": 1}).status_code == 200


def test_the_desk_picks_a_part(desk, hub):
    assert desk.post("/api/models/medium/use").status_code == 404
    assert desk.post("/api/models/ace-renderer-xl/use").status_code == 409
    _ace_runtime()
    _touch(*(models._part_key_file(pid) for pid in ("ace-planner", "ace-renderer", "ace-renderer-xl")))
    packs = {p["id"]: p for p in desk.post("/api/models/ace-renderer-xl/use").json()["packs"]}
    assert packs["ace-renderer-xl"]["in_use"] and not packs["ace-renderer"]["in_use"]
    assert packs["ace-renderer-xl"]["part"] == "renderer"


def test_a_song_needs_ace_step(desk):
    response = desk.post("/api/song", json={"prompt": "indie pop", "lyrics": "la la"})
    assert response.status_code == 409 and "ACE-Step" in response.json()["error"]
    assert desk.post("/api/song", json={"prompt": ""}).status_code == 400


def test_the_server_length_decides_completeness(hub, monkeypatch):
    """An estimated size that is off by a little must not fail a complete download."""
    real_open = models._open

    def with_length(url, timeout=60, start=0):
        response = real_open(url, timeout, start)
        response.headers = {"Content-Length": str(len(response.getvalue()))}
        return response

    monkeypatch.setattr(models, "_open", with_length)
    real = hub["sizes"]["dit_sm-sfx_f16.npz"]
    monkeypatch.setitem(models.SA3_SIZES, "dit_sm-sfx_f16.npz", real - 7)   # a slightly wrong estimate
    view = wait(models.start_download("sm-sfx"))
    assert view["phase"] == "done", view
    assert (hub["dir"] / "dit_sm-sfx_f16.npz").stat().st_size == real
