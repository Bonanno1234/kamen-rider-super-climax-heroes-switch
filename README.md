# Kamen Rider: Super Climax Heroes — Nintendo Switch 2P & Standalone NSP Edition
<img width="1280" height="720" alt="2026122811175700" src="https://github.com/user-attachments/assets/11d5d695-b9c2-42f0-973a-8446158b9ee0" />

> **Engsub & Switch 2P Port by Bonano**  

> Native 2-Player Local Multiplayer (Wii-style 2P) + Standalone Home Menu `.nsp` & Homebrew `.nro` patches for **Kamen Rider: Chou Climax Heroes** (`NPJH-50691`) on Nintendo Switch (Horizon OS, verified up to **FW 23.0.0**).

---
DEMO : https://youtu.be/979fO1U2D18
## ✨ What Makes This Release Special?

Originally released on PSP in Japan (`NPJH-50691`), *Kamen Rider: Super Climax Heroes* only supported single-player or wireless Ad-Hoc play on PSP — leaving local couch 2-player battles exclusive to the Wii version.

This project brings the complete **2-Player couch multiplayer experience** to **Nintendo Switch** via a custom-patched PPSSPP-Switch runtime, supporting both **Homebrew `.nro`** and a **100% standalone Home Menu `.nsp`** (with working Save/Load, built-in cheats, and zero-stutter combat tuning):

<img width="1280" height="720" alt="2026122823560900" src="https://github.com/user-attachments/assets/a9e524b1-e4ca-4fb6-ab7a-e7e98e0bef82" />

- **Native 2-Player Local Multiplayer (`src/KamenRider2P.h`)**:
  - Hooks `sceCtrl` and scans PSP memory via fast native pointers with a 4 ms poll cache (zero frame-pacing stutter when Controller 2 is connected).
  - Supports **Pro Controllers**, **Dual Joy-Cons**, and **Single Horizontal Joy-Cons** (`HidNpadJoyHoldType_Horizontal`).
  - Blocks Controller 2+ from leaking into Player 1's inputs in `SDLJoystick`.
- **True Standalone Home Menu `.nsp` Support (Horizon OS FW 23.0.0 Verified)**:
  - **SharedMemory Arena (`Common/MemArenaHorizon.cpp`)**: Automatically detects standalone NSO (`envGetOwnProcessHandle() == INVALID_HANDLE`) and maps PSP Scratchpad, 4× VRAM mirrors, and Main RAM using `svcCreateSharedMemory` + `svcMapSharedMemory` (~34 MB total), eliminating the `2168-0002` Data Abort crash on standalone NSPs while keeping `.nro` on its original path.
  - **Optimal Heap Split (`__nx_heap_size = 0x80000000`)**: Reserves 2 GiB for `newlib` heap on NSO and leaves ~1.2 GiB free for kernel `svcCreateSharedMemory` and GPU services (ignored on `.nro`).
  - **Fixed `Unable to save` on NSP (`Common/File/Path.cpp`)**: Recognizes libnx device prefixes (`sdmc:/`, `romfs:/`) as absolute root volumes so `File::CreateFullPath` properly creates `PSP/SAVEDATA/NPJH50691...` folders.
  - **JIT CodeMemory Wrapper (`__wrap_envIsSyscallHinted`)**: Exposes `svcCreateCodeMemory` (`0x4B`) / `svcControlCodeMemory` (`0x4C`) hints from `krsch.json` so `libnx` ARM64 JIT runs at full speed in NSO mode.
  - **Self-Contained `romfs:/` Assets & Auto-Boot**: Automatically boots `romfs:/game.iso` (or `sdmc:/switch/ppsspp/game.iso`), registers `romfs:/assets`, and copies cheats & optimal settings to SD on first launch.
- **English PSP System Save/Load Dialogs (`Core/Dialog/PSPMsgDialog.cpp`)**:
  - Translates Japanese `sceUtilityMsgDialog` save/load/overwrite prompts to clean English on the fly.
- **Built-in Cheats & Anti-Stutter Profile**:
  - `config/NPJH50691.ini`: 10 CWCheats (all `_C0` OFF by default; toggle via `L3 + R3` → Cheats).
  - `config/NPJH50691_ppsspp.ini`: Tuned for smooth explosion/particle effects and fast stage loading (`SkipGPUReadbackMode = 1`, `BloomHack = 1`, `SoftwareSkinning = True`, `IOTimingMethod = 0`, `CPUSpeed = 0`).

---
<img width="1280" height="720" alt="2026122823005600" src="https://github.com/user-attachments/assets/b3d29055-a152-4906-a51d-fa9cf7ea0ac6" />
## 📁 Repository Structure

```text
├── src/
│   └── KamenRider2P.h            # Native 2P local multiplayer & smooth polling patch
├── patches/
│   └── apply_krsch_patch.py      # Automated PPSSPP-Switch source patcher
├── config/
│   ├── krsch.json                # Switch NPDM metadata (Title ID 0100C1A050691000)
│   ├── NPJH50691.ini             # 10 CWCheats (OFF by default)
│   └── NPJH50691_ppsspp.ini      # Switch anti-stutter & fast-load PPSSPP profile
├── scripts/
│   └── build_switch.sh           # Portable devkitPro build script (NRO + optional NSP)
├── Build_Switch.bat              # Windows one-click build launcher (devkitPro MSYS2)
├── LICENSE                       # GNU GPL v2.0
└── .gitignore                    # Blocks ISOs, keys, and binaries from being committed
```

---
<img width="1280" height="720" alt="2026122812021000" src="https://github.com/user-attachments/assets/f948191c-484e-45aa-91d6-6ad852bc504f" />
## 🛠️ How to Build From Source

### Prerequisites
1. **devkitPro** with Switch toolchain installed (`devkitA64`, `switch-dev`, `switch-portlibs`, `switch-sdl2`, `switch-mesa`, `switch-libpng`, `cmake`, `ninja`, `python3`, `git`):
   - **Windows**: Install [devkitPro Graphical Installer](https://github.com/devkitPro/installer/releases) to `C:\devkitPro`, then open MSYS2 and run:
     ```bash
     dkp-pacman -S switch-dev switch-portlibs cmake ninja python git
     ```
   - **Linux / macOS**: Install devkitPro pacman and the same packages.
2. **Your legally dumped PSP ISO** of *Kamen Rider: Chou Climax Heroes* (`NPJH-50691`, Japanese or English-patched).
3. *(Optional, for standalone `.nsp` only)*:
   - Your Switch `prod.keys` (dumped from your own console via Lockpick_RCM).
   - [`hacBrewPack`](https://github.com/The-4n/hacBrewPack/releases) binary (`hacbrewpack.exe` on Windows or `hacbrewpack` on Linux).
   - A `256×256` baseline JPEG icon placed at `assets/icon.jpg`.

---

### Step-by-Step Build Instructions

#### 1. Clone this repository
```bash
git clone https://github.com/Bonanno1234/kamen-rider-super-climax-heroes-switch.git
cd kamen-rider-super-climax-heroes-switch
```

#### 2. Place your user-supplied files (never committed to Git)
- Copy your game ISO to:
  ```text
  assets/game.iso
  ```
- *(Optional)* Copy a `256×256` JPEG icon to:
  ```text
  assets/icon.jpg
  ```
- *(Optional, for `.nsp`)* Place `hacbrewpack.exe` (or `hacbrewpack`) and `prod.keys` into:
  ```text
  tools/hacbrewpack.exe
  tools/prod.keys
  ```

#### 3. Run the build
- **Windows**: Double-click **`Build_Switch.bat`** (or run `bash ./scripts/build_switch.sh` inside devkitPro MSYS2).
- **Linux / macOS**:
  ```bash
  chmod +x scripts/build_switch.sh
  ./scripts/build_switch.sh
  ```

The script automatically:
1. Clones [`SirSamael/ppsspp-switch-community-build`](https://github.com/SirSamael/ppsspp-switch-community-build) (`release-v0.6.0`) with submodules.
2. Applies all patches via `patches/apply_krsch_patch.py`.
3. Compiles PPSSPP-Switch (Release, Ninja + FFmpeg 57).
4. Outputs the ready-to-copy **Homebrew `.nro`** bundle to `output/switch/ppsspp/`.
5. If `assets/game.iso`, `assets/icon.jpg`, `tools/prod.keys`, and `tools/hacbrewpack` are present, packages the standalone **Home Menu `.nsp`** to `output/Kamen_Rider_Super_Climax_Heroes_EN_2P.nsp`.

> **Tip**: Subsequent rebuilds after editing `src/KamenRider2P.h` or `patches/apply_krsch_patch.py` use incremental Ninja builds and finish in seconds.

---
<img width="1280" height="720" alt="2026122900111900" src="https://github.com/user-attachments/assets/543aad8f-6ef9-48a7-b99f-ccf0378f2f0c" />
## 🎮 Installation & Controls on Nintendo Switch

- **Option 1 — Standalone Home Menu `.nsp`**:
  - Install `output/Kamen_Rider_Super_Climax_Heroes_EN_2P.nsp` via DBI / Tinfoil / Awoo / Goldleaf and launch directly from the Switch Home Menu.
  - Save data, cheats, and optimal config are automatically initialized at `sdmc:/switch/ppsspp/config/ppsspp/PSP/`.
- **Option 2 — Homebrew `.nro`**:
  - Copy `output/switch/` to the root of your SD card and launch PPSSPP via Homebrew Menu in **Title Override (Full RAM)** mode (hold `R` while opening any installed game).
- **Controls**:
  - **Player 1 & Player 2**: Pro Controller, Dual Joy-Con, or Single Horizontal Joy-Con (auto-detected).
  - **Open Pause / Cheats Menu**: Press **`L3 + R3`** (click both analog sticks simultaneously).

---

## 🇻🇳 Tóm Tắt Tiếng Việt

Dự án này cung cấp **toàn bộ mã nguồn mở, script patch và hướng dẫn tự build** bản port **Kamen Rider: Super Climax Heroes (PSP — NPJH-50691)** lên **Nintendo Switch** với:
- **Chơi 2 người (2P Local Multiplayer)** mượt mà trực tiếp trên 1 máy Switch (hỗ trợ Pro Controller & Joy-Con cầm ngang).
- **Hỗ trợ cả bản Homebrew `.nro` lẫn bản cài Home Menu `.nsp` độc lập** (đã fix triệt để lỗi crash `2168-0002` bằng `svcCreateSharedMemory` + `__nx_heap_size = 2 GiB` và fix lỗi `Unable to save` trên `sdmc:/`).
- **Tích hợp sẵn 10 CWCheats** (mặc định tắt, nhấn `L3 + R3` để bật) và cấu hình tối ưu chống giật hiệu ứng cháy nổ, load màn nhanh.
- **Cách tự build nhanh trên Windows**: Cài `devkitPro` (`switch-dev`, `switch-portlibs`, `cmake`, `ninja`, `python`, `git`), đặt file ISO game của bạn vào `assets/game.iso` (và tùy chọn `assets/icon.jpg`, `tools/prod.keys`, `tools/hacbrewpack.exe` nếu muốn đóng gói `.nsp`), rồi nhấp đúp **`Build_Switch.bat`**.

---

## ⚖️ Legal Notice & Credits

- **No Copyrighted Material**: This repository contains **zero** game ROMs/ISOs, game textures, firmware, or Nintendo Switch encryption keys. You must provide your own legally dumped copy of *Kamen Rider: Chou Climax Heroes* (`NPJH-50691`) and your own console keys.
- **Upstream**: Built on top of [PPSSPP](https://github.com/hrydgard/ppsspp) and [ppsspp-switch-community-build](https://github.com/SirSamael/ppsspp-switch-community-build) under **GPL-2.0**.
- **Author**: **Bonano** (*Engsub & Switch 2P Port by Bonano*).
