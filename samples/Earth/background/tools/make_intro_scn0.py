"""Intro camera for the Earth board as a standalone SCN0 (version 5) for import in BrawlCrate.

make_intro_scn0.py <out.scn0>
One camera (camera1) north of Europe, looking at the centre and turned round (twist 180 degrees), so Europe
is in the middle with north up; within 30 s (1800 frames, looped) it flies in towards Europe and back.
Same layout as the intro cameras of the original backgrounds (position keyframed with 5, 6 and 6 keys,
the other values constant), own values.
"""
import math, struct, sys

NAME = 'bigglobe_cam_intro01'
FRAMES = 1800                 # 30 s at 60 frames per second
ASPECT, NEAR, FAR, FOVY = 1.5, 1.0, 2000.0, 37.85
AIM = (0.0, 0.0, 0.0)
TWIST = 180.0                  # camera north of Europe: turned round, so north is up

# The board's poles lie on z (north at -z) and the camera keeps y as its up direction; in the intro the
# game makes it look at the centre (the aim of the animation is not used). From north of Europe north
# would point down on the screen, so the camera is turned round with twist, which the game does use.
# Distance and latitude change, the sideways sway is small: swinging round the Earth would tilt the picture.
last = FRAMES - 1
w = 2 * math.pi / last


def camera(f):
    ph = w * f
    dist = 235.0 + 35.0 * math.cos(ph)                 # 270 .. 200
    north = math.radians(47.0 + 9.0 * math.cos(ph))    # 56 .. 38 degrees north: flies towards Europe and back
    return (25.0 * math.sin(ph), dist * math.cos(north), -dist * math.sin(north))


def track(k):
    """value and slope per frame of one coordinate"""
    return lambda f: (camera(f)[k], (camera(f + 0.5)[k] - camera(f - 0.5)[k]))


pos_x, pos_y, pos_z = track(0), track(1), track(2)


def keys(fn, frames):
    out = struct.pack('>HHf', len(frames), 0, 1.0 / last)
    for f in frames:
        v, t = fn(f); out += struct.pack('>fff', float(f), v, t)
    return out


kx = keys(pos_x, [0, 450, 900, 1349, last])
ky = keys(pos_y, [0, 360, 720, 1080, 1440, last])
kz = keys(pos_z, [0, 360, 720, 1080, 1440, last])

CAM = 0x98
fields_off = CAM + 0x20
lists_off = fields_off + 15 * 4
size = lists_off + len(kx) + len(ky) + len(kz)
d = bytearray(size)
struct.pack_into('>4sIIi', d, 0, b'SCN0', size, 5, 0)
struct.pack_into('>6I', d, 0x10, 0x48, 0, 0, 0, 0, CAM)       # section group, light set, amb, light, fog, camera
struct.pack_into('>HHI', d, 0x34, last, 0, 1)                    # frame count, specular lights, loop
struct.pack_into('>HHHHHH', d, 0x3C, 0, 0, 0, 0, 1, 0)          # light sets, ambient, lights, fogs, cameras
# section group: one entry 'Cameras(NW4R)' -> camera group at 0x70; camera group: 'camera1' -> camera at 0x98
struct.pack_into('>IIHHHHIIHHHHII', d, 0x48, 0x28, 1, 0xFFFF, 0, 1, 0, 0, 0, 0x65, 0, 0, 1, 0, 0x28)
struct.pack_into('>IIHHHHIIHHHHII', d, 0x70, 0x28, 1, 0xFFFF, 0, 1, 0, 0, 0, 0x35, 0, 0, 1, 0, 0x28)
struct.pack_into('>IiIIIIII', d, CAM, 0x5C, -CAM, 0, 0, 0, 0, 0xFFF00003, 0)
fields = [lists_off - fields_off, lists_off + len(kx) - (fields_off + 4), lists_off + len(kx) + len(ky) - (fields_off + 8)]
struct.pack_into('>3I', d, fields_off, *fields)
struct.pack_into('>12f', d, fields_off + 12, ASPECT, NEAR, FAR, 0.0, 0.0, 0.0, *AIM, TWIST, FOVY, 0.0)
d[lists_off:] = kx + ky + kz

# string table after the data: each string is a length word, the characters and padding; offsets point
# at the characters and are relative to the structure that holds them
strings = bytearray(); where = {}
for s in (NAME, 'Cameras(NW4R)', 'camera1'):
    where[s] = size + len(strings) + 4
    raw = s.encode('ascii') + b'\0'
    strings += struct.pack('>I', len(s)) + raw + b'\0' * (-len(raw) % 4)
struct.pack_into('>I', d, 0x2C, where[NAME])
struct.pack_into('>I', d, 0x48 + 0x18 + 8, where['Cameras(NW4R)'] - 0x48)
struct.pack_into('>I', d, 0x70 + 0x18 + 8, where['camera1'] - 0x70)
struct.pack_into('>I', d, CAM + 8, where['camera1'] - CAM)
open(sys.argv[1], 'wb').write(bytes(d) + bytes(strings))
for f in (0, 450, 900, 1349):
    p = camera(f)
    print(f'frame {f:4}: camera {tuple(round(x) for x in p)}, distance {math.sqrt(sum(x * x for x in p)):.0f}')
print(f'{size} bytes of data, {len(strings)} bytes of strings')
