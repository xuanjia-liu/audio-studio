"""Importing audio and the prompt library on the studio desk. No model, no network."""
from __future__ import annotations

import json
import shutil

import numpy as np
import pytest
import soundfile as sf
from starlette.testclient import TestClient

from audio_studio_mcp import studio


@pytest.fixture
def desk(fake, tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(studio, "_busy", False)
    monkeypatch.setattr(studio, "_jobs", {})
    monkeypatch.setattr(studio, "_port", None)
    monkeypatch.setenv("AUDIO_STUDIO_LIBRARY", str(tmp_path / "lib" / "prompts.json"))
    with TestClient(studio.app, base_url="http://127.0.0.1") as client:
        yield client


def wav_bytes(tmp_path, name="in.wav", frames=8000, rate=8000, fmt="WAV"):
    path = tmp_path / name
    sf.write(path, np.full((frames, 2), 0.1, dtype=np.float32), rate, format=fmt)
    return path.read_bytes()


# ── import ───────────────────────────────────────────────────────────────────
def test_a_wav_is_imported_as_is(desk, tmp_path):
    data = wav_bytes(tmp_path)
    response = desk.post("/api/import?name=My%20Door.wav", content=data,
                         headers={"Content-Type": "application/octet-stream"})
    assert response.status_code == 200, response.text
    name = response.json()["name"]
    assert name == "My_Door.wav"
    assert (studio.OUTPUT_DIR / name).read_bytes() == data
    clip = desk.get("/api/library").json()["clips"][0]
    assert clip["meta"]["kind"] == "import" and clip["meta"]["title"] == "My Door"
    assert clip["meta"]["original_name"] == "My Door.wav" and clip["seconds"] == 1.0
    assert not list(studio.OUTPUT_DIR.glob(".incoming-*"))


def test_other_formats_become_wav(desk, tmp_path):
    data = wav_bytes(tmp_path, "in.aiff", fmt="AIFF")
    response = desk.post("/api/import?name=take.aiff", content=data)
    assert response.status_code == 200, response.text
    name = response.json()["name"]
    assert name == "take.wav" and sf.info(str(studio.OUTPUT_DIR / name)).subtype == "PCM_24"


def test_a_file_that_is_not_audio_is_refused(desk, monkeypatch):
    from audio_studio_mcp import post
    monkeypatch.setattr(post, "_ffmpeg_bin", lambda: shutil.which("ffmpeg"))
    response = desk.post("/api/import?name=notes.txt", content=b"just some words, not audio")
    assert response.status_code in (400, 500) and "error" in response.json()
    assert not [p for p in studio.OUTPUT_DIR.iterdir() if not p.name.startswith(".")]
    assert desk.post("/api/import?name=empty.wav", content=b"").status_code == 400


def test_a_path_in_the_name_is_ignored(desk, tmp_path):
    data = wav_bytes(tmp_path)
    name = desk.post("/api/import?name=..%2F..%2Fescape.wav", content=data).json()["name"]
    assert name == "escape.wav" and (studio.OUTPUT_DIR / "escape.wav").is_file()


# ── prompt library ───────────────────────────────────────────────────────────
def test_save_list_edit_and_delete(desk):
    assert desk.get("/api/prompts").json()["prompts"] == []
    saved = desk.post("/api/prompts", json={
        "audio_type": "sfx", "prompt": "", "sound_fields": {"source": "old door", "space": "stone hall"},
        "seconds": 3, "seed": 42, "tags": "Door, foley, door", "steps": 999}).json()["prompt"]
    assert saved["title"] == "old door, stone hall"
    assert saved["tags"] == ["door", "foley"] and saved["seed"] == 42 and saved["steps"] is None
    edited = desk.post("/api/prompts", json={**saved, "title": "Hall door", "tags": ["door"]}).json()["prompt"]
    assert edited["id"] == saved["id"] and edited["title"] == "Hall door"
    listed = desk.get("/api/prompts").json()["prompts"]
    assert [p["title"] for p in listed] == ["Hall door"]
    used = desk.post(f"/api/prompts/{saved['id']}/used").json()["prompt"]
    assert used["uses"] == 1 and used["used"]
    assert desk.post(f"/api/prompts/{saved['id']}/delete").status_code == 200
    assert desk.get("/api/prompts").json()["prompts"] == []
    assert desk.post(f"/api/prompts/{saved['id']}/delete").status_code == 404


def test_an_empty_prompt_is_refused(desk):
    assert desk.post("/api/prompts", json={"audio_type": "music", "prompt": "  "}).status_code == 400


def test_export_and_import_merge_without_duplicates(desk, tmp_path, monkeypatch):
    desk.post("/api/prompts", json={"audio_type": "music", "prompt": "Lo-fi beat", "bpm": 82})
    exported = desk.get("/api/prompts/export")
    assert exported.headers["content-disposition"].startswith("attachment")
    data = exported.json()
    assert data["version"] == 1 and len(data["prompts"]) == 1
    # A second machine: empty library, import twice.
    monkeypatch.setenv("AUDIO_STUDIO_LIBRARY", str(tmp_path / "other" / "prompts.json"))
    assert desk.post("/api/prompts/import", json=data).json()["added"] == 1
    assert desk.post("/api/prompts/import", json=data).json()["added"] == 0
    copy = {**data["prompts"][0], "id": "different"}
    assert desk.post("/api/prompts/import", json={"prompts": [copy]}).json()["added"] == 0, "same prompt"
    assert desk.post("/api/prompts/import", json={"nope": 1}).status_code == 400
    stored = json.loads((tmp_path / "other" / "prompts.json").read_text(encoding="utf-8"))
    assert stored["prompts"][0]["bpm"] == 82


def test_status_lists_models(desk, fake, monkeypatch):
    monkeypatch.setattr(fake, "model_names", lambda: ("medium", "sm-sfx"))
    monkeypatch.setattr(fake, "model_info", lambda m: ({"medium": "medium + same-l"}.get(m, "sm-sfx + same-s"),
                                                      380.0 if m == "medium" else 120.0))
    monkeypatch.setattr(fake, "downloaded", lambda m: m == "medium")
    models = desk.get("/api/status").json()["models"]
    assert models == [
        {"name": "medium", "label": "medium + same-l", "max_seconds": 380.0, "downloaded": True},
        {"name": "sm-sfx", "label": "sm-sfx + same-s", "max_seconds": 120.0, "downloaded": False},
    ]
