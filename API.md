# Astra 6.3 local engine reference

For human authors. Model files begin with `from astra_core import *`. Call `init` before creating materials. Pass a unique asset filename stem to `finish_asset`. Coordinates use metres with Z up and front facing negative Y. Rotations use XYZ degrees. RGB values use linear floats from 0 to 1.

```python
init(name, rig_type='biped')
pbr(name, rgb, met=0.0, r_min=0.18, r_max=0.45, bump=0.04, wear=0.25, dirt=0.35, coat=0.0, trans=0.0, emit=0.0)
mat(key)
reg_joint(bone, head, tail, parent=None, mirror_x=False)
mk_part(name, bm, mat, bone='Chest', bevel=0.005, segs=1, mirror_x=False, smooth=True)
bm_box(size, pos=(0, 0, 0), rot=(0, 0, 0), taper_top=(1.0, 1.0), taper_front=(1.0, 1.0))
bm_cyl(radius, height, verts=16, pos=(0, 0, 0), rot=(0, 0, 0), r_top=None)
mk_ring_lens(name, pos, radius, depth, rot=(0, 0, 0), bezel_mat=None, dark_mat=None, glow_mat=None, bone='Head', mirror_x=False)
mk_trim_panel(name, pos, size, rot=(0, 0, 0), trim_mat=None, plate_mat=None, bone='Chest', mirror_x=False)
mk_vent_slots(name, pos, size, rot=(0, 0, 0), slots=4, frame_mat=None, dark_mat=None, bone='Chest', mirror_x=False)
mk_led_bar(name, pos, size, count=4, colors=None, rot=(0, 0, 0), housing_mat=None, bone='Chest', mirror_x=False)
mk_tread_sole(name, pos, size, teeth=6, mat=None, bone='Foot', mirror_x=False)
mk_bolt(name, pos, radius=0.01, rot=(0, 0, 0), mat=None, bone='Chest', mirror_x=False)
mk_piston(name, p1, p2, radius=0.015, body_mat=None, rod_mat=None, bone='Shin', mirror_x=False)
mk_handle(name, pos, width, height, radius=0.012, mat=None, bone='Chest', mirror_x=False)
mk_cable(name, points, radius=0.008, mat=None, connectors=True, bone='Chest', mirror_x=False)
finish_asset(name, anims=None, out_dir='exports', tex_size=1024, max_tris=19500, preview=True)
```

Choose `biped`, `quadruped`, `prop` or `none`. Use no clips for `none`. A model uses 250–420 lines split into anatomy functions. Build the dark endoskeleton first. Inset, extrude and taper the editable shells before passing them to `mk_part`, which consumes and frees the BMesh. Give each separate armor plate a bone. Leave dark gaps at the hinges. Use 16–24 sides for optics, 10–12 for joints and 6 for small hardware. Aim for 13,000–19,000 triangles.

The compact prompt uses positional order. A question mark denotes a None default and a trailing colon expands to _mat=None. For mk_ helpers, prepend name and append bone='Chest', mirror_x=False unless explicitly listed. The two taper arguments each default to (1,1). Preset groups share their first prefix.

Place the front at negative Y. Lens and panel positions are housing centers. Mount the handle at its base on the upper rear torso. For flat feet set sole center Z to half its height. Register spine and limb pivots in the same world coordinates as the meshes. For paired limbs supply positive X and unsuffixed names with mirror_x=True to both registration and geometry. Positive X receives _L and reflected X receives _R. Mirrored parents follow the same side. For quadrupeds use arm bones for front legs and leg bones for rear legs. Each part follows one bone rigidly.

```text
Root
  Pelvis
    Spine
      Chest
        Head
        UpperArm_L/R -> Forearm_L/R -> Hand_L/R
    Thigh_L/R -> Shin_L/R -> Foot_L/R
```

Material keys include `paint_yellow`, `paint_red`, `paint_olive`, `paint_white`, `trim_black`, `gunmetal`, `steel`, `rubber`, `glass_dark`, `accent_white`, `chrome`, `copper`, `carbon`, `emissive_cyan`, `emissive_orange`, `emissive_red`, `emissive_white`.

Clips at 30 fps include `idle`, `walk`, `run`, `attack`, `jump`, `hover`.

## Local build

Use Python 3.9+ and Blender 4.x or later with Cycles and the glTF exporter enabled. Set BLENDER_EXE to the full executable path to override discovery. Run only trusted Python models. From the project root on Windows run

```bat
.\.agent\skills\astra-roblox-3d\build_roblox.bat models\sentry.py
```

Replace sentry.py with your saved model. Dragging it onto the batch file also works. The runner writes to exports beside models. For several clips, keep the master GLB and use the individual files in the asset's _clips folder for separate imports. The preview uses the procedural materials. The GLB uses a single opaque PBR material with ambient occlusion in base color, tangent normals, roughness in green and metalness in blue. Glass transmission, coat and lens glow are preview effects. Check scale, texture assignment and animation playback in Studio before publishing.
