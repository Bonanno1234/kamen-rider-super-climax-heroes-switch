#!/usr/bin/env bash
set -euo pipefail

export DEVKITPRO="${DEVKITPRO:-/opt/devkitpro}"
export DEVKITA64="${DEVKITA64:-$DEVKITPRO/devkitA64}"
export PATH="$DEVKITPRO/tools/bin:$DEVKITA64/bin:$DEVKITPRO/portlibs/switch/bin:/usr/bin:/bin:$PATH"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BUILD_ROOT="${BUILD_ROOT:-$ROOT_DIR/build}"
REPO_DIR="${PPSSPP_REPO_DIR:-$BUILD_ROOT/ppsspp-switch-community-build}"
OUT_DIR="$ROOT_DIR/output"
GAME_ISO="${GAME_ISO:-$ROOT_DIR/assets/game.iso}"
ICON_JPG="${ICON_JPG:-$ROOT_DIR/assets/icon.jpg}"
JOBS="${JOBS:-$(nproc 2>/dev/null || echo 8)}"

UPSTREAM_URL="https://github.com/SirSamael/ppsspp-switch-community-build.git"
UPSTREAM_BRANCH="release-v0.6.0"

echo "=== [1/5] Preparing upstream PPSSPP-Switch ($UPSTREAM_BRANCH) ==="
mkdir -p "$BUILD_ROOT" "$OUT_DIR"
if [ ! -d "$REPO_DIR/.git" ]; then
  echo "Cloning $UPSTREAM_URL (branch $UPSTREAM_BRANCH)..."
  git clone --depth 1 --branch "$UPSTREAM_BRANCH" --recurse-submodules --shallow-submodules "$UPSTREAM_URL" "$REPO_DIR"
else
  git -C "$REPO_DIR" checkout -- \
    CMakeLists.txt \
    Common/File/Path.cpp \
    Common/MemArenaHorizon.cpp \
    Core/HLE/sceCtrl.cpp \
    Core/Dialog/PSPMsgDialog.cpp \
    SDL/SDLJoystick.cpp \
    SDL/SDLMain.cpp \
    UI/EmuScreen.cpp \
    UI/NativeApp.cpp || true
fi

echo "=== [2/5] Applying Kamen Rider: Super Climax Heroes Switch 2P & NSP Patches ==="
python3 "$ROOT_DIR/patches/apply_krsch_patch.py" "$REPO_DIR"

echo "=== [3/5] Building PPSSPP-Switch Release (.elf) with JOBS=$JOBS ==="
cd "$REPO_DIR"
BUILD="$REPO_DIR/build-switch-v0.6.0"
FFMPEG_PREFIX="$REPO_DIR/build-switch-ffmpeg57-prefix"

if [ -f "$FFMPEG_PREFIX/lib/libavcodec.a" ]; then
  echo "FFmpeg 57 prefix found -> running incremental Ninja build..."
  cmake \
    -S "$REPO_DIR" \
    -B "$BUILD" \
    -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_TOOLCHAIN_FILE="$DEVKITPRO/cmake/Switch.cmake" \
    -DUSE_LIBNX=ON \
    -DUSING_EGL=ON \
    -DUSING_GLES2=ON \
    -DUSING_FBDEV=ON \
    -DUSE_NO_MMAP=ON \
    -DUSE_MINIUPNPC=OFF \
    -DUSE_SYSTEM_MINIUPNPC=OFF \
    -DUSE_SYSTEM_LIBPNG=ON \
    -DUSE_SYSTEM_LIBSDL2=ON \
    -DUSE_FFMPEG=ON \
    -DUSE_SYSTEM_FFMPEG=OFF \
    -DFFMPEG_DIR="$FFMPEG_PREFIX" \
    -DUSE_DISCORD=OFF \
    -DUSE_SYSTEM_ZSTD=OFF \
    -DARMIPS_USE_STD_FILESYSTEM=ON \
    -DCMAKE_DISABLE_PRECOMPILE_HEADERS=ON \
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5
  cmake --build "$BUILD" --parallel "$JOBS"
else
  JOBS="$JOBS" ./scripts/build-switch-release.sh
fi

echo "=== [4/5] Packaging Homebrew NRO (output/switch/ppsspp/) ==="
"$DEVKITPRO/tools/bin/nacptool" --create \
  "Kamen Rider: Super Climax Heroes" \
  "Bonano (EN + 2P Switch Edition)" \
  "1.0.0" \
  "$BUILD/PPSSPP.nacp" \
  --titleid=0100C1A050691000

ICON_ARG=()
if [ -f "$ICON_JPG" ]; then
  ICON_ARG=(--icon="$ICON_JPG")
else
  echo "[INFO] No custom assets/icon.jpg found (256x256 JPEG). Building NRO with default icon."
fi

"$DEVKITPRO/tools/bin/elf2nro" \
  "$BUILD/PPSSPPSDL.elf" \
  "$BUILD/PPSSPP.nro" \
  "${ICON_ARG[@]}" \
  --nacp="$BUILD/PPSSPP.nacp"

rm -rf "$OUT_DIR/switch/ppsspp"
mkdir -p "$OUT_DIR/switch/ppsspp/config/ppsspp/PSP/Cheats" "$OUT_DIR/switch/ppsspp/config/ppsspp/PSP/SYSTEM"
cp -f "$BUILD/PPSSPP.nro" "$OUT_DIR/switch/ppsspp/PPSSPP.nro"
cp -a "$BUILD/assets" "$OUT_DIR/switch/ppsspp/assets"
cp -f "$ROOT_DIR/config/NPJH50691.ini" "$OUT_DIR/switch/ppsspp/assets/NPJH50691.ini"
cp -f "$ROOT_DIR/config/NPJH50691_ppsspp.ini" "$OUT_DIR/switch/ppsspp/assets/NPJH50691_ppsspp.ini"
cp -f "$ROOT_DIR/config/NPJH50691.ini" "$OUT_DIR/switch/ppsspp/config/ppsspp/PSP/Cheats/NPJH50691.ini"
cp -f "$ROOT_DIR/config/NPJH50691_ppsspp.ini" "$OUT_DIR/switch/ppsspp/config/ppsspp/PSP/SYSTEM/NPJH50691_ppsspp.ini"
if [ -f "$GAME_ISO" ]; then
  cp -f "$GAME_ISO" "$OUT_DIR/switch/ppsspp/game.iso"
fi

echo "=== [5/5] Optional Standalone Home Menu NSP Packaging ==="
HBP=""
for cand in "$ROOT_DIR/tools/hacbrewpack.exe" "$ROOT_DIR/tools/hacbrewpack" "$(command -v hacbrewpack 2>/dev/null || true)"; do
  if [ -n "$cand" ] && [ -f "$cand" ]; then
    HBP="$cand"
    break
  fi
done

PROD_KEYS=""
for cand in "$ROOT_DIR/tools/prod.keys" "$HOME/.switch/prod.keys"; do
  if [ -f "$cand" ]; then
    PROD_KEYS="$cand"
    break
  fi
done

if [ -n "$HBP" ] && [ -n "$PROD_KEYS" ] && [ -f "$GAME_ISO" ] && [ -f "$ICON_JPG" ]; then
  NSP_WORK="$BUILD_ROOT/nsp_stage"
  rm -rf "$NSP_WORK"
  mkdir -p "$NSP_WORK/exefs" "$NSP_WORK/romfs" "$NSP_WORK/control" "$NSP_WORK/out"

  "$DEVKITPRO/tools/bin/elf2nso" "$BUILD/PPSSPPSDL.elf" "$NSP_WORK/exefs/main"
  "$DEVKITPRO/tools/bin/npdmtool" "$ROOT_DIR/config/krsch.json" "$NSP_WORK/exefs/main.npdm"
  cp -f "$BUILD/PPSSPP.nacp" "$NSP_WORK/control/control.nacp"
  cp -f "$ICON_JPG" "$NSP_WORK/control/icon_AmericanEnglish.dat"
  cp -f "$GAME_ISO" "$NSP_WORK/romfs/game.iso"
  cp -a "$BUILD/assets" "$NSP_WORK/romfs/assets"
  cp -f "$ROOT_DIR/config/NPJH50691.ini" "$NSP_WORK/romfs/assets/NPJH50691.ini"
  cp -f "$ROOT_DIR/config/NPJH50691_ppsspp.ini" "$NSP_WORK/romfs/assets/NPJH50691_ppsspp.ini"

  # Sanitize prod.keys for hacBrewPack compatibility
  python3 - "$PROD_KEYS" "$NSP_WORK/prod.keys" << 'PYEOF'
import sys, re
src, dst = sys.argv[1], sys.argv[2]
allowed_64 = {"header_key", "header_key_source", "sd_card_nca_key_source", "sd_card_save_key_source"}
keep_prefixes = (
    "master_key_0", "header_key", "header_kek_source", "aes_kek_generation_source",
    "aes_key_generation_source", "key_area_key_application_", "key_area_key_ocean_",
    "key_area_key_system_", "titlekek_", "package2_key_", "sd_card_"
)
out = []
with open(src, "r", encoding="utf-8", errors="ignore") as f:
    for line in f:
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = [x.strip() for x in s.split("=", 1)]
        if not re.fullmatch(r"[0-9a-fA-F]+", v):
            continue
        if k in allowed_64 and len(v) == 64:
            out.append(f"{k} = {v}\n")
        elif len(v) == 32 and any(k.startswith(p) for p in keep_prefixes):
            out.append(f"{k} = {v}\n")
with open(dst, "w", encoding="ascii", newline="\n") as f:
    f.writelines(out)
PYEOF

  "$HBP" \
    -k "$NSP_WORK/prod.keys" \
    --nologo \
    --titleid 0100C1A050691000 \
    --titlename "Kamen Rider: Super Climax Heroes" \
    --titlepublisher "Bonano" \
    --exefsdir "$NSP_WORK/exefs" \
    --romfsdir "$NSP_WORK/romfs" \
    --controldir "$NSP_WORK/control" \
    --nspdir "$NSP_WORK/out" \
    --ncadir "$NSP_WORK/nca" \
    --tempdir "$NSP_WORK/tmp"

  BUILT_NSP="$(find "$NSP_WORK/out" -iname '*.nsp' | head -n 1 || true)"
  if [ -n "$BUILT_NSP" ]; then
    cp -f "$BUILT_NSP" "$OUT_DIR/Kamen_Rider_Super_Climax_Heroes_EN_2P.nsp"
    echo "[OK] Standalone NSP built: $OUT_DIR/Kamen_Rider_Super_Climax_Heroes_EN_2P.nsp"
  fi
else
  echo "[INFO] NRO build finished! Skipping NSP packaging (optional)."
  echo "       To also package a standalone Home Menu .nsp, provide:"
  echo "         - assets/game.iso       (your legally dumped NPJH-50691 ISO)"
  echo "         - assets/icon.jpg       (256x256 JPEG icon)"
  echo "         - tools/prod.keys       (or ~/.switch/prod.keys)"
  echo "         - tools/hacbrewpack.exe (from hacBrewPack releases)"
fi

echo ""
echo "=========================================================="
echo " BUILD COMPLETE!"
echo " Output folder: $OUT_DIR"
echo "=========================================================="
