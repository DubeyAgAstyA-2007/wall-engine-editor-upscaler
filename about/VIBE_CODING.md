# Coding with an AI assistant

Paste the briefing below at the start of a session with any AI coding assistant, then describe your change in plain words.

## Briefing (copy this)

```text
Project: Wall Engine Editor & Upscaler, a Windows desktop app (Python 3.11, PySide6 Qt UI).
It unpacks Steam Workshop wallpapers, converts .tex textures to images, resizes them and upscales them with AI (Real-ESRGAN ncnn on the GPU).

Read first: about/ARCHITECTURE.md and about/RULES.md.

Layout: source/app/weq = UI. source/core/we_*.py = logic (must not import the UI). source/tests = tests. models.json = model list.
Run: cd source\app ; python -m weq.app
Test: set QT_QPA_PLATFORM=offscreen, WE_SETTINGS_PATH and WE_OUT_ROOT to temp paths, then run each source/tests/test_*.py.

Hard rules:
- No hard-coded colours or pixel sizes in the UI; use theme tokens and font-based sizing. Rows wrap. Contrast at least 4.5:1 in all four looks.
- Do not change we_tex.py, we_unpack.py or we_convert.py unless fixing a reproducible bug.
- Tests must never download anything or touch real settings.
- Never add model files, FFmpeg, .exe/.msi/.zip, secrets or personal paths to the repo.
- License is PolyForm Noncommercial 1.0.0; do not add incompatible code.
- Keep the change small and focused. Add or update a test.

Before you say you are done: run the tests and tell me honestly what passed, failed or was not tested.
```

## Good prompts

| Goal | Prompt |
|---|---|
| Fix a bug | "Here is the log: … Find the real cause in the code before changing anything, then fix it with the smallest change and add a test." |
| Add a UI option | "Add an option X to the Settings → Upscaler tab. Follow RULES.md for UI. Show me where you put it and how it is saved." |
| Add a model | "Add this model to models.json and MODELS.md. Official page: … Read the license from that page; do not upload the model." |
| Review | "Review my diff against about/RULES.md. List problems by severity. Do not rewrite anything." |
| Understand | "Explain how the Start button leads to a converted project, with file and function names." |

## Common AI mistakes to watch for

- Hard-coded colours or sizes "just to make it look right".
- Putting logic into the UI files, or importing `weq` from the core.
- Tests that download models or use your real settings.
- Claiming "all tests pass" without running them.
- Adding big dependencies for small jobs.
- Committing generated files, build output or personal paths.

## Before you open a pull request

Run the tests, look at the changed screen in a dark and a light theme, and read your own diff once. Remove anything you did not mean to change.
