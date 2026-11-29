# What this project is

**Wall Engine Editor & Upscaler** is a Windows app for people who use animated and scene wallpapers from the Steam Workshop.

## The problem

- Workshop wallpapers are packed into `scene.pkg` files with a private texture format (`.tex`), so they cannot be edited.
- Some wallpapers have giant textures that will not open, or are too small and blurry for a big monitor.

## What the app does

1. **Unpack** the `scene.pkg` and rebuild an editable project folder.
2. **Convert** `.tex` textures into normal `.png` / `.jpg`.
3. **Resize** to a chosen resolution, or compress to fit a folder size limit.
4. **Upscale** with AI (Real-ESRGAN through Vulkan, on the GPU). Several models, plus your own.
5. **Ultrawide fill:** AI paints the extra sides of a scene wallpaper.
6. Work in bulk with a queue, a Workshop library browser, drag and drop, themes and presets.

## Who uses it

Wallpaper fans with ordinary PCs. Many are not programmers, so the UI must stay simple and forgiving: no command line, clear messages, and never lose their original files unless they asked.

## Glossary

| Word | Meaning |
|---|---|
| Workshop | The Steam Workshop folder where subscribed wallpapers are stored |
| `scene.pkg` | The packed wallpaper (images, layers, settings) |
| `.tex` | A wallpaper texture in a private format |
| Project | An editable folder rebuilt from a wallpaper, put in `projects/myprojects` |
| Preset | A saved choice of resolution and options |
| Upscale | Make an image bigger and sharper with AI |
| ncnn | A small neural-network runtime that uses the GPU through Vulkan |
| Model | A trained AI file pair: `.param` (structure) and `.bin` (weights) |
| Catalogue | The list of models the app can download (`models.json`) |
| Token | A named design value (colour, radius, spacing) from the theme system |

## Not goals

- Editing the wallpapers inside this app (it only prepares them for the official editor).
- Anything that uploads user files to a server.
- Selling the app or bundling third-party model files.
