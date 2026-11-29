# Architecture

Two layers. The UI calls the core. The core never imports the UI.

```text
source/
├── app/weq/        UI layer (PySide6)
└── core/we_*.py    logic layer (Pillow, numpy, onnxruntime, standard library)
```

## Core (`source/core`)

| File | Job |
|---|---|
| `we_unpack.py` | `unpack(pkg, out)` reads a `scene.pkg` into files |
| `we_tex.py` | `parse` and `decode` turn a `.tex` texture into a Pillow image (protected) |
| `we_convert.py` | The pipeline: `convert(...)` runs unpack, texture conversion, resize, size limit, upscale and writes the project. Also finds the Workshop and projects folders |
| `we_upscale.py` | Model catalogue, engine and FFmpeg download, model install/remove, GPU check, running the upscaler, `models.json` loading |
| `we_widen.py` | Ultrawide fill (`widen_scene`, `fill_sides_ai`) with the LaMa model through onnxruntime |
| `we_settings.py` | Loads and saves `settings.json`, auto-detects the Wallpaper Engine folders |
| `we_theme.py` | Theme data: styles (Cyberpunk, One UI), dark/light, colour roles, `resolve_tokens` |

## UI (`source/app/weq`)

| File or folder | Job |
|---|---|
| `app.py` | Entry point: creates the app, applies the theme, shows the window, refreshes the model list in the background |
| `main_window.py` | Home screen: drop area, queue, presets, resolution, upscale options, Start |
| `settings_window.py` | Settings window with its tabs |
| `settings_appearance.py` | Appearance tab: theme, colours, backgrounds |
| `settings_upscaler.py` | Upscaler tab: models, download/delete, FFmpeg, GPU choice |
| `library.py` | Workshop library browser |
| `preview.py` | Before/after preview with synchronised pan and zoom |
| `queue_model.py` | The queue list model and its row painting |
| `workers.py` | Background work: `run_in_pool`, `ConvertRunner`, `ScanRunner` |
| `theme.py` | Turns theme tokens into one Qt style sheet and live updates |
| `effects.py`, `log.py` | Glow effects, the log |
| `widgets/` | Reusable parts: `Card`, `ShapeButton`, `FlowLayout`, `GradientSlider`, colour pickers |
| `dialogs/` | Pop-up dialogs (first run, download confirm, delete warning, file in use, failures) |

## How a wallpaper flows

```text
Drop folder ─▶ queue row ─▶ ConvertRunner (background thread)
                                │
                                ▼
              we_convert.convert()
              1. we_unpack.unpack()         scene.pkg → files
              2. we_tex.decode()            .tex → image
              3. resize / size limit        Pillow
              4. we_upscale (optional)      engine process on the GPU
              5. we_widen (optional)        ultrawide AI fill
              6. write project folder       projects/myprojects/<title> (editable)
                                │
                                ▼
              signals update the queue, log and progress bar
```

Long work always runs off the UI thread (`run_in_pool` or a runner) and reports back through Qt signals. Never block the UI thread.

## Where data lives on the user's PC

| What | Where |
|---|---|
| Settings | `%APPDATA%\WallpaperEditable\settings.json` |
| Upscaler engine, models, FFmpeg | `%APPDATA%\WallpaperEditable\upscaler\` |
| Last good model list | `models_cache.json` next to the upscaler folder |
| Converted wallpapers | the user's Wallpaper Engine `projects/myprojects` folder |

## Test and debug switches (environment variables)

| Variable | Effect |
|---|---|
| `WE_SETTINGS_PATH` | Use this settings file (and isolate the upscaler folder) |
| `WE_OUT_ROOT` | Write converted output here |
| `WE_SKIP_FIRST_RUN` | Skip the first-run dialog |
| `WE_NO_AUTOSCAN` | Do not scan the Workshop at start |
| `QT_QPA_PLATFORM=offscreen` | Run Qt without a visible window (tests) |

## Packaging

`source/build/build.ps1` makes the app folder with PyInstaller. `source/build/package.ps1` makes the `.zip` and the `.msi` (WiX). See [BUILD_AND_RELEASE.md](BUILD_AND_RELEASE.md).
