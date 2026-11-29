# About this project (start here)

Short guides for new contributors and for anyone coding with an AI assistant. Read them in this order. Each takes about two minutes.

| File | What you learn |
|---|---|
| [PROJECT.md](PROJECT.md) | What the app does, who uses it, the words used (glossary) |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Where every piece of code lives and how a wallpaper flows through it |
| [RULES.md](RULES.md) | The rules every change must follow (UI, safety, core pipeline) |
| [TESTING.md](TESTING.md) | How to run and write tests, and how to check the UI by eye |
| [MODELS_JSON.md](MODELS_JSON.md) | How the AI model list works and how to edit it |
| [BUILD_AND_RELEASE.md](BUILD_AND_RELEASE.md) | How to build the `.exe`, `.zip` and `.msi` and publish a release |
| [VIBE_CODING.md](VIBE_CODING.md) | A ready-to-paste briefing and prompts for AI coding assistants |

## 60-second summary

- **What:** a Windows desktop app (Python 3.11 + Qt/PySide6) that unpacks Steam Workshop wallpapers, converts their textures, resizes them, and upscales them with AI.
- **Where the code is:** `source/app/weq` is the window and screens, `source/core/we_*.py` is the logic. The logic never imports the UI.
- **How to run:** `cd source\app` then `python -m weq.app`.
- **How to test:** run every `source/tests/test_*.py` with `QT_QPA_PLATFORM=offscreen`. Tests never download anything.
- **License:** PolyForm Noncommercial 1.0.0. Free to use and change for non-commercial purposes; no selling.
- **Never commit:** models, FFmpeg, `.exe` / `.msi` / `.zip`, personal settings, or file paths with a user name.
