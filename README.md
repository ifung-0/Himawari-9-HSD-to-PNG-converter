# Himawari-8/9 Low-RAM Imagery Processor

This project downloads Himawari-8 and Himawari-9 AHI-L1b HSD segments from NOAA
AWS S3, processes them with Satpy, and writes PNG, JPEG, WebP, or GeoTIFF
images — or GIF/MP4 timelapses. The pipeline is designed for a conservative
10 GiB memory budget, with defaults that favor lower peak RAM over speed.

> **Current build:** `2026.08.10.00` — see [What's New](#whats-new) at the
> bottom of this file for the latest changes.

---

## Quickstart

Five steps to your first image. (Windows users can double-click `himawari.bat`
and pick an option from the menu instead of typing the commands.)

1. **Install Python 3.13 or 3.12**, then install the dependencies:
   ```bash
   python install_requirements.py
   ```
2. **Check your environment** (optional but recommended the first time):
   ```bash
   python check_environment.py        # add --fix to auto-repair
   ```
3. **Launch an interface** — pick one:
   ```bash
   python himawari_lowram_simple.py   # Simple GUI: just make a picture
   python himawari_lowram_processor.py# Full GUI: every option
   python himawari_cli.py --menu      # Terminal menu
   python himawari_tui.py             # Full-screen text UI (great over SSH)
   ```
4. **Choose what to make.** Leave the URL blank to use the latest scan, pick a
   product (True Color Reproduction is the default), and pick a look:
   - **Map View** — `native` is the round full-disk Earth; `flat` is a
     rectangular map you can crop to a **Region**.
   - **Output Quality** — higher = higher-resolution flat maps (more detail,
     larger file, slower). Native output is always full sensor resolution.
   - **Labels / Borders** — turn them on and set the **label size** and
     **border width**; both now stay visible even on the giant native disk.
5. **Click Run** (or `python himawari_cli.py --run --url ...`). Images land in
   your outputs folder — see [Where Files Go](#where-files-go).

**Want all three looks at once?** Use **3 TC Styles** (button, CLI
`--true-color-set`, or the menu entry) to render True Color as a native disk, a
flat map, and a Zoom Earth-style flat map in one go. See
[Generate 3 True Color styles at once](#generate-3-true-color-styles-at-once).

**Lowest RAM / fastest:** keep the default `native` resampler, 1 Dask worker,
and a small chunk size; use a **Region** + a lower **Output Quality** for flat
maps. More detail in [Why This Version Is Low RAM](#why-this-version-is-low-ram).

---

## Which Entry Point Should I Use?

- **GUI:** `himawari_lowram_processor.py` (launch with `python
  himawari_lowram_processor.py`). Use this for normal Himawari-8/9 AHI
  HSD downloads, true color, B13 infrared, flat-map output, overlays, single
  images, and timelapses.
- **Simple GUI:** `himawari_lowram_simple.py` (launch with `python
  himawari_lowram_simple.py`). A stripped-down window for when you just want a
  picture. See [Simple Version](#simple-version-himawari_lowram_simplepy) below.
- **CLI:** `himawari_cli.py` (launch with `python himawari_cli.py --help`). The
  terminal interface for the same HSD processor. Use this for repeatable
  commands or scripted runs.
- **TUI:** `himawari_tui.py` (launch with `python himawari_tui.py`). A
  keyboard-driven, full-screen *text* interface for systems with no graphical
  display (for example a server over SSH). It uses the same engine and shares
  settings with the GUI. If your terminal cannot run it, it automatically falls
  back to the CLI menu.

> **Note on file names:** the processor engine is `himawari_lowram_processor.py`.
> Older or renamed copies sometimes ship it as
> `himawari_lowram_processor_claude.py`; the Simple GUI, the TUI, and
> `check_environment.py` all detect either name automatically, and Python code
> can `import himawari_lowram_processor` in both cases. The companion modules
> `himawari_cli.py`, `himawari_tui.py`, `check_environment.py`, and
> `install_requirements.py` are referenced throughout this README; if you are
> using a single-file distribution, those helpers are not included and the
> relevant commands only apply to the full multi-file release.

---

## Download, Install & Update

### Get the program

**Option A — clone with git (recommended; makes updating trivial):**

```bash
git clone https://github.com/ifung-0/Himawari-9-HSD-to-PNG-converter.git
cd Himawari-9-HSD-to-PNG-converter
```

**Option B — download a ZIP:** open
<https://github.com/ifung-0/Himawari-9-HSD-to-PNG-converter>, click **Code →
Download ZIP**, then unzip it and `cd` into the folder.

### Install the dependencies

```bash
# (optional but recommended) create and activate a virtual environment
python -m venv .venv
# Windows:        .venv\Scripts\activate
# macOS / Linux:  source .venv/bin/activate

# install everything the processor needs
python -m pip install -r requirements.txt

# optional: GPU extras (only if you have a CUDA GPU and want the GPU path)
python -m pip install -r requirements-gpu.txt
```

Then confirm the environment is ready:

```bash
python check_environment.py
```

### Update to the latest version

Pick whichever matches how you installed:

```bash
# If you cloned with git:
git pull

# From the command-line interface (downloads the latest 'main', backs up, replaces):
python himawari_cli.py --update

# From the text interface: launch it and choose "Update program"
python himawari_tui.py

# From either GUI: click "Update App", or click "Quick Fix" to update AND repair
#   the Python environment in one step.
```

The in-app updaters (`--update`, **Update App**, **Quick Fix**) pull the latest
code from the project's **main** branch, save a timestamped backup of every
replaced file under a `backups/` folder, verify the download compiles, and only
then replace your local files. Your settings files are never touched. Restart
the program after an update so the new code takes effect.

---

## Simple Version (`himawari_lowram_simple.py`)

For people who just want a picture and don't want to think about satellite
layers, resamplers, or metadata sidecars, there is a stripped-down front-end to
the same low-RAM engine:

```powershell
python himawari_lowram_simple.py
```

It opens a modern Dark/Light studio window with the streamlined essentials:

**Run Setup tab:**
- **Source** — URL, **Latest FLDK**, **Choose Scan**, **Local Files...** (plus drag-and-drop).
- **Product & Export** — the same band/composite list as the full GUI, plus
  **Image Format** (`png`, `jpg`, `webp`, `tif`) and **IR Palette**
  (`none`, `dvorak_bd`, `rainbow_ir`, `water_vapor`, `inferno`).
- **Output** — Single Image / Timelapse, hours back, interval, FPS, animation
  format (`gif`/`mp4`).
- **Options** — the essentials:
  - **Map style**: *Native round disk*, *Standard flat map*, or *Zoom Earth-style flat map*.
  - **Labels**, **Coastline & borders**, and **Typhoon / cyclone tracks** toggles
    with live colour swatches, size/width spinners, and **Center on Active Storm**.
  - **Timestamp & satellite HUD badge** and **IR temperature colorbar** toggles.
  - **Output quality** dropdown (higher = higher-resolution flat maps).
- **Flat-map region** — the four latitude/longitude bound fields plus an
  **Interactive Map...** region picker.
- **Status** + **Start Processing** / **Stop**.

**Advanced tab — Performance & Cache:**
- Download workers, Dask workers + chunk size, RAM limit, **Max PNG Pixels**,
  **Max Flat Pixels**, flat interpolation (`bilinear`/`nearest`),
  **Safe / Balanced / Best Performance** auto-tune presets, experimental **Use GPU**
  toggle, and live **Temp Cache** readout with 1-click **Clear Temp Cache**.

**Bottom button row:** Quick Look (interactive zoom/pan), 3 TC Styles, Pick
Region, Compare (split-slider side-by-side viewer), Test Data Host, Check Env,
Quick Fix, Auto Fix, Open Outputs, Open Last, Copy Paths/Error/Log/Settings,
plus **Dark / Light** theme toggle, Update App, and Help in the header.

**What's locked (forced, not shown):**
- Satellite layer = `standard` (the live/HD layers were removed program-wide).
- Auto-download missing satellite files = **on** (always).
- Write metadata sidecar = **off** (always).
- Resampler = `native` (the low-RAM default).
- Night fallback = `hybrid`, crosshair/night-boundary off, segment-aware
  downloads on — sensible defaults without clutter.

The simple GUI saves its own settings file (`himawari_simple_settings.json`) so
it never clobbers the full GUI's saved settings. Everything heavy — downloads,
Satpy, true-color enhancement, basemap blend, timelapse assembly, progress
polling, cancellation — is inherited unchanged from the full processor, so an
image looks exactly the same either way.

---

## Why This Version Is Low RAM

- Downloads are streamed and decompressed incrementally.
- Active downloads can be canceled from the GUI; partial `.part` files are
  cleaned up when cancellation is requested.
- Dask chunks default to 32 MiB; 16 MiB is available for slower, lower-RAM runs.
- Download concurrency defaults to 2 workers and is capped to 4 workers.
- Dask execution is capped to 1 worker by default, with a hard max of 2.
- Custom composites use lazy xarray/Dask operations.
- The old full-frame `np.array(...values)` and percentile colorization paths
  are gone from processing.
- Full-disk output uses Satpy's `native` resampler by default to avoid
  bilinear KD-tree index arrays that can consume multiple GiB before saving.
- Timelapse frame areas are snapped to the finest native grid needed by the
  selected product, with compatibility checks across the required bands.
- Set `IMAGE_FORMAT = "tif"` to use Satpy/rasterio chunked GeoTIFF writing for
  very large full-disk outputs.
- Large PNG requests are automatically switched to GeoTIFF because the
  PNG/Pillow writer has to assemble one huge image in memory.

---

## Usage

Install dependencies first:

```powershell
python install_requirements.py
```

If true color fails with a Satpy error like `No dataset matching 'true_color'
found` or `No dataset matching 'true_color_reproduction' found`, run the
environment checker with the same Python that launches the GUI:

```powershell
python check_environment.py
python check_environment.py --auto
python check_environment.py --fix
```

The checker verifies the active Python executable, installed package versions,
Satpy's AHI reader/composite configuration, pyspectral, and GeoTIFF/overlay
helpers, including the optional `tkinterdnd2` package used by local file
drag/drop. With `--fix`, it upgrades packages from `requirements.txt` using the
current Python, creates required app cache/log/temp folders, archives broken
GUI/history JSON into `cleanup_archive/`, clears stale `.part` downloads from
app temp/cache folders, installs the overlay data used by border lines, and
archives confirmed obsolete root-level helper programs into
`cleanup_archive/`. The archives are reversible and ignored by git; no cleanup
path deletes user outputs. Use `--archive-unused` to run only the root-file
archive step, or `--no-archive-unused` with `--fix`/`--auto` to skip it. With
`--auto`, the checker does the same repair automatically and, if the active
Python is unsupported, tries to create/use a local `.venv` with Python 3.12 or
3.13 from the Windows `py` launcher.

### Experimental GPU Acceleration

Optional and NVIDIA/CUDA-only in this version. It uses CuPy for compatible
custom composite math after Satpy has loaded and resampled on the CPU, then
returns data to CPU chunks before saving. Speedups depend on the product and
output size; HSD reading, Pyresample reprojection, and PNG/GeoTIFF writing
remain CPU paths. GPU mode is intentionally limited to **True Color
Reproduction Image** and **True Color RGB (Enhanced)** in this build; other
products are blocked during setup/preflight so the run does not continue with
misleading settings. Install and check GPU support separately:

```powershell
python check_environment.py --gpu --plain
python check_environment.py --gpu-fix
```

---

## First Thing To Try

If the app fails on another machine, start from the project folder and run:

```powershell
git pull origin main
python himawari_cli.py --version
python check_environment.py --plain
python check_environment.py --auto
checkenv.bat
```

Expected current version: **`2026.08.10.00`**. If `--version` shows an older
value, the machine is not running the latest update. If `--plain` reports a
different Python than the one used to launch the GUI, use `himawari.bat` so the
same Python environment is selected.

### Launch the GUI

```powershell
python himawari_lowram_processor.py
run_gui.bat
```

The window opens in a simpler setup view with the source URL, safe presets,
output mode, product, output folder, run summary, setup status, and start
controls. Switch the **View Mode** selector to **Advanced** for timelapse
timing, Dask/download worker caps, output filename templates, resampling, temp
folders, overlays, and custom preset management.

- Use **Latest FLDK** to fill the URL from the most recent NOAA AWS full-disk
  scan the app can find, or **Choose Scan** to pick a recent FLDK scan and band
  from a bounded NOAA AWS listing.
- Use **Local Files...** to import already-downloaded Himawari HSD `.DAT` or
  `.DAT.bz2` segment files for offline processing; the app streams compressed
  files into the normal temp cache, disables auto-download, and processes the
  cached scan through the same low-RAM pipeline. Drag/drop accepts the same
  files when `tkinterdnd2` is installed; otherwise the **Local Files...**
  button remains available.
- **Safe presets** are available for a balanced true-color image, a quick B13
  infrared check, and a lower-RAM B13 timelapse. **Custom presets** can save
  and reload your current settings without changing the locked safe presets.

#### Output Quality, Map View, and Region

The **live** and **HD** satellite layers were removed — only the **standard**
layer remains, so there is no Satellite Layer selector any more. The standard
layer no longer forces flat/Zoom Earth styling, which means your **Map View**
and **Region** choices are always respected (previously picking a live/HD layer
could silently flip a native or regional choice back to a full flat map).

- **Map View** — `native` is the round full-disk Earth; `flat` is a rectangular
  Web Mercator map you can crop with the bounds or the **Pick Region** map.
- **Output Region** — regional presets and *Full Disk (flat map)* switch to the
  flat map and fill the bounds; *Full Disk (native)* uses the round-Earth view.
- **Output Quality** — a friendly resolution control for flat maps: higher
  quality means finer degrees-per-pixel, i.e. **higher resolution** (more
  detail, larger file, slower). It fills the `deg/px` box; typing a value by
  hand switches the dropdown to *Custom*. If a quality would exceed the flat-map
  pixel budget for the chosen region, the GUI coarsens it to the finest
  resolution that still fits and logs the adjustment. **Native output is always
  at the satellite's full sensor resolution** (already the highest quality), so
  this control affects flat / Zoom Earth maps.
- **Flat-map interpolation** — flat maps are sampled from the satellite
  directly. Use **Bilinear** (the default) for smooth, blended edges, or
  **Nearest** for a faster, crisper blocky look with slightly lower RAM. See
  [Flat-map resolution & quality](#flat-map-resolution--quality).
- **Zoom Earth-style flat map** — areas the satellite cannot see are now filled
  with a natural coloured basemap (deep-blue ocean, green/tan land) instead of a
  dull grey patch, so off-disk regions look like a real map.

### Flat-map resolution & quality

Flat maps let you trade pixel budget against detail. The processor keeps a RAM
ceiling on how many pixels a flat map may request, and coarsens the resolution
to stay under it.

**Quality presets** (deg/px, smaller = finer = higher resolution):

| Preset | deg/px | Notes |
| --- | --- | --- |
| Standard | 0.05 | Default |
| High | 0.03 | Finer detail |
| Very High | 0.015 | Great on a big screen |
| Ultra High | 0.01 | Very large flat map |
| Native 1 km (very large) | 0.009 | Very large flat map |
| Native 0.5 km (extreme, GeoTIFF) | 0.005 | Extreme size — auto-switches to GeoTIFF |

**RAM-tiered pixel budget.** When **Max flat pixels** is left at `0` (auto), the
allowed output size scales with the RAM limit you set (`--ram-limit-gb`):

| RAM limit | Allowed flat-map pixels |
| --- | --- |
| < 4 GiB | 30,000,000 px |
| < 8 GiB | 80,000,000 px |
| < 16 GiB | 200,000,000 px |
| ≥ 16 GiB | 400,000,000 px |

Setting **Max flat pixels** to a positive value overrides the auto tier. If a
chosen resolution would exceed the budget, the app coarsens it to the finest
resolution that still fits (and logs the adjustment). At the top of the budget
table, **Native 1 km** and **Native 0.5 km** are only reachable for small
regions or on high-RAM machines; on a low-RAM machine a global
*Native 0.5 km* flat map silently coarsens to what fits.

> **PNG → GeoTIFF fallback:** if the final image would exceed
> **Max PNG pixels** (default ~40 MP), the output is written as a GeoTIFF
> (`.tif`) instead of a `.png`. That keeps low-RAM machines safe while still
> allowing the highest-resolution outputs. The CLI exposes these via
> `--max-flat-pixels` and `--flat-interpolation {bilinear,nearest}`.


#### Overlays, Labels, and Output

- Optional coastline/country border overlays with a user-selected line color
  and a configurable **border width** (GUI spinbox, CLI `--border-width`).
- Flat-map label text size is configurable in the GUI beside the **Labels**
  toggle and from the CLI with `--map-label-size`.
- **Labels and borders now scale with the output resolution.** On the enormous
  native full disk (up to 22000×22000 px) a 1 px line and a 16 px label used to
  be sub-pixel and effectively invisible; they are now scaled up automatically
  so your chosen size/width stays visible at any output size. Images at or below
  a normal flat-map size are unchanged.
- In timelapse mode, **Image Format** controls the individual frame files
  (`.png` or `.tif`) and **Timelapse Format** controls the assembled animation
  (`.gif` or `.mp4`). If only one frame finishes successfully, the app now
  keeps that single frame image instead of creating a one-frame GIF/MP4.
- Overlay rendering uses Satpy/pycoast, so install requirements first and place
  pycoast-compatible coastline/border shapefiles under the project `overlays/`
  folder if your environment does not already provide them. **Check Overlay
  Setup** creates/opens the overlay folder and reports the exact pycoast files
  required; processing is blocked when border lines are enabled but those files
  are missing.

#### Progress, Estimates, and Cancellation

The progress bar advances while segment downloads and timelapse frame assembly
run, the phase/status strip summarizes the current stage, and the live log
panel shows memory checkpoints and processing details. During phases with
numeric progress, the GUI and CLI also show an estimated time remaining so you
can leave long downloads or timelapse builds running and come back later.

In **Advanced → Performance**, **Safe Mode** and **Best Performance** inspect
current CPU/RAM headroom and update worker, chunk-size, and RAM-limit settings
without starting a run.

**Night fallback** now defaults to `hybrid` for true-color products: the
sunlit side stays true color while the dark side is filled with B13 infrared
grayscale, with a soft transition near the terminator. Choose `whole_frame_ir`
if you prefer the older behavior of switching the entire frame to infrared
when a scene is dark.

Advanced users can enable **flat map view** to reproject the output to a
bounded Web Mercator map (the same projection style used by Google Maps and
OpenStreetMap), while keeping the satellite image as the output. The default
flat extent is lat `-60..60`, lon `80E..200E`, at approximately 0.05 degrees
per pixel at the equator; this creates a default target around
`2400×3018` pixels because Web Mercator stretches latitude. Flat mode does
**not** add Google labels, roads, or live map tiles.

**Zoom Earth-style** true-color flat maps keep central Himawari pixels as the
image and blend the low-confidence geostationary limb into a generated
rectangular ocean/land basemap, using the local GSHHS overlay data for land
fill when it is available. They can also add user-colored border lines, static
country/ocean labels, a high-contrast approximate night boundary, and a
configurable center crosshair. True-color flat maps use a direct low-RAM night
check, richer contrast/saturation, chroma-speckle cleanup, and subtler
selected-color overlays so borders and crosshairs do not look like data noise.
Single-band products keep their normal band rendering. Radar, wind animation,
heat spots, active fires, tropical systems, and temperatures are shown as
unavailable because this app does not include those external data feeds.

Native disk output remains the low-RAM default. Use **Stop Processing** to
cancel the current run, including active segment downloads and pending frames.
**Check Env** runs the diagnostic checker inline; **Quick Fix** first downloads
the latest code from the project's **main** branch (backing up and replacing the
local files) and then repairs the current Python in a separate console, so a
broken build gets both the newest code and a working environment; **Auto Fix**
uses the stronger `.venv` repair path for wrong or unsupported Python installs. **Advanced →
Performance** also has **Use GPU (Experimental)** and **GPU Fix**; the button
installs optional packages from `requirements-gpu.txt` instead of the normal
CPU requirements file.

Before processing, the GUI shows a run summary with source, frames, bands,
segment estimate, output behavior, warnings, timelapse resume details, and
blocking setup errors. The same setup/preflight checks now catch unwritable
output/temp folders, missing offline cache segments, unsupported GPU/product
combinations, broken border overlay setup, invalid flat-map bounds, and unsafe
output sizes before expensive downloads or Satpy processing start. After
completion, use **Open Last** and **Copy Paths**; after a failure, use **Copy
Error** for a support report. The **Recent Runs** tab persists completed,
canceled, and failed GUI runs, including outputs, manifest/frame locations,
per-run log files, re-run settings, copy/open actions, and a safe preview for
normal image outputs. Very large images, GeoTIFFs, MP4s, and unsupported files
show metadata only.

### Launch the Terminal Interface

```powershell
python himawari_cli.py --help
python himawari_cli.py --menu
run_cli.bat
runcli.bat
```

The CLI uses the same `ProcessorConfig` and processing functions as the GUI.
Run without arguments, or with `--menu`, for a guided menu. Use `--run` with
flags for repeatable commands:

```powershell
python himawari_cli.py --run --composite "B13 (Infrared Window)" --ir-colormap dvorak_bd --ir-colorbar yes --timestamp-hud yes
python himawari_cli.py --run --composite "True Color Reproduction Image" --region "Australia" --image-format webp --image-quality 90 --export-aspect "16:9 Full HD (1920x1080)"
python himawari_cli.py --run --composite "Day Cloud Phase Distinction RGB" --map-view flat --region "Southeast Asia 3"
python himawari_cli.py --run --composite "Volcanic Ash RGB" --timestamp-hud yes --hud-tz-offset 9 --hud-position top-right
python himawari_cli.py --run --center-typhoon --follow-typhoon yes --mode Timelapse --hours-back 6 --interval-minutes 20
python himawari_cli.py --batch-products "True Color Reproduction Image" "B13 (Infrared Window)" --batch-regions "Australia" "New Zealand"
python himawari_cli.py --watch --watch-interval 600 --watch-wallpaper --timestamp-hud yes
python himawari_cli.py --list-regions
python himawari_cli.py --browse-scans
python himawari_cli.py --cache-status
python himawari_cli.py --clear-cache
```

Use `--quality Standard`/`High`/`Very High`/`Ultra High`/`Native 1 km (very
large)`/`Native 0.5 km (extreme, GeoTIFF)` for a friendly flat-map resolution
(higher = higher resolution). Use `--region <name>` (see `--list-regions`) to
auto-fill flat-map bounds without hand-typing latitude/longitude. The live/HD
satellite layers were removed, so there is no `--satellite-layer` flag any more
— the standard layer is always used.

If you enable GPU acceleration from the CLI, choose one of the two supported
true-color products. For B13, B11/SO2, and other single-band or specialty RGB
products, leave `--gpu-acceleration no` so the normal CPU low-RAM path is used.

Windows helper launchers prefer `.venv\Scripts\python.exe` when it exists, then
`py -3.13`, `py -3.12`, and finally `python`.

### Launch the Text Interface (TUI)

For a full-screen, keyboard-driven interface in the terminal — ideal for
servers over SSH or any machine without a graphical display:

```bash
python himawari_tui.py
```

The redesigned TUI opens a **two-column studio dashboard** showing live
navigation alongside your active scan, product, projection, overlay chips,
engine limits, and readiness badge. Move with the arrow keys (or `j`/`k`),
press **Enter** to select, toggle, or edit a setting, **Left/Right** to cycle
options, **/** to live-filter long choice lists (products, regions, scans),
**s** to save immediately, **r** to render, **q** or **Esc** to go back, and
**?** for the keyboard reference card.

Dashboard one-key studio shortcuts:
- `b` — **Browse recent NOAA AWS scans** (searchable list)
- `p` — **Quick Region Presets** (Australia, SE Asia, Pacific Islands, Full Disk, etc.)
- `t` — **Center on Active Typhoon** (auto-crops flat bounds around the active eye)
- `w` — **Live Watch** (auto-polls new 10-minute scans with optional wallpaper/rolling timelapse)
- `B` — **Multi-Product Batch Queue** (shares temp segment cache across products)
- `c` — **Clear Temp Cache** (also shown inside *Output & temp folders* with live size)

It shares `himawari_gui_settings.json` with the Full GUI, so a configuration
made in one opens in the other. If your terminal can't run curses (for example
a bare Windows Python without `windows-curses`), it falls back to the CLI menu;
force that with `python himawari_tui.py --no-tui`.

### Generate 3 True Color styles at once

Sometimes you want the same scene in every map style for comparison. The
**3 TC Styles** action renders the *True Color Reproduction* product three
times from your current source and settings, once per map style, and saves each
image with its style in the filename:

1. **Native** — the round full-disk Earth (`map_view = native`).
2. **Standard flat map** — the rectangular flat map (`map_view = flat`,
   Zoom Earth styling off).
3. **Zoom Earth-style flat map** — the same flat map with the Zoom Earth look
   (`map_view = flat`, Zoom Earth styling on).

It forces the product to True Color Reproduction, a single image, and the
standard satellite layer, but keeps the rest of your settings (source URL, flat
bounds, performance, overlays). Output files are suffixed `_native`,
`_flat_standard`, and `_flat_zoomearth` so they never overwrite each other.

How to run it:

```bash
# GUI (full or simple): click the "3 TC Styles" button on the bottom button row.

# CLI: one command (combine with --url, bounds, etc. as usual)
python himawari_cli.py --true-color-set
python himawari_cli.py --true-color-set --flat-min-lat -45 --flat-max-lat 45 --flat-min-lon 90 --flat-max-lon 180

# CLI menu: choose "Render 3 true color styles (native / flat / Zoom Earth)".

# TUI: choose "Render 3 true color styles (native / flat / Zoom Earth)".
```

### Verify the Installed App Version

```powershell
python himawari_cli.py --version
python check_environment.py --plain
```

Current fixed build: **`2026.08.10.00`**. Processing logs should include:

```
App version: 2026.08.10.00
```

This build accepts Himawari-8 and Himawari-9 raw HSD file names and NOAA S3
URLs. It also avoids the high-memory KD-tree path for custom true-color flat
maps. Flat true-color outputs now force the direct low-RAM RGB writer instead
of Satpy's normal composite PNG writer. It samples the Himawari source grid
into Web Mercator tiles directly, then keeps the existing Zoom Earth-style
basemap blend, borders, labels, night boundary, and crosshair overlays. The
direct flat-map night check avoids the old high-memory visible-band
reprojection path before hybrid IR blending. For direct true-color flat maps,
invalid pixels now require both valid geostationary geometry and real
sampled-band signal before they remain satellite data, which prevents
disk/limb fill pixels from becoming random red or green artifacts in the
rectangular map.

For official-looking true color and true color reproduction, keep the
lower-quality fallback checkbox off and make sure `pyspectral` is installed in
the same Python environment that launches the GUI. `install_requirements.py`
installs it from `requirements.txt`.

### Changing Default Settings

You can still change the default values near the top of
`himawari_lowram_processor.py` if you want the GUI to open with
different initial settings:

```python
USER_URL = "https://noaa-himawari9.s3.amazonaws.com/..."
MODE = "Single Image"
COMPOSITE_CHOICE = "True Color Reproduction Image"
IMAGE_FORMAT = "png"
```

### Where Files Go

- GUI settings are saved in `himawari_gui_settings.json` and loaded on startup.
- Recent run history is saved in `himawari_recent_runs.json`, and custom
  presets are saved in `himawari_custom_presets.json`; all three files are
  ignored by git because they contain local paths and preferences.
- Persistent processing logs are written under
  `%LOCALAPPDATA%\Himawari9LowRamProcessor\logs`; use the GUI **Copy Log**
  button to copy the latest saved run log, or the visible log panel when a
  saved run log is not available yet.
- Outputs are written to `outputs/`. Downloaded `.DAT` files are cached under
  `temp/` for retry reuse. Incomplete `.part` files are cleaned after each
  frame.
- Timelapse frame images are written under `outputs/frames/<run_id>/`, with a
  manifest under `outputs/manifests/`. Retrying the same timelapse
  automatically reuses completed frame images recorded by the manifest before
  assembling the GIF or MP4.
- The output filename template supports `{scan_time}`, `{area}`, `{product}`,
  `{mode}`, `{band}`, and `{format}` tokens and rejects unsafe path characters.

Cancellation is cooperative. Downloads stop at the next streamed chunk or
request timeout, while Satpy load/resample/save calls finish their current call
before the processor observes the stop request.

---

## Supported Choices

- All standalone bands are supported from **B01 through B16**.
- Built-in Satpy composites include true color, true color reproduction,
  natural color, day/night microphysics, dust, airmass, day snow-fog, and day
  convective storm mappings where available in the installed Satpy AHI
  configuration.
- Custom lazy composites:
  - **Day Cloud Phase Distinction RGB** (`B03`, `B05`, `B13`) — separates liquid water clouds, cold ice cloud tops, and snow/glaciers
  - **Volcanic Ash RGB** (`B11`, `B13`, `B14`, `B15`) — highlights silicate ash plumes (red/magenta) and SO₂ gas (green)
  - **Sandwich (B03 + B13)**
  - **B03 and B13 at night**
  - **Heavy Rainfall Potential**

---

## Studio Features & Modular Architecture

All new studio features are cleanly organized inside the modular `himawari/`
package while `himawari_lowram_processor.py` stays a 100% backward-compatible
facade for scripts and tests:

| Module | Capability |
| --- | --- |
| `himawari/hud.py` | Translucent corner **Timestamp & Satellite HUD** badge (UTC + optional local timezone offset `-14..+14`, satellite name, product name) across PNG, JPEG, WebP, and GeoTIFF outputs. |
| `himawari/colormaps.py` | **Meteorological IR Color Palettes** (`dvorak_bd`, `rainbow_ir`, `water_vapor`, `inferno`) for B07–B16 single bands + optional `-90°C..+30°C` **IR temperature colorbar** legend. |
| `himawari/composites.py` | Lazy Dask/xarray operational weather RGB composites: **Day Cloud Phase Distinction RGB** and **Volcanic Ash RGB**. |
| `himawari/storm.py` | **Auto-Crop & Storm-Following Mode** for typhoons: 1-click *Center on Active Storm* plus frame-by-frame moving flat-map crops that track a cyclone eye smoothly across timelapses. |
| `himawari/export.py` | **JPEG / WebP export** with quality control (`50–100`), **Aspect / Resolution Presets** (`16:9 4K 3840x2160`, `16:9 1080p`, `1:1 2048x2048`, `9:16 1080x1920`), and cross-platform desktop wallpaper setter. |
| `himawari/cache.py` | **Temp Cache Manager** (live size readout, 1-click clear, configurable `max_temp_cache_gb` auto-LRU pruning) and **parallel multi-core `.bz2` decompression** for local HSD imports. |
| `himawari/watch.py` | **Live Auto-Poll ("Watch Latest")** mode: polls NOAA AWS on a timer, skips already-rendered timestamps, optionally updates the desktop wallpaper, and optionally builds a rolling timelapse. |
| `himawari/batch.py` | **Multi-Product / Multi-Region Batch Queue** that renders combinations of products and region presets sequentially while reusing downloaded temp segments. |
| `himawari/viewer.py` | **Interactive Zoom/Pan Quick Look** viewer (scroll-wheel zoom, drag-to-pan, Fit/100%) and **Side-by-Side Split-Slider Comparison** dialog (`Compare` button). |

---

## Common Errors and Fixes

### Quick Repair Commands

Use these commands from the project folder before trying a more specific fix:

```powershell
git pull origin main
python himawari_cli.py --version
python check_environment.py --plain
python check_environment.py --auto
checkenv.bat
```

If `check_environment.py --plain` shows optional warnings only, core
processing can still work. If it shows critical failures, use the Python
executable shown by the checker when installing or launching the app.

### Wrong version or old files

**Symptom:** a friend says the fix is installed, but logs do not show
`App version: 2026.08.10.00`.

**Likely cause:** their folder is still on an old commit, or they downloaded a
ZIP before the latest push.

**Quick fix:**

```powershell
cd path\to\Himawari-9-HSD-to-PNG-converter
git pull origin main
python himawari_cli.py --version
```

If they do not use Git, download the latest ZIP from GitHub again, then check
`python himawari_cli.py --version`.

### GUI or CLI uses the wrong Python

**Symptom:** requirements were installed, but the app still reports missing
Satpy, pyspectral, rasterio, or other packages.

**Likely cause:** packages were installed into one Python, while the GUI/CLI
runs with another Python.

**Quick fix:**

```powershell
python check_environment.py --plain
check_environment.bat
run_gui.bat
run_cli.bat
```

If the checker reports Python 3.14 or another unsupported version, run:

```powershell
python check_environment.py --auto
```

### Downloading 50 segments feels slow

**Symptom:** one full-disk true color frame downloads 40 or 50 files.

**Likely cause:** full-disk (FLDK) Himawari files are split into 10 scan
segments per band. True color reproduction needs B01, B02, B03, and B04; with
hybrid night fallback enabled the app also downloads B13 so the night side can
be filled without producing a black half-disk.

**Quick fix:**

```powershell
python himawari_cli.py --run --composite "True Color Reproduction Image" --night-fallback no
```

Or in the GUI, turn off **Use night fallback for day-only products** for faster
daytime single images. Already-downloaded complete `.DAT` files are kept under
`temp/`, so retrying the same timestamp can reuse them.

### True color has a black night side

**Symptom:** a partly-lit FLDK true-color image shows a black side at night.

**Fix:** leave **Use night fallback for day-only products** enabled and keep
**Night Fallback Mode** set to `hybrid`. The app blends B13 infrared into dark
visible pixels lazily with xarray/Dask, so it avoids full-frame materialization.
If you want the whole image to become infrared at night, set the mode to
`whole_frame_ir`.

After pressing **Stop Processing**, wait for the canceled message before
starting again. The app lets active download workers close their `.part` files
first so Windows does not leave temporary files locked.

### No dataset matching 'true_color' found

**Symptom:** the log says Satpy cannot find `true_color`.

**Likely cause:** old Satpy install, broken Satpy AHI composite config, or the
app is using the wrong Python environment.

The app now falls back automatically to a custom low-RAM RGB approximation and
continues writing an output. The log will say:

```
Satpy true_color unavailable; using custom low-RAM fallback
```

Use the checker below if you want to repair the official Satpy composite.

**Quick fix:**

```powershell
python check_environment.py --plain
python check_environment.py --auto
python check_environment.py --fix
```

If it still fails, check that the reported Python executable is the same one
used to launch `himawari_lowram_processor.py`.

### Satpy true_color_reproduction unavailable; using custom low-RAM fallback

**Symptom:** the saved image does not look like official true color
reproduction.

**Likely cause:** Satpy could not create `true_color_reproduction`, so the app
used its approximate RGB fallback. That output is useful, but it is not
official Satpy/JMA true color reproduction.

Update the app first. Current versions let Satpy resample the prerequisites and
then save the generated `true_color_reproduction` dataset. If Satpy still
cannot create it, the app falls back automatically and the log will say:

```
Satpy true_color_reproduction unavailable; using custom low-RAM fallback approximation (not official Satpy/JMA true color reproduction)
```

Use the checker below to verify that `pyspectral` and Satpy's AHI composite
configuration are available to the same Python used by the app.

**Quick fix:**

```powershell
git pull origin main
python himawari_cli.py --version
python check_environment.py --plain
python check_environment.py --auto
python check_environment.py --fix
```

If it still fails, check that the reported Python executable is the same one
used to launch `himawari_lowram_processor.py`. Python 3.12 or 3.13 is
recommended; if the checker reports Python 3.14, use `--auto` to create a
supported `.venv` when Python 3.12/3.13 is installed.

### True color says pyspectral is missing

**Symptom:** official-looking true color reports missing `pyspectral`.

**Likely cause:** `pyspectral` is not installed in the active Python
environment.

**Quick fix:**

```powershell
python check_environment.py --fix
python check_environment.py --plain
```

As a temporary workaround, enable the lower-quality fallback checkbox or
choose **B13 (Infrared Window)**.

### Full-disk PNG changes to GeoTIFF

**Symptom:** image format is set to `png`, but the app saves `.tif`.

**Likely cause:** this is expected for very large outputs, especially 500 m
full-disk true color. PNG/Pillow has to build a huge image in memory, so the
app switches to chunked GeoTIFF for low-RAM writing. The **Max PNG Pixels**
field on the Advanced tab controls this threshold (default 40,000,000).

**Quick fix if GeoTIFF output fails:**

```powershell
python check_environment.py --fix
```

Custom RGB outputs, including single-band flat maps such as B11/SO2, are
written with the app's chunked rasterio path and checked after saving. If an
RGB GeoTIFF is constant or near-black, the run fails instead of reporting a
bad file as saved.

Use **Single Image** for full-disk 500 m true color. Use smaller Target areas
or coarser products for PNG workflows.

### Saving GeoTIFF takes a long time

**Symptom:** the GUI status stays on `Saving ... .tif` for 10 minutes or
longer.

**Likely cause:** full-disk 500 m true color is about 484 million pixels.
Satpy and Dask do much of the real composite calculation during save, so the
output file may stay small until computation finishes.

**Quick fix:**

```powershell
python himawari_cli.py --run --composite "B13 (Infrared Window)" --image-format tif
```

If the quick B13 test works, the original true color job is probably just
heavy. For faster true color tests, use a Target area URL such as `R301`
instead of full-disk `FLDK`.

### OneDrive or cloud sync makes saving slow

**Symptom:** large `.tif` saves are much slower in a synced
Desktop/OneDrive folder.

**Likely cause:** cloud sync scans or uploads the large GeoTIFF while
Satpy/rasterio is still writing it.

**Quick fix:**

```powershell
python himawari_cli.py --menu
```

In the menu, set output and temp folders to local non-synced folders such as:

```
%LOCALAPPDATA%\Himawari9LowRamProcessor\outputs
%LOCALAPPDATA%\Himawari9LowRamProcessor\temp
```

New installs use these local folders by default, even when the project code
lives in OneDrive.

### Timelapse finishes with no GIF/MP4

**Symptom:** processing ends but no GIF/MP4 is created.

**Likely cause:** all frames failed or only one frame finished. Common causes
are invalid timestamps, missing NOAA segments, network/DNS failures, or
unsupported composites in the active Satpy environment.

If one frame succeeds, the output is intentionally the frame image (Image
Format, usually PNG) instead of a one-frame animation (Timelapse Format,
GIF/MP4). Increase **Hours Back**, reduce **Interval**, or rerun after network
errors if you need an actual animation.

Full-disk 500 m true-color timelapses are intentionally rejected when the app
would need GeoTIFF frame output. GIF/MP4 assembly has to read every finished
frame into memory, which is not low-RAM at full-disk true-color size.

**Quick fix:**

```powershell
python check_environment.py --plain
python himawari_cli.py --run --mode Timelapse --composite "B13 (Infrared Window)" --hours-back 2 --interval-minutes 60 --timelapse-format gif
```

If B13 works, use **Single Image** for full-disk 500 m true-color GeoTIFF
output or switch to a smaller Target area for true-color timelapses.

### Single image says failed and no output was created

**Symptom:** the GUI reports failure and no image appears in `outputs/`.

**Likely cause:** the only requested frame failed. The error now includes the
real frame failure summary and the persistent run log path; open that log from
**Recent Runs → Open Log** or copy it with **Copy Error**.

**Quick fix:**

```powershell
git pull origin main
python check_environment.py --auto
```

### Aggregation factors are not integers or Expand factor must be a whole number

Use the latest app version. Target areas are now snapped to the finest native
grid needed by the selected product, so 500 m true color uses the B03 grid
instead of a B13-derived grid. Avoid changing the resampler to `bilinear` for
full-disk low-RAM work.

**Quick fix:**

```powershell
git pull origin main
python himawari_cli.py --version
python -m unittest discover -s tests
```

### Downloads are slow, stuck, or partially written

**Symptom:** downloads take a long time, stop midway, or leave `.part` files.

**Likely cause:** large full-disk products need many compressed NOAA segments,
and unstable networks can interrupt workers.

**Quick fix:**

```powershell
python himawari_cli.py --run --composite "B13 (Infrared Window)" --download-workers 1
```

Retry the same timestamp to reuse completed `.DAT` files. Partial `.part`
files are cleaned up automatically.

### Border overlays do not draw

**Symptom:** coastline/country borders are missing or the log says overlay
failed.

**Likely cause:** overlay rendering needs `pycoast`, `aggdraw`, and compatible
coastline/border shapefiles. The Python packages are installed by requirements,
but shapefile data may still need to be placed under `overlays/`.

**Quick fix:**

```powershell
python check_environment.py --fix
```

**Quick Fix** installs/upgrades the overlay Python packages in the current
Python, creates required app folders, backs up corrupt GUI/history JSON,
clears stale partial downloads from app temp/cache folders, creates the
project `overlays/` folder if needed, downloads the official GSHHG shapefile
archive from SOEST mirrors, and extracts the low-resolution GSHHS/WDBII files
the app needs. If every mirror is unreachable, place `gshhg-shp-2.3.7.zip` in
the project folder, `overlays/`, `downloads/`, the app overlay cache, or your
Windows Downloads folder, then run Quick Fix again. It will use the local
archive automatically. For the default low-resolution overlay setting, the app
expects these files:

```
overlays/GSHHS_shp/l/GSHHS_l_L1.shp
overlays/GSHHS_shp/l/GSHHS_l_L1.dbf
overlays/WDBII_shp/l/WDBII_border_l_L1.shp
overlays/WDBII_shp/l/WDBII_border_l_L1.dbf
```

If border lines are enabled and these files or the `.shx` sidecars are missing
or empty, the GUI and CLI block **Start** before running the long
image-processing job. **Check Env** also reports a pycoast overlay runtime
result so package/data problems are visible before processing. Disable border
lines to process without overlays.

### MP4 output falls back to GIF

**Symptom:** timelapse format is set to MP4, but a GIF is written.

**Likely cause:** MP4 writing needs `imageio-ffmpeg`. If it is missing, the
app logs a warning and writes a GIF instead.

**Quick fix:**

```powershell
python check_environment.py --fix
```

### URL not recognised

**Symptom:** the app rejects the URL before downloading.

**Likely cause:** the app expects a NOAA AWS AHI object URL or NOAA AWS index
URL. Make sure the URL includes an AHI-L1b area (`FLDK`, `Target`, or `Japan`),
timestamp, band, resolution, and segment pattern.

Example object URL:

```
https://noaa-himawari9.s3.amazonaws.com/AHI-L1b-FLDK/2024/07/25/0400/HS_H09_20240725_0400_B01_FLDK_R10_S0110.DAT.bz2
```

Himawari-8 raw HSD object URLs and local filenames are also accepted:

```
https://noaa-himawari8.s3.amazonaws.com/AHI-L1b-FLDK/2022/12/13/0400/HS_H08_20221213_0400_B01_FLDK_R10_S0110.DAT.bz2
HS_H08_20221213_0400_B13_FLDK_R20_S0110.DAT
```

### My settings reverted to defaults / GPU turned itself off

If you saved with GPU acceleration enabled and then launched where the GPU is
unavailable (no CUDA, broken CuPy, after a driver update), the app now
auto-disables GPU and keeps the rest of your settings — it logs `GPU
acceleration was enabled in saved settings but GPU support is not ready`.
Re-enable GPU on the Advanced tab after running **GPU Fix**, or leave it off.

### Typed values or picked colours disappeared after I closed the window

Fixed in build `2026.06.17.04`: the window now saves on close and every colour
pick saves immediately. If you are on an older build, update.

---

## Verification

Run the local checks:

```powershell
python -m py_compile himawari_lowram_processor.py himawari_lowram_simple.py himawari_cli.py himawari_tui.py check_environment.py install_requirements.py himawari/*.py
python scripts/smoke_entry_points.py
python -m pytest tests test_new_features.py -q
```

Full live rendering requires network access to NOAA AWS S3 and the Satpy AHI
reader dependencies.

---

## What's New

### 2026.08.10.00 — Complete UI Redesign, Modular `himawari/` Package & 10 Studio Features

- **Dark / Light Studio UI Overhaul across every program:**
  - **Full & Simple GUIs:** Elevated card surfaces, persistent **Dark / Light**
    theme toggle (with native Windows dark titlebar), live readiness status
    pill, color-coded activity log with Clear button, live color-picker
    swatches, upgraded Region Picker (quick region chips + cursor lat/lon),
    searchable Scan Browser, and clean memory/timer teardown (zero leaks).
  - **TUI (`himawari_tui.py`):** Redesigned two-column framed dashboard
    (Navigation + live Active Configuration), framed settings table with live
    Field Inspector card, `/` instant search filter on long lists, centered
    Confirm modal, `ESCDELAY=25`, and 1-key tool hotkeys (`b`, `p`, `t`, `w`,
    `B`, `c`).
  - **CLI & Environment Doctor:** TTY-only ANSI styling (`NO_COLOR`-aware),
    clean progress bars, instant Windows NTFS ACL write-check fix, and polished
    `himawari.bat` launcher.
- **Timestamp & Satellite HUD Watermark:** Translucent midnight-glass corner
  badge burning scan UTC (+ optional local timezone offset), satellite ID, and
  product name onto PNG/JPG/WebP/GeoTIFF and timelapse frames.
- **Meteorological IR Color Palettes & Colorbar:** `dvorak_bd` (Typhoon BD),
  `rainbow_ir`, `water_vapor`, and `inferno` LUTs for B07–B16 single bands,
  plus an optional `-90°C..+30°C` temperature colorbar legend.
- **2 New Operational RGB Composites:** **Day Cloud Phase Distinction RGB**
  (`B03`/`B05`/`B13`) and **Volcanic Ash RGB** (`B11`/`B13`/`B14`/`B15`), built
  lazily with xarray/Dask.
- **Typhoon Auto-Crop & Storm-Following Mode:** 1-click **Center on Active
  Storm** (GUI, TUI `t`, CLI `--center-typhoon`) plus per-frame moving
  flat-map crops (`follow_typhoon` / `--follow-typhoon`) that track the eye
  across timelapses with uniform frame dimensions.
- **WebP / JPEG Export & Aspect/Resolution Presets:** Export directly to
  `.jpg` or `.webp` with configurable quality (`50–100`) and optional
  center-crop/resize presets (`16:9 4K`, `16:9 1080p`, `1:1 Square`, `9:16
  Vertical`).
- **Temp Cache Manager & Parallel `.bz2` Decompression:** Live cache usage
  readout, 1-click Clear Cache, automatic LRU pruning (`max_temp_cache_gb` /
  `--max-cache-gb`), and multi-core `.bz2` decompression for local HSD imports.
- **Live Auto-Poll ("Watch Latest") Mode:** Continuously watches NOAA AWS for
  new 10-minute scans with optional desktop wallpaper updates and rolling
  timelapses (GUI `Watch Live...`, TUI `w`, CLI `--watch`).
- **Multi-Product / Multi-Region Batch Queue:** Queue multiple products and
  regions in one run while reusing cached segments (GUI `Batch...`, TUI `B`,
  CLI `--batch-products` / `--batch-regions`).
- **Interactive Zoom/Pan Quick Look & Split-Slider Compare:** Scroll-wheel
  zoom and click-drag pan inside Quick Look, plus an interactive side-by-side
  split-slider comparator (`Compare` button) for comparing `3 TC Styles` or any
  two outputs.
- **Memory-Leak & Reliability Fixes:** Fixed Tk handler/image/timer leaks,
  file-log level capture (`INFO`), ETA estimator zero-elapsed skew, flat-map
  empty-output rounding and pixel-budget overflow errors, single-band Zoom
  Earth invalid fill, and mutable default folder bindings.

### 2026.07.04.01 — Visible labels/borders, Output Quality, standard layer only

- **Map labels & borders now show on the native full disk.** They were being
  drawn at the size you chose (e.g. 16 px text, 1 px lines) directly onto the
  22000×22000 px native raster, where they are sub-pixel and vanish once the
  image is viewed scaled down. Overlays now **scale with the output resolution**
  so your chosen sizes stay visible at any output size; normal flat maps are
  unchanged.
- **Choose your border thickness and label text size.** Both are exposed in
  every interface — GUI spinboxes, the Simple GUI, CLI (`--border-width`,
  `--map-label-size`), and TUI — and are honored at every resolution.
- **New Output Quality control.** A friendly *Standard → Ultra High* selector
  for flat-map resolution: higher quality = higher resolution (finer
  degrees-per-pixel, larger file, slower). It fills the `deg/px` value; editing
  the value by hand switches it to *Custom*. Available in the GUI, Simple GUI,
  CLI (`--quality`), and TUI. Native output is always full sensor resolution.
- **Output Region / Pick Region reliability.** The live/HD satellite layers used
  to silently override a native or regional choice back to a full flat map.
  Removing those layers (below) means Map View and Region are now always
  respected.
- **The live and HD satellite layers were removed — standard only.** The
  Satellite Layer selector is gone from the GUI, the `--satellite-layer` CLI
  flag and TUI field are removed, and any old saved config/preset that still
  says `live`/`hd` loads and is treated as `standard`.
- **"9 TC Styles" is now "3 TC Styles".** With only the standard layer, the
  batch renders the True Color Reproduction product in the three map styles —
  **Native**, **Standard flat map**, and **Zoom Earth-style flat map** — with
  `…_native`, `…_flat_standard`, and `…_flat_zoomearth` filenames. The button,
  CLI `--true-color-set`, and the TUI/CLI menu item all reflect this.
- **Zoom Earth flat map: coloured basemap.** Areas the satellite cannot see are
  now filled with a natural coloured basemap (deep-blue ocean, green/tan land)
  instead of a dull grey patch, so off-disk regions look like a real map.
- **Launcher adds the Simple GUI.** `himawari.bat` now offers *Run Simple GUI*
  in the menu and a `simple` action (`himawari simple`).

### 2026.07.02.01 — 9-cell True Color matrix, typhoon tracks, and bug fixes

> Superseded by 2026.07.04.01: the live/HD satellite layers and the 9-cell
> matrix described below were removed; the batch is now the 3-style set.

- **"3 TC Styles" is now "9 TC Styles".** The batch action now renders
  **3 satellite layers × 3 map styles = 9** True-Color images. The layers are
  **Standard** (raw TCR), **Live** (latest scan + HD tone), and **HD** (HD tone).
  The styles are **Native** (round disk), **Flat map** (faithful), and
  **Zoom Earth flat** (cosmetic). Each cell writes a distinct
  `…_<layer>_<style>` filename so nothing overwrites. The button in both GUIs
  now reads **"9 TC Styles"**; the CLI flag `--true-color-set` and the TUI/CLI
  menu item work the same.
- **New typhoon track overlay.** When enabled, the app draws a storm's past
  track (solid line + dots), current position (intensity-coloured cyclone
  marker + ring), forecast track (dashed), and name/category label over the
  image. Track data comes from a local `himawari_typhoon_tracks.json` file or
  an external feed. See the new `himawari_typhoon_tracks.example.json` for the
  documented schema. Enabled via GUI checkbox, CLI `--typhoon-tracks`, and TUI.
- **Bug fixes and clean-ups:**
  - `himawari.bat` now correctly quotes `%PYTHON_CMD%` on every launch line,
    fixing paths-with-spaces issues while keeping the `py` launcher working.
  - Archive misclassification fixed: `himawari_tui.py` and
    `himawari_lowram_simple.py` are no longer flagged as obsolete during cleanup.
  - CLI `edit_advanced_settings` now builds `ProcessorConfig` before mutating
    global output/temp folders, preventing half-changed state on abort.
  - Root `test_processor.py` removed (broken, stale version assertion);
    replaced by `test_new_features.py` (24 tests, self-contained).
  - Colour science verified: no yellow/brown disk bug, no hue skew. The
    enhancement chain stays neutral on grey patches, keeps ocean blue, and
    preserves clean white clouds. These properties are now locked in by tests.

### 2026.08.04.00 — RAM-tiered flat-map budget, bilinear limb fix, TUI refresh

- **RAM-tiered flat-map budget is now reachable.** `checked_flat_map_parameters`
  now uses the effective RAM-tiered budget (up to 400 Mpx for ≥ 16 GiB RAM)
  instead of the old hard 30 Mpx cap, and automatically coarsens the resolution
  to fit. The new tiered budget system actually works end-to-end.
- **Preset-snapping after coarsening.** After budget-driven coarsening, the
  resolution snaps to the nearest named quality preset (`Standard`, `High`, etc.)
  so the TUI/CLI "Output quality" field reports the friendly name instead of
  `Custom`.
- **Unrounded pixel budget check.** Budget checks now use unrounded pixel counts,
  so per-axis `int(round(...))` rounding can never push a budget-exact crop over
  the cap.
- **Bilinear limb seam fix.** The bilinear sampler now clamps the `+1` corner
  neighbour at the very last source row/column instead of marking those edge
  pixels invalid. The 1-pixel ring along the disk limb no longer falls through
  to the basemap.
- **CLI accepts "Custom" quality.** `--quality Custom` is now accepted by
  argparse, and the interactive settings menu offers `Custom` as the first
  quality choice.
- **TUI refresh.** Fixed a critical bug where the "Quit" menu entry was
  unreachable (off-by-one index). Non-selected menu items are now dim instead of
  cyan. The review screen groups settings under section headers with colorized
  values. Output quality now includes "Custom" in its choice list.
- **`.gitignore` cleanup.** Added `*.pgw`, `*.prj`, `*.tfw`, `*.jgw`, `*.wld`,
  `*.json` sidecars, `*.gif`, `*.png`, `*.tif`, `*.jpg`, `*.part`, `backups/`,
  and `cleanup_archive/`.
- **New tests.** 4 new test cases for budget coarsening + preset snapping,
  bilinear edge clamping, and quality label resolution tolerance.
- **`.gitignore` cleaned.** Stale `out.pgw`/`out.prj`/`out.png.json` artefacts
  no longer pollute `git status`.

### 2026.06.17.08 — Text interface (TUI), smarter Quick Fix, and reliability fixes

- **New "3 TC Styles" action.** A single button (full and simple GUIs), CLI flag
  (`--true-color-set`), and TUI/CLI menu item renders the True Color
  Reproduction product in all three map styles at once — native (round disk),
  standard flat map, and Zoom Earth-style flat map — each saved with its style in
  the filename (`_native`, `_flat_standard`, `_flat_zoomearth`).

- **New text interface (`himawari_tui.py`).** A full-screen, keyboard-driven
  terminal interface for machines with no graphical display (for example a
  server over SSH). It uses the same engine and shares settings with the GUI,
  and falls back to the CLI menu when curses is unavailable. See **Launch the
  Text Interface (TUI)** above.
- **Quick Fix now updates first, then repairs.** The **Quick Fix** button (in
  both GUIs) now downloads the latest code from the project's **main** branch —
  backing up and replacing your local files — *before* repairing the Python
  environment, so a broken build picks up the actual code fix. If the download
  fails (for example offline), it still repairs the environment. Your settings
  files are never overwritten by any updater.
- **New update commands.** `python himawari_cli.py --update` updates from the
  command line, and the TUI and CLI menus both offer an **Update program**
  option. See **Download, Install & Update** above.
- **Simple GUI now starts reliably.** It imports the processor under its real
  name (`himawari_lowram_processor.py`) and also detects a renamed
  `himawari_lowram_processor_claude.py` copy, so the previous "could not find"
  startup failure is gone. It also loads its own settings file (not the full
  GUI's), correctly restores the saved **Map style**, and disables every helper
  button while a render is running.
- **The CLI and TUI now run on headless systems.** tkinter (a GUI-only
  dependency) is imported lazily, so importing the engine for command-line or
  text use no longer requires a display toolkit.
- **Consistent live/hd border colour.** The live/hd satellite layers and the
  border-colour picker now use the same bright green (`#00ff00`).
- **Wider self-update coverage.** Updates now also refresh
  `himawari_lowram_simple.py`, `himawari_cli.py`, `himawari_tui.py`, the
  requirements files, and the Windows launchers.

### 2026.06.17.07 — Simple version (`himawari_lowram_simple.py`)

A new stripped-down front-end for users who just want a picture. It exposes
only Source, Product, Output mode/timing, and three Options (map style, labels,
coastline/borders), keeps all the bottom helper buttons, and locks everything
else to safe defaults (standard satellite layer, auto-download on, no metadata
sidecar, native resampler). See the **Simple Version** section above.

### 2026.08.09.00 — True color reproduction: less gray, less oversaturated

Fixed two major image quality problems with the True Color Reproduction
flat-map output:

- **Gray washed-out regions eliminated**: `soften_repaired_true_color_channels`
  was blending 45% toward grayscale for pixels with ≤1 valid visible band,
  which turned large areas of the disk limb and high latitudes ashy. Reduced
  to 4% so repaired pixels retain their original colour.
- **Oversaturation reduced**: the base composite applied stacked contrast
  (1.13×/1.10×/1.04×) and saturation (1.18×) gains, and the Zoom Earth
  post-processing added another 1.10× Color + 1.03× Contrast pass, producing
  a cumulative ~37% saturation boost. All enhancement multipliers have been
  pulled back so ocean stays a natural deep blue and clouds stay clean white.

### 2026.06.17.06 — No more red spots, blue top edge, or black corners

Three visual defects on Zoom-Earth-style flat-map output are fixed:

- **Red/magenta spots** over ocean: the chroma-speckle cleanup now runs *last*
  (after the final saturation/sharpen pass), so it catches the specks that pass
  was re-emphasising instead of removing them.
- **Blue tint at the top edge**: a new "subtle blue limb" detector catches the
  mild blue cast left along the top and sides by the gentler colour
  enhancement, so the basemap blend neutralises it instead of leaving a blue
  band.
- **Black corners**: the off-disk fill and ocean basemap were near-black
  `(8,12,18)`, so the flat-map corners (outside the Himawari disk) looked
  black. They are now a visible dark blue-gray `(18,24,32)`, and the basemap
  blend now fully replaces *all* off-disk pixels (not just the limb-fade band),
  so corners show the neutral basemap instead of the raw fill.

### 2026.06.17.05 — Pick Region now shows a real world map

The **Pick Region** dialog used to be a blank blue grid, so you had to guess
where the continents were when drawing your flat-map crop. It now draws a
simplified but recognisable world map — the continents and major islands
(Asia, India, SE Asia, Indonesia, Borneo, New Guinea, the Philippines, Japan,
Taiwan, Sri Lanka, Australia, New Zealand, Hawaii) with place-name labels — on
top of the graticule, with the Himawari full-disk coverage still outlined. The
map is built into the app, so it works fully offline with no extra data to
download.

### 2026.06.17.04 — Settings reliability fixes

Several settings-persistence and GUI-stability bugs that could make the app
"randomly glitch" are fixed:

- **Max PNG Pixels** now has a GUI field and round-trips through settings (it
  previously silently reset to the default on every save).
- The internal message pump can no longer freeze mid-run (each message is
  handled in its own try/except and the pump always reschedules).
- Typed values and picked colours now survive a window close (save-on-close +
  colour-pick-saves).
- GPU-enabled-but-unsupported no longer discards all settings (auto-disable
  with a log note; other settings preserved).
- Live/HD map-label size now matches between the GUI and the runtime.

### 2026.06.17.02 — Zoom-Earth true color neutral and bright; no blue veil

- The Zoom-Earth / live / HD true-color enhancement no longer turns the Earth
  yellow-brown (targeted white balance instead of a whole-disk blue cut).
- The flat-map ocean basemap is no longer a saturated deep blue; invalid-pixel
  fill is neutral, so the "blue spot at the top" is gone.

### 2026.06.17.01 — True color flat maps match the native look; Quick Look; Pick Region; segment-aware downloads; metadata sidecars; overlay themes; better time estimates

Flat-map true color now matches the native round-disk look. New **Quick Look**
(fast coarse preview), **Pick Region** (clickable map), **Test Data Host**
(connectivity check), metadata sidecar files, overlay colour themes, and
rough time estimates in the run summary.

### 2026.06.15.00 — Brighter true color; output region presets; labels on native; Copy Settings; Update App

- Highlight-preserving shadow/midtone lift for brighter true color over ocean.
- **Output Region (Area Preset)** selector with regional presets.
- Map labels now also draw on the native full-disk view.
- **Copy Settings** button copies the last run's settings as JSON.
- **Update App** button downloads and applies the latest code with backups.
