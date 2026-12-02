---
name: setup
description: Install, update or repair the local Audio Studio engine (Stable Audio 3 on an Apple Silicon Mac) that this plugin's audio-studio MCP server runs. Use when the audio-studio server failed to connect or its tools are missing, when a session note says the engine isn't installed, or when the user asks to install, update or fix Audio Studio.
---

# Set up Audio Studio

The plugin only holds a launcher. The engine is a checkout of the audio-studio-mcp repo in `$AUDIO_STUDIO_HOME` (default `~/audio-studio-mcp`) with its own `.venv`, the Stable Audio 3 runtime in `vendor/`, and the generated audio in `outputs/`. Model weights go to the Hugging Face cache (`~/.cache/huggingface`).

Work through the steps in order and tell the user what you are doing as you go.

## 1. Check the machine

Run `uname -sm`, `sysctl -n hw.memsize`, `df -h ~` and `command -v git uv ffmpeg`.

- Supported: macOS on Apple Silicon (`Darwin arm64`). 16 GB of RAM is recommended. The default model needs about 8 GB of free disk; the fast draft models add 2.6 GB, and songs (ACE-Step, downloaded later from the desk) about 11 GB more.
- `Darwin x86_64` on an Apple Silicon Mac means the shell runs under Rosetta: run the installer as `arch -arm64 ./install.sh`.
- Intel Mac or Linux: stop and say the engine needs an Apple Silicon Mac (or Windows with an NVIDIA GPU).
- Windows: this plugin's launcher isn't tested there. Point the user to the Windows section of the repo README (`install.ps1`, a Hugging Face login, then `claude mcp add`), and suggest disabling this plugin so a failed server doesn't show up in every session.
- No `git`: ask the user to run `xcode-select --install`, and stop until it's done.
- No `uv`: the installer can install it with the official script, but ask the user before you pass `-y` to allow that. They can also run `brew install uv`.
- No `ffmpeg`: generation works without it, but trimming, loudness and export need it. Suggest `brew install ffmpeg`, and install it only on a yes.

## 2. Get or update the code

```bash
DIR="${AUDIO_STUDIO_HOME:-$HOME/audio-studio-mcp}"
REPO="${AUDIO_STUDIO_REPO:-https://github.com/xuanjia-liu/audio-studio.git}"
```

- `DIR` doesn't exist: `git clone "$REPO" "$DIR"`. "Repository not found" or a password prompt means the user doesn't have access to the repo yet: tell them to ask whoever shared the plugin, and stop.
- `DIR` is an audio-studio-mcp checkout (its `pyproject.toml` has `name = "audio-studio-mcp"`): `git -C "$DIR" pull --ff-only`. If the checkout has local changes or the pull isn't a fast-forward, leave it as it is and say so.
- `DIR` exists but is anything else: stop and ask the user where to install (see the last section).

## 3. Run the installer

`cd "$DIR" && ./install.sh`, adding `-y` only if the user agreed to install uv, and `--model all` if they want the fast draft models too. The first run downloads about 6 GB: run it in the background and tell the user it will take a while. Running it again on an existing install is quick and safe; it is also how an update is applied.

If it fails, show the user the error lines and stop. Ignore the `claude mcp add` command it prints at the end: the plugin already registers the server.

## 4. Connect

- If `claude mcp get audio-studio` shows a server the user registered by hand earlier, Claude now has two copies of every tool. Offer to remove the manual one with `claude mcp remove audio-studio -s <its scope>`, and do it only on a yes.
- Tell the user to run `/mcp` and reconnect the plugin's audio-studio server, or to start a new session.
- To check it end to end, `"$DIR/.venv/bin/python" "$DIR/scripts/smoke_test.py"` runs every tool once in a temporary folder (about 30 seconds once the weights are downloaded).

## Use an existing install or another folder

Set `AUDIO_STUDIO_HOME` to the absolute path of an audio-studio-mcp folder in the `env` block of `~/.claude/settings.json`, then restart Claude Code. Set `AUDIO_STUDIO_REPO` the same way to install from another fork.
