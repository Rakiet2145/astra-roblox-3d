# astra-roblox-3d

[![Roblox Ready](https://img.shields.io/badge/Roblox-Studio_Ready-00A2FF?style=flat-square&logo=roblox)](https://create.roblox.com/)
[![Blender 4+](https://img.shields.io/badge/Blender-4.x%2B-F5792A?style=flat-square&logo=blender&logoColor=white)](https://www.blender.org/)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Triangle Budget](https://img.shields.io/badge/Tris-%E2%89%A419.5k_Budget-2EA44F?style=flat-square)](#binary-glb-verification)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow?style=flat-square)](LICENSE)

**An AI Agent Skill and headless Blender 4+ asset compiler for generating rigged, animated, PBR-baked Roblox-ready 3D characters, mechs, and props (≤ 19,500 triangles, `.glb`).**

Designed to let AI coding agents (Codex, Claude Code, Antigravity, Cursor, etc.) author compact, single-shot Python geometry scripts (`250–420` lines) that compile locally into verified, game-ready Roblox Studio `.glb` assets—complete with procedural PBR texture baking, rigid armature skinning, looping animations, and an orthographic studio preview render.

---

## Features

- **Compact Agent Prompt (`SKILL.md`)** — Ultra-dense specification tuned for one-shot model script generation (`models/<name>.py`) without wasting tokens.
- **Procedural Hard-Surface Modeling (`scripts/astra_core.py`)** — Built-in BMesh primitives and mech/character greeble builders:
  - `bm_box` (with top & front tapering), `bm_cyl` (frustum support), automatic chamfer bevels (`BEVEL`), and `WEIGHTED_NORMAL` shading.
  - Ready-made mechanical components: `mk_ring_lens`, `mk_trim_panel`, `mk_vent_slots`, `mk_led_bar`, `mk_tread_sole`, `mk_bolt`, `mk_piston`, `mk_handle`, `mk_cable`.
  - Automatic X-axis mirroring (`mirror_x=True` → `_L` / `_R` meshes and bones).
- **17 Built-in Procedural PBR Material Presets** — Cycles node materials with ambient occlusion, pointiness edge wear, grime, and micro-bump (`paint_yellow`, `paint_red`, `paint_olive`, `paint_white`, `trim_black`, `gunmetal`, `steel`, `rubber`, `glass_dark`, `accent_white`, `chrome`, `copper`, `carbon`, `emissive_cyan`, `emissive_orange`, `emissive_red`, `emissive_white`), plus custom `pbr(...)` support.
- **Automatic UV Unwrap & Single-Material PBR Baking** — Bakes all procedural materials into a single Roblox-compatible opaque PBR material (BaseColor with AO, Tangent Normal map, Roughness/Metalness packed texture).
- **Auto-Decimation Budget Guard** — Automatically keeps triangle count under Roblox's 20k mesh limit (`max_tris=19500` default).
- **Rigid Rigging & 6 Looping Animations (30 FPS)** — Supports `biped`, `quadruped`, `prop`, and `none` rigs with built-in NLA clips: `idle`, `walk`, `run`, `attack`, `jump`, `hover`.
- **Binary GLB Verifier & Clip Splitter (`scripts/local_runner.py`)** — Runs Blender headless (`--factory-startup`), inspects the output binary `.glb` structure (glTF 2.0 header, 3 embedded PNG textures, rigid 1-bone skin weights, closed-loop animation timing, triangle budget), and splits multi-clip exports into per-clip `.glb` files in `exports/<name>_clips/`.

---

## Repository Structure

```text
astra-roblox-3d/
├── SKILL.md                  # Compact agent skill instructions
├── API.md                    # Human-readable engine & API reference
├── build_roblox.bat          # Windows one-click / drag-and-drop build launcher
├── scripts/
│   ├── astra_core.py         # Blender 4+ BMesh, PBR bake, rig, animation & GLB compiler
│   └── local_runner.py       # Headless Blender runner + binary GLB/clip verifier
├── LICENSE                   # MIT License
└── README.md
```

---

## Installation as an AI Agent Skill

Clone this repository into your agent's skills directory:

### Codex / OpenAI Desktop
```bash
git clone https://github.com/Rakiet2145/astra-roblox-3d.git ~/.codex/skills/astra-roblox-3d
```

### Claude Code
```bash
git clone https://github.com/Rakiet2145/astra-roblox-3d.git ~/.claude/skills/astra-roblox-3d
```

### Project-local (`.agent/skills` / Antigravity / Cursor)
```bash
git clone https://github.com/Rakiet2145/astra-roblox-3d.git .agent/skills/astra-roblox-3d
```

---

## Requirements

- **Python 3.9+**
- **Blender 4.x or newer** (with **Cycles** and **glTF 2.0** exporter enabled — both are enabled by default in standard Blender installs).
- *(Optional)* Set the `BLENDER_EXE` environment variable to point to a specific `blender.exe` path; otherwise `local_runner.py` auto-discovers Blender from `PATH`, `Program Files\Blender Foundation`, `%LOCALAPPDATA%\Programs\Blender Foundation`, or Steam.

---

## Quick Start (Local Build)

1. Generate (or write) a model script under `models/<name>.py` using `from astra_core import *` (see [API.md](API.md) for the full function signatures).
2. Run the builder from your project root on Windows:

```bat
.\.agent\skills\astra-roblox-3d\build_roblox.bat models\sentry.py
```

*(You can also drag-and-drop a `.py` model file directly onto `build_roblox.bat`, or run `python scripts/local_runner.py models/sentry.py` on any OS.)*

### Output Files

Running the build creates an `exports/` folder alongside `models/`:

- `exports/<name>.glb` — Master rigged & animated GLB with baked PBR textures (`1024×1024` default).
- `exports/<name>_preview.png` — `768×768` orthographic 3-point-lit studio preview render using full Cycles procedural materials.
- `exports/<name>_clips/<clip>.glb` — Individual single-clip GLB files when multiple animation clips are exported (for separate animation import in Roblox Studio).

---

## Rig Hierarchy & Coordinate System

- **Units:** Metres, **Z-up**, front facing **-Y**, rotations in **XYZ degrees**.
- **Mirroring:** Pass positive `X` coordinates with `mirror_x=True` to generate paired `_L` (`+X`) and `_R` (`-X`) joints and meshes.
- **Standard Skeleton:**

```text
Root
└── Pelvis
    ├── Spine
    │   └── Chest
    │       ├── Head
    │       └── UpperArm_L/R → Forearm_L/R → Hand_L/R
    └── Thigh_L/R → Shin_L/R → Foot_L/R
```

---

## Binary GLB Verification

Every build automatically passes through `local_runner.py`'s binary verifier before reporting success:

- Valid glTF 2.0 binary container (`glTF` header + JSON + `BIN` chunk)
- Single merged mesh & single PBR material with 3 valid embedded PNG textures (BaseColor, MetallicRoughness, Normal)
- All registered skeleton bones present with strictly rigid (`1.0` single-bone) skinning weights
- Triangle count verified strictly within `0 < tris ≤ 19,500` (Roblox 20k limit pass)
- Every animation clip verified for exact 30 FPS duration, closed seamless loop endpoints, and non-static motion
- Preview PNG verified as `768×768`

For complete function signatures and authoring rules, read [API.md](API.md).

---

## License

Released under the [MIT License](LICENSE).
