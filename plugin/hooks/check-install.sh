#!/bin/sh
# SessionStart: when the engine isn't installed, tell Claude so it offers setup
# instead of failing on the first request. Prints nothing once it is installed.
home="${AUDIO_STUDIO_HOME:-$HOME/audio-studio-mcp}"
for bin in "$home/.venv/bin/audio-studio-mcp" "$home/.venv/Scripts/audio-studio-mcp.exe"; do
    if [ -x "$bin" ]; then
        exit 0
    fi
done
echo "The audio-studio plugin is enabled, but its local engine isn't installed (nothing in $home), so its MCP server can't start. If the user asks for music, BGM, sound effects or songs, offer to run the audio-studio:setup skill first. It downloads about 6 GB."
