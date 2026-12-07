# Contributing

Thanks for helping make Wall Engine Editor & Upscaler better. Bug fixes, features, better models, translations and docs are all welcome.

New here, or building with an AI assistant? Read **[about/](../about/)** first. It explains the whole project in a few short pages.

## Ways to help

| You want to… | Do this |
|---|---|
| Report a bug | Open a [bug report](../../../issues/new/choose). Include steps, what you expected, and the log (Show Log button). |
| Suggest a feature | Open a [feature request](../../../issues/new/choose). |
| Fix a dead model link | Edit [`models.json`](../models.json) and open a pull request. See [about/MODELS_JSON.md](../about/MODELS_JSON.md). |
| Write code | Follow the steps below. |
| Pick something to do | Look for [`good first issue`](../../../labels/good%20first%20issue) and [`help wanted`](../../../labels/help%20wanted). |

## How to send a change

1. **Fork** the repository and clone your fork.
2. Create a branch: `git switch -c fix/short-name`.
3. Make your change and **run the tests** (below).
4. Push the branch and open a **pull request** to `main`. Fill in the checklist.
5. A maintainer reviews it. Small, focused pull requests are merged fastest.

`main` is protected: nobody pushes to it directly, every change goes through a pull request.

## Set up

Windows 10 or 11 and Python 3.11.

```powershell
git clone https://github.com/<your-username>/wall-engine-editor-upscaler.git
cd wall-engine-editor-upscaler
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r source\requirements.txt
cd source\app
python -m weq.app
```

## Run the tests

The tests never download models or FFmpeg and never touch your real settings.

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
$env:WE_SETTINGS_PATH = "$env:TEMP\we_test_settings.json"
$env:WE_OUT_ROOT = "$env:TEMP\we_test_out"
Get-ChildItem source\tests\test_*.py | ForEach-Object { python $_.FullName }
```

Every file should end with `OK` or `35/35 PASS`. Add a test for new logic when you can.

## Rules for code

Short version (full list in [about/RULES.md](../about/RULES.md)):

- No hard-coded colours or pixel sizes in the UI. Use the theme tokens and font-based sizing.
- Rows of buttons must wrap, text must wrap, and text must keep good contrast in every theme.
- UI code lives in `source/app/weq/`. Conversion, upscaling and settings live in `source/core/we_*.py` and must not import the UI.
- `we_tex.py`, `we_unpack.py` and `we_convert.py` are the core pipeline. Change them only to fix a real, reproducible bug, and explain it in the pull request.
- Never commit build output (`.exe`, `.msi`, release `.zip` packages), your settings, or anything with personal paths, keys or tokens. Add a model to `models/` only if its licence allows sharing, and credit it in [MODELS.md](../MODELS.md).

## License of contributions

This project uses the [PolyForm Noncommercial License 1.0.0](../LICENSE). By submitting a pull request, you agree to license your contribution under the project's PolyForm Noncommercial 1.0.0 license, and that it may be included and changed in this project. Do not submit code you do not have the right to share.

## Be kind

Please follow the [Code of Conduct](CODE_OF_CONDUCT.md).
