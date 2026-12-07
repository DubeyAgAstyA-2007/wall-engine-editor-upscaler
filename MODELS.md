# AI models, licences and credits

Wall Engine did not train any of these models. All credit goes to their creators.

Where the licence allows it, unchanged copies are kept in the [`models`](models) folder of this repository so the app can download them from one place, with the original source as a fallback. Every file is checked against a fixed size and hash.

The same data, in machine-readable form, is in [`models.json`](models.json) (fields `author`, `license`, `page`).

## Models kept in this repository

| Name in app | Creator | Licence | Source |
|---|---|---|---|
| General (`realesrgan-x4plus`) | [Xintao Wang](https://github.com/xinntao), Liangbin Xie, Chao Dong, Ying Shan | [BSD-3-Clause](https://github.com/xinntao/Real-ESRGAN/blob/master/LICENSE) | [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) |
| Anime / Drawn art (`realesrgan-x4plus-anime`) | same as above | BSD-3-Clause | [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) |
| Animated video (`realesr-animevideov3`) | same as above | BSD-3-Clause | [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) |
| High Fidelity (`high-fidelity-4x`, 4xHFA2k) | [Philip Hofmann (Helaman)](https://github.com/Phhofm) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | [4xHFA2k release](https://github.com/Phhofm/models/releases/tag/4xHFA2k) · [OpenModelDB](https://openmodeldb.info/models/4x-HFA2k) |
| Real-life video (`4xLSDIRCompactC3`) | [Philip Hofmann (Helaman)](https://github.com/Phhofm) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | [4xLSDIRCompact3 release](https://github.com/Phhofm/models/releases/tag/4xLSDIRCompact3) · [OpenModelDB](https://openmodeldb.info/models/4x-LSDIRCompactC3) |
| Ultra Sharp (`ultrasharp-4x`) | [Kim2091](https://github.com/Kim2091) | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), **non-commercial** | [Kim2091-Models](https://github.com/Kim2091/Kim2091-Models) · [OpenModelDB](https://openmodeldb.info/models/4x-UltraSharp) |
| Remacri (`remacri-4x`) | FoolhardyVEVO | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), **non-commercial** | [OpenModelDB](https://openmodeldb.info/models/4x-Remacri) |
| Ultrawide AI fill (`lama-fp32`) | [LaMa authors](https://github.com/advimman/lama) (Roman Suvorov et al.); ONNX export by [Carve](https://huggingface.co/Carve) | [Apache-2.0](https://github.com/advimman/lama/blob/main/LICENSE) | [advimman/lama](https://github.com/advimman/lama) · [Carve/LaMa-ONNX](https://huggingface.co/Carve/LaMa-ONNX) |

The ncnn files for High Fidelity, Real-life video, Ultra Sharp and Remacri are the conversions distributed by [Upscayl](https://github.com/upscayl/upscayl) and [upscayl/custom-models](https://github.com/upscayl/custom-models).

## Models not re-hosted here

These have no licence of their own. The app downloads them straight from [Upscayl](https://github.com/upscayl/upscayl) when you ask for them.

| Name in app | Creator | Licence |
|---|---|---|
| Lite (`upscayl-lite-4x`) | Not named; distributed by the Upscayl project | None of its own (the Upscayl repository is AGPL-3.0) |
| Ultramix Balanced (`ultramix-balanced-4x`) | [Kim2091](https://github.com/Kim2091), as credited by Upscayl | None stated |

## Tools

| Tool | Author | Licence | Source |
|---|---|---|---|
| Real-ESRGAN ncnn Vulkan engine (our copy is a repack: demo files removed, licence texts added; [original](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.5.0)) | [xinntao](https://github.com/xinntao); built on [ncnn](https://github.com/Tencent/ncnn), with code by [nihui](https://github.com/nihui) | [MIT](https://github.com/xinntao/Real-ESRGAN-ncnn-vulkan/blob/master/LICENSE) | [Real-ESRGAN-ncnn-vulkan](https://github.com/xinntao/Real-ESRGAN-ncnn-vulkan) |
| FFmpeg (downloaded on request) | FFmpeg developers; Windows build by gyan.dev | GPL (see the build page) | [ffmpeg.org](https://ffmpeg.org/) · [gyan.dev builds](https://www.gyan.dev/ffmpeg/builds/) · backup: [GyanD/codexffmpeg](https://github.com/GyanD/codexffmpeg/releases) |

## Notes

- **Non-commercial models** may be used for personal wallpapers. Do not use their output commercially without checking the licence.
- Licences were read on 2026-12-07 and can change. Remacri's licence is taken from its OpenModelDB listing.
- Are you a creator and want a credit corrected or a file removed? Open a [model or credit report](../../issues/new?template=model_credit.yml).
- This is an independent project, not affiliated with, endorsed by or connected to any wallpaper software or its makers. It is provided as is, with no warranty (see LICENSE).
