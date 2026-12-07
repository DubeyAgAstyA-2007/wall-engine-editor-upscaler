# Build and release

You need Windows 10/11, Python 3.11 and the packages in `source/requirements.txt` (includes PyInstaller).

## 1. Build the app folder

```powershell
$env:WE_PYTHON = "C:\Path\To\Python311\python.exe"   # optional; otherwise "py -3.11" is used
.\source\build\build.ps1
```

Result: `dist\WallEngineEditor\WallEngineEditor.exe`. The script starts it once with throw-away settings and fails if the window does not appear. If a running copy locks `dist\`, use `-Dist <other folder>`.

## 2. Make the zip and the installer

1. Download the free **WiX Toolset 3.14** binaries zip (`wix314-binaries.zip`) from <https://github.com/wixtoolset/wix3/releases> and unzip it anywhere. No installation needed.
2. Run:

```powershell
.\source\build\package.ps1 -Version 1.0.0 -WixBin C:\path\to\wix314-binaries
```

Results in `release\`:

| File | What it is |
|---|---|
| `WallEngineEditor-<version>-portable.zip` | Unzip and run |
| `WallEngineEditor-<version>-x64.msi` | Installer. Per user (no administrator), Start menu and desktop shortcuts, shows in Settings → Apps for uninstall, upgrades older versions automatically |

The installer definition is `source/build/installer/product.wxs`. Do **not** change its `UpgradeCode`, or upgrades will stop working.

## 3. Check before publishing

- [ ] Run all tests ([TESTING.md](TESTING.md)).
- [ ] Start the built `.exe` and the installed app; open Settings and the Upscaler tab.
- [ ] Scan the build for personal paths (no user name, no `C:\Users\...`).
- [ ] Bump the version in the release name.

## 4. Publish

Create a GitHub **Release** (tag like `v1.0.0`), attach only the `.zip` and the `.msi`, and write short notes. Models, the engine and FFmpeg are not release files: they live in the `models` folder (add a file there only if its licence allows sharing, and credit it in [MODELS.md](../MODELS.md)). To rebuild FFmpeg, see [ffmpeg/README.md](../ffmpeg/README.md), then update `FFMPEG_SHA256` in `source/core/we_upscale.py` and `models.json`. **Never commit** build output to the repository; `dist/`, `build/` and `release/` are ignored.

## Notes

- The app is **not code-signed**, so Windows SmartScreen shows "unknown publisher". Say so in the release notes.
- `models.json` is read from the `main` branch. Merging a change to it updates every user's model list on their next start.
