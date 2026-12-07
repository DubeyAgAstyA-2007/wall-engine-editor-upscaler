#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 3 ]]; then
    echo "Usage: $0 <SRC_DIR> <WORK_DIR> <OUT_DIR>" >&2
    exit 1
fi

SRC_DIR="$(cd "$1" && pwd)"
mkdir -p "$2" "$3"
WORK_DIR="$(cd "$2" && pwd)"
OUT_DIR="$(cd "$3" && pwd)"

X264_COMMIT="b35605ace3ddf7c1a5d67a2eb553f034aef41d55"
FFMPEG_TAR="$SRC_DIR/ffmpeg-9.1.tar.xz"
X264_TAR="$SRC_DIR/x264-${X264_COMMIT}.tar.bz2"

if [[ ! -f "$FFMPEG_TAR" ]]; then
    echo "Missing FFmpeg archive: $FFMPEG_TAR" >&2
    exit 1
fi
if [[ ! -f "$X264_TAR" ]]; then
    echo "Missing x264 archive: $X264_TAR" >&2
    exit 1
fi

X264_SRC="$WORK_DIR/x264-${X264_COMMIT}"
FFMPEG_SRC="$WORK_DIR/ffmpeg-9.1"
PREFIX="$WORK_DIR/prefix"

rm -rf "$X264_SRC" "$FFMPEG_SRC" "$PREFIX"
mkdir -p "$PREFIX"

echo "==> Extracting sources"
tar -xf "$X264_TAR" -C "$WORK_DIR"
tar -xf "$FFMPEG_TAR" -C "$WORK_DIR"

echo "==> Building static x264 (8-bit, no CLI)"
pushd "$X264_SRC" >/dev/null
./configure \
    --prefix="$PREFIX" \
    --enable-static \
    --disable-cli \
    --bit-depth=8 \
    --disable-opencl
make -j"$(nproc)"
make install
popd >/dev/null

export PKG_CONFIG_PATH="$PREFIX/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"

echo "==> Configuring FFmpeg 9.1"
pushd "$FFMPEG_SRC" >/dev/null
./configure \
    --arch=x86_64 \
    --target-os=mingw32 \
    --enable-gpl \
    --enable-libx264 \
    --enable-zlib \
    --enable-w32threads \
    --disable-autodetect \
    --disable-network \
    --disable-doc \
    --disable-ffplay \
    --disable-ffprobe \
    --disable-debug \
    --pkg-config-flags="--static --dont-define-prefix" \
    --extra-ldflags=-static \
    --disable-everything \
    --enable-decoder=h264,hevc,vp8,vp9,av1,mpeg4,mjpeg,png,gif,webp \
    --enable-encoder=png,libx264 \
    --enable-demuxer=mov,matroska,avi,gif,image2 \
    --enable-muxer=mp4,mov,image2,matroska,webm \
    --enable-parser=h264,hevc,vp8,vp9,av1,mpeg4video,mjpeg,png,gif,webp,aac,aac_latm,mpegaudio,opus,vorbis,ac3,flac \
    --enable-protocol=file,pipe \
    --enable-filter=scale,format,null,anull,buffer,buffersink,abuffer,abuffersink,aformat,aresample,fps,setpts,copy,trim \
    --enable-bsf=aac_adtstoasc

echo "==> Building FFmpeg 9.1"
make -j"$(nproc)"

echo "==> Copying binary and writing LICENSE.txt"
mkdir -p "$OUT_DIR/bin"
cp ffmpeg.exe "$OUT_DIR/bin/ffmpeg.exe"

{
    cat "$FFMPEG_SRC/COPYING.GPLv3"
    printf '\n================================================================================\n\n'
    cat "$X264_SRC/COPYING"
    printf '\n================================================================================\n'
    cat <<'EOF'
This FFmpeg build is licensed under GPL-3.0 (FFmpeg 9.1 + x264).
The exact source archives are in the `ffmpeg/src` folder of:
https://github.com/DubeyAgAstyA-2007/wall-engine-editor-upscaler
EOF
} > "$OUT_DIR/LICENSE.txt"
popd >/dev/null

echo "==> Verifying static binary"
"$OUT_DIR/bin/ffmpeg.exe" -hide_banner -version
dll_lines="$(objdump -p "$OUT_DIR/bin/ffmpeg.exe" | grep "DLL Name")"
printf '%s\n' "$dll_lines"

non_system="$(printf '%s\n' "$dll_lines" | awk '{print $NF}' | grep -Eiv '^(kernel32|msvcrt|api-ms-win-crt-.*|user32|advapi32|bcrypt|ole32|shell32|ws2_32|gdi32|shlwapi|secur32|crypt32|ucrtbase|ntdll|winmm|psapi|version|oleaut32)\.dll$' || true)"
if [[ -n "$non_system" ]]; then
    echo "ERROR: non-system DLL dependencies found:" >&2
    printf '%s\n' "$non_system" >&2
    exit 1
fi
