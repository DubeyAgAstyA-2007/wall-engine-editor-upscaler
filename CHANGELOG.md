# Changelog

All notable changes to Wall Engine are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [1.0.0] - 2026-12-07

### Added

- Unpack Steam Workshop `scene.pkg` files and convert `.tex` textures into `.png` / `.jpg` images as editable projects in `projects/myprojects`.
- Resize wallpapers using presets (1080p, 1440p, ultrawide 1440p) or custom dimensions, plus folder size-limit compression (*Resolution + size* marked experimental).
- AI upscaling with Real-ESRGAN (Vulkan GPU), model downloads in **Settings -> Upscaler**, live `models.json` refresh, and custom `.param` / `.bin` ncnn model support.
- Ultrawide AI side-fill (LaMa) for scene wallpapers and FFmpeg download support in **Settings -> Upscaler** for video wallpapers.
- Workshop Library browser with search, drag selection, hover previews, hidden wallpapers management, and a Converted view with synchronised pan/zoom preview.
- Cyberpunk and One UI themes in Light, Dark, or System mode with custom colours and per-effect animation switches in **Settings -> Animations**.
- All AI models, the Real-ESRGAN ncnn engine and the project's own small FFmpeg build (FFmpeg 9.1 with x264, GPL-3.0, source in `ffmpeg/`) download from this repository's `models` folder, with each file's original source as a hash-checked backup.
- Automatic and manual update checks in **Settings -> About**, `.msi` installer, and portable `.zip` package with `Setup.cmd`.
