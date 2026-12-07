<h1 align="center">Wall Engine</h1>

<p align="center">
  <img src="source/assets/banner.png" alt="Wall Engine Editor &amp; Upscaler" width="100%" />
</p>

<p align="center">
  <strong>Unpack Steam Workshop wallpapers into editable projects, resize them to fit your screen and upscale them with AI. Everything runs on your own PC.</strong>
</p>

<p align="center">
  <a href="../../releases/latest"><img src="https://img.shields.io/github/v/release/DubeyAgAstyA-2007/wall-engine-editor-upscaler?label=release" alt="Latest release" /></a>
  <a href="#install"><img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&amp;logoColor=white" alt="Windows 10 and 11" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-PolyForm%20Noncommercial-orange.svg" alt="License: PolyForm Noncommercial 1.0.0" /></a>
</p>

<p align="center">
  <a href="../../releases/latest"><strong>Download</strong></a> ·
  <a href="#highlights">Highlights</a> ·
  <a href="#install">Install</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#ai-models">AI models</a> ·
  <a href="#updates">Updates</a> ·
  <a href="#faq">FAQ</a>
</p>

<p align="center">
  <img src="source/assets/screenshots/main.png" alt="Main window: drop area, queue, presets and AI upscaling options" width="80%" />
</p>

---

## Why this exists

Wall Engine repacks and edits the wallpaper files of Wallpaper Engine. Many Workshop wallpapers ship huge textures that will not open in the editor, or are too small for your monitor. Wall Engine turns a downloaded wallpaper into a normal, editable project and makes it fit your screen, with no command line.

Typical jobs: *edit a Steam Workshop wallpaper*, *unpack scene.pkg*, *convert .tex to png*, *open a wallpaper that is too big*, *upscale a wallpaper to 4K*, *make a wallpaper fit an ultrawide screen*.

## Highlights

| | |
|---|---|
| **Unpack** | Opens `scene.pkg` and rebuilds an editable project in your `projects/myprojects` folder. |
| **Convert textures** | Turns `.tex` files back into normal `.png` / `.jpg` images. |
| **Resize to fit** | Presets (1080p, 1440p, ultrawide 1440p) or your own resolution. |
| **Size limit** | Set a size for the whole folder and the app compresses to match it. *Resolution + size* together is marked experimental. |
| **AI upscaling** | Real-ESRGAN on your graphics card (NVIDIA, AMD or Intel through Vulkan), with several models to pick from. |
| **Ultrawide fill** | AI (LaMa) paints the extended sides of a scene wallpaper for ultrawide screens. |
| **Custom models** | Add your own ncnn upscaling model (`.param` + `.bin`). |
| **Library** | Browse installed Workshop wallpapers, search, drag-select and queue many at once; animated previews play on hover; hide the ones you never use. |
| **Themes** | Cyberpunk and One UI looks in Light, Dark or System mode, with your own colours. Every combination is checked for readable contrast. |
| **Animations** | Scan lines, grid drift, button effects and Library hover previews, each with its own switch in **Settings → Animations**. |
| **Updates** | Optional automatic update check, and a model list that can change without a new release. |

<p align="center">
  <img src="source/assets/screenshots/upscaler.png" alt="Settings, Upscaler tab: model list with Refresh list and Download buttons" width="49%" />
  <img src="source/assets/screenshots/animations.png" alt="Settings, Animations tab: a switch for every animation" width="49%" />
</p>

## Install

Download one file from the **[latest release](../../releases/latest)**:

| File | For | What happens |
|---|---|---|
| `WallEngineEditor-<version>-x64.msi` | Most people | Installer for your user only, no administrator needed. Pages: license, install folder, shortcuts (Start menu on, Desktop off), **AI models**. Uninstall from *Settings → Apps* or the *Uninstall* entry in the Start menu folder. |
| `WallEngineEditor-<version>-portable.zip` | No install | Unzip anywhere, then run `Setup.cmd`. It shows the same pages (license, shortcuts, AI models) without installing anything. Or skip it and run `WallEngineEditor\WallEngineEditor.exe` directly. |

Both packages include the [license](LICENSE), which you accept on the first page.

**AI models page.** Tick the upscaling models you want (General is ticked by default). The app downloads them the first time it starts. You can skip any of them: every model can be downloaded later in **Settings → Upscaler**, and models added later show up there too.

> **Windows SmartScreen:** the app is not code-signed, so Windows may say "unknown publisher". Choose *More info → Run anyway*, or build it from source.

## Quick Start

1. Install with the `.msi` or unzip the portable zip and run `Setup.cmd`.
2. Start **Wall Engine**. On first start, point it at your Wallpaper Engine folder. In Steam: right-click Wallpaper Engine → *Manage* → *Browse local files*, then choose that folder. The **Show me how, with pictures** drop-down walks you through it.
3. Drop a wallpaper folder onto the window, or open **Library** and pick wallpapers.
4. Choose a preset (for example **1440p**), and tick **Use AI upscaling** if you want sharper results.
5. Press **Start**. The new project appears in Wallpaper Engine's *myprojects* and in **Converted**.

<p align="center">
  <img src="source/assets/screenshots/settings.png" alt="Settings, Appearance tab: theme, mode and colours" width="70%" />
</p>

## AI models

Copies of every model (unchanged), the Real-ESRGAN ncnn engine (repacked with its licences) and our own small FFmpeg build (source in [`ffmpeg`](ffmpeg)) are kept in the [`models`](models) folder of this repository, and the app downloads them from there (the 208 MB LaMa model is stored in 3 parts, because GitHub allows at most 100 MB per file); if that fails, it falls back to the original source. Every file is checked against a fixed size and hash before use.

The list of models lives in [`models.json`](models.json). The app reads it at start-up, and **Settings → Upscaler → Refresh list** reads it again on demand. Changing that file on GitHub updates names, descriptions, links and new models for everyone who has the app, without a new release.

Every model keeps its own license. Authors, licenses and official pages are listed in **[MODELS.md](MODELS.md)**.

> Some community models are licensed **non-commercial**. They are fine for personal wallpapers. Check [MODELS.md](MODELS.md) before using their output commercially.

AI upscaling needs a Vulkan-capable graphics card. Video wallpapers also need FFmpeg: **Settings → Upscaler** downloads our own small build (FFmpeg 9.1 with x264, GPL-3.0) from the [`models`](models) folder. Its exact source code and build script are in [`ffmpeg`](ffmpeg).

### Use your own AI model

The app loads **ncnn** super-resolution models: a `.param` file (the network) and a `.bin` file (the weights) with the same name.

1. Put both files in one folder.
2. Open **Settings → Upscaler → Add custom model…** and choose that folder (or the `.param` file).
3. The model appears in the list and can be picked like any other.

`.pth`, `.pt`, `.safetensors` and `.onnx` upscalers must be converted to ncnn first, for example with [chaiNNer](https://github.com/chaiNNer-org/chaiNNer). Ready-made ncnn files are in [upscayl/custom-models](https://github.com/upscayl/custom-models). Check each model's license before you use it.

## Updates

<p align="center">
  <img src="source/assets/screenshots/about.png" alt="Settings, About tab: version, GitHub link, automatic update switch and Check for updates button" width="70%" />
</p>

**Settings → About** shows the version and a link to this repository.

- **Check for updates automatically** (on by default): a few seconds after start-up the app asks GitHub for the latest release. If a newer version exists, it asks before doing anything.
- **Check for updates**: checks now. On *Update now*, it downloads the matching package from the release (the `.msi` for installed copies, the portable zip for portable copies), closes the app and installs it. A portable copy restarts by itself once the new files are in place; after an `.msi` update, start the app again.

Updates come only from this repository's releases.

## Run from source

Windows 10/11 and Python 3.11.

```powershell
git clone https://github.com/DubeyAgAstyA-2007/wall-engine-editor-upscaler.git
cd wall-engine-editor-upscaler
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r source\requirements.txt
cd source\app
python -m weq.app
```

Build the `.exe`, zip and installer: see [about/BUILD_AND_RELEASE.md](about/BUILD_AND_RELEASE.md).

Run the tests (PowerShell, from the repo folder). Tests never download anything and never touch your real wallpapers:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
Get-ChildItem source\tests\test_*.py | ForEach-Object { python $_.FullName }
```

## Contribute

Fixes, features, better models, translations and docs are welcome.

- Read **[CONTRIBUTING](.github/CONTRIBUTING.md)** (set-up, tests, pull request checklist).
- New to the code, or working with an AI assistant? Start with the **[about/](about/)** folder. It explains the project in a few short pages.
- Found a dead model link? Edit [`models.json`](models.json) and open a pull request.

```text
.
├── README.md          this page
├── LICENSE            PolyForm Noncommercial 1.0.0
├── MODELS.md          every model: author, license, official link
├── CHANGELOG.md       what changed in each release
├── SUPPORT.md         where to ask for help
├── models.json        the model list the app reads at start-up
├── models/            AI models, the upscaler engine and FFmpeg that the app downloads
├── ffmpeg/            source code and build script of our FFmpeg build (GPL-3.0)
├── about/             short guides for contributors and AI assistants
├── .github/           contributing guide, issue and PR templates, CI
└── source/            all the code
    ├── app/weq/       the Qt user interface
    ├── core/          conversion, upscaling and settings (no UI)
    ├── assets/        logo, icon, fonts, how-to pictures, screenshots
    ├── tests/         automated tests
    └── build/         build scripts and the Windows installer definition
```

## FAQ

**Does it change my original wallpaper?** No, unless you turn on *Delete original after conversion*. It writes a new project next to it.

**Does it need internet?** Only to download models and FFmpeg, refresh the model list and check for updates. Converting and upscaling work offline. Turn off the update check in **Settings → About**.

**Is it safe?** Downloads are https only. Models, the engine and FFmpeg are checked by size and hash; update packages come only from this repository's GitHub releases. The app never uploads your files. See [SECURITY](.github/SECURITY.md).

**Can I add models later?** Yes. **Settings → Upscaler** lists every model with a Download button, whatever you picked in the installer.

## Credits

[Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) by Xintao Wang et al., models by [Philip Hofmann (Helaman)](https://github.com/Phhofm), [Kim2091](https://github.com/Kim2091) and FoolhardyVEVO, [Upscayl](https://github.com/upscayl/upscayl), [LaMa](https://github.com/advimman/lama) and the [Carve ONNX export](https://huggingface.co/Carve/LaMa-ONNX), [ncnn](https://github.com/Tencent/ncnn), [FFmpeg](https://ffmpeg.org/) and [x264](https://www.videolan.org/developers/x264.html). Fonts: Orbitron, Rajdhani and Share Tech Mono (SIL Open Font License, copies in `source/assets/fonts`). Full list with licenses in [MODELS.md](MODELS.md).

Wall Engine is an independent project. It is not affiliated with, endorsed by or connected to Wallpaper Engine, Steam or their makers. "Wallpaper Engine" and "Steam" are trademarks of their respective owners and are named here only to say which files this tool works with.

## License

[PolyForm Noncommercial License 1.0.0](LICENSE): free for personal and other non-commercial use. You may not sell it or use it to make money. Each AI model keeps its own license; see [MODELS.md](MODELS.md).
