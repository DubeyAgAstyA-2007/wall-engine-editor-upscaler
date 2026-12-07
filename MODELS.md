# AI models, licenses and credits

**No model files are stored in the git repository.** Unchanged copies of the files below (plus the Real-ESRGAN ncnn engine zip) are attached to each [GitHub release](../../releases/latest) so the app can download them from one place; if that fails it falls back to the official source. Every file is checked against a fixed size and hash. Every model belongs to its author and keeps its own license, listed below with the official page.

The same data, in machine-readable form, is in [`models.json`](models.json) (fields `author`, `license`, `page`). The app reads that file at start-up.

## Models

| Name in app | Author / credit | License | Official page |
|---|---|---|---|
| General (`realesrgan-x4plus`) | Xintao Wang, Liangbin Xie, Chao Dong, Ying Shan | BSD-3-Clause | [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) |
| Anime / Drawn art (`realesrgan-x4plus-anime`) | same as above | BSD-3-Clause | [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) |
| Animated video (`realesr-animevideov3`) | same as above | BSD-3-Clause | [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) |
| Lite (`upscayl-lite-4x`) | Upscayl team | Not stated, check the page | [Upscayl](https://github.com/upscayl/upscayl) |
| Ultra Sharp (`ultrasharp-4x`) | Kim2091 | CC-BY-NC-SA-4.0, **non-commercial** | [OpenModelDB: 4x-UltraSharp](https://openmodeldb.info/models/4x-UltraSharp) |
| High Fidelity (`high-fidelity-4x`) | Helaman (HFA2k), packaged by Upscayl | Not verified, check the page | [Upscayl](https://github.com/upscayl/upscayl) |
| Remacri (`remacri-4x`) | FoolhardyVEVO | CC-BY-NC-SA-4.0, **non-commercial** | [OpenModelDB: 4x-Remacri](https://openmodeldb.info/models/4x-Remacri) |
| Ultramix Balanced (`ultramix-balanced-4x`) | Kim2091 | Not verified, check the page | [Upscayl](https://github.com/upscayl/upscayl) |
| Real-life video (`4xLSDIRCompactC3`) | Helaman | CC-BY-4.0 | [OpenModelDB: 4x-LSDIRCompactC3](https://openmodeldb.info/models/4x-LSDIRCompactC3) |
| Ultrawide AI fill (`lama-fp32`) | LaMa authors (Roman Suvorov et al.); ONNX export by Carve | Apache-2.0 | [Carve/LaMa-ONNX](https://huggingface.co/Carve/LaMa-ONNX) · [advimman/lama](https://github.com/advimman/lama) |

## Tools the app downloads

| Tool | Author | License | Official page |
|---|---|---|---|
| Real-ESRGAN ncnn Vulkan engine | xinntao | MIT | [Real-ESRGAN-ncnn-vulkan](https://github.com/xinntao/Real-ESRGAN-ncnn-vulkan) |
| FFmpeg (Windows build) | FFmpeg developers; build by gyan.dev | GPL (see the build page) | [ffmpeg.org](https://ffmpeg.org/) · [gyan.dev builds](https://www.gyan.dev/ffmpeg/builds/) |

## Notes

- **Non-commercial (NC) models** may be used for personal wallpapers. Do not use their output commercially without checking the license.
- **"Not verified" or "Not stated"** means the license was not confirmed when this list was written. Check the official page before relying on it.
- Licenses were read from the official pages on 2026-11-30 and can change. If something here is wrong, please open an issue and it will be fixed.
- This is an independent project, not affiliated with, endorsed by or connected to any wallpaper software or its makers. It is provided as is, with no warranty (see LICENSE).
