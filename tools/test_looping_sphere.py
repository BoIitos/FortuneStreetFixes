"""Tests LoopingSphere: Game::GameTileMap::CalcTilePos in looping mode 1 with and without the patch, in unicorn.

Usage: test_looping_sphere.py <main.dol of Boom Street>   (needs: pip install unicorn)
Places squares on a grid and checks:
- original: position R (sin a, cos a cos b, sin b) (the bug is reproduced);
- patched: position R (sin a cos b, cos a cos b, sin b), i.e. on the sphere and along the up axis of the
  rotation (b, 0, -a), which the patch leaves unchanged.
Then Game::GameBcamera::calcUpVector for cameras around targets on the sphere:
- mode 1 patched: the up vector is always the direction of the target (the original turns it round
  whenever x of camera x target is positive);
- mode 2: unchanged, patched and original agree.
Then Game::GameTile::RefreshRotate on a pole (N = 16): seen from the square before it on each of four
columns, the pole must turn about its up axis so that its axes match that square (patched: steps of 90
degrees; the original only turns by 180 and leaves two of the four ways turned by 90 degrees).
Then the cursor hook in Game::TileCursorUI::exec: with the target exactly opposite on the sphere, the
original step (part of target - position, then back onto the sphere) never moves the cursor; after the
hook it arrives. Positions and targets on the sphere and on a flat board (mode 0) that are not
opposite stay untouched.
Then Game::TileCursorUI::normalizePos for a cursor moved along its own axes (as the control pad does)
once round the equator and once over both poles: patched, it goes all the way round and its up axis
always points away from the centre (the original gets stuck at 90 degrees east, where its cylinder
angle flips the cursor round), and once round the circle of latitude at 45 degrees, where its forward
axis must stay on the grid (south) instead of turning away as it would when only carried along. This runs the part of Game::TileCursorUI::exec from the fade towards the
target square to after normalizePos, so the patches there (no fade, no flattening in mode 1) are
included.
"""
import os, sys, struct, math
here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [here, os.path.join(os.path.dirname(here), 'mod')]
from unicorn import *
from unicorn.ppc_const import *
import LoopingSphere as m

dol = open(sys.argv[1], 'rb').read()
G_BOARD = 0x8054D018
GAME_MANAGER_PTR = 0x8081794C       # Game::GameManager::Get() reads this
GAME_MANAGER = 0x81100000
TILEMAP = 0x81000000
CODE = 0x81200000
OUT = 0x81300000
RET = 0x80001800
STACK = 0x81700000
CALC_TILE_POS = 0x8007CD5C
RADIUS, PADDING, COUNT = 28.0, 1.0, 16.0

mu = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
mu.mem_map(0x80000000, 0x01800000)
offs = struct.unpack('>18I', dol[0:72]); addrs = struct.unpack('>18I', dol[72:144]); sizes = struct.unpack('>18I', dol[144:216])
for o, a, s in zip(offs, addrs, sizes):
    if s: mu.mem_write(a, dol[o:o+s])
mu.mem_write(RET, struct.pack('>I', 0x48000000))  # b .
mu.reg_write(UC_PPC_REG_MSR, mu.reg_read(UC_PPC_REG_MSR) | 0x2000)   # FPU on
mu.mem_write(GAME_MANAGER_PTR, struct.pack('>I', GAME_MANAGER))
mu.mem_write(GAME_MANAGER + 0x41C, struct.pack('>I', 1))              # looping mode 1
mu.mem_write(TILEMAP + 0x28, struct.pack('>I', G_BOARD))
mu.mem_write(TILEMAP + 0x78, struct.pack('>fff', RADIUS, PADDING, COUNT))

# unicorn has no paired singles: emulate the few CalcTilePos uses (psq_l, psq_st with qr0 = float, ps_muls0)
ps1 = {}
def fpr(n): return struct.unpack('>d', struct.pack('>Q', mu.reg_read(UC_PPC_REG_FPR0 + n)))[0]
def set_fpr(n, v): mu.reg_write(UC_PPC_REG_FPR0 + n, struct.unpack('>Q', struct.pack('>d', v))[0])
replaced = set()                          # functions done in Python; their first instruction is left to that hook
def paired(uc, addr, size, ud):
    if addr in replaced:
        return
    w = struct.unpack('>I', uc.mem_read(addr, 4))[0]
    op, d, ra = w >> 26, w >> 21 & 31, w >> 16 & 31
    if op in (56, 60):
        single = w >> 15 & 1; off = w & 0xFFF; off -= 0x1000 if off & 0x800 else 0
        ea = uc.reg_read(UC_PPC_REG_0 + ra) + off
        if op == 56:
            v = struct.unpack('>ff', uc.mem_read(ea, 8)) if not single else (struct.unpack('>f', uc.mem_read(ea, 4))[0], 1.0)
            set_fpr(d, v[0]); ps1[d] = v[1]
        else:
            uc.mem_write(ea, struct.pack('>f', fpr(d)) + (b'' if single else struct.pack('>f', ps1.get(d, 0.0))))
    elif op == 4 and (w >> 1 & 31) == 12:          # ps_muls0 d, a, c
        c = w >> 6 & 31; f = fpr(c)
        set_fpr(d, struct.unpack('>f', struct.pack('>f', fpr(ra) * f))[0]); ps1[d] = ps1.get(ra, 0.0) * f
    else:
        return
    uc.reg_write(UC_PPC_REG_PC, addr + 4)
mu.hook_add(UC_HOOK_CODE, paired, begin=CALC_TILE_POS, end=CALC_TILE_POS + 0x5C4)

a = m.assemble(CODE, lambda x: x)
code = a
mu.mem_write(CODE, b''.join(struct.pack('>I', w) for w in a.words()))
site, original, label, link = m.HOOKS[0]
hooked = 18 << 26 | (a.labels[label] - site) & 0x03FFFFFC | int(link)
up_site, up_original, up_label, up_link = m.HOOKS[1]
up_hooked = 18 << 26 | (a.labels[up_label] - up_site) & 0x03FFFFFC | int(up_link)

def calc(X, Y, patched):
    mu.mem_write(site, struct.pack('>I', hooked if patched else original))
    mu.ctl_remove_cache(site, site + 4)
    mu.mem_write(G_BOARD + 2, struct.pack('>hh', X, Y))
    mu.reg_write(UC_PPC_REG_1, STACK); mu.reg_write(UC_PPC_REG_2, 0x80820FA0); mu.reg_write(UC_PPC_REG_13, 0x8081CC80)
    mu.reg_write(UC_PPC_REG_LR, RET)
    for r, v in zip((UC_PPC_REG_3, UC_PPC_REG_4, UC_PPC_REG_5, UC_PPC_REG_6), (TILEMAP, 0, OUT, OUT + 12)):
        mu.reg_write(r, v)
    mu.emu_start(CALC_TILE_POS, RET, count=1000000)
    return struct.unpack('>6f', mu.mem_read(OUT, 24))

errors = 0
for X in range(-8, 9):
    for Y in range(-4, 5):
        x64, y64 = X * 64, Y * 64
        an = 2 * math.pi * X / COUNT; bn = 2 * math.pi * Y / COUNT
        up = (math.sin(an) * math.cos(bn), math.cos(an) * math.cos(bn), math.sin(bn))
        old = (math.sin(an), math.cos(an) * math.cos(bn), math.sin(bn))
        for patched, want in ((False, old), (True, up)):
            res = calc(x64, y64, patched)
            pos = res[:3]
            if any(abs(p - RADIUS * w) > 1e-3 for p, w in zip(pos, want)):
                errors += 1; print('position', X, Y, 'patched' if patched else 'original', pos, [RADIUS * w for w in want])
            rot = res[3:]
            want_rot = (bn % (2 * math.pi), 0.0, (-an) % (2 * math.pi))
            if any(min(abs(r - w), abs(abs(r - w) - 2 * math.pi)) > 1e-4 for r, w in zip(rot, want_rot)):
                errors += 1; print('rotation', X, Y, rot, want_rot)
print(f'{17 * 9 * 2} squares, {errors} errors')

# calcUpVector: PSVECMag, PSVECCrossProduct and PSVECNormalize use paired singles, done in Python
CALC_UP = 0x8008D5AC
VEC_NORMALIZE, VEC_MAG, VEC_CROSS = 0x802C4C80, 0x802C4CD0, 0x802C4D40
rv = lambda p: list(struct.unpack('>3f', mu.mem_read(p, 12)))
wv = lambda p, v: mu.mem_write(p, struct.pack('>3f', *v))
def vec_hook(uc, addr, size, ud):
    r = lambda n: uc.reg_read(UC_PPC_REG_3 + n - 3)
    if addr == VEC_MAG:
        set_fpr(1, math.sqrt(sum(x * x for x in rv(r(3)))))
    elif addr == VEC_NORMALIZE:
        v = rv(r(3)); n = math.sqrt(sum(x * x for x in v)); wv(r(4), [x / n for x in v])
    elif addr == VEC_CROSS:
        p, q = rv(r(3)), rv(r(4))
        wv(r(5), [p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0]])
    uc.reg_write(UC_PPC_REG_PC, uc.reg_read(UC_PPC_REG_LR))
for addr in (VEC_NORMALIZE, VEC_MAG, VEC_CROSS):
    mu.hook_add(UC_HOOK_CODE, vec_hook, begin=addr, end=addr)

def up_vector(camera, target, mode, patched):
    mu.mem_write(GAME_MANAGER + 0x41C, struct.pack('>I', mode))
    mu.mem_write(up_site, struct.pack('>I', up_hooked if patched else up_original))
    mu.ctl_remove_cache(up_site, up_site + 4)
    wv(OUT + 0x20, camera); wv(OUT + 0x30, target)
    mu.reg_write(UC_PPC_REG_1, STACK); mu.reg_write(UC_PPC_REG_2, 0x80820FA0); mu.reg_write(UC_PPC_REG_13, 0x8081CC80)
    mu.reg_write(UC_PPC_REG_LR, RET)
    for r, v in zip((UC_PPC_REG_3, UC_PPC_REG_4, UC_PPC_REG_5, UC_PPC_REG_6), (0x81400000, OUT, OUT + 0x20, OUT + 0x30)):
        mu.reg_write(r, v)
    mu.emu_start(CALC_UP, RET, count=1000000)
    return rv(OUT)

up_errors = flips = 0
for X in range(-8, 8):
    for Y in (-3, -1, 0, 2):
        an = 2 * math.pi * X / COUNT; bn = 2 * math.pi * Y / COUNT
        n = (math.sin(an) * math.cos(bn), math.cos(an) * math.cos(bn), math.sin(bn))
        south = (-math.sin(an) * math.sin(bn), -math.cos(an) * math.sin(bn), math.cos(bn))   # direction of +Y
        target = [RADIUS * x for x in n]
        camera = [target[k] + 40 * n[k] + 30 * south[k] for k in range(3)]
        orig = up_vector(camera, target, 1, False); new = up_vector(camera, target, 1, True)
        if any(abs(new[k] - n[k]) > 1e-4 for k in range(3)):
            up_errors += 1; print('mode 1 up', X, Y, new, n)
        flips += any(abs(orig[k] - new[k]) > 1e-4 for k in range(3))
        for mode in (2,):
            if up_vector(camera, target, mode, False) != up_vector(camera, target, mode, True):
                up_errors += 1; print('mode 2 changed', X, Y)
print(f'calcUpVector: {up_errors} errors, the original turned the picture round for {flips} of {16 * 4} targets')

# RefreshRotate: SinCos, PSMTXInverse and PSMTXMultVec use paired singles, done in Python
REFRESH_ROTATE = 0x80088938
SINCOS, INVERSE, MULTVEC = 0x8000E3F4, 0x802C3F90, 0x802C49C0
def rotation(x, y, z):
    sx, cx, sy, cy, sz, cz = math.sin(x), math.cos(x), math.sin(y), math.cos(y), math.sin(z), math.cos(z)
    return [[cz * cy, sx * cz * sy - cx * sz, cx * cz * sy + sx * sz],
            [sz * cy, sx * sz * sy + cx * cz, cx * sz * sy - sx * cz],
            [-sy, cy * sx, cy * cx]]
def mread(p): return [list(struct.unpack('>4f', mu.mem_read(p + 16 * r, 16))) for r in range(3)]
def mwrite(p, m): mu.mem_write(p, b''.join(struct.pack('>4f', *row) for row in m))
def ps_hook(uc, addr, size, ud):
    r = lambda n: uc.reg_read(UC_PPC_REG_3 + n - 3)
    if addr == SINCOS:
        x = struct.unpack('>f', uc.mem_read(r(3), 4))[0]
        uc.mem_write(r(4), struct.pack('>ff', math.sin(x), math.cos(x)))
    elif addr == INVERSE:
        m = mread(r(3)); rt = [[m[c][k] for c in range(3)] for k in range(3)]   # rotation only: transpose
        t = [-sum(rt[k][c] * m[c][3] for c in range(3)) for k in range(3)]
        mwrite(r(4), [rt[k] + [t[k]] for k in range(3)]); uc.reg_write(UC_PPC_REG_3, 1)
    elif addr == MULTVEC:
        m = mread(r(3)); v = rv(r(4)) + [1.0]
        wv(r(5), [sum(m[k][c] * v[c] for c in range(4)) for k in range(3)])
    uc.reg_write(UC_PPC_REG_PC, uc.reg_read(UC_PPC_REG_LR))
for addr in (SINCOS, INVERSE, MULTVEC):
    mu.hook_add(UC_HOOK_CODE, ps_hook, begin=addr, end=addr)
TILE = 0x81500000
def refresh(base, direction, patched):
    for addr, orig, new in m.PATCHES:
        mu.mem_write(addr, struct.pack('>I', new if patched else orig))
    mu.ctl_remove_cache(m.PATCHES[0][0], m.PATCHES[-1][0] + 4)
    mu.mem_write(GAME_MANAGER + 0x41C, struct.pack('>I', 1))
    mu.mem_write(TILE, bytes(0x100)); wv(TILE + 0xA8, base); wv(OUT + 0x40, direction)
    mu.reg_write(UC_PPC_REG_1, STACK); mu.reg_write(UC_PPC_REG_2, 0x80820FA0); mu.reg_write(UC_PPC_REG_13, 0x8081CC80)
    mu.reg_write(UC_PPC_REG_LR, RET)
    for r, v in zip((UC_PPC_REG_3, UC_PPC_REG_4, UC_PPC_REG_5), (TILE, OUT + 0x40, 1)):
        mu.reg_write(r, v)
    mu.emu_start(REFRESH_ROTATE, RET, count=1000000)
    return struct.unpack('>f', mu.mem_read(TILE + 0xD0, 4))[0]   # turn about the up axis

N16 = 16
pole = (-math.pi / 2, 0.0, 0.0)                     # north pole, stored on column X = 0
pole_errors = old_wrong = 0
for X in (0, 4, -4, -8):
    a = 2 * math.pi * X / N16; b = 2 * math.pi * -3 / N16
    ref = rotation(b, 0, -a)                         # the square before the pole on column X
    direction = [sum(ref[k][c] * v for c, v in enumerate((0.0, 1.0, 12.0))) for k in range(3)]   # procTileRotate
    for patched in (False, True):
        yaw = refresh(pole, direction, patched)
        base = rotation(*pole); turn = rotation(0, yaw, 0)
        frame = [[sum(base[i][k] * turn[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
        aligned = sum(frame[k][2] * ref[k][2] for k in range(3)) > 0.9   # local z (south) axes agree
        if patched and not aligned:
            pole_errors += 1; print('pole from column', X, 'turned by', math.degrees(yaw))
        old_wrong += not patched and not aligned
print(f'RefreshRotate: {pole_errors} errors, the original left the pole turned for {old_wrong} of 4 ways')

CURSOR = 0x81600000
def nudge(pos, target, mode):
    mu.mem_write(GAME_MANAGER + 0x41C, struct.pack('>I', mode))
    wv(CURSOR + m.CURSOR_POS, pos); wv(CURSOR + m.CURSOR_TARGET, target)
    mu.reg_write(UC_PPC_REG_1, STACK); mu.reg_write(UC_PPC_REG_2, 0x80820FA0); mu.reg_write(UC_PPC_REG_13, 0x8081CC80)
    mu.reg_write(UC_PPC_REG_31, CURSOR)
    mu.emu_start(code.labels['sphere_cursor'], code.labels['sphere_cursor_done'], count=10000)
    return rv(CURSOR + m.CURSOR_POS)
def follow(pos, target, steps=400):
    """the cursor step in mode 1: a part of (target - position), then back onto the sphere"""
    for _ in range(steps):
        pos = [p + 0.2 * (t - p) for p, t in zip(pos, target)]
        n = math.sqrt(sum(x * x for x in pos)); pos = [RADIUS * x / n for x in pos]
    return math.dist(pos, target)
cursor_errors = 0
for X in range(-8, 8):
    for Y in (-3, 0, 2):
        an = 2 * math.pi * X / COUNT; bn = 2 * math.pi * Y / COUNT
        t = [RADIUS * math.sin(an) * math.cos(bn), RADIUS * math.cos(an) * math.cos(bn), RADIUS * math.sin(bn)]
        opposite = [-x for x in t]
        step = [p + 0.2 * (q - p) for p, q in zip(opposite, t)]
        n = math.sqrt(sum(x * x for x in step)); step = [RADIUS * x / n for x in step]
        if math.dist(step, opposite) > 1e-3:
            cursor_errors += 1; print('original step leaves the opposite point', X, Y)
        if follow(nudge(opposite, t, 1), t) >= 1:
            cursor_errors += 1; print('cursor stays opposite', X, Y)
        near = [RADIUS * math.sin(an + 0.4) * math.cos(bn), RADIUS * math.cos(an + 0.4) * math.cos(bn), t[2]]
        for pos, mode in ((near, 1), (opposite, 0), (opposite, 2)):
            if any(abs(p - q) > 1e-4 for p, q in zip(nudge(pos, t, mode), pos)):
                cursor_errors += 1; print('cursor moved', X, Y, mode)
print(f'cursor: {cursor_errors} errors')

NORMALIZE = 0x8009A1B0
ATAN2_FIDX, ROT_XYZ_FIDX = 0x80376E20, 0x803771C0
FIDX = 256 / (2 * math.pi)
def fidx_hook(uc, addr, size, ud):
    if addr == ATAN2_FIDX:
        set_fpr(1, math.atan2(fpr(1), fpr(2)) * FIDX)
    else:
        rot = rotation(fpr(1) / FIDX, fpr(2) / FIDX, fpr(3) / FIDX)
        mwrite(uc.reg_read(UC_PPC_REG_3), [row + [0.0] for row in rot])
    uc.reg_write(UC_PPC_REG_PC, uc.reg_read(UC_PPC_REG_LR))
for addr in (ATAN2_FIDX, ROT_XYZ_FIDX):
    mu.hook_add(UC_HOOK_CODE, fidx_hook, begin=addr, end=addr)
mu.hook_add(UC_HOOK_CODE, paired, begin=NORMALIZE, end=NORMALIZE + 0x5AC)
axes_site, axes_original, axes_label, _ = m.HOOKS[3]
axes_hooked = 18 << 26 | (code.labels[axes_label] - axes_site) & 0x03FFFFFC
CURSOR2 = 0x81680000
EXEC_FROM, EXEC_TO = m.CURSOR_FADE, m.CURSOR_FLATTEN_NEXT
cursor_hooks = [(site, orig, 18 << 26 | (code.labels[label] - site) & 0x03FFFFFC | int(link))
                for site, orig, label, link in m.HOOKS[3:7]]
replaced.update((VEC_NORMALIZE, VEC_MAG, VEC_CROSS, SINCOS, INVERSE, MULTVEC, ATAN2_FIDX, ROT_XYZ_FIDX))
mu.hook_add(UC_HOOK_CODE, paired)          # exec, FadeAngle and pow use psq_l/psq_st as well: everywhere from here on
GAME_SPEED = 0x81140000                    # GameSpeed::Manager with speed 1 (+0xC), read by the fade
mu.mem_write(0x808173E0, struct.pack('>I', GAME_SPEED)); mu.mem_write(GAME_SPEED + 0xC, struct.pack('>f', 1.0))
def walk(direction, steps, patched, latitude=0.0, grid=True):
    """move the cursor along its own x (east) or z (south) axis; return the largest tilt and the angle
    travelled, in degrees"""
    mu.mem_write(GAME_MANAGER + 0x41C, struct.pack('>I', 1))
    for site, orig, new in cursor_hooks:
        on = patched and (grid or site != m.CURSOR_FORWARD)
        mu.mem_write(site, struct.pack('>I', new if on else orig))
        mu.ctl_remove_cache(site, site + 4)
    mu.mem_write(CURSOR2, bytes(0x100)); mu.mem_write(CURSOR2 + 0x48, struct.pack('>I', TILEMAP))
    mu.mem_write(TILE, bytes(0x100)); mu.mem_write(CURSOR2 + 0x30, struct.pack('>I', TILE))   # a target square
    wv(CURSOR2 + m.CURSOR_POS, [0.0, RADIUS * math.cos(latitude), RADIUS * math.sin(latitude)])
    wv(CURSOR2 + m.CURSOR_ROT, [latitude % (2 * math.pi), 0.0, 0.0])
    worst = travelled = off_grid = 0
    for _ in range(steps):
        rot = rotation(*rv(CURSOR2 + m.CURSOR_ROT)); pos = rv(CURSOR2 + m.CURSOR_POS)
        axis = [rot[k][direction] for k in range(3)]
        wv(CURSOR2 + m.CURSOR_POS, [pos[k] + 2 * axis[k] for k in range(3)])
        mu.reg_write(UC_PPC_REG_1, STACK); mu.reg_write(UC_PPC_REG_2, 0x80820FA0); mu.reg_write(UC_PPC_REG_13, 0x8081CC80)
        mu.reg_write(UC_PPC_REG_31, CURSOR2); mu.reg_write(UC_PPC_REG_1, STACK - 0x200)
        mu.emu_start(EXEC_FROM, EXEC_TO, count=2000000)
        before = pos
        rot = rotation(*rv(CURSOR2 + m.CURSOR_ROT)); pos = rv(CURSOR2 + m.CURSOR_POS)
        i, j = (0, 1) if direction == 0 else (2, 1)          # net progress about z (east) or x (poles)
        d = math.atan2(pos[i], pos[j]) - math.atan2(before[i], before[j])
        travelled += math.degrees((d + math.pi) % (2 * math.pi) - math.pi)
        up = [rot[k][1] for k in range(3)]
        c = sum(u * p for u, p in zip(up, pos)) / math.sqrt(sum(p * p for p in pos))
        worst = max(worst, math.degrees(math.acos(max(-1.0, min(1.0, c)))))
        u = [q / RADIUS for q in pos]; h = math.hypot(u[0], u[1])
        if h > 0.1:                                          # angle between forward axis and the grid
            east = [u[1] / h, -u[0] / h, 0.0]; south = [-u[0] * u[2] / h, -u[1] * u[2] / h, h]
            fwd = [rot[k][2] for k in range(3)]
            best = max(abs(sum(f * e for f, e in zip(fwd, east))), abs(sum(f * e for f, e in zip(fwd, south))))
            off_grid = max(off_grid, math.degrees(math.acos(min(1.0, best))))
    return worst, abs(travelled), off_grid
lap = int(2 * math.pi * RADIUS / 2) + 1
axes_errors = 0
for direction, name, lat in ((0, 'east', 0.0), (2, 'over the poles', 0.0), (0, 'east at 45 degrees', math.pi / 4)):
    steps = lap if lat == 0 else int(lap * math.cos(lat) * 1.1)
    (old_tilt, old_way, old_grid), (new_tilt, new_way, new_grid) = walk(direction, steps, False, lat), walk(direction, steps, True, lat)
    print(f'  {name}: travelled original {old_way:.0f}, patched {new_way:.0f} degrees; '
          f'largest tilt original {old_tilt:.1f}, patched {new_tilt:.1f}; off the grid patched {new_grid:.1f} degrees')
    if new_tilt > 1 or new_way < 350 or new_grid > 2:
        axes_errors += 1
    if lat:
        carried = walk(direction, steps, True, lat, grid=False)[2]
        print(f'  without snapping to the grid the forward axis turns {carried:.0f} degrees away')
        if carried < 10:
            axes_errors += 1
    if direction == 0 and old_way > 180:
        axes_errors += 1; print('  the original went round as well')
print(f'normalizePos: {axes_errors} errors')
sys.exit(1 if errors or up_errors or not flips or pole_errors or not old_wrong or cursor_errors or axes_errors else 0)
