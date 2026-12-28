"""Run a trusted model with Blender, then inspect the binary deliverable."""
import json
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import sys
import re


def blender():
    if os.getenv('BLENDER_EXE'):
        return os.environ['BLENDER_EXE'].strip('"')
    found = shutil.which('blender')
    if found:
        return found
    roots = [Path(os.getenv('ProgramFiles',r'C:\Program Files'))/'Blender Foundation',
             Path.home()/'AppData/Local/Programs/Blender Foundation',
             Path(r'C:\Program Files (x86)\Steam\steamapps\common\Blender')]
    choices = [f for root in roots for pattern in ('Blender */blender.exe','blender.exe')
               for f in root.glob(pattern)]
    if not choices:
        raise FileNotFoundError('Install Blender 4+ or set BLENDER_EXE to blender.exe')
    return str(max(choices,key=lambda p:tuple(map(int,re.findall(r'\d+',p.parent.name)))))


def check(ok,message):
    if not ok:
        raise ValueError(message)


def verify(result,split=True):
    path = Path(result['path'])
    raw = path.read_bytes()
    magic,version,length,n,tag = struct.unpack_from('<4sIII4s',raw)
    check((magic,version,length,tag)==(b'glTF',2,len(raw),b'JSON'),'Invalid GLB')
    doc = json.loads(raw[20:20+n])
    size,tag = struct.unpack_from('<I4s',raw,20+n)
    buf = memoryview(raw)[28+n:]
    check(tag==b'BIN\0' and size==len(buf),'Missing GLB binary')
    def view(index):
        v = doc['bufferViews'][index]
        start = v.get('byteOffset',0)
        data = buf[start:start+v['byteLength']]
        check(v['buffer']==0 and len(data)==v['byteLength'],'Invalid buffer view')
        return data
    def rows(index):
        a = doc['accessors'][index]
        fmt = struct.Struct('<'+{5121:'B',5123:'H',5125:'I',5126:'f'}[a['componentType']]*
                            {'SCALAR':1,'VEC3':3,'VEC4':4}[a['type']])
        i = a['bufferView']
        data = view(i)
        stride = doc['bufferViews'][i].get('byteStride',fmt.size)
        for k in range(a['count']):
            yield fmt.unpack_from(data,a.get('byteOffset',0)+k*stride)
    check(len(doc['meshes'])==len(doc['materials'])==1,'Expected one mesh and material')
    m = doc['materials'][0]
    pbr = m['pbrMetallicRoughness']
    sources = set()
    for tex in [pbr['baseColorTexture'],pbr['metallicRoughnessTexture'],m['normalTexture']]:
        i = doc['textures'][tex['index']]['source']
        sources.add(i)
        check(bytes(view(doc['images'][i]['bufferView'])[:8])==b'\x89PNG\r\n\x1a\n','Missing PNG')
    check(len(sources)==3,'Missing texture channels')
    if result['bones']:
        skin = next(node['skin'] for node in doc['nodes'] if 'mesh' in node)
        joints = doc['skins'][skin]['joints']
        check(set(result['bones'])<={doc['nodes'][j]['name'] for j in joints},'Missing bones')
    tris = 0
    for p in doc['meshes'][0]['primitives']:
        attrs = p['attributes']
        check(p.get('mode',4)==4 and 'TEXCOORD_0' in attrs and 'NORMAL' in attrs,'Invalid surface')
        tris += doc['accessors'][p['indices']]['count']//3
        if result['bones']:
            for weights,ids in zip(rows(attrs['WEIGHTS_0']),rows(attrs['JOINTS_0'])):
                check(sorted(weights)==[0,0,0,1] and ids[weights.index(1)]<len(joints),'Nonrigid skin')
    check(0<tris<=result['limit'],'Triangle budget exceeded')
    clips = doc.get('animations',[])
    check(sorted(c['name'] for c in clips)==sorted(result['clips']),'Unexpected clips '+str([c['name'] for c in clips]))
    for c in clips:
        moving = False
        for sampler in c['samplers']:
            times = list(rows(sampler['input']))
            values = list(rows(sampler['output']))
            check(abs(times[-1][0]-times[0][0]-result['clips'][c['name']]/30)<.001,'Bad duration '+c['name'])
            check(max(abs(a-b) for a,b in zip(values[0],values[-1]))<.0001,'Open loop')
            moving |= len(set(values))>1
        check(moving,'Static clip '+c['name'])
    if result['preview']:
        png = Path(result['preview']).read_bytes()
        check(png.startswith(b'\x89PNG') and struct.unpack_from('>II',png,16)==(768,768),'Invalid preview')
    if not split:
        return
    if len(clips)>1:
        directory = path.parent/(path.stem+'_clips')
        directory.mkdir(exist_ok=True)
        for clip in clips:
            single = dict(doc,animations=[clip])
            payload = json.dumps(single,separators=(',',':')).encode()
            payload += b' '*(-len(payload)%4)
            target = directory/(clip['name']+'.glb')
            header = struct.pack('<4sIII4s',magic,version,len(raw)-n+len(payload),len(payload),b'JSON')
            target.write_bytes(header+payload+raw[20+n:])
            verify(dict(result,path=str(target),clips={clip['name']:result['clips'][clip['name']]}),False)
        print('SINGLE-CLIP GLBS',directory)
    print(f"TRIS {tris:,} | ROBLOX 20K PASS\nANIMATIONS EXPORTED {', '.join(result['clips']) or 'none'}")
    print(path)
    if result['preview']:
        print(result['preview'])


def main():
    if len(sys.argv)!=2:
        raise ValueError('Usage: build_roblox.bat models\\name.py')
    model = Path(sys.argv[1]).resolve(strict=True)
    check(model.suffix.lower()=='.py','Expected a Python model')
    root = model.parent.parent if model.parent.name.lower()=='models' else model.parent
    proc = subprocess.run([blender(),'-b','--factory-startup','--python-exit-code','1',
                           '--python',str(Path(__file__).resolve()),'--','astra-build',str(model)],
                          cwd=root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                          encoding='utf-8',errors='replace')
    results = [line[13:] for line in proc.stdout.splitlines() if line.startswith('ASTRA_RESULT ')]
    if proc.returncode or len(results)!=1 or 'Traceback (most recent call last)' in proc.stdout:
        print(proc.stdout[-3400:])
        raise RuntimeError('Blender build failed')
    verify(json.loads(results[0]))


if __name__=='__main__':
    if sys.argv[-2:-1]==['astra-build']:
        sys.dont_write_bytecode = True
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        runpy.run_path(sys.argv[-1],run_name='__main__')
    else:
        try:
            main()
        except Exception as exc:
            sys.exit('ASTRA ERROR: '+str(exc))
