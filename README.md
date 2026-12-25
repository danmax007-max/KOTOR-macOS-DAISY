# KOTOR 1 Native macOS Apple Silicon (ARM64) Port via DAISY

Run the DRM-free Windows GOG edition of **Star Wars: Knights of the Old Republic (2003)** natively on Apple Silicon Macs (M1–M5) using [DAISY](https://github.com/nullmoth/daisy) static binary translation — no Wine, no Rosetta, no VM.

> **Copyright notice:** This repository contains **only** open-source patches and helper scripts. You must supply your own legally owned DRM-free GOG copy of *Star Wars: Knights of the Old Republic*.

---

## Features & Fixes Included

- **Renderer blink-loop fixed (`w64/user32.m`, `w64/win.h`):** Gates `WM_ACTIVATEAPP` on real app-level activation transitions so creating KOTOR's fullscreen window no longer triggers an infinite window-rebuild loop.
- **Rock-solid 60 FPS (`w64/user32.m`, `w64/win.h`, `w64/glcore.h`):**
  - Fixes a `PeekMessageA(PM_NOREMOVE)` bug where `due()` consumed Win32 `WM_TIMER` ticks prematurely, causing `GetMessageA` to stall for ~50 ms (20 FPS) per frame.
  - Replaces per-frame `glFinish()` with `glFlush()`, throttles per-frame main-thread `glc_size()` queries, and adds a precise 60 FPS frame pacer (`DAISY_FPS_CAP`, default `60`, set `0` for uncapped).
- **True 2K / 4K HiDPI fullscreen (`w64/user32.m`, `w64/glcore.h`):** Dynamically detects `NSScreen.mainScreen` backing pixel resolution, advertises `2560x1440` and `3840x2160` in `EnumDisplaySettings`, resizes lazy/active borderless fullscreen windows, and uses `NSApplicationPresentationAutoHideMenuBar | NSApplicationPresentationHideDock` (hover top of screen to reveal Menu Bar; `Cmd+Tab` restores Dock/Menu Bar).
- **In-game FPS HUD + Menu Bar toggle (`w64/glcore.h`, `w64/user32.m`):** Adds a **View → Metal HUD** (`⌘⇧H`) toggle in the macOS Menu Bar for a lightweight `CATextLayer` resolution/FPS/frame-time overlay.
- **Full Miles Sound System audio (`tools/build.py`, `runtime/loader.c`):** Indexes and lifts Miles `.asi`/`.m3d`/`.flt` PE32 plugins (`mssmp3.asi`, `mssvoice.asi`, `msssoft.m3d`, `mssds3d.m3d`, `Msseax.m3d`, `mssdsp.flt`) and fixes mixed-slash path basenames (`C:\data\Miles/mssmp3.asi`).
- **Negative-indexed CRT jump tables (`pe2mac/rewrite.py`):** Extends `switch_tables()` and `relocated_switch_tables()` to scan backward for MSVC `memcpy`/`memmove` negative-indexed jump tables (fixing Exit 73 indirect-branch crashes).
- **4K UI & Font helper scripts (`scripts/`):** Unlocks `>= 800x600` in GOG `swkotor.exe`, generates proportional 2× upscaled fonts from `swpc_tex_gui.erf`, expands `dialog.gui` for 4K letterbox replies, and scales the minimap 4×.

---

## Prerequisites

1. **Apple Silicon Mac** (macOS 13+) with **Xcode Command Line Tools** (`xcode-select --install`).
2. **Python 3** with `capstone` installed in a venv (and `ffmpeg` via `brew install ffmpeg` if using the 4K font upscaler).
3. **DRM-free GOG copy of KOTOR 1**, extracted to a game data directory (e.g., `~/Library/Application Support/DAISY/Games/KOTOR/data`).
4. *(Optional, recommended for 4K)* **KotOR High Resolution Menus 1.5** (`k1hrm-1.5`) for full 4K menu layouts.

---

## Quick Start

### 1. Clone DAISY (`v1.3`) and apply `daisy-kotor.patch`

```bash
git clone https://github.com/nullmoth/daisy.git
cd daisy
git checkout v1.3
git apply /path/to/KOTOR-macOS-DAISY/daisy-kotor.patch
```

### 2. Unlock 2K/4K resolutions in GOG `swkotor.exe`

```bash
python3 scripts/patch_kotor_resolution.py \
  "$HOME/Library/Application Support/DAISY/Games/KOTOR/data/swkotor.exe"
```

*(Optional — Full 4K High-Resolution Menus)* If you downloaded `k1hrm-1.5`:

```bash
perl ~/Downloads/k1hrm-1.5/hires_patcher.pl 3840 2160 yes \
  "$HOME/Library/Application Support/DAISY/Games/KOTOR/data/swkotor.exe"
mkdir -p "$HOME/Library/Application Support/DAISY/Games/KOTOR/data/Override"
cp ~/Downloads/k1hrm-1.5/16-by-9/gui.3840x2160/*.gui \
  "$HOME/Library/Application Support/DAISY/Games/KOTOR/data/Override/"
```

### 3. Generate 4K fonts, expanded dialogue box, and 4× minimap

```bash
python3 scripts/upscale_kotor_ui.py \
  "$HOME/Library/Application Support/DAISY/Games/KOTOR/data"
```

### 4. Recommended `swkotor.ini` `[Graphics Options]`

```ini
[Graphics Options]
RefreshRate=60
V-Sync=0
Anisotropy=16
Frame Buffer=0
Anti Aliasing=0
Texture Quality=2
Emitters=1
Grass=1
Soft Shadows=0
Shadows=1
Disable Vertex Buffer Objects=0
Width=3840
Height=2160
```

*(Set `V-Sync=0` so DAISY's 60 FPS frame pacer handles pacing cleanly on ProMotion / high-refresh displays.)*

### 5. Lift, build, and package `KOTOR.app`

```bash
python3 -m venv venv && venv/bin/pip install capstone

venv/bin/python3 daisy/tools/build.py \
  "$HOME/Library/Application Support/DAISY/Games/KOTOR/data" \
  "$HOME/Library/Application Support/DAISY/cache/kotor32" \
  swkotor.exe --auto --arch arm64

chmod +x scripts/package_app.sh
./scripts/package_app.sh \
  "$HOME/Library/Application Support/DAISY/cache/kotor32/swkotor" \
  KOTOR.app
```

### 6. Run

```bash
MTL_HUD_ENABLED=1 ./KOTOR.app/Contents/MacOS/KOTOR
```

- Hover the cursor at the top of the screen in fullscreen to reveal the Menu Bar and toggle **View → Metal HUD** (`⌘⇧H`).
- Override the frame rate cap with `DAISY_FPS_CAP=120` (or `DAISY_FPS_CAP=0` for uncapped).
