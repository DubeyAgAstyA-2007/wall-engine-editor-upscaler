<div align="center">

<img src="source/assets/banner.png" alt="Wall Engine Editor & Upscaler" width="100%" />

<br />

**Unpack Steam Workshop wallpapers into editable projects, resize them to fit your screen, and upscale them with AI. Everything runs on your own PC.**

[![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)](#install)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](#run-from-source)
[![Qt](https://img.shields.io/badge/UI-Qt%20(PySide6)-41CD52?logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![AI](https://img.shields.io/badge/AI%20upscaling-Real--ESRGAN%20%2B%20Vulkan-7c3aed)](MODELS.md)
[![License: PolyForm Noncommercial](https://img.shields.io/badge/License-PolyForm%20Noncommercial-orange.svg)](LICENSE)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](.github/CONTRIBUTING.md)

[**Download**](../../releases/latest) · [Features](#features) · [Install](#install) · [Custom AI models](#use-your-own-ai-model) · [Contribute](#contribute) · [FAQ](#faq) · [About folder](about/)

<br />

<img src="source/assets/screenshots/main.png" alt="Main window: drop area, queue, presets and AI upscaling options" width="62%" />
<img src="source/assets/screenshots/settings.png" alt="Settings: live theme preview and theme picker" width="36%" />

</div>

---

## Why this exists

Wall Engine is a tool for repacking and editing the wallpaper files of Wallpaper Engine. Many Workshop wallpapers ship huge textures that will not open in the editor, or they are too small for your monitor. This app turns a downloaded wallpaper into a normal, editable project and makes it fit your screen, with no command line.

People usually search for: *how to edit a Steam Workshop wallpaper*, *unpack scene.pkg*, *convert .tex to png*, *wallpaper too big to open*, *upscale a wallpaper to 4K*, *make a wallpaper fit ultrawide*. This is the tool for that.

## Features

| | |
|---|---|
| **Unpack** | Opens `scene.pkg` and rebuilds an editable project in your `projects/myprojects` folder. |
| **Convert textures** | Turns `.tex` files back into normal `.png` / `.jpg` images. |
| **Resize to fit** | Pick a preset (1080p, 1440p, ultrawide, 4K, phone) or type your own resolution. |
| **Size limit** | Set a size for the whole folder and the app compresses to match it. |
| **AI upscaling** | Real-ESRGAN on your graphics card (NVIDIA, AMD or Intel). Several models to choose from. |
| **Custom models** | Add your own ncnn upscaling model (`.param` + `.bin`). [How to](#use-your-own-ai-model) · [Examples](#example-models-for-different-uses) |
| **Ultrawide fill** | AI paints the extended sides of a scene wallpaper for ultrawide screens. |
| **Library** | Browse your installed Workshop wallpapers, search, filter and queue many at once. |
| **Drag and drop** | Drop a wallpaper folder onto the window to add it to the queue. |
| **Themes** | Cyberpunk and One UI looks, dark or light, with your own colours. |

## Install

Download from the **[latest release](../../releases/latest)**. Pick one:

| File | For | Notes |
|---|---|---|
| `WallEngineEditor-<version>-x64.msi` | Most people | Installs for your user only (no administrator needed). Adds Start menu and desktop shortcuts and appears in *Settings → Apps* so you can uninstall it. |
| `WallEngineEditor-<version>-portable.zip` | No install | Unzip anywhere and run `WallEngineEditor.exe`. |

> **Windows SmartScreen:** the app is not code-signed, so Windows may say "unknown publisher". Choose *More info → Run anyway*, or build it from source yourself.

**First run:** open **Settings → Locations** and point the app at your wallpaper app folder. In Steam: right-click the app → *Manage* → *Browse local files*, then choose that folder. The first-run window and Settings both have a **Show me how, with pictures** drop-down that walks you through it.

AI upscaling needs a Vulkan-capable graphics card. Models are not bundled; download the ones you want from **Settings → Upscaler**.

## AI models: nothing is re-hosted

This repository contains **no model files**. The app downloads each model straight from its official page, and every model is listed with author, license and link in **[MODELS.md](MODELS.md)**. The list lives in [`models.json`](models.json). The app reads it at start-up, so names, descriptions and links can be corrected here without a new release.

> Some community models are licensed **non-commercial**. They are fine for personal wallpapers. Check [MODELS.md](MODELS.md) before using their output commercially.

## Use your own AI model

The app loads **ncnn** models only. A model is a pair of files with the same name:

| File | What it is |
|---|---|
| `my_model.param` | the network structure |
| `my_model.bin` | the trained weights |

1. Put both files in one folder.
2. Open **Settings → Upscaler → Add custom model…** and choose that folder (or the `.param` file).
3. The model appears in the list and can be picked like any other.

**Not supported directly:** `.pth` / `.pt` (PyTorch), `.safetensors` and `.onnx` upscaler files. Convert them to ncnn first, for example with [chaiNNer](https://github.com/chaiNNer-org/chaiNNer). Most models on [OpenModelDB](https://openmodeldb.info/) are `.pth` and need this step. Ready-made ncnn files can be found in [upscayl/custom-models](https://github.com/upscayl/custom-models).

The model must be an image **super-resolution** model (Real-ESRGAN style). Check its license before you use it.

### Example models for different uses

Examples only; none are included or hosted here. **NC** = non-commercial license.

| Use | Model | Author | License | Format on official page |
|---|---|---|---|---|
| Anything, when unsure | [Real-ESRGAN x4plus](https://github.com/xinntao/Real-ESRGAN) | Xintao Wang et al. | BSD-3-Clause | ncnn, ready to use |
| Anime and drawn art | [Real-ESRGAN x4plus anime](https://github.com/xinntao/Real-ESRGAN) | Xintao Wang et al. | BSD-3-Clause | ncnn, ready to use |
| Anime, cartoons and text | [4x-AnimeSharp](https://openmodeldb.info/models/4x-AnimeSharp) | Kim2091 | CC-BY-NC-SA-4.0 (NC) | `.pth`, convert first |
| Game screenshots, 3D renders | [4x-UltraSharp](https://openmodeldb.info/models/4x-UltraSharp) | Kim2091 | CC-BY-NC-SA-4.0 (NC) | `.pth`, convert first |
| Landscapes and textures | [4x-Remacri](https://openmodeldb.info/models/4x-Remacri) | FoolhardyVEVO | CC-BY-NC-SA-4.0 (NC) | `.pth`, convert first |
| Realistic photos, faces, nature | [4x-ClearRealityV1](https://openmodeldb.info/models/4x-ClearRealityV1) | Kim2091 | CC-BY-NC-SA-4.0 (NC) | `.pth` (SPAN), convert first |
| Compressed / JPEG images | [4x-NMKD-Siax-CX](https://openmodeldb.info/models/4x-NMKD-Siax-CX) | Nmkd | WTFPL | `.pth`, convert first |
| Real-life video, fast | [4x-LSDIRCompactC3](https://openmodeldb.info/models/4x-LSDIRCompactC3) | Helaman | CC-BY-4.0 | `.pth`; ncnn copy in [upscayl/custom-models](https://github.com/upscayl/custom-models) |

Some of these are already in the app's list (General, Anime, Ultra Sharp, Remacri, Real-life video). Not every architecture converts to ncnn cleanly; if a converted model fails, try another.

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

## New here? Your first contribution in 10 minutes

No experience with this code is needed. Follow these steps in order.

1. **Install the tools:** [Python 3.11](https://www.python.org/downloads/) and [Git](https://git-scm.com/downloads). Both have normal installers.
2. **Get the code:** click **Fork** on GitHub, then clone *your* fork (the commands under [Run from source](#run-from-source)).
3. **Start the app:** `python -m weq.app` (from `source\app`). If a window opens, your setup works.
4. **Find something small:** open an issue labelled [`good first issue`](../../labels/good%20first%20issue), or fix a typo or a dead link in [`models.json`](models.json).
5. **Know where things live:**
   - the look and the screens are in `source/app/weq/`
   - the unpacking, converting and upscaling logic is in `source/core/` (no UI code there)
   - every screen has a test in `source/tests/`
6. **Make your change** on a new branch: `git checkout -b my-fix`.
7. **Run the tests** before you commit. In PowerShell, from the repo folder:
   ```powershell
   $env:QT_QPA_PLATFORM = "offscreen"
   Get-ChildItem source\tests\test_*.py | ForEach-Object { python $_.FullName }
   ```
   Each file should end with `OK` or `PASS`. Tests never download anything and never touch your real wallpapers.
8. **Open a pull request** and fill in the short template. Small pull requests get reviewed fastest.

Stuck? Open an issue and say what you tried. Questions are welcome. The [about/](about/) folder explains the project, the rules and the test set-up in short pages.

## Contribute

Fixes, features, better models, translations and docs are all welcome.

- Read **[CONTRIBUTING](.github/CONTRIBUTING.md)** (set-up, tests, pull request checklist).
- New to the code, or working with an AI assistant? Start with the **[about/](about/)** folder. It explains the whole project in a few short pages.
- Look for issues labelled [`good first issue`](../../labels/good%20first%20issue) and [`help wanted`](../../labels/help%20wanted).
- Found a dead model link? Edit [`models.json`](models.json) and open a pull request.

```text
.
├── README.md          this page
├── LICENSE            PolyForm Noncommercial 1.0.0
├── MODELS.md          every model: author, license, official link
├── models.json        the model list the app reads at start-up
├── about/             short guides for contributors and AI assistants
├── .github/           contributing guide, issue and PR templates, CI
└── source/            all the code
    ├── app/weq/       the Qt user interface
    ├── core/          conversion, upscaling and settings (no UI)
    ├── assets/        logo, icon, fonts, how-to pictures
    ├── tests/         automated tests (never download anything)
    └── build/         build script and Windows installer definition
```

## FAQ

**Does it change my original wallpaper?** No, unless you turn on *Delete original after conversion*. It writes a new project next to it.

**Does it need internet?** Only to download models and FFmpeg and to refresh the model list. Converting and upscaling work offline.

**Video wallpapers?** Video upscaling needs FFmpeg. The app can download it for you from Settings → Upscaler.

**Is it safe?** Downloads are https only and checked by size and hash. The app never uploads your files. See [SECURITY](.github/SECURITY.md).

## Credits

Real-ESRGAN by Xintao Wang et al., Upscayl, OpenModelDB authors, LaMa by the advimman team and the Carve ONNX export. Fonts: Orbitron, Rajdhani and Share Tech Mono (SIL Open Font License, copies in `source/assets/fonts`). Full list with licenses in [MODELS.md](MODELS.md).

Wall Engine is an independent project. It is not affiliated with, endorsed by or connected to Wallpaper Engine, Steam or their makers. "Wallpaper Engine" and "Steam" are trademarks of their respective owners and are named here only to say which files this tool works with.

## License

[PolyForm Noncommercial License 1.0.0](LICENSE): free for personal and other non-commercial use. You may not sell it or use it to make money. Each AI model keeps its own license; see [MODELS.md](MODELS.md).
