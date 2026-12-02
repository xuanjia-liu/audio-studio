<div align="center">

<img src="docs/assets/banner-zh.jpg" alt="Audio Studio MCP：在本机用 AI 生成 BGM 和音效，给 Claude Code 和所有 MCP 客户端" width="820">

<p>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-6b4dff?style=flat-square"></a>
  <img alt="macOS Apple Silicon" src="https://img.shields.io/badge/macOS-Apple_Silicon-111?style=flat-square&logo=apple">
  <img alt="Windows NVIDIA GPU" src="https://img.shields.io/badge/Windows-NVIDIA_GPU-76b900?style=flat-square&logo=nvidia&logoColor=white">
  <a href="https://modelcontextprotocol.io"><img alt="MCP server" src="https://img.shields.io/badge/MCP-server-19b8d6?style=flat-square"></a>
  <img alt="Python 3.10 to 3.13" src="https://img.shields.io/badge/python-3.10–3.13-3776ab?style=flat-square&logo=python&logoColor=white">
  <a href="https://github.com/kanaworksai-hue/audio-studio-mcp/actions/workflows/tests.yml"><img alt="Tests" src="https://img.shields.io/github/actions/workflow/status/kanaworksai-hue/audio-studio-mcp/tests.yml?style=flat-square&label=tests"></a>
  <a href="https://github.com/kanaworksai-hue/audio-studio-mcp/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/kanaworksai-hue/audio-studio-mcp?style=flat-square&logo=github&label=stars&color=f5c518"></a>
</p>

<p><a href="https://github.com/kanaworksai-hue"><img src="docs/brand/kanaworks-mark.png" height="22" alt="" align="absmiddle"></a>&nbsp;<a href="https://github.com/kanaworksai-hue"><b>KanaWorks_AI 出品</b></a></p>

[English](README.md) | **简体中文** | [日本語](README.ja.md)

[🎧 试听样例](https://kanaworksai-hue.github.io/audio-studio-mcp/) · [快速开始](#-快速开始) · [工具](#-工具) · [常见问题](#-常见问题) · [⭐ 点个 Star](#-点个-star-支持一下)

</div>

**Audio Studio MCP** 给 Claude Code、Claude Desktop、Cursor 以及任何 [MCP](https://modelcontextprotocol.io) 客户端配上一个在你自己的 Mac 或 Windows 电脑上运行的音频工作室。用自然语言要一段 BGM 或一个音效，模型就会用 [Stable Audio 3](https://github.com/Stability-AI/stable-audio-3) 在本机生成。之后还能做成循环、统一响度，导出给游戏引擎或剪辑软件。不用云服务，不需要 API Key，生成不花钱。

<p align="center">
  <img src="docs/assets/demo-zh.png" alt="真实的 Claude Code 会话：一句话生成两个 lo-fi BGM 候选，并导出 Godot 用的无缝循环 OGG" width="820">
  <br><sub>真实会话（有删减）。Claude 把循环长度定成正好 11 小节，这样循环时节拍不会乱。</sub>
</p>

## ✨ 亮点

<table>
<tr>
<td align="center" width="25%"><img src="docs/assets/icon-generate.png" width="72" alt=""><br><b>生成</b><br><sub>一句话生成 BGM、乐器 loop 和音效，每次 1–4 个候选</sub></td>
<td align="center" width="25%"><img src="docs/assets/icon-edit.png" width="72" alt=""><br><b>编辑</b><br><sub>整段换风格、重绘某个时间段、续写延长</sub></td>
<td align="center" width="25%"><img src="docs/assets/icon-process.png" width="72" alt=""><br><b>后期</b><br><sub>无缝循环、淡入淡出、响度（LUFS）、48 kHz WAV / OGG / FLAC</sub></td>
<td align="center" width="25%"><img src="docs/assets/icon-local.png" width="72" alt=""><br><b>本机运行</b><br><sub>在 Apple Silicon（MLX）或 NVIDIA 显卡（PyTorch）上运行，不上传任何东西</sub></td>
</tr>
</table>

- **可复现：** 每个文件都带一个 `.json`，记录 prompt、seed 和参数。
- **内置 prompt 指南：** 服务器会把官方 Stable Audio 3 的 prompt 格式告诉客户端，“来个吱呀作响的木门”这种说法会被改写成模型能理解的 prompt。
- **结果和官方一致：** 在 Mac 上，同一个 seed 的输出和官方 `sa3` 命令行逐位相同；在 Windows 上直接调用官方的 Stable Audio 3 PyTorch API。

## 🎧 试听

下面全部由这个服务器在 M1 Mac 上生成，没有人工修改。**[打开试听页面 →](https://kanaworksai-hue.github.io/audio-studio-mcp/)**

| | 样例 | Prompt |
|---|---|---|
| <img src="docs/samples/lofi_cafe.svg" width="200" alt=""> | [**Lo-fi 咖啡馆**](https://kanaworksai-hue.github.io/audio-studio-mcp/#lofi_cafe)<br><sub>音乐 · 30 秒 · 85 BPM</sub> | Lo-fi hip-hop chill track with mellow electric piano, soft vinyl crackle, low-pass filtered drums… |
| <img src="docs/samples/epic_orchestral.svg" width="200" alt=""> | [**史诗管弦乐**](https://kanaworksai-hue.github.io/audio-studio-mcp/#epic_orchestral)<br><sub>音乐 · 30 秒</sub> | Epic cinematic orchestral trailer music with thundering taiko drums, soaring French horns… |
| <img src="docs/samples/chiptune_adventure.svg" width="200" alt=""> | [**8-bit 冒险**](https://kanaworksai-hue.github.io/audio-studio-mcp/#chiptune_adventure)<br><sub>音乐 · 20 秒 · 150 BPM</sub> | Upbeat 8-bit chiptune adventure theme with a bright square wave lead… |
| <img src="docs/samples/glass_shatter.svg" width="200" alt=""> | [**玻璃碎裂**](https://kanaworksai-hue.github.io/audio-studio-mcp/#glass_shatter)<br><sub>音效 · 3 秒</sub> | source: glass bottle · action: shattering on impact · material: thick green glass · space: concrete floor |
| <img src="docs/samples/rain_thunder.svg" width="200" alt=""> | [**雨声和雷声**](https://kanaworksai-hue.github.io/audio-studio-mcp/#rain_thunder)<br><sub>音效 · 12 秒</sub> | source: heavy rain and distant thunder · space: outdoor forest at night, wide stereo |
| <img src="docs/samples/synthwave_drive_extended.svg" width="200" alt=""> | [**Synthwave 续写**](https://kanaworksai-hue.github.io/audio-studio-mcp/#synthwave_drive_extended)<br><sub>编辑 · 20 秒 → 40 秒</sub> | `edit_audio` continue：把 20 秒的曲子续写到 40 秒 |

MP3 文件在 [`docs/samples/`](docs/samples)，prompt 和 seed 在 [`samples.json`](docs/samples/samples.json) 里。

## 🧭 工作原理

```mermaid
flowchart LR
    U["你<br/>“做一段温馨咖啡馆 BGM”"] --> C["Claude Code · Desktop<br/>Cursor · 任何 MCP 客户端"]
    C -- "MCP" --> S["audio-studio-mcp<br/>生成 · 编辑 · 后期"]
    S --> M["Stable Audio 3<br/>Apple Silicon 上的 MLX<br/>NVIDIA 显卡上的 PyTorch"]
    M --> F["WAV / OGG / FLAC + .json<br/>直接用于游戏和视频"]
```

## 🚀 快速开始

### Claude Code 插件（macOS，Apple Silicon）

插件会注册服务器，在每次会话开始时检查引擎是否已安装，并添加 `/audio-studio:setup` 和 `/audio-studio:desk` 两个命令。

```bash
claude plugin marketplace add xuanjia-liu/audio-studio
claude plugin install audio-studio@audio-studio-mcp
```

然后在 Claude Code 中运行 `/audio-studio:setup`。它会把本仓库 clone 到 `~/audio-studio-mcp`，运行 `install.sh`（环境要求与下方 macOS 相同），并告诉你何时重新连接。若要使用已有的安装，在 `~/.claude/settings.json` 的 `env` 中把 `AUDIO_STUDIO_HOME` 设为它的绝对路径。Windows 请使用下方的手动安装。详见 [plugin/README.md](plugin/README.md)（英文）。

### macOS（Apple Silicon）

**环境要求：**

- Apple Silicon Mac（M1 及以上），建议 16 GB 内存
- 模型约占 6 GB 磁盘
- `git` 和 [`ffmpeg`](https://ffmpeg.org)（`brew install ffmpeg`）

```bash
git clone https://github.com/xuanjia-liu/audio-studio.git
cd audio-studio
./install.sh
```

安装脚本会做这些事：

1. 需要时安装 [`uv`](https://docs.astral.sh/uv/)。
2. 把官方 Stable Audio 3 运行时 clone 到 `vendor/`，固定在测试过的 commit。
3. 创建 `.venv/`。
4. 从 [Hugging Face](https://huggingface.co/stabilityai/stable-audio-3-optimized) 下载 **medium** 模型（1.4B，约 5.9 GB）。

最后会打印出注册用的完整命令：

```bash
claude mcp add --scope user audio-studio -- /path/to/audio-studio-mcp/.venv/bin/audio-studio-mcp
```

### Windows（NVIDIA 显卡）

**环境要求：**

- 64 位 Windows 10 或 11，NVIDIA 显卡（显存 8 GB 以上）和较新的驱动。已在 RTX 3060 12 GB 上测试
- 模型和 PyTorch 约占 14 GB 磁盘
- `git`（`winget install Git.Git`）和 [`ffmpeg`](https://ffmpeg.org)（`winget install Gyan.FFmpeg`）
- 一个免费的 [Hugging Face](https://huggingface.co) 账号。PyTorch 版权重需要先同意许可：打开 [stabilityai/stable-audio-3-medium](https://huggingface.co/stabilityai/stable-audio-3-medium)，同意一次许可即可

```powershell
git clone https://github.com/xuanjia-liu/audio-studio.git
cd audio-studio
powershell -ExecutionPolicy Bypass -File install.ps1
```

安装脚本的步骤和 macOS 相同，区别是会安装带 CUDA 的 PyTorch，并下载 **medium** 模型的官方 PyTorch 权重（约 10.4 GB）。如果还没登录 Hugging Face，它会让你粘贴一个 read 权限的 access token（[在这里创建](https://huggingface.co/settings/tokens)）。在没有控制台的环境里（例如由 AI agent 运行），它不会等待输入，而是打印登录步骤后停止；登录后重新运行即可。最后同样会打印注册命令：

```powershell
claude mcp add --scope user audio-studio -- "C:\path\to\audio-studio-mcp\.venv\Scripts\audio-studio-mcp.exe"
```

不需要安装 Flash Attention。没有它时，运行时会自动改用 PyTorch 自带的注意力实现。

<details>
<summary><b>Claude Desktop、Cursor 等客户端</b></summary>

把下面这段加到 `claude_desktop_config.json`、`.cursor/mcp.json` 或客户端的 MCP 配置里：

```json
{
  "mcpServers": {
    "audio-studio": {
      "command": "/path/to/audio-studio-mcp/.venv/bin/audio-studio-mcp"
    }
  }
}
```

Windows 上 command 写成 `C:\\path\\to\\audio-studio-mcp\\.venv\\Scripts\\audio-studio-mcp.exe`（JSON 里反斜杠要写两个）。
</details>

<details>
<summary><b>安装选项</b></summary>

| macOS | Windows | 作用 |
|---|---|---|
| `--model all` | `-Model all` | 额外下载小而快的 `sm-music` 和 `sm-sfx` 模型（macOS 多 2.6 GB，Windows 多 7 GB） |
| `--skip-weights` | `-SkipWeights` | 先不下载，第一次生成时再下载 |
| `-y` | `-Yes` | 不询问，直接安装 `uv` |

macOS 上下载不需要登录，用 `hf auth login` 登录后 Hugging Face 的限速会更宽松。Windows 上的 PyTorch 权重需要先同意许可：在要下载的每个模型页面同意许可（[medium](https://huggingface.co/stabilityai/stable-audio-3-medium)、[small-music](https://huggingface.co/stabilityai/stable-audio-3-small-music)、[small-sfx](https://huggingface.co/stabilityai/stable-audio-3-small-sfx)），并登录。
</details>

> [!TIP]
> **让 AI 帮你装。** 把这句话贴给 Claude Code：
> *“按照 https://github.com/xuanjia-liu/audio-studio 的 README（包括写给 AI agent 的说明）安装它，并注册成 MCP 服务器。”*
>
> **写给 AI agent 的说明（仅 Windows；macOS 不需要登录）：** 权重需要同意许可，必须用用户本人的 Hugging Face 账号登录。
> - 下载权重前先用 `hf auth whoami` 检查登录状态（安装脚本运行过一次后用 `.venv\Scripts\hf.exe auth whoami`）。`install.ps1` 也会检查，未登录时会打印 `ACTION NEEDED` 并停止。
> - 如果未登录，或下载因 401/403 失败（没同意许可，或用别的账号同意的），请停下来，把安装脚本打印的步骤转告用户：注册免费账号、在每个模型页面同意许可、在用户自己的终端里运行 `hf auth login`。等用户说完成后，再重新运行安装脚本。
> - 不要让用户把 token 贴到聊天里，也不要用 `-SkipWeights` 绕过去：之后生成时会因为同样的错误失败。

然后直接提要求就行：

- “做一段 60 秒、85 BPM 的咖啡馆 lo-fi BGM loop，给我 3 个候选。”
- “要一个厚重木门在石头走廊里猛地关上的音效，导出成 Godot 用的 OGG。”
- “把这首曲子续写到 90 秒，再把响度标准化到 −16 LUFS。”

## 🧰 工具

| 工具 | 用途 |
|---|---|
| `generate_audio` | 文本生成 BGM、乐器 loop/分轨或音效。每次 1–4 个候选，支持 `bpm` 和结构化音效字段 |
| `edit_audio` | `variation`（整段换风格）、`inpaint`（重绘某个时间段）、`continue`（续写延长），同样 1–4 个候选 |
| `process_audio` | 裁剪 → 去首尾静音 → 单声道 → 重采样/响度 → 无缝循环 → 淡入淡出 → 峰值归一化或峰值上限 → WAV / OGG / FLAC / MP3。不修改原文件 |
| `generate_song` | 用 ACE-Step 1.5 生成带人声和歌词的歌曲（或纯音乐），10 秒到 10 分钟，支持 50 多种语言。需要安装 ACE-Step |
| `unload_models` | 立刻释放模型占用的内存 |

<details>
<summary><b>参数说明</b></summary>

- **`audio_type`**：`music` / `instrument` / `sfx` / `raw`。服务器会自动加上模型训练时用的前缀（`TrackType: Music, VocalType: Instrumental,` 等）。不加 SFX 前缀的话，音效经常会被生成成音乐。
- **`variations`**：1–4 个候选，seed 依次为 `seed, seed+1, …`。`seed` 不传或传 `-1` 时随机。
- **`sound_source` / `sound_action` / `sound_material` / `sound_space`**：分别描述音效的声源、触发方式和变化、材质音色、所处空间。
- **`peak_ceiling_db`**（默认 −1）：安全上限。峰值超过就整体压低，低于的不会提升。需要标准化时用 `process_audio`。
- **`process_audio` 的标准化**：音效常用 `peak`；`loudness` 会标准化到目标 LUFS，−14 用于流媒体和视频，−16 用于游戏 BGM，−23 用于广播。

生成的文件是 44.1 kHz 24-bit 立体声 WAV，写到本目录的 `outputs/`，旁边各有一个 `<文件名>.json`。处理后的文件会在 `source` 里保留原始生成信息。

Prompt、种子和模型也会写入每个文件自身的标签（WAV INFO、FLAC 和 OGG 注释、MP3 ID3），所以只把音频复制到游戏引擎或剪辑软件时也不会丢失。MP3 的注释标签需要 ffmpeg。

- **`model`**（generate 和 edit）：本次调用使用 `medium`、`sm-music` 或 `sm-sfx`。小模型快几倍，适合打草稿，最长 120 秒。同一个种子换了模型会得到不同的声音。尚未下载的权重会在首次使用时自动下载（macOS 上每个约 1.3 GB）。
</details>

## 🎛️ 工作台与 Mac 应用

除了 MCP 工具，服务器还带有一个浏览器里的小工作台，不用聊天客户端也能生成、试听、编辑和导出。它调用同样的工具，写入同一个 `outputs/` 文件夹。

```bash
.venv/bin/audio-studio-mcp --ui            # 打开 http://127.0.0.1:8787/
.venv/bin/audio-studio-mcp --ui 8790 --no-browser
```

在 Mac 上可以把它装进原生窗口。构建需要 Xcode Command Line Tools 和 macOS 14 或更高版本：

```bash
macos/build-app.sh                         # 在本文件夹生成「Audio Studio.app」
open "Audio Studio.app"                     # 或双击「Open Audio Studio.command」
```

应用会在 8787 到 8796 中第一个空闲端口启动工作台，退出时将其停止。如果已有工作台在运行，应用会直接使用它，退出时也不会停止它。导出和保存使用 macOS 的保存面板。服务器日志位于 `~/Library/Logs/Audio Studio.log`。

工作台只监听 `127.0.0.1`，并拒绝来自其他网站的请求，所以浏览器里打开的网页无法操控它。同一个进程里 `--ui` 和 `--http` 只能二选一。

<details>
<summary><b>工作台能做什么</b></summary>

- **同一次请求的几个结果放在一起。** 用 A–D 按钮或数字键 1–4 切换，播放位置保持不变，方便对比。
- **Remix**把某个结果的 prompt、类型、时长、速度和设置载入编辑区。勾选「Same seed」即可再生成同样的结果。
- 可以对列表**重命名、加星、搜索和筛选**。「Move to Trash」可以在弹出的提示里撤销，「Keep only B」会清掉同一请求的其他结果。
- **进度**显示正在生成第几个，并在计时过一次热启动后显示大约剩余时间。生成多个时可以在当前这个完成后停止，保留已完成的部分。
- **Prompt 辅助：** 字数统计、对人声相关词和非英文 prompt 的提醒，以及模型实际读取的文本。
- **导出预设**（游戏音效、游戏循环、视频），并记住上次的设置。「Hear the seam」可在导出前听循环结尾接回开头的效果。
- **导入：** 用导入按钮或把文件拖到列表上，即可导入 WAV、FLAC、OGG、MP3、AIFF、M4A 等。WAV、FLAC、OGG、MP3 原样保留，其他格式转为 WAV。导入的音频可以像其他结果一样延长、改风格、局部重绘和导出。
- **草稿：** 打开「Draft」后，用对应类型的小模型生成（快几倍）。草稿的「Make final」可以在完整模型上生成新结果，或用「Keep this shape」在完整模型上保留草稿的结构重新生成。
- **歌曲：** 「Song」标签页用 ACE-Step 1.5（MIT 许可）生成带人声的歌曲。描述风格，填入带 `[verse]` / `[chorus]` 标记的歌词，或留空生成纯音乐，并选择语言或自动识别。闲置后的第一首需要约 1 分钟加载模型，之后 30 秒的歌曲在 M 系列 Mac 上约 20 秒。「Write lyrics」用 ACE-Step 的规划模型起草歌词（对「Xmas」这样简短的想法，也会补全风格描述）。没有段落标记的歌词会自动加上 `[verse]`，因为带标记的歌词更容易被唱出来；短于 30 秒的歌曲常常还没唱就结束了。
- **模型：** 「Settings > Models」可以下载、查看和删除各个模型：Stable Audio 3 medium（6.9 GB，必需）、两个小型草稿模型（各 1.4 GB，共用部分文件）和 ACE-Step 1.5（含运行环境、turbo 渲染器和 1.7B 歌曲规划器约 11 GB）。歌曲也可以改用更快的 0.6B 规划器（1.4 GB）或更大的 XL turbo 渲染器（20 GB，约慢 10 倍）；用「Use」选择歌曲使用哪一个。下载会显示进度，停止后可续传，一次只下载一个。删除 medium 后，重新下载之前无法生成；删除前工作台会提示。
- **Prompt 库：** 用 prompt 下方的「Save」或结果菜单里的「Save prompt…」，连同名称、标签和可选的种子一起保存。从「Library」打开，可搜索、按标签筛选，并导出或导入 JSON 文件来分享。所有项目共用一个库。
- **浅色／深色**跟随系统。Mac 应用在后台生成完成时会发通知并显示 Dock 角标。

快捷键：<kbd>Space</kbd> 播放／暂停，<kbd>↑</kbd> <kbd>↓</kbd> 在结果间移动，<kbd>1</kbd>–<kbd>4</kbd> 选择结果，<kbd>S</kbd> 加星，<kbd>L</kbd> 循环播放，<kbd>/</kbd> 搜索，<kbd>⌘</kbd><kbd>↩</kbd> 生成。
</details>

## ⚙️ 配置

<details>
<summary><b>环境变量</b></summary>

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `AUDIO_STUDIO_OUTPUT_DIR` | `<repo>/outputs` | 音频输出目录 |
| `AUDIO_STUDIO_IDLE_UNLOAD_MIN` | `10` | 闲置多少分钟后释放模型（`0` = 不释放） |
| `AUDIO_STUDIO_SA3_MODEL` | `medium` | `medium`（质量最好，最长 380 秒）、`sm-music` 或 `sm-sfx`（小而快，最长 120 秒） |
| `AUDIO_STUDIO_MLX_CACHE_GB` | `1` | macOS：MLX 缓冲区缓存上限。不设的话，生成长曲子后可能多占约 6 GB |
| `AUDIO_STUDIO_DEVICE` | 有 CUDA 时为 `cuda` | Windows/Linux：PyTorch 设备，例如 `cuda`、`cuda:1` 或 `cpu` |
| `AUDIO_STUDIO_SA3_DIR` | `<repo>/vendor/stable-audio-3` | 使用别处的 stable-audio-3 checkout |
| `AUDIO_STUDIO_BACKEND` | `auto` | `auto`、`sa3-mlx`（Apple Silicon）或 `sa3-torch`（PyTorch，NVIDIA） |
| `AUDIO_STUDIO_FFMPEG` | `PATH` 里的 `ffmpeg` | ffmpeg 路径 |
| `AUDIO_STUDIO_ACE_DIR` | `<repo>/vendor/ace-step` | ACE-Step 1.5 本体、Python 环境和权重的位置 |
| `AUDIO_STUDIO_LIBRARY` | 应用数据目录 | 工作台 prompt 库的文件。macOS：`~/Library/Application Support/Audio Studio/prompts.json` |

用 `claude mcp add ... -e 名称=值` 传入，或写在客户端配置的 `env` 里。
</details>

<details>
<summary><b>多个会话共用一个服务器</b></summary>

默认情况下，每个客户端会话都会启动自己的服务器进程，第一次调用时加载模型，闲置后释放。想让所有会话共用一个常驻的进程，可以作为本机 HTTP 服务运行，只监听 `127.0.0.1`：

```bash
.venv/bin/audio-studio-mcp --http 8765 --preload
claude mcp add --scope user --transport http audio-studio http://127.0.0.1:8765/mcp
```

Windows 上用 `.venv\Scripts\audio-studio-mcp.exe --http 8765 --preload` 启动。
</details>

## ⚡ 性能

M1 Mac 16 GB，medium 模型：

| 场景 | 耗时 |
|---|---|
| 冷启动，2 个 3 秒音效 | 约 13 秒 |
| 热状态，20 秒音乐 | 约 10 秒（2 倍实时） |
| 续写到 35 秒（含首次加载编码器） | 约 27 秒 |
| `sm-music` 热状态，15 秒音乐 | 约 1 秒 |

Windows + RTX 3060 12 GB，medium 模型：

| 场景 | 耗时 |
|---|---|
| 冷启动，2 个 3 秒音效（含约 20 秒模型加载） | 约 25 秒 |
| 热状态，20 秒音乐 | 约 1.3 秒 |
| 热状态，续写到 30 秒 | 约 2.2 秒 |
| 热状态，380 秒音乐（最长） | 约 15 秒 |
| `sm-music` 热状态，15 秒音乐 | 约 0.7 秒 |

在 Mac 上，模型加载后占用约 5–7 GB 内存；在 RTX 3060 上，medium 模型的显存峰值约 5.3 GB。闲置超时或调用 `unload_models` 后释放。

## 📝 Prompt 技巧

<details>
<summary><b>来自官方 Stable Audio 3 prompt 指南</b></summary>

1. **英文，1–2 句，最多约 45 词。** 不要写 vocals、singer、lyrics 这类人声词。
2. **音乐：** 曲风 + 形容词 → 主奏乐器 → 辅助层 → 鼓和节奏 → 情绪。速度放在 `bpm` 参数里。
   > Lo-fi hip-hop chill track with mellow electric piano, soft vinyl crackle, low-pass filtered drums and soft plucked bass for a relaxed, dreamy vibe.
3. **音效：** 填好声源、动作、材质、空间四个字段。
   > source: glass bottle / action: shattering on impact, fragments scattering / material: thick green glass, sharp bright transient / space: concrete floor, close-up, dry
4. **时长要和内容匹配：** 撞击 1–3 秒，动作 3–6 秒，环境声 6–15 秒以上，loop 6–20 秒，完整曲子 120–300 秒（上限 380 秒）。
5. **按秒的结构指令**（比如“15 秒处到高潮”）执行得不可靠。先生成，再用 `inpaint` 或 `continue` 调整。
6. 默认 `steps=8`、`cfg=1.0` 是官方设定。想更贴合 prompt，或让 `negative_prompt` 生效，就把 `cfg` 调到 3–7，速度会慢一倍左右。
7. 不同 seed 差别很大：要 2–4 个 `variations`，再挑最好的。

完整指南也会作为服务器说明（instructions）发送给客户端。
</details>

## ❓ 常见问题

<details>
<summary><b>能在 Windows、Linux 或 Intel Mac 上用吗？</b></summary>

**Windows：** 可以，需要 NVIDIA 显卡，见[快速开始](#windowsnvidia-显卡)。

**Linux：** 有 NVIDIA 显卡时用的是同一个 PyTorch 后端，理论上能用，但没有测试过，也还没有安装脚本。可以把上游运行时 clone 到 `vendor/stable-audio-3`（commit 用 `install.sh` 里固定的那个），再运行 `uv sync --extra cuda` 和 `hf auth login`。

**Intel Mac 和 AMD 显卡**不支持。
</details>

<details>
<summary><b>明明是 Apple Silicon Mac，却提示「Intel Macs are not supported」？</b></summary>

环境是用 Rosetta 下运行的 x86_64 版 Python（例如 `/usr/local` 里旧的 Intel 版 Homebrew）建的，所以没有装上 MLX。现在的 `install.sh` 会让 uv 使用 arm64 的 Python，并重建这样的 `.venv`，重新运行 `./install.sh` 即可。如果你自己设置了 `UV_PYTHON`，请改成 arm64 版：`UV_PYTHON=cpython-3.11-macos-aarch64 ./install.sh`。
</details>

<details>
<summary><b>能生成带人声的歌吗？</b></summary>

不能。Stable Audio 3 只生成纯音乐和音效，唱不出能听清的歌词。
</details>

<details>
<summary><b>生成的音频可以商用吗？</b></summary>

本项目代码是 MIT 协议。模型权重适用 [Stability AI Community License](https://huggingface.co/stabilityai/stable-audio-3-optimized)，模型和生成内容的使用条件由它规定，商用前请先阅读。截至本文撰写时，该许可证允许年收入低于 100 万美元的个人和组织商用。
</details>

<details>
<summary><b>8 GB 内存的 Mac 能用吗？</b></summary>

没有测试过。medium 模型加载后需要约 5–7 GB，所以建议 16 GB。小模型 `sm-music` / `sm-sfx` 会轻一些。
</details>

<details>
<summary><b>循环的接缝处有咔哒声。</b></summary>

循环请用 WAV 或 OGG。MP3 会在头尾加入填充，没法无缝循环。也可以把 `loop_crossfade_ms` 调长一些，或者让模型在小节线上裁切。
</details>

## 🗺️ 路线图

- [x] Apple Silicon 后端（Stable Audio 3、MLX）
- [x] 面向 NVIDIA 显卡的 Windows 后端（Stable Audio 3、PyTorch）
- [ ] LoRA 支持（上游运行时已经支持）

欢迎提 Issue 和 Pull Request。

## ⭐ 点个 Star 支持一下

如果 Audio Studio 帮你做出了真正用上的声音，请在[仓库页面](https://github.com/kanaworksai-hue/audio-studio-mcp)顶部点一下 **⭐ Star**。免费，只要一秒，作用却不小：

- **让更多人发现它。** Star 越多，项目在 GitHub 上越容易被看到，更多做游戏、做视频的人就能用上。
- **让更新更有动力。** 每一个 Star 都在告诉我“这个东西有人在用”。这就是我继续做下一版（比如 LoRA 支持）的动力。

其他支持方式：遇到问题或有新想法，欢迎[提 Issue](https://github.com/kanaworksai-hue/audio-studio-mcp/issues)；也欢迎在 X 上分享你做的声音，并 @[KanaWorks_AI](https://x.com/KanaWorks_AI)。

## 🛠️ 开发

```bash
uv run pytest                              # 离线测试，不需要模型
uv run ruff check                          # lint
.venv/bin/python scripts/smoke_test.py     # 用真实模型的端到端测试（M1 上约 30 秒）
```

Windows 上：`.venv\Scripts\python scripts\smoke_test.py`（RTX 3060 上约 45 秒，含模型加载）。

```
src/audio_studio_mcp/
  server.py            MCP 工具（与后端无关）
  studio.py            工作台服务器（--ui）
  ui/                  工作台页面、脚本、样式和内置字体
  prompts.py           prompt 拼接，以及发给客户端的说明
  post.py              后期处理和导出
  backends/base.py     后端接口
  backends/sa3_mlx.py  Apple Silicon 上的 Stable Audio 3（MLX）
  backends/sa3_torch.py  NVIDIA 显卡上的 Stable Audio 3（PyTorch）
```

新平台以新后端的形式加到 `backends/` 里。

## 📄 许可证与致谢

- **本项目：** [MIT](LICENSE)。
- **Stable Audio 3 运行时：** 安装时下载到 `vendor/`，© Stability AI，MIT 协议。
- **模型权重：** 适用 [Stability AI Community License](https://huggingface.co/stabilityai/stable-audio-3-optimized)。权重从 Hugging Face 下载（macOS：`stable-audio-3-optimized`；Windows：`stable-audio-3-medium` 及小模型），本项目不分发。
- **品牌：** KanaWorks_AI 名称、logo 和 Kana 形象版权归东京AI映像合同会社所有，**不在** MIT 授权范围内。详见 [docs/brand](docs/brand/README.md)。
- **基于：** [Stable Audio 3](https://github.com/Stability-AI/stable-audio-3)、[MLX](https://github.com/ml-explore/mlx)、[PyTorch](https://pytorch.org) 和 [Model Context Protocol](https://modelcontextprotocol.io)。

本项目是独立项目，与 Stability AI、Apple、NVIDIA、Anthropic 都没有关联，也未获其背书。

<br>

<div align="center">

<a href="https://x.com/KanaWorks_AI"><img src="docs/brand/kana-wave.png" width="150" alt="KanaWorks_AI 的吉祥物 Kana 在挥手"></a>

<p><b><a href="https://x.com/KanaWorks_AI">KanaWorks_AI</a> 用 ♥ 制作</b></p>

<p><sub>如果 Audio Studio 帮你省了时间，点个 ⭐ 就是对更新最好的鼓励，也能让更多人看到它。更多项目：<a href="https://github.com/kanaworksai-hue">github.com/kanaworksai-hue</a></sub></p>

</div>
