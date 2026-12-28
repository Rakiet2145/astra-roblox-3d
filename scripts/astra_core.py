"""Local asset compiler. Coordinates in metres, Z up, face -Y, XYZ degrees."""
import bpy
import bmesh
from mathutils import Matrix
from mathutils.geometry import interpolate_bezier
import math
import re
import json
from pathlib import Path
from math import sin, cos, pi, radians
from mathutils import Vector, Euler

C = bpy.context
D = bpy.data
O = bpy.ops
parts = []
anchors = {}
parents = {}
cache = {}
paired = {}
presets = {
    'paint_yellow': ((.90,.50,.06),.05,.22,.42,.15),
    'trim_black': ((.045,.050,.058),0,.48,.68,0),
    'gunmetal': ((.14,.16,.19),.88,.24,.44,0),
    'steel': ((.48,.51,.55),.92,.18,.35,0),
    'rubber': ((.03,.032,.036),0,.72,.88,0),
    'glass_dark': ((.015,.02,.025),0,.03,.08,.8),
    'accent_white': ((.86,.87,.85),0,.35,.50,0),
    'emissive_cyan': ((0,.84,1),0,.1,.2,0),
    'emissive_orange': ((1,.24,.01),0,.1,.2,0),
    'emissive_red': ((1,.012,.008),0,.1,.2,0),
    'emissive_white': ((1,1,1),0,.1,.2,0),
    'paint_red': ((.65,.03,.018),.18,.21,.4,.19),
    'paint_olive': ((.16,.19,.075),.17,.32,.49,.1),
    'paint_white': ((.82,.81,.76),.2,.26,.45,.2),
    'chrome': ((.78,.82,.86),1,.055,.14,0),
    'copper': ((.92,.34,.15),.92,.21,.39,0),
    'carbon': ((.032,.04,.05),.22,.25,.46,.12)
}


def init(name, rig_type='biped'):
    global rig
    if rig_type not in ('biped','quadruped','prop','none'):
        raise ValueError(rig_type)
    rig = rig_type
    O.wm.read_factory_settings(use_empty=True)
    s = C.scene
    s.name = name
    s.unit_settings.system = 'METRIC'
    s.render.engine = 'CYCLES'
    s.render.fps = 30
    s.view_settings.view_transform = 'AgX'
    s.cycles.samples = 8
    s.cycles.max_bounces = 3
    s.cycles.use_denoising = True
    parts.clear()
    anchors.clear()
    paired.clear()
    cache.clear()
    parents.clear()
    parents['Root'] = None
    if rig in ('biped','quadruped'):
        parents.update(Pelvis='Root', Spine='Pelvis', Chest='Spine', Head='Chest')
        for side in ('_L','_R'):
            for path in [('Chest','UpperArm','Forearm','Hand'),('Pelvis','Thigh','Shin','Foot')]:
                parent = path[0]
                for child in path[1:]:
                    parents[child+side] = parent
                    parent = child+side


def _shader(name):
    m = D.materials.new(name)
    if not m.use_nodes:
        m.use_nodes = True
    return m, m.node_tree, m.node_tree.nodes.get('Principled BSDF')


def pbr(name, rgb, met=0.0, r_min=0.18, r_max=0.45, bump=0.04, wear=0.25, dirt=0.35, coat=0.0, trans=0.0, emit=0.0):
    m,t,b = _shader(name)
    node,link = t.nodes.new,t.links.new
    color = (*rgb[:3],1)
    for k,v in [('Metallic',met),('Specular IOR Level',.45),('Coat Weight',coat),
                ('Transmission Weight',trans),('Subsurface Weight',0),
                ('Emission Color',color),('Emission Strength',emit)]:
        b.inputs[k].default_value = v
    def noise(scale):
        n = node('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = scale
        return n.outputs['Fac']
    def remap(source,lo,hi,a=0,z=1):
        n = node('ShaderNodeMapRange')
        link(source,n.inputs[0])
        for i,v in enumerate((a,z,lo,hi),1):
            n.inputs[i].default_value = v
        return n.outputs[0]
    def blend(mode,f,x,y):
        n = node('ShaderNodeMixRGB')
        n.blend_type = mode
        for i,v in enumerate((f,x,y)):
            if isinstance(v,bpy.types.NodeSocket):
                link(v,n.inputs[i])
            else:
                n.inputs[i].default_value = v
        return n.outputs[0]
    ao = node('ShaderNodeAmbientOcclusion')
    ao.inputs['Distance'].default_value = .14
    ao.samples = 6
    base = blend('MULTIPLY',.32,color,noise(5))
    edges = remap(node('ShaderNodeNewGeometry').outputs['Pointiness'],0,wear,.51,.64)
    base = blend('MIX',edges,base,(.48,.5,.54,1))
    link(blend('MULTIPLY',dirt,base,ao.outputs['AO']),b.inputs['Base Color'])
    link(remap(noise(31),r_min,r_max),b.inputs['Roughness'])
    micro = node('ShaderNodeBump')
    micro.inputs['Strength'].default_value = bump
    micro.inputs['Distance'].default_value = .002
    link(noise(160),micro.inputs['Height'])
    link(micro.outputs[0],b.inputs['Normal'])
    return m


def mat(key):
    if key not in cache:
        rgb,metal,lo,hi,coat = presets[key]
        glow = key.startswith('emissive_')
        cache[key] = pbr(key,rgb,metal,lo,hi,bump=.003 if glow or hi<.2 else .035,
                         dirt=.45,wear=.28,coat=coat,emit=6.0 if glow else 0)
    return cache[key]


_material = mat

def _sides(mirror):
    return [(1,'_L'),(-1,'_R')] if mirror else [(1,'')]


def _flip(p,x):
    return Vector((x*p[0],p[1],p[2]))


def _rot(rot):
    return Euler(tuple(map(radians,rot))).to_matrix()


def reg_joint(bone, head, tail, parent=None, mirror_x=False):
    a,z = Vector(head),Vector(tail)
    if not bone or len(a)!=3 or len(z)!=3 or not all(map(math.isfinite,(*a,*z))) or (a-z).length<1e-5:
        raise ValueError(f'Invalid pivot {bone}')
    for x,s in _sides(mirror_x):
        k = bone+s
        anchors[k] = (_flip(a,x),_flip(z,x))
        if parent is None:
            parents.setdefault(k,'Root')
        else:
            parents[k] = parent
            if s:
                paired[k] = (parent.removesuffix('_L').removesuffix('_R'),s)


def _resolve():
    for k,(base,s) in paired.items():
        parents[k] = base+s if base+s in parents and base+s!=k else base
    for k in parents:
        seen = set()
        while k is not None:
            if k not in parents or k in seen:
                raise ValueError(f'Unknown or cyclic parent at {k}')
            seen.add(k)
            k = parents[k]


def mk_part(name, bm, mat, bone='Chest', bevel=0.005, segs=1, mirror_x=False, smooth=True):
    """Consume world-space BMesh. Reflect across the global YZ plane."""
    try:
        if not bm.faces or not bone or bevel<0 or segs<1:
            raise ValueError(f'Invalid part {name}')
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        for f in bm.faces:
            f.smooth = smooth
            f.material_index = 0
        for sign,s in _sides(mirror_x):
            if sign<0:
                for v in bm.verts:
                    v.co.x *= -1
                bmesh.ops.reverse_faces(bm,faces=list(bm.faces))
            bm.normal_update()
            mesh = D.meshes.new(name+s)
            bm.to_mesh(mesh)
            mesh.update()
            obj = D.objects.new(name+s,mesh)
            C.collection.objects.link(obj)
            material = _material(mat or 'gunmetal') if isinstance(mat,str) or mat is None else mat
            mesh.materials.append(material)
            if bevel:
                mod = obj.modifiers.new('Chamfer','BEVEL')
                mod.width,mod.segments = bevel,segs
                mod.limit_method = 'ANGLE'
                mod.angle_limit = .55
                mod.use_clamp_overlap = True
            if smooth:
                obj.modifiers.new('Face normals','WEIGHTED_NORMAL').keep_sharp = True
            k = bone+s
            if rig!='none':
                obj.vertex_groups.new(name=k).add(list(range(len(mesh.vertices))),1,'REPLACE')
            parts.append((obj,k))
            parents.setdefault(k,bone if s and bone in parents else 'Root')
    finally:
        bm.free()


def _loft(rings,closed=False):
    bm = bmesh.new()
    rows = [[bm.verts.new(p) for p in ring] for ring in rings]
    if not closed:
        bm.faces.new(rows[0][::-1])
        bm.faces.new(rows[-1])
    for a,b in zip(rows,rows[1:]+(rows[:1] if closed else [])):
        for i in range(len(a)):
            bm.faces.new((a[i-1],a[i],b[i],b[i-1]))
    for seq in (bm.verts,bm.edges,bm.faces):
        seq.ensure_lookup_table()
        seq.index_update()
    bm.normal_update()
    return bm


def bm_box(size, pos=(0,0,0), rot=(0,0,0), taper_top=(1.0,1.0), taper_front=(1.0,1.0)):
    if min(*size,*taper_top,*taper_front)<=0:
        raise ValueError('Positive dimensions required')
    w,d,h = size
    R,p = _rot(rot),Vector(pos)
    rings = []
    for z in (-1,1):
        u,v = taper_top if z>0 else (1,1)
        ring = []
        for x,y in ((-1,-1),(1,-1),(1,1),(-1,1)):
            a,b = taper_front if y<0 else (1,1)
            ring.append(p+R@Vector((x*w*u*a,y*d*v,z*h*b))*.5)
        rings.append(ring)
    return _loft(rings)


def bm_cyl(radius, height, verts=16, pos=(0,0,0), rot=(0,0,0), r_top=None):
    top = radius if r_top is None else r_top
    if verts<3 or min(radius,top,height)<=0:
        raise ValueError('Invalid frustum')
    R,p = _rot(rot),Vector(pos)
    return _loft([[p+R@Vector((r*cos(2*pi*i/verts),r*sin(2*pi*i/verts),z))
                   for i in range(verts)] for r,z in ((radius,-height/2),(top,height/2))])


def _mount(name,bm,pos,rot,m,bone,mirror,edge):
    bm.transform(Matrix.Translation(Vector(pos))@_rot(rot).to_4x4())
    mk_part(name,bm,m,bone,edge,mirror_x=mirror)


def mk_ring_lens(name, pos, radius, depth, rot=(0,0,0), bezel_mat=None, dark_mat=None, glow_mat=None, bone='Head', mirror_x=False):
    """Optical axis points toward local -Y. Profile coordinates are radius and depth."""
    dark = dark_mat or 'trim_black'
    def ring(label,outer,inner,back,front,m):
        profile = [(outer,back),(outer,front),(inner,front),(inner,back)]
        bm = _loft([[(radius*r*cos(i*pi/12),-depth*z,radius*r*sin(i*pi/12))
                     for i in range(24)] for r,z in profile],True)
        _mount(name+label,bm,pos,rot,m,bone,mirror_x,min(radius*(outer-inner),depth*(front-back))*.15)
    ring('Bezel',1,.81,-.5,.5,bezel_mat or 'steel')
    ring('Barrel',.81,.59,-.48,.36,dark)
    ring('Iris',.59,.41,-.36,.24,glow_mat or 'emissive_cyan')
    for label,r,front,back,m in [('Pupil',.41,.09,-.45,dark),('Glass',.37,.17,.09,'glass_dark')]:
        bm = bm_cyl(r*radius,(front-back)*depth,24,(0,-(front+back)*depth/2,0),(90,0,0))
        _mount(name+label,bm,pos,rot,m,bone,mirror_x,min(depth,radius)*.015)


def _panel(name,pos,size,rot,frame,inner,bone,mirror):
    w,d,h = size
    t = min(w,h)*.085
    def corners(u,v,y):
        return [(x*u/2,y,z*v/2) for x,z in ((-1,-1),(1,-1),(1,1),(-1,1))]
    rim = _loft([corners(w,h,d/2),corners(w,h,-d/2),
                 corners(w-2*t,h-2*t,-d/2),corners(w-2*t,h-2*t,d/2)],True)
    _mount(name+'Frame',rim,pos,rot,frame,bone,mirror,min(t,d)*.2)
    plate = bm_box((w-2*t,d*.66,h-2*t),(0,d*.16,0))
    _mount(name+'Back',plate,pos,rot,inner,bone,mirror,min(t,d)*.17)


def mk_trim_panel(name, pos, size, rot=(0,0,0), trim_mat=None, plate_mat=None, bone='Chest', mirror_x=False):
    _panel(name,pos,size,rot,trim_mat or 'trim_black',plate_mat or 'paint_yellow',bone,mirror_x)


def mk_vent_slots(name, pos, size, rot=(0,0,0), slots=4, frame_mat=None, dark_mat=None, bone='Chest', mirror_x=False):
    frame = frame_mat or 'gunmetal'
    _panel(name,pos,size,rot,frame,dark_mat or 'trim_black',bone,mirror_x)
    w,d,h = size
    pitch = h*.80/slots
    for i in range(slots):
        bm = bm_box((w*.84,d*.29,pitch*.45),(0,-.31*d,(i-(slots-1)/2)*pitch),(12,0,0))
        _mount(name+'Slat',bm,pos,rot,frame,bone,mirror_x,min(pitch,d)*.04)


def mk_led_bar(name, pos, size, count=4, colors=None, rot=(0,0,0), housing_mat=None, bone='Chest', mirror_x=False):
    _panel(name,pos,size,rot,housing_mat or 'trim_black','rubber',bone,mirror_x)
    colors = colors or ['emissive_cyan']
    w,d,h = size
    step = w*.81/count
    for i in range(count):
        bm = bm_box((.76*step,d*.24,h*.54),((i-(count-1)/2)*step,-.28*d,0))
        _mount(name+'LED',bm,pos,rot,colors[i%len(colors)],bone,mirror_x,min(d,h)*.055)


def mk_tread_sole(name, pos, size, teeth=6, mat=None, bone='Foot', mirror_x=False):
    w,d,h = size
    p = Vector(pos)
    pitch = d/teeth
    rubber = mat or 'rubber'
    mk_part(name,bm_box((w,d,h*.56),p+Vector((0,0,h*.22)),taper_top=(.94,.97)),
            rubber,bone,h*.05,mirror_x=mirror_x)
    for i in range(teeth):
        q = p+Vector((0,(i-(teeth-1)/2)*pitch,-h*.28))
        bm = bm_box((w*.93,pitch*.65,h*.44),q,taper_top=(1.06,1.36))
        mk_part(name+'Lug',bm,rubber,bone,min(pitch,h)*.04,mirror_x=mirror_x)


def mk_bolt(name, pos, radius=0.01, rot=(0,0,0), mat=None, bone='Chest', mirror_x=False):
    bm = bm_cyl(radius,radius*.65,6,rot=(90,0,0))
    _mount(name,bm,pos,rot,mat or 'steel',bone,mirror_x,radius*.09)


def _bar(name,a,b,r,m,bone,mirror,n=10):
    a,b = Vector(a),Vector(b)
    bm = bm_cyl(r,(b-a).length,n)
    bm.transform(Matrix.Translation((a+b)/2)@(b-a).to_track_quat('Z','Y').to_matrix().to_4x4())
    mk_part(name,bm,m,bone,r*.09,mirror_x=mirror)


def mk_piston(name, p1, p2, radius=0.015, body_mat=None, rod_mat=None, bone='Shin', mirror_x=False):
    a,b = Vector(p1),Vector(p2)
    _bar(name+'Sleeve',a,a.lerp(b,.6),radius,body_mat or 'gunmetal',bone,mirror_x)
    _bar(name+'Rod',a.lerp(b,.55),b,radius*.61,rod_mat or 'chrome',bone,mirror_x)


def mk_handle(name, pos, width, height, radius=0.012, mat=None, bone='Chest', mirror_x=False):
    a,b = [Vector(pos)+Vector((x*width/2,0,0)) for x in (-1,1)]
    up = Vector((0,0,height))
    for p in (a,b):
        _bar(name+'Mount',p,p+up,radius*1.22,mat,bone,mirror_x)
    _bar(name,a+up,b+up,radius,mat,bone,mirror_x)


def mk_cable(name, points, radius=0.008, mat=None, connectors=True, bone='Chest', mirror_x=False):
    pts = list(map(Vector,points))
    if len(pts)<2 or any((a-b).length<1e-6 for a,b in zip(pts,pts[1:])):
        raise ValueError('Cable needs distinct consecutive points')
    path = []
    for i,(a,b) in enumerate(zip(pts,pts[1:])):
        start = a+(b-pts[max(i-1,0)])/6
        end = b-(pts[min(i+2,len(pts)-1)]-a)/6
        path.extend(interpolate_bezier(a,start,end,b,4)[:-1])
    path.append(pts[-1])
    rings = []
    for i,p in enumerate(path):
        axis = (path[min(i+1,len(path)-1)]-path[max(0,i-1)]).normalized()
        u = axis.orthogonal().normalized() if not i else prev.rotation_difference(axis)@u
        v = axis.cross(u)
        rings.append([p+radius*(u*cos(j*pi/3)+v*sin(j*pi/3)) for j in range(6)])
        prev = axis
    mk_part(name,_loft(rings),mat or 'rubber',bone,0,mirror_x=mirror_x)
    if connectors:
        for i,j in [(0,1),(-1,-2)]:
            a = pts[i]
            _bar(name+'Collar',a,a+(pts[j]-a).normalized()*radius*3,radius*1.6,'steel',bone,mirror_x,6)



def _select(*objects):
    O.object.select_all(action='DESELECT')
    for o in objects:
        o.select_set(True)
    C.view_layer.objects.active = objects[0]


def _count(o):
    return sum(len(f.vertices)-2 for f in o.data.polygons)


def _bounds(objects):
    vs = [Vector(v) for o in objects for v in o.bound_box]
    return Vector(tuple(map(min,zip(*vs)))),Vector(tuple(map(max,zip(*vs))))


def _prepare(limit):
    if not parts:
        raise ValueError('Empty asset')
    objects = [o for o,b in parts]
    _select(*objects)
    O.object.convert(target='MESH')
    total = sum(map(_count,objects))
    for step in range(24):
        if total<=limit:
            break
        before = total
        for o in sorted(objects,key=_count,reverse=True):
            n = _count(o)
            if n<=12:
                continue
            mod = o.modifiers.new('Budget','DECIMATE')
            mod.ratio = max(.75,12/n,1-(total-limit+1)/n)
            mod.use_collapse_triangulate = True
            _apply(o,mod)
            total += _count(o)-n
            if total<=limit:
                break
        if before==total:
            break
    if total>limit:
        raise ValueError(f'Cannot preserve all parts under {limit} triangles ({total} remaining)')
    C.view_layer.update()
    lo,hi = _bounds(objects)
    center = (lo+hi)/2
    center.z = lo.z
    groups = {}
    copies = []
    for o,b in parts:
        o.location = -center
        groups.setdefault(b,[]).append(o)
        clone = o.copy()
        clone.data = o.data.copy()
        C.collection.objects.link(clone)
        if rig!='none':
            clone.vertex_groups[b].add(list(range(len(clone.data.vertices))),1,'REPLACE')
        copies.append(clone)
        clone.hide_render = True
    for b in parents:
        if b in anchors:
            anchors[b] = tuple(v-center for v in anchors[b])
        else:
            p = sum(_bounds(groups[b]),Vector())/2-center if b in groups else Vector((0,0,(hi.z-lo.z)*dict(Pelvis=.44,Spine=.55,Chest=.69,Head=.87).get(b,0)))
            anchors[b] = (p,p+Vector((0,0,max(.01,(hi.z-lo.z)*.07))))
    _select(*copies)
    if len(copies)>1:
        O.object.join()
    mesh = C.object
    O.object.transform_apply(location=True,rotation=True,scale=True)
    mesh.name = 'Surface'
    return mesh,hi-lo


def _apply(o,mod):
    C.view_layer.objects.active = o
    O.object.modifier_apply(modifier=mod.name)


def _preview(path,size):
    s = C.scene
    radius = size.length*.52
    target = Vector((0,0,size.z/2))
    s.world = D.worlds.new('Studio')
    s.world.color = (.14,.16,.2)
    for pos,power,tint in [((-2,-3,4),330,(1,.89,.76)),((3,-1,2),150,(.63,.8,1)),((1,2,3),460,(.72,.87,1))]:
        O.object.light_add(type='AREA',location=target+Vector(pos)*radius)
        light = C.object
        light.rotation_euler = (target-light.location).to_track_quat('-Z','Y').to_euler()
        light.data.energy = power*radius**2
        light.data.color = tint
        light.data.size = 2*radius
    O.object.camera_add(location=target+Vector((2,-4,1.35))*radius)
    s.camera = cam = C.object
    cam.rotation_euler = (target-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = radius*2.15
    cam.data.clip_start = radius*.01
    cam.data.clip_end = radius*20
    s.render.resolution_x = s.render.resolution_y = 768
    s.render.resolution_percentage = 100
    s.render.filepath = str(path)
    s.render.image_settings.file_format = 'PNG'
    O.render.render(write_still=True)


def _bake(mesh,res):
    for o,b in parts:
        o.hide_render = True
        o.hide_set(True)
    mesh.hide_render = False
    _select(mesh)
    O.object.mode_set(mode='EDIT')
    O.mesh.select_all(action='SELECT')
    O.uv.smart_project(island_margin=.02)
    O.object.mode_set(mode='OBJECT')
    scene = C.scene
    scene.cycles.samples = 4
    scene.render.bake.margin = max(1,min(6,res//256))
    scene.render.bake.use_selected_to_active = False
    images = {}
    for kind in ('Normal','BaseColor','MetalRough'):
        img = D.images.new(kind,res,res,alpha=False)
        img.colorspace_settings.name = 'sRGB' if kind=='BaseColor' else 'Non-Color'
        images[kind] = img
        for m in set(mesh.data.materials):
            t = m.node_tree
            n = t.nodes.new
            link = t.links.new
            tex = n('ShaderNodeTexImage')
            tex.image = img
            t.nodes.active = tex
            if kind=='Normal':
                continue
            b = t.nodes['Principled BSDF']
            emission = n('ShaderNodeEmission')
            if kind=='BaseColor':
                source = b.inputs['Base Color'].links[0].from_socket
            else:
                pack = n('ShaderNodeCombineColor')
                pack.inputs[0].default_value = 1
                link(b.inputs['Roughness'].links[0].from_socket,pack.inputs[1])
                pack.inputs[2].default_value = b.inputs['Metallic'].default_value
                source = pack.outputs[0]
            link(source,emission.inputs[0])
            link(emission.outputs[0],t.nodes['Material Output'].inputs['Surface'])
        O.object.bake(type='NORMAL' if kind=='Normal' else 'EMIT',normal_space='TANGENT')
        img.pack()
    m,t,b = _shader('SurfaceAppearance')
    def image(kind):
        tex = t.nodes.new('ShaderNodeTexImage')
        tex.image = images[kind]
        return tex.outputs[0]
    link = t.links.new
    link(image('BaseColor'),b.inputs['Base Color'])
    normal = t.nodes.new('ShaderNodeNormalMap')
    link(image('Normal'),normal.inputs['Color'])
    link(normal.outputs[0],b.inputs['Normal'])
    split = t.nodes.new('ShaderNodeSeparateColor')
    link(image('MetalRough'),split.inputs[0])
    link(split.outputs[1],b.inputs['Roughness'])
    link(split.outputs[2],b.inputs['Metallic'])
    mesh.data.materials.clear()
    mesh.data.materials.append(m)
    for p in mesh.data.polygons:
        p.material_index = 0


def _bind(mesh):
    arm = D.objects.new('Rig',D.armatures.new('Skeleton'))
    C.collection.objects.link(arm)
    _select(arm)
    O.object.mode_set(mode='EDIT')
    bones = arm.data.edit_bones
    for k,(a,z) in anchors.items():
        bone = bones.new(k)
        bone.head,bone.tail = a,z
        if bone.name!=k or bone.length<.00001:
            raise ValueError('Invalid bone '+k)
    for k,parent in parents.items():
        if parent:
            bones[k].parent = bones[parent]
    O.object.mode_set(mode='OBJECT')
    mesh.parent = arm
    mesh.modifiers.new('Rigid','ARMATURE').object = arm
    return arm


lengths = dict(idle=60,walk=30,run=20,attack=24,jump=24,hover=48)


def _motion(clip,u):
    phase = u*2*pi
    a,b = sin(phase),cos(phase)
    angles = {}
    drift = 0
    lift = 0
    if clip=='idle':
        angles.update(Chest=(2*a,0,0),Head=(0,0,7*a),Pelvis=(0,b,0))
        drift,lift = .006*b,.005*a
    if clip in ('walk','run'):
        run = clip=='run'
        angles.update(Chest=((16 if run else 4),0,9*a),Pelvis=(0,3*b,-5*a))
        lift = (.046 if run else .022)*a*a
    if clip=='attack':
        def pulse(start,end):
            return sin(pi*(u-start)/(end-start))**2 if start<u<end else 0
        wind,hit,recoil = pulse(0,.45),pulse(.31,.73),pulse(.62,1)
        angles.update(Chest=(14*hit,0,24*wind-34*hit+7*recoil),
                      UpperArm_R=(-46*wind+94*hit,0,0),Forearm_R=(52*wind+14*recoil,0,0))
    if clip=='jump':
        squat = sin(phase)**4
        tuck = max(0,-b)**2
        lift = .28*tuck-.075*squat
        angles['Chest'] = (17*squat,0,0)
    if clip=='hover':
        angles['Root'] = (3*a,4*b,0)
        lift = .06*a
    for side,sign in [('_L',1),('_R',-1)]:
        swing = sign*a
        if clip=='idle':
            angles['UpperArm'+side] = (4*swing,0,0)
        if clip in ('walk','run'):
            bend = max(0,sign*b)
            angles['Thigh'+side] = ((50 if run else 29)*swing,0,0)
            angles['Shin'+side] = (-(73 if run else 39)*bend,0,0)
            angles['UpperArm'+side] = (-(54 if run else 26)*swing,0,0)
            angles['Forearm'+side] = ((65 if run else 16)+9*swing,0,0)
            if rig=='quadruped':
                angles['Forearm'+side] = (32*max(0,-sign*b),0,0)
        if clip=='jump':
            angles['Thigh'+side] = (32*squat+52*tuck,0,0)
            angles['Shin'+side] = (-64*squat-70*tuck,0,0)
            angles['UpperArm'+side] = (117*tuck-28*squat,0,0)
    if rig=='prop' and clip!='hover':
        angles['Root'] = angles.get('Chest',(0,0,0))
        angles.pop('Chest',None)
    return angles,Vector((drift,0,lift))


def _animate(arm,clips,height):
    data = arm.animation_data_create()
    bones = arm.pose.bones
    basis = {p.name:p.bone.matrix_local.to_quaternion() for p in bones}
    for clip in clips:
        duration = lengths[clip]
        action = D.actions.new(clip)
        data.action = action
        for frame in range(duration+1):
            angles,shift = _motion(clip,frame%duration/duration)
            for p in bones:
                k = p.name
                q = basis[k]
                p.rotation_mode = 'QUATERNION'
                p.rotation_quaternion = q.inverted()@_rot(angles.get(k,(0,0,0))).to_quaternion()@q
                p.keyframe_insert('rotation_quaternion',frame=frame,group=k)
            root = bones['Root']
            root.location = basis['Root'].inverted()@(shift*height)
            root.keyframe_insert('location',frame=frame,group='Root')
        if hasattr(action,'layers'):
            curves = [f for layer in action.layers for st in layer.strips for bag in st.channelbags for f in bag.fcurves]
        else:
            curves = action.fcurves
        for f in curves:
            for k in f.keyframe_points:
                k.interpolation = 'LINEAR'
            f.modifiers.new('CYCLES')
        data.action = None
        track = data.nla_tracks.new()
        track.name = clip
        strip = track.strips.new(clip,0,action)
        strip.extrapolation = 'NOTHING'
    C.scene.frame_start = 0
    C.scene.frame_end = max(map(lengths.get,clips))
    C.scene.frame_set(0)


def finish_asset(name, anims=None, out_dir='exports', tex_size=1024, max_tris=19500, preview=True):
    if not re.fullmatch(r'[\w-][\w .-]*',name):
        raise ValueError('Use a filename stem')
    clips = list(dict.fromkeys(anims or []))
    if set(clips)-lengths.keys() or (clips and rig=='none'):
        raise ValueError('Invalid clips or missing rig')
    dest = Path(out_dir).resolve()
    dest.mkdir(parents=True,exist_ok=True)
    glb = dest/(name+'.glb')
    png = dest/(name+'_preview.png')
    limit = min(int(max_tris),19500)
    _resolve()
    mesh,size = _prepare(limit)
    if preview:
        _preview(png,size)
    _bake(mesh,int(tex_size))
    if rig!='none':
        arm = _bind(mesh)
        if clips:
            _animate(arm,clips,size.z)
        _select(arm,mesh)
    else:
        _select(mesh)
    opts = dict(export_nla_strips=True,export_animation_mode='NLA_TRACKS',
                export_optimize_animation_size=False,export_force_sampling=True)
    props = O.export_scene.gltf.get_rna_type().properties
    O.export_scene.gltf(filepath=str(glb),export_format='GLB',use_selection=True,
        export_skins=True,export_animations=bool(clips),export_materials='EXPORT',
        export_normals=True,export_tangents=True,export_image_format='AUTO',
        **{k:v for k,v in opts.items() if k in props})
    print('ASTRA_RESULT '+json.dumps(dict(path=str(glb),preview=str(png) if preview else None,
          clips={k:lengths[k] for k in clips},bones=list(parents) if rig!='none' else [],limit=limit)))
    return str(glb)
