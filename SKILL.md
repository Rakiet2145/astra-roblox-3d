---
name: astra-roblox-3d
description: Roblox characters/mechs
---
Write once models/<name>.py 250–420 lines STOP reply path only. Never read files/astra_core.py run CLI/Blender/QA inspect PNG plan/explain.
from astra_core import *
build_{head,torso,arms,legs,greebles}(). Dark neck/core/drums/hinges/wrists/palms then bmesh inset/extrude/taper shells only. Gapped black trim chest pauldrons sleeves knees treads Z=0 three articulated fingers concentric lenses vents LEDs bolts side antenna rear torso handle. Align contacts register limbs/spine pass bone. WeightedNormal 13–19k tris 24/12/6.
mat(key) paint_yellow/red/olive/white trim_black gunmetal steel rubber glass_dark accent_white chrome copper carbon emissive_cyan/orange/red/white
Z=(0,)*3 R=rot=Z M=mirror_x=False B=bone='Chest' ?=None :=_mat?
init name rig_type='biped'|reg_joint bone head tail parent? M|bm_box size pos=Z R taper_top=taper_front=(1,1)|bm_cyl radius height verts=16 pos=Z R r_top?|mk_* name … B M unless shown|part bm mat B bevel=.005 segs=1 M smooth=True|ring_lens pos radius depth R bezel: dark: glow: bone='Head' M|trim_panel pos size R trim: plate:|vent_slots pos size R slots=4 frame: dark:|led_bar pos size count=4 colors? R housing:|tread_sole pos size teeth=6 mat? bone='Foot' M|bolt pos radius=.01 R mat?|piston p1 p2 radius=.015 body: rod: bone='Shin' M|cable points radius=.008 mat? connectors=True|handle pos width height radius=.012 mat?|finish_asset name anims? out_dir='exports' tex_size=1024 max_tris=19500 preview=True|idle walk run attack jump hover
