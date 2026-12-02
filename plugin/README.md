# Audio Studio plugin for Claude Code

Make BGM, sound effects and songs from Claude. The models (Stable Audio 3, and ACE-Step for songs) run on your own Mac, so nothing is uploaded and there is no per-generation cost.

The plugin holds no models itself. It adds:

- the **audio-studio** MCP server (`generate_audio`, `edit_audio`, `process_audio`, `generate_song`, `unload_models`), started from your local install
- `/audio-studio:setup`, which installs, updates or repairs that local install
- `/audio-studio:desk`, which opens the studio desk in your browser
- a check at the start of each session, so Claude offers setup instead of failing when nothing is installed yet

## Requirements

- An Apple Silicon Mac (M1 or later), 16 GB of RAM recommended
- About 8 GB of free disk for the default model
- `git` and, for trimming, loudness and export, `ffmpeg` (`brew install ffmpeg`)

Windows isn't supported by the plugin yet. Use the manual install in the [main README](../README.md#windows-nvidia-gpu).

## Install

```bash
claude plugin marketplace add xuanjia-liu/audio-studio
claude plugin install audio-studio@audio-studio-mcp
```

Then run `/audio-studio:setup` in Claude Code. It clones the repo into `~/audio-studio-mcp`, runs `install.sh` (the first run downloads about 6 GB), and tells you when to reconnect the server.

## Settings

Set these in the `env` block of `~/.claude/settings.json`, then restart Claude Code:

| Variable | Default | Meaning |
|---|---|---|
| `AUDIO_STUDIO_HOME` | `~/audio-studio-mcp` | The install the plugin starts. Use an absolute path to reuse an install you already have. |
| `AUDIO_STUDIO_REPO` | `https://github.com/xuanjia-liu/audio-studio.git` | The repo `/audio-studio:setup` clones. |

The server's own settings (output folder, idle unload, model) are in the [main README](../README.md#%EF%B8%8F-configuration).

## Uninstall

```bash
claude plugin uninstall audio-studio@audio-studio-mcp
```

This leaves `~/audio-studio-mcp` (code, environment and your generated audio) and the model weights in `~/.cache/huggingface` in place. Delete them yourself if you no longer need them.
