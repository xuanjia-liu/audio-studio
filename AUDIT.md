# Audio Studio MCP: audit and ideas (2026-10-20)

Scope: the fork at this checkout (`main`, plus the uncommitted MP3 export and icon work), compared with `upstream/main` (kanaworksai-hue). Covers the MCP server, the local studio desk (`--ui`), the Mac app, tests, installer and docs.

## 1. State of the project

- Offline test suite: **78 passed** in 4.6 s (`.venv/bin/python -m pytest -q`).
- Ruff (default rules + a few extras): 28 findings, 11 auto-fixable. Nothing functional, see 3.12.
- Fork is **2 commits behind upstream** (v0.2.1: `seconds` accepted as an alias for `duration_seconds`, release notes). It is 2 commits ahead (studio desk + Mac app) and has uncommitted work (MP3 export, new app icon, window min width 320).
- The studio desk and Mac app are **not mentioned anywhere in the README**.

### What is solid

- Clean backend abstraction (`backends/base.py`): single worker thread per backend, serialized model calls, idle reaper, preload that waits for the stdio transport. The stdout-to-stderr redirection to protect JSON-RPC is handled consistently.
- `_tool` wrapper turns every exception into a readable `ToolError`; tests prove the input schema survives it.
- Atomic output naming (`O_CREAT|O_EXCL`), UTF-8 sidecars, `source` chaining in process metadata, true-peak-aware loudnorm with linear fallback, `audible_end` for continuation. All tested.
- Studio desk: `safe_output` keeps file access inside the reel, a busy flag serializes jobs, jobs survive a page reload via `sessionStorage`, the waveform/span handles are keyboard-accessible, reduced-motion is respected.
- Mac app: finds or starts the server, probes a port range, logs to `~/Library/Logs`, restores an off-screen window, shows the log tail on failure.

## 2. Findings, most important first

### 2.1 Studio API accepts requests from any origin (verified)

`studio.py` has no Host or Origin check and no CSRF token. I sent requests to the running server on 8787:

```
curl -H "Host: evil.example.com" http://127.0.0.1:8787/api/status      -> 200
curl -X POST -H "Origin: https://evil.example.com" -H "Content-Type: text/plain" \
     --data '{"audio_type":"music"}' http://127.0.0.1:8787/api/generate  -> 400 "Write a prompt…"
```

The 400 shows the request reached the handler. A `text/plain` POST is a "simple request", so any web page open in any browser on the Mac can fire it without a CORS preflight. Consequences while the desk is running:

- Any website can start generations, unload the model, pop Finder (`/api/reveal`), or run `/api/process` with a `destination` of its choosing. `deliver_export` deletes and replaces an existing file at that path. The extension is forced to `.wav/.ogg/.flac/.mp3`, so the blast radius is "overwrite any of the user's audio files", not system files, but that still includes a game project's sound assets.
- With DNS rebinding the attacker's origin becomes same-origin, so `/api/library`, the sidecars (prompts, titles) and `/media/*` become readable.

Fix (small): a Starlette middleware that rejects any request whose `Host` is not `127.0.0.1:<port>` or `localhost:<port>`, and rejects mutating requests whose `Origin` header is present and not the studio's own origin. Optionally require a custom header like `X-Audio-Studio: 1` on POSTs (custom headers force a preflight, which then fails). The Mac app's WKWebView loads `http://127.0.0.1:<port>/`, so it keeps working.

### 2.2 Export dialog allows "Seamless loop" with MP3

The uncommitted change adds MP3 to `process_audio` and to the Export dialog. The README FAQ already says MP3 cannot loop seamlessly because the encoder pads the start and end. The dialog now lets a user tick Loop and pick MP3 and get a clicking loop. Disable the loop row when MP3 is selected, or show the FAQ sentence inline.

### 2.3 Quick "Save" link probably does not download inside the Mac app (not verified)

`renderTakes` builds `<a class="edit-save" download href="/media/…">`. WKWebView ignores the `download` attribute unless the app implements `WKDownloadDelegate` and returns `.download` from `decidePolicyFor navigationResponse`. Without that, clicking Save most likely navigates the studio page to the raw audio response and the UI disappears. Export already has the `pickSave` bridge; route Save through the same bridge (or implement the download delegate). Worth a 30-second manual check in the built app.

### 2.4 The Mac app kills a server it did not start

`boot()` adopts an already-running studio on 8787–8796 and sets `ownsServer = true` when the listener's command line contains `audio-studio-mcp`. Quitting the app then SIGTERMs a server the user started from Terminal (for example `--ui --preload` kept warm on purpose). Either never kill adopted servers, or only adopt and kill servers whose parent is the app.

### 2.5 Undocumented desk and app, and a binary in git

- README has no section for `--ui`, `macos/build-app.sh`, `Open Audio Studio.command` or the app's requirements (Xcode CLT, macOS 14). Users of the fork cannot discover it.
- `macos/AudioStudio` (142 KB Mach-O) is tracked. `build-app.sh` regenerates it, so it belongs in `.gitignore` like `Audio Studio.app/`.

### 2.6 Declare the web dependencies

`studio.py` imports `starlette` and `uvicorn`, which arrive only transitively through `mcp`. A future `mcp` release can drop or re-pin them. Add them to `dependencies` (or an `ui` extra), and `webbrowser` is stdlib so fine.

### 2.7 Unbounded app log

The app pipes server output to `~/Library/Logs/Audio Studio.log` and never rotates it. uvicorn runs at `log_level="info"` with access logs on, and the desk polls `/api/jobs/<id>` every 700 ms during a job, so each generation adds dozens of lines. Pass `access_log=False` (or `log_level="warning"`) in `serve`, and truncate the log at launch when it passes a few MB.

### 2.8 `reveal` is macOS-only

`/api/reveal` shells out to `open` / `open -R`. On Windows it fails silently (`check=False`). Use `os.startfile` or `explorer /select,` on Windows and `xdg-open` on Linux, or hide the button when `/api/status` reports another platform.

### 2.9 Network font in a "nothing leaves this Mac" product

`index.html` loads Instrument Sans from fonts.googleapis.com on every page load. It contradicts the README's privacy story, adds a ~300 ms render delay when offline, and leaks the fact that the studio is open to Google. Vendor the WOFF2 under `ui/` or use the system stack.

### 2.10 Tests

- `test_process_writes_mp3` is skipped when ffmpeg is absent, but with `sample_rate: 44100` and no loudness the path never calls ffmpeg. The real prerequisite is libsndfile's MP3 support. Drop the skip, or skip on `"MP3" not in sf.available_formats()`.
- `test_studio.py` tests the payload builders only. The routes (`_enqueue` 409 when busy, job lifecycle, `_guard` error mapping, `/media` content-type, `reveal` input checks) have no coverage. `starlette.testclient.TestClient(studio.app)` with the fake backend would cover them in ~40 lines and would also be where a Host/Origin test lives.
- No lint step in CI. `uvx ruff check` with `I`, `W`, `BLE`, `ASYNC`, `S` selected would catch the current 28.

### 2.11 Smaller code points

- `ASYNC221` x2: `subprocess.run` inside async route handlers (`reveal`). Wrap in `asyncio.to_thread`.
- `BLE001` x7 and `S110`: bare `except Exception` in `list_clips`, `_load_sidecar`, `probe` paths. Fine for tolerance, but log at debug so a corrupt sidecar is noticed.
- `W605` x3: invalid escape sequences in regex strings; use raw strings.
- `setValue(false, forKey: "drawsBackground")` on `WKWebView` is private KVC. It works today; `webView.underPageBackgroundColor` is the public API on macOS 12+.
- `renderTakes` calls `stopPlayer()` and rebuilds the whole reel every time the library reloads, so finishing a job stops whatever the user was auditioning. Diff by name and only insert new rows.
- `list_clips` runs `sf.info` on up to 80 files per call and the desk calls it after every job. Cache by `(name, mtime)`.
- `.combo-menu` has `role="listbox"` but contains `<button>`s, not `role="option"` items. Screen readers announce an empty listbox. Use `role="menu"`/`menuitem`, or plain buttons with a group label.
- `.chip` presets attach on `mousedown` and call `preventDefault`, so they are not reachable by keyboard; the typed input still works.
- Window `minSize` width 320 in the uncommitted diff lets the macOS window shrink below the 480 px breakpoint where the dock loses its card styling. Confirm that is intended.

## 3. UI and UX ideas

Ordered by expected impact for a solo sound designer or game developer.

1. **Group candidates as one take with A/B.** `variations: 4` produces four unrelated rows. Show one card per generation with 4 swatches, hover-to-audition, keyboard 1–4 to switch, a "keep this one" that archives the rest. This is the core loop of the tool and currently invisible.
2. **"Remix" on every take.** One click loads the take's prompt, type, length, BPM, cfg, steps and seed back into the composer, with "same seed" / "new seed" toggles. The sidecar already has everything. Today the only way to iterate is retyping.
3. **Cancel and progress.** Show step N/8 instead of elapsed seconds (upstream `run_generation` exposes timings; a progress callback or a polled counter from the worker thread would do), plus a Cancel that at least abandons the job in the UI and skips remaining variations.
4. **Done signal when the window is hidden.** A macOS notification or dock bounce when a job finishes. Generations take 10–60 s and people switch away.
5. **Keep the starters reachable.** The Ideas board disappears once the reel has one take. Put an "Ideas" button in the composer, and add Japanese/Chinese starter labels since the READMEs are trilingual.
6. **Prompt help where it is typed.** The MCP path has Claude translating and structuring prompts; the desk does not. Add a one-line hint under the box ("English, 1–2 sentences, no vocal words"), a word counter capped at ~45, and for SFX a live preview of the exact string the model will see ("TrackType: SFX, old wooden door, creaking…").
7. **Export presets.** "Godot/Unity SFX" (mono, 48 k, peak −1, OGG), "Game BGM loop" (loop, −16 LUFS, OGG), "Video" (48 k, −14 LUFS, WAV). Remember the last preset. Show the destination folder and let the user set a default so the save panel is skipped.
8. **Loop audition.** When Loop is ticked in Export, play the seam (last 2 s + first 2 s) in the dialog before writing.
9. **Dark mode.** Add `color-scheme: light dark` and a dark token set; the Mac app forces `.aqua`, so lift that and follow the system.
10. **Reel management.** Rename, delete (to Trash), star, filter by type, and search prompt text. The reel is capped at 80 and already has 44 files after one day.
11. **Playback transport.** Space to play/pause the open take, J/K or ↑/↓ to move between takes, loop-playback toggle, volume. The player is a hidden `<audio>` with no global controls.
12. **ffmpeg awareness.** `/api/status` should report whether ffmpeg was found; the lamp or the Export dialog can then say "48 kHz and loudness need ffmpeg: brew install ffmpeg" before the user hits the error.
13. **Microcopy.** "Cutting", "take", "reel", "on the machine" is a nice studio metaphor, but "The cut did not finish" and "A take is already on the machine" hide the cause. Keep the metaphor in labels and make errors plain: "ffmpeg not found", "Another job is running (12 s)".
14. **Responsive layout.** At <860 px the dock moves below the reel and is capped at 58 dvh, which is fine on a phone. On the Mac the window can now shrink to 320 px, where chips wrap onto three lines. Either keep the 880 min width or collapse chips into a single "Settings" popover below 600 px.

## 4. Feature ideas

1. **One process for Claude and the desk.** `--ui` and `--http` are mutually exclusive, so Claude Code and the desk each load a 5 GB model. Mount the MCP streamable-HTTP app inside the studio Starlette app at `/mcp`, and have the reel refresh when a file lands in `outputs/` (poll mtime of the directory or use an SSE channel). Then Claude's generations appear live on the reel and the desk can refine them.
2. **Import external audio.** `edit_audio` and `process_audio` accept any path over MCP, but the desk only edits reel files. Drag-and-drop or an Open button that copies the file into the reel with a sidecar `kind: "import"` unlocks restyle/extend/repaint of the user's own recordings.
3. **Batch and variations of variations.** "Generate 4, then extend the best to 60 s" as one queued pipeline; a job queue instead of a single busy flag (the backend already serializes).
4. **Project folders.** `AUDIO_STUDIO_OUTPUT_DIR` per project, switchable in the desk, with a recent list. Game projects want sounds grouped.
5. **LoRA support.** Already on the README roadmap; the MLX backend passes `lora_specs` through `_reconcile_lora`, so plumbing an `AUDIO_STUDIO_LORA` env var and a `lora` tool argument is mostly wiring.
6. **Stems and layering.** Generate "instrument" takes and mix two or three in the desk with gain and offset, exporting the sum. Covers the common "I want the drums from take A under the pad from take B" request without a DAW.
7. **Metadata embedding.** Write the prompt and seed into the file itself (WAV `LIST/INFO` or `bext`, Vorbis comments for OGG/FLAC, ID3 for MP3) so the sidecar is not lost when files are copied into an engine.
8. **Export manifest for engines.** A `manifest.json` or CSV per export folder (name, duration, loop flag, LUFS) that a Godot/Unity importer script can read.
9. **Small-model fast preview.** Let the desk switch to `sm-sfx`/`sm-music` for 1 s previews and re-run the chosen seed on `medium`. Both models fit in memory on 16 GB only one at a time, so this needs an unload between them; still a big speedup for exploration.
10. **Windows desk.** The desk is platform-neutral except `reveal` and the save-panel bridge. A thin Tauri/WebView2 shell or just `--ui` with the browser's own download would get Windows users the same UI.
11. **MCP resources.** Expose the reel as MCP resources (`audio-studio://outputs/<name>`) so clients can list and fetch takes without knowing the path, and a `list_outputs` tool for the same reason.
12. **Prompt library.** Save and tag prompts that worked, with their seed, shareable as a JSON file. Combine with the starters.

## 5. Suggested order

1. Host/Origin guard on the studio API, plus a route-level test file. Half a day.
2. Merge `upstream/main` (v0.2.1), commit the MP3 work with the loop/MP3 guard, document the desk and app in the README, untrack the binary.
3. Fix Save in the Mac app and the adopted-server kill. Quiet the log.
4. Candidate grouping + Remix + cancel/progress. These three change how the desk feels more than anything else.
5. Then the single-process MCP+desk mode, which turns the desk from a parallel tool into the place where Claude's work shows up.
