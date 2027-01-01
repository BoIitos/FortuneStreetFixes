"""Star sky for the Earth board: a cube puffed up to a sphere (6 faces, facing inwards), every face showing a
seamless 1024 x 1024 star tile 2 x 2 times. GX textures can be at most 1024 wide and high; one texture
round the whole sky would be magnified about 13 times, the tile only about 1.7 times.

make_sky.py <out dir> [stars per tile]
"""
import math, os, random, sys
from PIL import Image, ImageDraw

out = sys.argv[1]
STARS = int(sys.argv[2]) if len(sys.argv) > 2 else 600
TILE, REPEAT, GRID = 1024, 2, 8


def star_tile(seed=8):
    """Seamless: stars near an edge are drawn again on the opposite side; drawn at twice the size and
    reduced with a box filter, so the tile edges stay seamless."""
    rnd = random.Random(seed); n = 2 * TILE
    img = Image.new('RGB', (n, n)); d = ImageDraw.Draw(img)
    for _ in range(STARS):
        x, y = rnd.uniform(0, n), rnd.uniform(0, n)
        mag = rnd.random() ** 4                               # mostly faint, few bright
        b = int(90 + 165 * mag); r = 1.0 + 1.8 * mag
        tint = rnd.choice([(1.0, 1.0, 1.0), (1.0, 1.0, 1.0), (0.85, 0.9, 1.0), (1.0, 0.93, 0.82), (1.0, 0.86, 0.76)])
        col = tuple(int(b * c) for c in tint)
        for dx in (-n, 0, n):
            for dy in (-n, 0, n):
                cx, cy = x + dx, y + dy
                if -4 < cx < n + 4 and -4 < cy < n + 4:
                    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
    return img.reduce(2)


def cube_sphere_dae(path, name, texture):
    faces = [((1, 0, 0), (0, 0, -1), (0, 1, 0)), ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
             ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (-1, 0, 0), (0, 1, 0)),
             ((0, 1, 0), (1, 0, 0), (0, 0, -1)), ((0, -1, 0), (1, 0, 0), (0, 0, 1))]
    pos, nrm, uv, tris = [], [], [], []
    for c, u, v in faces:
        base = len(pos)
        for j in range(GRID + 1):
            for i in range(GRID + 1):
                s, t = 2 * i / GRID - 1, 2 * j / GRID - 1
                p = [c[k] + s * u[k] + t * v[k] for k in range(3)]
                l = math.sqrt(sum(x * x for x in p)); p = [x / l for x in p]
                pos.append(p); nrm.append([-x for x in p]); uv.append((REPEAT * i / GRID, REPEAT * j / GRID))
        for j in range(GRID):
            for i in range(GRID):
                a = base + j * (GRID + 1) + i; b, cc, dd = a + 1, a + GRID + 1, a + GRID + 2
                for tri in ((a, b, dd), (a, dd, cc)):
                    pa, pb, pc = (pos[k] for k in tri)
                    e1 = [pb[k] - pa[k] for k in range(3)]; e2 = [pc[k] - pa[k] for k in range(3)]
                    n = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
                    outward = sum(n[k] * (pa[k] + pb[k] + pc[k]) for k in range(3)) > 0
                    tris.append(tri if not outward else (tri[0], tri[2], tri[1]))   # front face towards the centre
    fl = lambda vs: ' '.join(f'{x:.6f}' for vv in vs for x in vv)
    acc = lambda src, n, names: f'<technique_common><accessor source="#{src}" count="{n}" stride="{len(names)}">' + \
        ''.join(f'<param name="{c}" type="float"/>' for c in names) + '</accessor></technique_common>'
    img_name = os.path.splitext(texture)[0]
    dae = f'''<?xml version="1.0" encoding="utf-8"?>
<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">
  <asset><unit name="meter" meter="1"/><up_axis>Y_UP</up_axis></asset>
  <library_images><image id="img" name="{img_name}"><init_from>{texture}</init_from></image></library_images>
  <library_effects><effect id="fx"><profile_COMMON>
    <newparam sid="surf"><surface type="2D"><init_from>img</init_from></surface></newparam>
    <newparam sid="samp"><sampler2D><source>surf</source><wrap_s>WRAP</wrap_s><wrap_t>WRAP</wrap_t></sampler2D></newparam>
    <technique sid="common"><lambert><diffuse><texture texture="samp" texcoord="UVMap"/></diffuse></lambert></technique>
  </profile_COMMON></effect></library_effects>
  <library_materials><material id="mat" name="{name}"><instance_effect url="#fx"/></material></library_materials>
  <library_geometries><geometry id="mesh" name="{name}"><mesh>
    <source id="pos"><float_array id="pos-a" count="{3 * len(pos)}">{fl(pos)}</float_array>{acc('pos-a', len(pos), 'XYZ')}</source>
    <source id="nrm"><float_array id="nrm-a" count="{3 * len(nrm)}">{fl(nrm)}</float_array>{acc('nrm-a', len(nrm), 'XYZ')}</source>
    <source id="uv"><float_array id="uv-a" count="{2 * len(uv)}">{fl(uv)}</float_array>{acc('uv-a', len(uv), 'ST')}</source>
    <vertices id="vtx"><input semantic="POSITION" source="#pos"/></vertices>
    <triangles material="mat" count="{len(tris)}">
      <input semantic="VERTEX" source="#vtx" offset="0"/><input semantic="NORMAL" source="#nrm" offset="1"/>
      <input semantic="TEXCOORD" source="#uv" offset="2" set="0"/>
      <p>{' '.join(f'{t} {t} {t}' for tri in tris for t in tri)}</p>
    </triangles>
  </mesh></geometry></library_geometries>
  <library_visual_scenes><visual_scene id="scene" name="scene"><node id="{name}" name="{name}" type="NODE">
    <instance_geometry url="#mesh"><bind_material><technique_common>
      <instance_material symbol="mat" target="#mat"><bind_vertex_input semantic="UVMap" input_semantic="TEXCOORD" input_set="0"/></instance_material>
    </technique_common></bind_material></instance_geometry>
  </node></visual_scene></library_visual_scenes>
  <scene><instance_visual_scene url="#scene"/></scene>
</COLLADA>
'''
    open(path, 'w', encoding='utf-8').write(dae)
    return len(pos), len(tris)


os.makedirs(out, exist_ok=True)
star_tile().save(os.path.join(out, 'bigglobe_stars.png'))
print('sky', cube_sphere_dae(os.path.join(out, 'bigglobe_sky.dae'), 'bigglobe_sky', 'bigglobe_stars.png'))
