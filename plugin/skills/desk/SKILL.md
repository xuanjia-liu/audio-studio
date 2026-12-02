---
name: desk
description: Open the Audio Studio desk, a studio in the browser for generating, auditioning, editing and exporting takes without the chat. Use when the user asks to open the studio, the desk or the Audio Studio app.
---

# Open the studio desk

`DIR="${AUDIO_STUDIO_HOME:-$HOME/audio-studio-mcp}"`. If `$DIR/.venv/bin/audio-studio-mcp` doesn't exist, run the audio-studio:setup skill first.

Start the desk in the background:

```bash
"$DIR/.venv/bin/audio-studio-mcp" --ui
```

It opens http://127.0.0.1:8787/ in the default browser. If that port is busy, pass another one, for example `--ui 8790`. The desk writes to the same `outputs/` folder as the chat tools. Tell the user the address, and that stopping the background task closes the desk.

The desk and the chat tools each load their own copy of the model, so on a 16 GB Mac avoid generating in both at the same time.

On macOS 14 or later with the Xcode Command Line Tools, the user can also build a native app that wraps the desk: `"$DIR/macos/build-app.sh"`, then `open "$DIR/Audio Studio.app"`.
