# Testing

## Run everything

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
$env:WE_SETTINGS_PATH = "$env:TEMP\we_test_settings.json"
$env:WE_OUT_ROOT = "$env:TEMP\we_test_out"
Get-ChildItem source\tests\test_*.py | ForEach-Object { python $_.FullName }
```

Each file prints `OK` (or `35/35 PASS` for `test_core.py`). Any `FAIL` or traceback is a problem. GitHub runs the same thing on every pull request (`.github/workflows/tests.yml`).

## What each file covers

| File | Covers |
|---|---|
| `test_core.py` | Theme, widgets, log, queue model, workers, scanning |
| `test_catalogue.py` | Model list, `models.json` rules and validation, deleting models |
| `test_settings.py` | Settings window, Appearance and Upscaler tabs, no horizontal overflow in all themes |
| `test_screens.py` | Main screens at several widths, nothing cut off |
| `test_dialogs.py` | The pop-up dialogs |
| `test_simple_widgets.py` | Small reusable widgets |
| `test_delete_original.py` | Safe deleting of the original after conversion |

## Rules for tests

- **Never download** a model, the engine or FFmpeg. Fake the files instead.
- **Never use real settings.** Always set `WE_SETTINGS_PATH` and `WE_OUT_ROOT` to temporary places.
- A test that waits for the UI should use a short loop that waits for a condition, not one fixed sleep (slow machines).
- Add a test for every new branch, parser or rule, and for every bug you fix.

## Checking the look by eye

Automated tests catch overflow and contrast, not taste. For a UI change:

1. Run the app (`cd source\app`, `python -m weq.app`).
2. Open the changed screen at the smallest window size, a normal size and a wide size.
3. Switch Cyberpunk and One UI, dark and light.
4. Check text is readable and nothing is cut off, then attach screenshots to your pull request.

## Not covered by automatic tests

Real downloads, real GPUs, real Windows display scaling and real conversions of large wallpapers. Say in your pull request what you tried by hand.
