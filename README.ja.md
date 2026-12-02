<div align="center">

<img src="docs/assets/banner-ja.jpg" alt="Audio Studio MCP：ローカル AI で BGM と効果音を、Claude Code とすべての MCP クライアントへ" width="820">

<p>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-6b4dff?style=flat-square"></a>
  <img alt="macOS Apple Silicon" src="https://img.shields.io/badge/macOS-Apple_Silicon-111?style=flat-square&logo=apple">
  <img alt="Windows NVIDIA GPU" src="https://img.shields.io/badge/Windows-NVIDIA_GPU-76b900?style=flat-square&logo=nvidia&logoColor=white">
  <a href="https://modelcontextprotocol.io"><img alt="MCP server" src="https://img.shields.io/badge/MCP-server-19b8d6?style=flat-square"></a>
  <img alt="Python 3.10 to 3.13" src="https://img.shields.io/badge/python-3.10–3.13-3776ab?style=flat-square&logo=python&logoColor=white">
  <a href="https://github.com/kanaworksai-hue/audio-studio-mcp/actions/workflows/tests.yml"><img alt="Tests" src="https://img.shields.io/github/actions/workflow/status/kanaworksai-hue/audio-studio-mcp/tests.yml?style=flat-square&label=tests"></a>
  <a href="https://github.com/kanaworksai-hue/audio-studio-mcp/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/kanaworksai-hue/audio-studio-mcp?style=flat-square&logo=github&label=stars&color=f5c518"></a>
</p>

<p><a href="https://github.com/kanaworksai-hue"><img src="docs/brand/kanaworks-mark.png" height="22" alt="" align="absmiddle"></a>&nbsp;<a href="https://github.com/kanaworksai-hue"><b>KanaWorks_AI のプロジェクト</b></a></p>

[English](README.md) | [简体中文](README.zh-CN.md) | **日本語**

[🎧 サンプルを聴く](https://kanaworksai-hue.github.io/audio-studio-mcp/) · [クイックスタート](#-クイックスタート) · [ツール](#-ツール) · [FAQ](#-faq) · [⭐ Star で応援](#-star-で応援する)

</div>

**Audio Studio MCP** は、Claude Code、Claude Desktop、Cursor など任意の [MCP](https://modelcontextprotocol.io) クライアントに、自分の Mac や Windows PC で動くサウンドスタジオを追加します。BGM や効果音を普通の言葉で頼むと、[Stable Audio 3](https://github.com/Stability-AI/stable-audio-3) がローカルで生成します。さらにループ化やラウドネス調整をして、ゲームエンジンや動画編集ソフト向けに書き出せます。クラウドサービスも API キーも不要で、生成にお金はかかりません。

<p align="center">
  <img src="docs/assets/demo-ja.png" alt="実際の Claude Code セッション：1 回の依頼で lo-fi BGM を 2 候補作り、Godot 用のシームレスループ OGG を書き出す" width="820">
  <br><sub>実際のセッション（一部省略）。ループの長さを 85 BPM のちょうど 11 小節に合わせ、繰り返してもリズムがずれないようにしています。</sub>
</p>

## ✨ 特長

<table>
<tr>
<td align="center" width="25%"><img src="docs/assets/icon-generate.png" width="72" alt=""><br><b>生成</b><br><sub>1 文から BGM、楽器ループ、効果音を生成。1 回で 1〜4 候補</sub></td>
<td align="center" width="25%"><img src="docs/assets/icon-edit.png" width="72" alt=""><br><b>編集</b><br><sub>全体のスタイル変換、指定区間の再生成、曲の延長</sub></td>
<td align="center" width="25%"><img src="docs/assets/icon-process.png" width="72" alt=""><br><b>仕上げ</b><br><sub>シームレスループ、フェード、ラウドネス（LUFS）、48 kHz WAV / OGG / FLAC</sub></td>
<td align="center" width="25%"><img src="docs/assets/icon-local.png" width="72" alt=""><br><b>ローカル</b><br><sub>Apple Silicon（MLX）または NVIDIA GPU（PyTorch）で動作。何もアップロードしません</sub></td>
</tr>
</table>

- **再現できる：** すべてのファイルに、プロンプト・シード・設定を記録した `.json` が付きます。
- **プロンプト作りも任せられる：** サーバーが公式の Stable Audio 3 プロンプト形式をクライアントに伝えるので、「きしむドアの音」のような頼み方でも、モデルが理解できるプロンプトに書き換えられます。
- **公式と同じ出力：** Mac では、同じシードなら公式の `sa3` CLI とビット単位で同じ結果になります。Windows では公式の Stable Audio 3 PyTorch API をそのまま呼び出します。

## 🎧 サンプル

すべてこのサーバーで M1 Mac 上で生成したもので、手作業での編集はしていません。**[サンプルページを開く →](https://kanaworksai-hue.github.io/audio-studio-mcp/)**

| | サンプル | プロンプト |
|---|---|---|
| <img src="docs/samples/lofi_cafe.svg" width="200" alt=""> | [**Lo-fi カフェ**](https://kanaworksai-hue.github.io/audio-studio-mcp/#lofi_cafe)<br><sub>音楽 · 30 秒 · 85 BPM</sub> | Lo-fi hip-hop chill track with mellow electric piano, soft vinyl crackle, low-pass filtered drums… |
| <img src="docs/samples/epic_orchestral.svg" width="200" alt=""> | [**壮大なオーケストラ**](https://kanaworksai-hue.github.io/audio-studio-mcp/#epic_orchestral)<br><sub>音楽 · 30 秒</sub> | Epic cinematic orchestral trailer music with thundering taiko drums, soaring French horns… |
| <img src="docs/samples/chiptune_adventure.svg" width="200" alt=""> | [**8bit アドベンチャー**](https://kanaworksai-hue.github.io/audio-studio-mcp/#chiptune_adventure)<br><sub>音楽 · 20 秒 · 150 BPM</sub> | Upbeat 8-bit chiptune adventure theme with a bright square wave lead… |
| <img src="docs/samples/glass_shatter.svg" width="200" alt=""> | [**ガラスが割れる音**](https://kanaworksai-hue.github.io/audio-studio-mcp/#glass_shatter)<br><sub>効果音 · 3 秒</sub> | source: glass bottle · action: shattering on impact · material: thick green glass · space: concrete floor |
| <img src="docs/samples/rain_thunder.svg" width="200" alt=""> | [**雨と雷**](https://kanaworksai-hue.github.io/audio-studio-mcp/#rain_thunder)<br><sub>効果音 · 12 秒</sub> | source: heavy rain and distant thunder · space: outdoor forest at night, wide stereo |
| <img src="docs/samples/synthwave_drive_extended.svg" width="200" alt=""> | [**シンセウェーブの延長**](https://kanaworksai-hue.github.io/audio-studio-mcp/#synthwave_drive_extended)<br><sub>編集 · 20 秒 → 40 秒</sub> | `edit_audio` continue：20 秒の曲を 40 秒まで延長 |

MP3 は [`docs/samples/`](docs/samples) に、プロンプトとシードは [`samples.json`](docs/samples/samples.json) にあります。

## 🧭 しくみ

```mermaid
flowchart LR
    U["あなた<br/>「カフェの BGM を作って」"] --> C["Claude Code · Desktop<br/>Cursor · 任意の MCP クライアント"]
    C -- "MCP" --> S["audio-studio-mcp<br/>生成 · 編集 · 仕上げ"]
    S --> M["Stable Audio 3<br/>Apple Silicon 上の MLX<br/>NVIDIA GPU 上の PyTorch"]
    M --> F["WAV / OGG / FLAC + .json<br/>ゲームや動画にそのまま"]
```

## 🚀 クイックスタート

### Claude Code プラグイン（macOS・Apple Silicon）

プラグインはサーバーを登録し、セッション開始時にエンジンがインストール済みかを確認し、`/audio-studio:setup` と `/audio-studio:desk` を追加します。

```bash
claude plugin marketplace add xuanjia-liu/audio-studio
claude plugin install audio-studio@audio-studio-mcp
```

インストール後、Claude Code で `/audio-studio:setup` を実行してください。このリポジトリを `~/audio-studio-mcp` に clone して `install.sh` を実行し（動作要件は下の macOS と同じです）、再接続のタイミングを案内します。すでにあるインストールを使う場合は、`~/.claude/settings.json` の `env` に `AUDIO_STUDIO_HOME` を絶対パスで設定します。Windows では下の手動インストールを使ってください。詳しくは [plugin/README.md](plugin/README.md)（英語）を参照してください。

### macOS（Apple Silicon）

**動作要件：**

- Apple Silicon Mac（M1 以降）、メモリ 16 GB 推奨
- モデル用に約 6 GB のディスク容量
- `git` と [`ffmpeg`](https://ffmpeg.org)（`brew install ffmpeg`）

```bash
git clone https://github.com/xuanjia-liu/audio-studio.git
cd audio-studio
./install.sh
```

インストーラーは次のことを行います：

1. 必要なら [`uv`](https://docs.astral.sh/uv/) を導入します。
2. 公式 Stable Audio 3 ランタイムを、動作確認済みのコミットで `vendor/` に clone します。
3. `.venv/` を作成します。
4. [Hugging Face](https://huggingface.co/stabilityai/stable-audio-3-optimized) から **medium** モデル（1.4B、約 5.9 GB）をダウンロードします。

最後に、登録用のコマンドがそのまま表示されます：

```bash
claude mcp add --scope user audio-studio -- /path/to/audio-studio-mcp/.venv/bin/audio-studio-mcp
```

### Windows（NVIDIA GPU）

**動作要件：**

- 64 ビット版 Windows 10 / 11、NVIDIA GPU（VRAM 8 GB 以上）と新しめのドライバー。RTX 3060 12 GB で動作確認済み
- モデルと PyTorch 用に約 14 GB のディスク容量
- `git`（`winget install Git.Git`）と [`ffmpeg`](https://ffmpeg.org)（`winget install Gyan.FFmpeg`）
- 無料の [Hugging Face](https://huggingface.co) アカウント。PyTorch 版の重みは利用規約への同意が必要です。[stabilityai/stable-audio-3-medium](https://huggingface.co/stabilityai/stable-audio-3-medium) を開き、一度ライセンスに同意してください

```powershell
git clone https://github.com/xuanjia-liu/audio-studio.git
cd audio-studio
powershell -ExecutionPolicy Bypass -File install.ps1
```

インストーラーの流れは macOS と同じですが、CUDA 版の PyTorch を導入し、**medium** モデルの公式 PyTorch 版の重み（約 10.4 GB）をダウンロードします。Hugging Face にまだログインしていない場合は、read 権限のアクセストークンを貼り付けるよう求められます（[ここで作成](https://huggingface.co/settings/tokens)）。コンソールのない環境（AI エージェントが実行した場合など）では入力を求めず、ログイン手順を表示して止まるので、ログインしてからもう一度実行してください。最後に登録用のコマンドが表示されます：

```powershell
claude mcp add --scope user audio-studio -- "C:\path\to\audio-studio-mcp\.venv\Scripts\audio-studio-mcp.exe"
```

Flash Attention は不要です。入っていない場合、ランタイムは PyTorch 標準のアテンションを使います。

<details>
<summary><b>Claude Desktop、Cursor などのクライアント</b></summary>

`claude_desktop_config.json`、`.cursor/mcp.json`、またはクライアントの MCP 設定に追加します：

```json
{
  "mcpServers": {
    "audio-studio": {
      "command": "/path/to/audio-studio-mcp/.venv/bin/audio-studio-mcp"
    }
  }
}
```

Windows では command を `C:\\path\\to\\audio-studio-mcp\\.venv\\Scripts\\audio-studio-mcp.exe` にします（JSON ではバックスラッシュを 2 つ重ねます）。
</details>

<details>
<summary><b>インストーラーのオプション</b></summary>

| macOS | Windows | 内容 |
|---|---|---|
| `--model all` | `-Model all` | 小型で高速な `sm-music` と `sm-sfx` モデルも取得（macOS は +2.6 GB、Windows は +7 GB） |
| `--skip-weights` | `-SkipWeights` | 今はダウンロードせず、最初の生成時にダウンロード |
| `-y` | `-Yes` | 確認なしで `uv` を導入 |

macOS ではダウンロードにログインは不要で、`hf auth login` でログインすると Hugging Face の速度制限が緩くなります。Windows の PyTorch 版の重みは、ダウンロードするモデルごとにページでライセンスに同意し（[medium](https://huggingface.co/stabilityai/stable-audio-3-medium)、[small-music](https://huggingface.co/stabilityai/stable-audio-3-small-music)、[small-sfx](https://huggingface.co/stabilityai/stable-audio-3-small-sfx)）、ログインしておく必要があります。
</details>

> [!TIP]
> **エージェントにインストールを任せる。** Claude Code に次の文を貼り付けてください：
> *「https://github.com/xuanjia-liu/audio-studio の README（AI エージェント向けの注意も含めて）に従ってインストールし、MCP サーバーとして登録して。」*
>
> **AI エージェント向けの注意（Windows のみ。macOS はログイン不要）：** 重みは利用規約への同意が必要で、ユーザー本人の Hugging Face ログインが要ります。
> - 重みをダウンロードする前に `hf auth whoami` でログイン状態を確認してください（インストーラーを一度実行した後は `.venv\Scripts\hf.exe auth whoami`）。`install.ps1` も確認し、未ログインなら `ACTION NEEDED` を表示して止まります。
> - 未ログイン、またはダウンロードが 401/403 で失敗した（ライセンス未同意、または別のアカウントで同意した）場合は作業を止め、インストーラーが表示した手順をユーザーに伝えてください：無料アカウントを作る、各モデルのページでライセンスに同意する、ユーザー自身のターミナルで `hf auth login` を実行する。終わったと言われてから、インストーラーを再実行します。
> - トークンをチャットに貼るようユーザーに頼まないでください。`-SkipWeights` で回避するのも不可です（後で生成するときに同じエラーで失敗します）。

あとは普通に頼むだけです：

- 「カフェのシーン用に 85 BPM、60 秒の lo-fi BGM ループを作って。候補は 3 つ。」
- 「石造りの廊下で重い木の扉がバタンと閉まる効果音を作って、Godot 用に OGG で書き出して。」
- 「この曲を 90 秒まで延ばして、−16 LUFS に正規化して。」

## 🧰 ツール

| ツール | 内容 |
|---|---|
| `generate_audio` | テキストから BGM、楽器ループ／ステム、効果音を生成。1 回で 1〜4 候補、`bpm` と効果音用の構造化フィールドに対応 |
| `edit_audio` | `variation`（全体のスタイル変換）、`inpaint`（指定区間を再生成）、`continue`（延長）。1〜4 候補 |
| `process_audio` | トリミング → 無音カット → モノラル化 → リサンプリング／ラウドネス → シームレスループ → フェード → ピーク正規化または上限 → WAV / OGG / FLAC / MP3。元ファイルは変更しません |
| `generate_song` | ACE-Step 1.5 で歌声と歌詞のある曲（またはインスト）を生成。10 秒〜10 分、50 以上の言語。ACE-Step のインストールが必要 |
| `unload_models` | モデルが使っているメモリをすぐ解放 |

<details>
<summary><b>パラメータの補足</b></summary>

- **`audio_type`**：`music` / `instrument` / `sfx` / `raw`。モデルの学習時と同じプレフィックス（`TrackType: Music, VocalType: Instrumental,` など）をサーバーが自動で付けます。SFX プレフィックスがないと、効果音が音楽になりがちです。
- **`variations`**：1〜4 候補。シードは `seed, seed+1, …` です。`seed` を省略するか `-1` にするとランダムになります。
- **`sound_source` / `sound_action` / `sound_material` / `sound_space`**：効果音の音源、鳴り方と変化、素材・音色、空間を記述します。
- **`peak_ceiling_db`**（既定 −1）：安全上限です。ピークが超えた場合だけ全体を下げ、小さい音を持ち上げることはありません。正規化は `process_audio` で行います。
- **`process_audio` の正規化**：効果音には `peak` がよく使われます。`loudness` は目標 LUFS に合わせます。目安は配信・動画 −14、ゲーム BGM −16、放送 −23 です。

生成ファイルは 44.1 kHz 24-bit ステレオ WAV で、このフォルダの `outputs/` に保存され、それぞれ隣に `<ファイル名>.json` が付きます。後処理したファイルには、元の生成情報が `source` として残ります。

プロンプト・シード・モデルは各ファイル自体のタグ（WAV INFO、FLAC と OGG のコメント、MP3 の ID3）にも書き込まれるので、音声だけをゲームエンジンや編集ソフトにコピーしても残ります。MP3 のコメントタグには ffmpeg が必要です。

- **`model`**（generate と edit）：その呼び出しだけ `medium`・`sm-music`・`sm-sfx` を使います。小さいモデルは数倍速く、下書きに向いています（最大 120 秒）。同じシードでもモデルが違えば別の音になります。まだディスクにない重みは初回に自動でダウンロードされます（macOS で各 約 1.3 GB）。
</details>

## 🎛️ スタジオデスクと Mac アプリ

MCP ツールのほかに、チャットクライアントなしで生成・試聴・編集・書き出しができるブラウザ用の小さなスタジオがあります。同じツールを使い、同じ `outputs/` フォルダに書き込みます。

```bash
.venv/bin/audio-studio-mcp --ui            # http://127.0.0.1:8787/ を開きます
.venv/bin/audio-studio-mcp --ui 8790 --no-browser
```

Mac ではネイティブのウィンドウにできます。ビルドには Xcode Command Line Tools と macOS 14 以降が必要です。

```bash
macos/build-app.sh                         # このフォルダに「Audio Studio.app」を作成
open "Audio Studio.app"                     # または「Open Audio Studio.command」をダブルクリック
```

アプリは 8787〜8796 の空いているポートでスタジオを起動し、終了時に停止します。すでにスタジオが動いている場合はそれを使い、終了しても止めません。書き出しと保存は macOS の保存パネルで行います。サーバーのログは `~/Library/Logs/Audio Studio.log` にあります。

スタジオは `127.0.0.1` でのみ待ち受け、ほかのサイトからのリクエストは拒否します。ブラウザで開いている Web ページから操作されることはありません。1 つのプロセスでは `--ui` と `--http` のどちらか一方だけを使ってください。

<details>
<summary><b>デスクでできること</b></summary>

- **1 回のリクエストのテイクはまとめて表示します。** A〜D のボタンか 1〜4 キーで切り替えられ、再生位置はそのままなので聴き比べができます。
- **Remix**は、テイクのプロンプト・種類・長さ・テンポ・設定をコンポーザーに読み込みます。「Same seed」にチェックすると同じテイクをもう一度作れます。
- リールの**名前変更・スター・検索・絞り込み**ができます。「Move to Trash」は表示されるメッセージから取り消せます。「Keep only B」は同じリクエストのほかのテイクを片付けます。
- **進捗**は実行中のテイクと、ウォームな実行を一度計測したあとはおおよその残り時間を表示します。複数テイクのときは今のテイクのあとで止め、できた分を残せます。
- **プロンプトの補助:** 単語数、歌声に関する語や英語以外のプロンプトへの注意、モデルが実際に読むテキストを表示します。
- **書き出しプリセット**（ゲーム効果音・ゲームループ・動画）。前回の設定を覚えています。「Hear the seam」で、書き出す前にループの終わりから頭へのつながりを確認できます。
- **読み込み:** 読み込みボタンか、リールへのドロップで WAV・FLAC・OGG・MP3・AIFF・M4A などを取り込めます。WAV・FLAC・OGG・MP3 はそのまま、ほかの形式は WAV になります。取り込んだ音声も、ほかのテイクと同じように延長・リスタイル・部分再生成・書き出しができます。
- **下書き:** 「Draft」をオンにすると、種類に合った小さいモデルで生成します（数倍速い）。下書きの「Make final」から、フルモデルで新しいテイクを作るか、「Keep this shape」で下書きの形を保ったままフルモデルでリスタイルできます。
- **曲:** 「Song」タブで ACE-Step 1.5（MIT ライセンス）による歌入りの曲を作れます。スタイルを書き、`[verse]` / `[chorus]` タグ付きの歌詞を入れるか、空にしてインストにし、言語を選ぶか自動判定にします。しばらく使っていなかった後の最初の曲はモデルの読み込みに約 1 分かかり、その後 30 秒の曲は M シリーズの Mac で約 20 秒です。「Write lyrics」は ACE-Step のプランナーで歌詞を下書きします（「Xmas」のような短いアイデアなら、スタイルも詳しくします）。セクションタグのない歌詞には `[verse]` タグが付きます。タグ付きの歌詞のほうがずっと確実に歌われるためです。また 30 秒より短い曲は、歌が始まる前に終わりがちです。
- **モデル:** 「Settings > Models」で各モデルのダウンロード・確認・削除ができます。Stable Audio 3 medium（6.9 GB、必須）、2 つの小さい下書き用モデル（各 1.4 GB、一部のファイルを共有）、ACE-Step 1.5（ランタイム、turbo レンダラー、1.7B ソングプランナー込みで約 11 GB）。曲には、より速い 0.6B プランナー（1.4 GB）や、より大きい XL turbo レンダラー（20 GB、約 10 倍遅い）も使えます。「Use」でどれを使うか選べます。ダウンロードは進捗を表示し、止めても続きから再開し、1 つずつ実行されます。medium を削除すると、もう一度ダウンロードするまで生成できなくなります。削除前にデスクが警告します。
- **プロンプトライブラリ:** プロンプト下の「Save」か、テイクのメニューの「Save prompt…」で、名前・タグ・必要ならシードと一緒に保存します。「Library」から開き、検索やタグで絞り込み、JSON ファイルとして書き出し・読み込みして共有できます。ライブラリはすべてのプロジェクトで共通です。
- **ライト／ダーク**はシステムに合わせます。Mac アプリはバックグラウンドでテイクが終わると通知と Dock のバッジで知らせます。

キー: <kbd>Space</kbd> 再生／一時停止、<kbd>↑</kbd> <kbd>↓</kbd> テイク間の移動、<kbd>1</kbd>〜<kbd>4</kbd> テイクの選択、<kbd>S</kbd> スター、<kbd>L</kbd> ループ再生、<kbd>/</kbd> 検索、<kbd>⌘</kbd><kbd>↩</kbd> 生成。
</details>

## ⚙️ 設定

<details>
<summary><b>環境変数</b></summary>

| 環境変数 | 既定値 | 説明 |
|---|---|---|
| `AUDIO_STUDIO_OUTPUT_DIR` | `<repo>/outputs` | 音声の出力先 |
| `AUDIO_STUDIO_IDLE_UNLOAD_MIN` | `10` | 何分使われなかったらモデルを解放するか（`0` = 解放しない） |
| `AUDIO_STUDIO_SA3_MODEL` | `medium` | `medium`（最高品質、最長 380 秒）、`sm-music` または `sm-sfx`（小型・高速、最長 120 秒） |
| `AUDIO_STUDIO_MLX_CACHE_GB` | `1` | macOS：MLX のバッファキャッシュ上限。設定しないと、長い曲の生成後に約 6 GB 余分に残ることがあります |
| `AUDIO_STUDIO_DEVICE` | CUDA があれば `cuda` | Windows/Linux：PyTorch のデバイス。`cuda`、`cuda:1`、`cpu` など |
| `AUDIO_STUDIO_SA3_DIR` | `<repo>/vendor/stable-audio-3` | 別の stable-audio-3 チェックアウトを使う |
| `AUDIO_STUDIO_BACKEND` | `auto` | `auto`、`sa3-mlx`（Apple Silicon）、`sa3-torch`（PyTorch、NVIDIA） |
| `AUDIO_STUDIO_FFMPEG` | `PATH` 上の `ffmpeg` | ffmpeg のパス |
| `AUDIO_STUDIO_ACE_DIR` | `<repo>/vendor/ace-step` | ACE-Step 1.5 本体・Python 環境・重みの置き場所 |
| `AUDIO_STUDIO_LIBRARY` | アプリデータのフォルダ | スタジオデスクのプロンプトライブラリのファイル。macOS: `~/Library/Application Support/Audio Studio/prompts.json` |

`claude mcp add ... -e 名前=値` で渡すか、クライアント設定の `env` に書きます。
</details>

<details>
<summary><b>複数のセッションで 1 つのサーバーを共有する</b></summary>

通常はクライアントのセッションごとにサーバープロセスが起動します。モデルは最初の呼び出しで読み込まれ、アイドル時間が過ぎると解放されます。すべてのセッションで常駐プロセスを 1 つだけ使いたい場合は、ローカル HTTP サーバーとして起動します。待ち受けは `127.0.0.1` のみです。

```bash
.venv/bin/audio-studio-mcp --http 8765 --preload
claude mcp add --scope user --transport http audio-studio http://127.0.0.1:8765/mcp
```

Windows では `.venv\Scripts\audio-studio-mcp.exe --http 8765 --preload` で起動します。
</details>

## ⚡ パフォーマンス

M1 Mac 16 GB、medium モデル：

| 内容 | 所要時間 |
|---|---|
| コールドスタート、3 秒の効果音 × 2 | 約 13 秒 |
| ウォーム、20 秒の音楽 | 約 10 秒（実時間の 2 倍速） |
| 35 秒まで延長（エンコーダーの初回読み込みを含む） | 約 27 秒 |
| `sm-music` でウォーム、15 秒の音楽 | 約 1 秒 |

Windows + RTX 3060 12 GB、medium モデル：

| 内容 | 所要時間 |
|---|---|
| コールドスタート、3 秒の効果音 × 2（約 20 秒のモデル読み込みを含む） | 約 25 秒 |
| ウォーム、20 秒の音楽 | 約 1.3 秒 |
| ウォーム、30 秒まで延長 | 約 2.2 秒 |
| ウォーム、380 秒の音楽（最大） | 約 15 秒 |
| `sm-music` でウォーム、15 秒の音楽 | 約 0.7 秒 |

Mac ではモデルを読み込んでいる間、約 5〜7 GB のメモリを使います。RTX 3060 では medium モデルの VRAM 使用量のピークが約 5.3 GB でした。アイドル時間の経過、または `unload_models` で解放されます。

## 📝 プロンプトのコツ

<details>
<summary><b>公式 Stable Audio 3 プロンプトガイドより</b></summary>

1. **英語で 1〜2 文、約 45 語まで。** vocals、singer、lyrics など歌に関する語は避けます。
2. **音楽：** ジャンル＋形容詞 → メイン楽器 → 補助的なレイヤー → ドラム／リズム → ムード。テンポは `bpm` で指定します。
   > Lo-fi hip-hop chill track with mellow electric piano, soft vinyl crackle, low-pass filtered drums and soft plucked bass for a relaxed, dreamy vibe.
3. **効果音：** 音源、動作、素材、空間の 4 項目を埋めます。
   > source: glass bottle / action: shattering on impact, fragments scattering / material: thick green glass, sharp bright transient / space: concrete floor, close-up, dry
4. **長さは内容に合わせる：** 衝撃音 1〜3 秒、動作 3〜6 秒、環境音 6〜15 秒以上、ループ 6〜20 秒、フル楽曲 120〜300 秒（最大 380 秒）。
5. **秒単位の構成指示**（「15 秒でクライマックス」など）は確実には守られません。まず生成してから `inpaint` や `continue` で調整します。
6. 既定の `steps=8`、`cfg=1.0` が公式設定です。プロンプトへの忠実度を上げたい場合や `negative_prompt` を効かせたい場合は、`cfg` を 3〜7 にします（約 2 倍遅くなります）。
7. シードによって結果が大きく変わります。`variations` を 2〜4 にして、いちばん良いものを選びましょう。

ガイド全文は、サーバーの instructions としてクライアントにも送られます。
</details>

## ❓ FAQ

<details>
<summary><b>Windows、Linux、Intel Mac で動きますか？</b></summary>

**Windows：** NVIDIA GPU があれば動きます。[クイックスタート](#windowsnvidia-gpu)を参照してください。

**Linux：** NVIDIA GPU なら同じ PyTorch バックエンドで動くはずですが、未テストで、インストーラーもまだありません。上流のランタイムを `vendor/stable-audio-3` に（`install.sh` で固定しているコミットで）clone し、`uv sync --extra cuda` と `hf auth login` を実行してください。

**Intel Mac と AMD GPU** には対応していません。
</details>

<details>
<summary><b>Apple Silicon の Mac なのに「Intel Macs are not supported」と出ます</b></summary>

Rosetta で動く x86_64 版の Python（たとえば `/usr/local` にある Intel 版 Homebrew の Python）で環境が作られ、MLX がインストールされなかったのが原因です。現在の `install.sh` は uv に arm64 の Python を指定し、そうした `.venv` は作り直すので、`./install.sh` を実行し直せば直ります。`UV_PYTHON` を自分で設定している場合は arm64 版を指定してください：`UV_PYTHON=cpython-3.11-macos-aarch64 ./install.sh`
</details>

<details>
<summary><b>歌入りの曲は作れますか？</b></summary>

作れません。Stable Audio 3 が生成するのはインストと効果音だけで、聞き取れる歌詞は歌えません。
</details>

<details>
<summary><b>生成した音声は商用利用できますか？</b></summary>

このプロジェクトのコードは MIT ライセンスです。モデルの重みには [Stability AI Community License](https://huggingface.co/stabilityai/stable-audio-3-optimized) が適用され、モデルと生成物の利用条件はこのライセンスで決まります。商用利用の前に必ず確認してください。執筆時点では、年間収益 100 万米ドル未満の個人・組織による商用利用が認められています。
</details>

<details>
<summary><b>メモリ 8 GB の Mac でも使えますか？</b></summary>

テストしていません。medium モデルは読み込まれている間、約 5〜7 GB 使うため、16 GB を推奨します。小型の `sm-music` / `sm-sfx` モデルはもっと軽量です。
</details>

<details>
<summary><b>ループの継ぎ目でプチッと音がします。</b></summary>

ループには WAV か OGG を使ってください。MP3 は先頭と末尾に無音のパディングが入るので、シームレスにループできません。`loop_crossfade_ms` を長くするか、小節の区切りでカットするようモデルに頼む方法もあります。
</details>

## 🗺️ ロードマップ

- [x] Apple Silicon バックエンド（Stable Audio 3、MLX）
- [x] NVIDIA GPU 向けの Windows バックエンド（Stable Audio 3、PyTorch）
- [ ] LoRA 対応（上流のランタイムは対応済み）

Issue やプルリクエストを歓迎します。

## ⭐ Star で応援する

Audio Studio で作った音を実際に使ってもらえたなら、[リポジトリページ](https://github.com/kanaworksai-hue/audio-studio-mcp)上部の **⭐ Star** を押してもらえるとうれしいです。無料で 1 秒で終わりますが、効果は見た目以上です：

- **もっと多くの人に届きます。** Star が増えるほど GitHub 上で見つけてもらいやすくなり、ゲームや動画を作る人に広がります。
- **更新の励みになります。** Star は「使っている人がいる」という何よりのサインです。次のアップデート（LoRA 対応など）を進める力になります。

ほかの応援方法：不具合やアイデアは [Issue](https://github.com/kanaworksai-hue/audio-studio-mcp/issues) へどうぞ。作った音を X でシェアして [@KanaWorks_AI](https://x.com/KanaWorks_AI) を付けてもらえるのも大歓迎です。

## 🛠️ 開発

```bash
uv run pytest                              # オフラインテスト（モデル不要）
uv run ruff check                          # lint
.venv/bin/python scripts/smoke_test.py     # 実モデルでのエンドツーエンドテスト（M1 で約 30 秒）
```

Windows では `.venv\Scripts\python scripts\smoke_test.py`（RTX 3060 で約 45 秒、モデル読み込みを含む）。

```
src/audio_studio_mcp/
  server.py            MCP ツール（バックエンド非依存）
  studio.py            スタジオデスクのサーバー（--ui）
  ui/                  スタジオデスクのページ・スクリプト・スタイル・同梱フォント
  prompts.py           プロンプトの組み立てと、クライアントに送る説明
  post.py              後処理と書き出し
  backends/base.py     バックエンドのインターフェース
  backends/sa3_mlx.py  Apple Silicon 上の Stable Audio 3（MLX）
  backends/sa3_torch.py  NVIDIA GPU 上の Stable Audio 3（PyTorch）
```

新しいプラットフォームは、`backends/` にバックエンドとして追加します。

## 📄 ライセンスとクレジット

- **このプロジェクト：** [MIT](LICENSE)
- **Stable Audio 3 ランタイム：** インストール時に `vendor/` へダウンロードされます。© Stability AI、MIT ライセンスです。
- **モデルの重み：** [Stability AI Community License](https://huggingface.co/stabilityai/stable-audio-3-optimized) が適用されます。重みは Hugging Face からダウンロードされ（macOS：`stable-audio-3-optimized`、Windows：`stable-audio-3-medium` と小型モデル）、本プロジェクトでは配布していません。
- **ブランド：** KanaWorks_AI の名称、ロゴ、Kana のキャラクターの権利は東京AI映像合同会社に帰属し、MIT ライセンスの対象**外**です。詳しくは [docs/brand](docs/brand/README.md) を参照してください。
- **使用している技術：** [Stable Audio 3](https://github.com/Stability-AI/stable-audio-3)、[MLX](https://github.com/ml-explore/mlx)、[PyTorch](https://pytorch.org)、[Model Context Protocol](https://modelcontextprotocol.io)

本プロジェクトは独立したプロジェクトであり、Stability AI、Apple、NVIDIA、Anthropic とは関係がなく、その承認も受けていません。

<br>

<div align="center">

<a href="https://x.com/KanaWorks_AI"><img src="docs/brand/kana-wave.png" width="150" alt="手を振る KanaWorks_AI のマスコット Kana"></a>

<p><b><a href="https://x.com/KanaWorks_AI">KanaWorks_AI</a> が ♥ を込めて制作</b></p>

<p><sub>Audio Studio が役に立ったら ⭐ で応援してください。更新の励みになり、他の人にも見つけてもらいやすくなります。ほかのプロジェクト：<a href="https://github.com/kanaworksai-hue">github.com/kanaworksai-hue</a></sub></p>

</div>
