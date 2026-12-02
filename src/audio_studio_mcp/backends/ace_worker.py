"""ACE-Step 1.5 song worker. Runs with ACE-Step's own Python, never imported by the studio.

The studio starts it as a long-lived subprocess so the PyTorch/MPS runtime of
ACE-Step and the MLX runtime of Stable Audio stay in separate processes.

Protocol: one JSON object per line.
  in : {"id": "…", "cmd": "generate", "caption": "…", "lyrics": "…", "instrumental": false,
        "vocal_language": "en", "bpm": null, "duration": 60, "seeds": [1, 2], "out_dir": "/tmp/x"}
       {"id": "…", "cmd": "write", "idea": "a Christmas pop song", "vocal_language": "en"}
       {"cmd": "quit"}
  out: {"event": "ready"}
       {"id": "…", "event": "progress", "value": 0.4, "desc": "Decoding audio..."}
       {"id": "…", "event": "result", "audios": [{"path": "…", "sample_rate": 48000, "seed": 1, "meta": {…}}]}
       {"id": "…", "event": "lyrics", "caption": "…", "lyrics": "…", "bpm": 96, "duration": 120, …}
       {"id": "…", "event": "error", "message": "…"}
Everything ACE-Step prints goes to stderr; stdout carries only the protocol.
"""
from __future__ import annotations

import json
import os
import platform
import sys
import traceback
from pathlib import Path

# Keep stdout for the protocol: library prints (Python and C level) go to stderr.
_proto = os.fdopen(os.dup(1), "w", buffering=1, encoding="utf-8")
os.dup2(2, 1)
sys.stdout = sys.stderr

ROOT = Path(sys.argv[1]).resolve()          # the ACE-Step checkout
CHECKPOINTS = ROOT / "checkpoints"
LM = sys.argv[2] if len(sys.argv) > 2 else "acestep-5Hz-lm-1.7B"   # the song planner's folder
DIT = sys.argv[3] if len(sys.argv) > 3 else "acestep-v15-turbo"     # the renderer's folder


def send(**message) -> None:
    _proto.write(json.dumps(message, ensure_ascii=False) + "\n")
    _proto.flush()


def load():
    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)
    import acestep.model_downloader as downloads
    # The studio installs the planner and renderer of the user's choice, so the
    # main-model check must not ask for the 1.7B planner or turbo it ships with.
    downloads.MAIN_MODEL_COMPONENTS[:] = [DIT, "vae", "Qwen3-Embedding-0.6B"]
    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler

    dit = AceStepHandler()
    message, ok = dit.initialize_service(project_root=str(ROOT), config_path=DIT, device="auto")
    if not ok:
        raise RuntimeError(f"ACE-Step could not load: {message}")
    llm = LLMHandler()
    apple = platform.system() == "Darwin" and platform.machine() == "arm64"
    message, ok = llm.initialize(checkpoint_dir=str(CHECKPOINTS), lm_model_path=LM,
                                 backend="mlx" if apple else "pt", device="auto")
    if not ok:
        print(f"[ace-worker] planner not loaded, songs use the DiT only: {message}", file=sys.stderr)
        llm = None
    return dit, llm


def generate(dit, llm, request: dict) -> list[dict]:
    import soundfile as sf
    from acestep.inference import GenerationConfig, GenerationParams, generate_music

    rid = request.get("id")
    lyrics = (request.get("lyrics") or "").strip()
    instrumental = bool(request.get("instrumental")) or not lyrics
    params = GenerationParams(
        caption=(request.get("caption") or "").strip(),
        lyrics=lyrics if not instrumental else "[Instrumental]",
        instrumental=instrumental,
        vocal_language=request.get("vocal_language") or "unknown",
        bpm=request.get("bpm") or None,
        duration=float(request.get("duration") or -1),
        inference_steps=8,
        shift=3.0,                  # recommended for the turbo model
        thinking=llm is not None,
    )
    for key in ("use_cot_caption", "use_cot_language"):   # optional planner switches
        if key in request:
            setattr(params, key, bool(request[key]))
    seeds = [int(s) for s in request.get("seeds") or [-1]]
    config = GenerationConfig(batch_size=len(seeds), use_random_seed=False, seeds=seeds, audio_format="wav")

    def progress(value, desc=None, **_kw):
        try:
            send(id=rid, event="progress", value=float(value), desc=desc or "")
        except (TypeError, ValueError):
            pass

    result = generate_music(dit, llm, params, config, save_dir=None, progress=progress)
    if not result.success:
        raise RuntimeError(result.error or result.status_message or "ACE-Step did not return audio")
    out_dir = Path(request["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    audios = []
    for index, item in enumerate(result.audios):
        tensor = item["tensor"]
        data = tensor.detach().float().cpu().numpy() if hasattr(tensor, "detach") else tensor
        path = out_dir / f"song_{index}.wav"
        sf.write(str(path), data.T, int(item.get("sample_rate") or 48000), subtype="FLOAT")
        used = item.get("params") or {}
        meta = {key: used.get(key) for key in ("bpm", "keyscale", "timesignature", "vocal_language",
                                               "cot_bpm", "cot_keyscale", "cot_duration",
                                               "cot_vocal_language", "cot_caption")
                if used.get(key) not in (None, "", "unknown")}
        audios.append({"path": str(path), "sample_rate": int(item.get("sample_rate") or 48000),
                       "seed": int(used.get("seed", seeds[min(index, len(seeds) - 1)])), "meta": meta})
    return audios


def write(llm, request: dict) -> dict:
    """Caption, lyrics and metadata from a plain idea, by ACE-Step's planner ("simple mode")."""
    if llm is None:
        raise RuntimeError("Writing lyrics needs ACE-Step's planner, which did not load.")
    from acestep.inference import create_sample

    language = request.get("vocal_language") or None
    result = create_sample(llm, query=(request.get("idea") or "").strip(), instrumental=False,
                           vocal_language=None if language == "unknown" else language)
    if not result.success:
        raise RuntimeError(result.error or result.status_message or "ACE-Step wrote nothing")
    return {"caption": result.caption, "lyrics": result.lyrics, "bpm": result.bpm,
            "duration": result.duration, "keyscale": result.keyscale, "language": result.language}


def main() -> None:
    try:
        dit, llm = load()
    except Exception as exc:  # noqa: BLE001 - reported to the studio
        traceback.print_exc()
        send(event="fatal", message=f"{type(exc).__name__}: {exc}")
        return
    send(event="ready", planner=llm is not None)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except ValueError:
            continue
        if request.get("cmd") == "quit":
            break
        if request.get("cmd") not in ("generate", "write"):
            continue
        try:
            if request["cmd"] == "write":
                send(id=request.get("id"), event="lyrics", **write(llm, request))
                continue
            send(id=request.get("id"), event="result", audios=generate(dit, llm, request))
        except Exception as exc:  # noqa: BLE001 - one failed song keeps the worker alive
            traceback.print_exc()
            send(id=request.get("id"), event="error", message=f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
