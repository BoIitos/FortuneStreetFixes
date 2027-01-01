"""Own background for the Earth board: Earth and Moon, no game content (the star sky comes from make_sky.py).

make_space.py <earth image> <moon image> <out dir>
Writes the Earth and Moon models (COLLADA, unit spheres), their textures, the scene, the turnlot images
and the map icon. The stars behind the Earth in the turnlot images are drawn here, they are not written.
Board frame: poles of the board on the z axis (north at -z), the bank's column on +y.
"""
import math, os, random, sys
from PIL import Image, ImageDraw, ImageFilter

earth_src, moon_src, out = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(out, exist_ok=True)
LANCZOS = Image.Resampling.LANCZOS if hasattr(Image, 'Resampling') else Image.LANCZOS

EARTH_SCALE = 53.0                 # squares at 54
SKY_SCALE = 800.0                  # beyond every camera, inside the far plane
MOON_SCALE = 35.0
MOON_DIR = (0.4353, -0.7613, 0.4805)   # beside the Earth as seen by the intro camera
MOON_DISTANCE = 613.6             # farther than any camera: it can never stand between camera and Earth
LON_AT_BANK = 10.0                 # Earth: meridian 10 degrees east on the bank's column


def sphere_dae(path, name, texture, lon_at_front=0.0, inward=False, seg_lon=64, seg_lat=32, front=None):
    basis = None
    if front:                                    # turn the model so that +y (longitude lon_at_front) points along front
        l = math.sqrt(sum(x * x for x in front)); fy = [x / l for x in front]
        ref = (0.0, 0.0, -1.0) if abs(fy[2]) < 0.9 else (1.0, 0.0, 0.0)
        fx = [fy[1] * ref[2] - fy[2] * ref[1], fy[2] * ref[0] - fy[0] * ref[2], fy[0] * ref[1] - fy[1] * ref[0]]
        l = math.sqrt(sum(x * x for x in fx)); fx = [x / l for x in fx]
        fz = [fx[1] * fy[2] - fx[2] * fy[1], fx[2] * fy[0] - fx[0] * fy[2], fx[0] * fy[1] - fx[1] * fy[0]]
        basis = (fx, fy, fz)
    turn = (lambda p: p) if basis is None else (lambda p: tuple(p[0] * basis[0][k] + p[1] * basis[1][k] + p[2] * basis[2][k] for k in range(3)))
    pos, nrm, uv, idx, tris = [], [], [], {}, []
    for j in range(seg_lat + 1):
        lat = 90.0 - 180.0 * j / seg_lat
        for i in range(seg_lon + 1):
            lon = -180.0 + 360.0 * i / seg_lon
            a = math.radians(lon - lon_at_front); f = math.radians(lat)
            p = turn((math.sin(a) * math.cos(f), math.cos(a) * math.cos(f), -math.sin(f)))
            idx[i, j] = len(pos); pos.append(p)
            nrm.append(tuple(-x for x in p) if inward else p)
            uv.append(((lon + 180.0) / 360.0, (lat + 90.0) / 180.0))
    def add(a, b, c):
        pa, pb, pc = pos[a], pos[b], pos[c]
        u = [pb[k] - pa[k] for k in range(3)]; v = [pc[k] - pa[k] for k in range(3)]
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        if math.sqrt(sum(x * x for x in n)) < 1e-9: return
        out_facing = sum(n[k] * (pa[k] + pb[k] + pc[k]) for k in range(3)) > 0
        tris.append((a, b, c) if out_facing != inward else (a, c, b))   # front face towards the viewer
    for j in range(seg_lat):
        for i in range(seg_lon):
            a, b, c, d = idx[i, j], idx[i + 1, j], idx[i, j + 1], idx[i + 1, j + 1]
            add(a, c, b); add(b, c, d)
    fl = lambda vs: ' '.join(f'{x:.6f}' for v in vs for x in v)
    acc = lambda src, n, names: f'<technique_common><accessor source="#{src}" count="{n}" stride="{len(names)}">' + \
        ''.join(f'<param name="{c}" type="float"/>' for c in names) + '</accessor></technique_common>'
    dae = f'''<?xml version="1.0" encoding="utf-8"?>
<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">
  <asset><unit name="meter" meter="1"/><up_axis>Y_UP</up_axis></asset>
  <library_images><image id="img" name="{os.path.splitext(texture)[0]}"><init_from>{texture}</init_from></image></library_images>
  <library_effects><effect id="fx"><profile_COMMON>
    <newparam sid="surf"><surface type="2D"><init_from>img</init_from></surface></newparam>
    <newparam sid="samp"><sampler2D><source>surf</source></sampler2D></newparam>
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


def star_texture(w, h, seed=8):
    """Black sky with stars spread evenly over the sphere (wider dots towards the poles, where the map
    is stretched) and a faint Milky Way along a tilted great circle."""
    rnd = random.Random(seed)
    glow = Image.new('L', (w // 4, h // 4), 0); gd = ImageDraw.Draw(glow)
    tilt = math.radians(62)
    for _ in range(26000):                       # Milky Way: points near a tilted great circle
        t = rnd.uniform(0, 2 * math.pi); off = rnd.gauss(0, 0.12)
        x, y, z = math.cos(t), math.sin(t) * math.cos(tilt), math.sin(t) * math.sin(tilt)
        lat = math.asin(max(-1, min(1, z + off * math.cos(tilt)))); lon = math.atan2(y, x)
        px = int((lon / (2 * math.pi) + 0.5) * glow.width) % glow.width; py = int((0.5 - lat / math.pi) * glow.height)
        gd.point((px, min(py, glow.height - 1)), fill=min(255, 30 + int(rnd.random() * 40)))
    glow = glow.filter(ImageFilter.GaussianBlur(3)).resize((w, h), LANCZOS)
    sky = Image.merge('RGB', [glow.point(lambda v: int(v * 0.45)), glow.point(lambda v: int(v * 0.48)),
                              glow.point(lambda v: int(v * 0.62))])
    W2, H2 = 2 * w, 2 * h                        # stars drawn at twice the size, then scaled down: fine dots
    big = sky.resize((W2, H2), LANCZOS); d = ImageDraw.Draw(big)
    for _ in range(7000):
        z = rnd.uniform(-1, 1); lon = rnd.uniform(-math.pi, math.pi); lat = math.asin(z)
        x = (lon / (2 * math.pi) + 0.5) * W2; y = (0.5 - lat / math.pi) * H2
        mag = rnd.random() ** 4                  # mostly faint, few bright
        b = int(90 + 165 * mag); r = 0.8 + 1.4 * mag
        tint = rnd.choice([(1.0, 1.0, 1.0), (1.0, 1.0, 1.0), (0.85, 0.9, 1.0), (1.0, 0.93, 0.82), (1.0, 0.86, 0.76)])
        col = tuple(int(b * c) for c in tint)
        rx = r / max(0.15, math.cos(lat))
        d.ellipse((x - rx, y - r, x + rx, y + r), fill=col)
    return big.resize((w, h), LANCZOS)


def view_dir(lat, lon):
    """Direction from the Earth's centre to the point lat/lon (degrees) of the Earth texture."""
    f, a = math.radians(lat), math.radians(lon - LON_AT_BANK)
    return (math.cos(f) * math.sin(a), math.cos(f) * math.cos(a), -math.sin(f))


def render(size, earth, moon, stars, cam_dir, up, fov_deg, earth_rot_deg=0.0, icon=False):
    """Turnlot picture: Earth in front of the stars (and the Moon if it is in view), simple lighting.
    icon: only the Earth, transparent around it."""
    W, H = size; img = Image.new('RGBA' if icon else 'RGB', size); o = img.load()
    ep, mp, sp = earth.load(), moon.load(), stars.load()
    def norm(v): l = math.sqrt(sum(x * x for x in v)); return [x / l for x in v]
    def cross(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
    fwd = norm([-x for x in cam_dir]); right = norm(cross(fwd, up)); upv = cross(right, fwd)
    cam = [x * 160 for x in cam_dir]; tanf = math.tan(math.radians(fov_deg) / 2)
    moon_c = [x * MOON_DISTANCE for x in norm(MOON_DIR)]
    sun = norm([0.75 * cam_dir[k] - 0.45 * right[k] + 0.45 * upv[k] for k in range(3)])   # light from top left of the view
    def hit(c, r, dv):
        oc = [cam[k] - c[k] for k in range(3)]; b = sum(oc[k] * dv[k] for k in range(3))
        disc = b * b - (sum(x * x for x in oc) - r * r)
        return None if disc < 0 else -b - math.sqrt(disc)
    for y in range(H):
        for x in range(W):
            sx = (2 * (x + 0.5) / W - 1) * tanf * W / H; sy = (1 - 2 * (y + 0.5) / H) * tanf
            dv = norm([fwd[k] + sx * right[k] + sy * upv[k] for k in range(3)])
            col = None
            for c, r, tex, rot in (((0, 0, 0), EARTH_SCALE, ep, LON_AT_BANK + earth_rot_deg), (moon_c, MOON_SCALE, mp, 0.0))[:1 if icon else 2]:
                t = hit(c, r, dv)
                if t is not None and t > 0:
                    p = [(cam[k] + t * dv[k] - c[k]) / r for k in range(3)]
                    lat = math.degrees(math.asin(max(-1, min(1, -p[2])))); lon = math.degrees(math.atan2(p[0], p[1])) + rot
                    lon = (lon + 180) % 360 - 180
                    tw, th = (earth if tex is ep else moon).size
                    tc = tex[int((lon + 180) / 360 * (tw - 1)), int((90 - lat) / 180 * (th - 1))]
                    light = 0.35 + 0.65 * max(0.0, sum(p[k] * sun[k] for k in range(3)))
                    col = tuple(min(255, int(ch * light)) for ch in tc); break
            if icon:
                col = col + (255,) if col else (0, 0, 0, 0)
            elif col is None:
                lat = math.degrees(math.asin(max(-1, min(1, -dv[2])))); lon = math.degrees(math.atan2(dv[0], dv[1]))
                col = sp[int((lon + 180) / 360 * (stars.width - 1)), int((90 - lat) / 180 * (stars.height - 1))]
            o[x, y] = col
    return img


earth = Image.open(earth_src).convert('RGB').resize((1024, 512), LANCZOS)
moon = Image.open(moon_src).convert('RGB').resize((1024, 512), LANCZOS)
stars = star_texture(2048, 1024)            # only for the turnlot images
earth.save(os.path.join(out, 'bigglobe_earth.png'))
moon.save(os.path.join(out, 'bigglobe_moon.png'))
print('earth', sphere_dae(os.path.join(out, 'bigglobe_earth.dae'), 'bigglobe_earth', 'bigglobe_earth.png', LON_AT_BANK))
print('moon', sphere_dae(os.path.join(out, 'bigglobe_moon.dae'), 'bigglobe_moon', 'bigglobe_moon.png', 0.0, seg_lon=48, seg_lat=24,
                         front=[-x for x in MOON_DIR]))

# turnlot pictures (853 x 448): America, East Asia, Europe (north up); map icon: Europe like picture c
VIEWS = {'a': (25.0, -90.0), 'b': (32.0, 118.0), 'c': (34.0, 12.5)}
for chr_, (lat, lon) in VIEWS.items():
    render((853, 448), earth, moon, stars, view_dir(lat, lon), (0, 0, -1), 55).save(os.path.join(out, f'ui_menu_earth_{chr_}.png'))
# icon 79 x 78: Earth filling the picture (distance 160, radius 53 -> half angle 19.35 degrees, a pixel of margin)
render((79, 78), earth, moon, stars, view_dir(*VIEWS['c']), (0, 0, -1), 2 * 19.35 * 78 / 76, icon=True).save(os.path.join(out, 'Earth.png'))
print('turnlot pictures and icon written')


# scene: own content; the eight lights and two ambient lights keep the values the original boards use
LIGHTS = [(0, 0, (255, 255, 255), (-0.55, -0.8, 0.15)), (1, 1, (200, 200, 200), (-0.55, -0.8, -0.1)),
          (2, 0, (180, 223, 255), (0.276196, 0.840270, 0.466542)), (3, 0, (255, 213, 210), (-0.923874, 0.109805, 0.366605)),
          (4, 0, (240, 248, 250), (0.028825, -0.998473, -0.047120)), (5, 1, (203, 210, 230), (0.020281, -0.760530, -0.648999)),
          (6, 0, (210, 210, 210), (0.425096, 0.703399, 0.569669)), (7, 0, (210, 190, 200), (-0.375336, 0.797521, -0.472316))]
AMBIENT = [(0, (235, 245, 255)), (1, (140, 140, 140))]


def vec(ind, name, v, typ='Vector', keys='XYZ'):
    return [f'{ind}{name}:', f'{ind}  __Type: {typ}'] + [f'{ind}  {k}: {x}' for k, x in zip(keys, v)]


def mover(ind, trans=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0)):
    f = lambda v: tuple(f'{x:.6f}' for x in v)
    return [f'{ind}TLMover:', f'{ind}  __Type: TLMover', f'{ind}  StartTime: 0.0', f'{ind}  EndTime: 30.0',
            f'{ind}  LoopType: ENDLESS'] + vec(ind + '  ', 'Trans', f(trans)) + vec(ind + '  ', 'Rot', f(rot)) + vec(ind + '  ', 'Scale', f(scale))


def model(ind, name, priority, **mv):
    return [f'{ind}{name}.rmdl:', f'{ind}  __Type: TLModel', f'{ind}  StartTime: 0.0', f'{ind}  EndTime: 30.0',
            f'{ind}  Filename: {name}.rmdl', f'{ind}  EntryDraw: 1', f'{ind}  EntryShadow: 0', f'{ind}  EntryMirror: 0',
            f'{ind}  EntryBooleanSrc: 0', f'{ind}  EntryBooleanDst: 0', f'{ind}  EntryAlphaObj: 0',
            f'{ind}  Priority: {priority}', f'{ind}  BufferOption: 0'] + mover(ind + '  ', **mv)


L = ['Root:', '  __Type: Root', '  Resource:', '    __Type: Resource', '  SetupFlag:', '    __Type: SetupFlag',
     '    UseShadow: 1', '    UseMirror: 0', '    UseBloom: 0', '    UseDof: 0', '    UseDof2: 1', '    UseBoolean: 0',
     '  FogSetting:', '    __Type: FogSetting', '    FogType: 0', '    ZStart: 500.000000', '    ZEnd: 3500.000000']
L += vec('    ', 'Color', (0, 0, 0), 'Color', 'RGB')
L += ['  BloomSetting:', '    __Type: BloomSetting', '    ProcType: 1', '    Border: 250', '    AddShift: 2',
      '    SoftShiftX: 6.45', '    SoftShiftY: 6.40'] + vec('    ', 'Color', (0, 0, 0, 0), 'RGBA', 'RGBA') + ['    SoftKN: 4']
L += ['  Dof2Setting:', '    __Type: Dof2Setting', '    Fnum: 2.8', '    FocalLength: 37', '    S: 0.033', '    Blend: 1',
      '    FrontBlurMax: 0.000000', '    Front: 6', '    BackBlurMax: 0.000000', '    Back: 6']
L += ['  LightSetting:', '    __Type: LightSetting']
for num, spec, col, d in LIGHTS:
    L += ['    Light:', '      __Type: Light2', f'      LightNum: {num}', '      Enable: 1', f'      IsSpecular: {spec}']
    L += vec('      ', 'Color', col, 'Color', 'RGB') + vec('      ', 'Dir', d)
for num, col in AMBIENT:
    L += ['    AmbLight:', '      __Type: AmbLight2', f'      LightNum: {num}'] + vec('      ', 'Color', col, 'Color', 'RGB')
L += ['  TLItemRoot:', '    __Type: TLItemRoot', '    PlayType: AUTO', '    StartTime: 0.0', '    EndTime: 30.0',
      '    LoopType: ENDLESS'] + mover('    ')
l = math.sqrt(sum(x * x for x in MOON_DIR))
L += model('    ', 'bigglobe_sky', 0, scale=(SKY_SCALE,) * 3)
L += model('    ', 'bigglobe_earth', 0, scale=(EARTH_SCALE,) * 3)
L += model('    ', 'bigglobe_moon', 0, trans=tuple(x / l * MOON_DISTANCE for x in MOON_DIR), scale=(MOON_SCALE,) * 3)
L += ['  V_INTRO1:', '    __Type: TLItemRoot', '    PlayType: STOP', '    StartTime: 0.0', '    EndTime: 30.0',
      '    LoopType: ENDLESS', '    bigglobe_cam_intro01.rsca:', '      __Type: TLCameraAnim', '      StartTime: 0.0',
      '      EndTime: 30.0', '      LoopType: ENDLESS', '      Filename: bigglobe_cam_intro01.rsca']   # SCN0 from make_intro_scn0.py
open(os.path.join(out, 'Earth.scene'), 'w', encoding='ascii', newline='\n').write('\n'.join(L) + '\n')
print('scene written')
