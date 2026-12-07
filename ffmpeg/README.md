# Wall Engine FFmpeg Build

This folder contains the build setup for Wall Engine's own minimal, static FFmpeg binary (GPL-3.0).

## Source Archives (`src/`)
- `ffmpeg-9.1.tar.xz` — FFmpeg 9.1 from ffmpeg.org
- `x264-b35605ace3ddf7c1a5d67a2eb553f034aef41d55.tar.bz2` — x264 commit `b35605ac`

## Build Tools
- MSYS2 **MINGW64** (`mingw-w64-x86_64-gcc` 16.2.0, `mingw-w64-x86_64-zlib` 1.4-2, `make`, `nasm` 3.02, `pkgconf`)
- zlib (zlib licence) is linked in statically from that MSYS2 package; its licence text is in the zip's `LICENSE.txt`.
- Use work and output folders without spaces (x264's installer cannot handle them).

## Rebuild Command
Run in an MSYS2 MINGW64 shell from the repository root:
```bash
bash ffmpeg/build.sh ffmpeg/src /tmp/ffmpeg-work /tmp/ffmpeg-out
```

## Output
The packaged binary and license are stored in `models/ffmpeg-wallengine-9.1.zip`.
