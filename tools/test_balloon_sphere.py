"""Tests the balloon hook of LoopingSphere: Game::Balloon::procMove in looping mode 1, in unicorn.

Usage: test_balloon_sphere.py <main.dol of Boom Street>   (needs: pip install unicorn)
Flies the warp balloon between squares of a sphere (N = 32, R = 54 as on the Earth board) and reads the position
and rotation procMove hands to the model. Patched, the balloon must stay on the sphere: its up axis along
the position (at least R away from the centre), its x axis pointing east like the squares below it, and at
the start exactly above the start square. The original (cylinder) is measured for comparison. In mode 2
the patched code must give the same as the original.
"""
import os, sys, struct, math
here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [here, os.path.join(os.path.dirname(here), 'mod')]
from unicorn import *
from unicorn.ppc_const import *
import LoopingSphere as m

dol = open(sys.argv[1], 'rb').read()
G_BOARD = 0x8054D018
GAME_MANAGER_PTR = 0x8081794C
GAME_PROGRESS_PTR = 0x80817908
GAME_MANAGER, GAME_PROGRESS, TILEMAP = 0x81100000, 0x81110000, 0x81000000
CODE, BALLOON, VTABLE, ENTRIES, OBJS = 0x81200000, 0x81300000, 0x81310000, 0x81320000, 0x81330000
STUB_POS, STUB_ROT = 0x80001900, 0x80001904
RET, STACK = 0x80001800, 0x81700000
PROC_MOVE = 0x8018441C
VEC_MAG, MTX_IDENTITY, SINCOS = 0x802C4CD0, 0x802C3CC0, 0x8000E3F4
ATAN2_FIDX, ROT_XYZ_FIDX = 0x80376E20, 0x803771C0
RADIUS, PADDING, COUNT = 54.0, 1.0, 32.0

mu = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
mu.mem_map(0x80000000, 0x01800000)
offs = struct.unpack('>18I', dol[0:72]); addrs = struct.unpack('>18I', dol[72:144]); sizes = struct.unpack('>18I', dol[144:216])
for o, a, s in zip(offs, addrs, sizes):
    if s: mu.mem_write(a, dol[o:o+s])
def rf(addr): return struct.unpack('>f', mu.mem_read(addr, 4))[0]
mu.mem_write(RET, struct.pack('>I', 0x48000000))
mu.mem_write(STUB_POS, struct.pack('>II', 0x4E800020, 0x4E800020))
mu.reg_write(UC_PPC_REG_MSR, mu.reg_read(UC_PPC_REG_MSR) | 0x2000)
mu.mem_write(GAME_MANAGER_PTR, struct.pack('>I', GAME_MANAGER))
mu.mem_write(GAME_PROGRESS_PTR, struct.pack('>I', GAME_PROGRESS))
mu.mem_write(GAME_PROGRESS + m.TILE_MAP, struct.pack('>I', TILEMAP))
mu.mem_write(TILEMAP + 0x78, struct.pack('>fff', RADIUS, PADDING, COUNT))
mu.mem_write(BALLOON, struct.pack('>I', VTABLE))
mu.mem_write(VTABLE + 0x20, struct.pack('>I', STUB_POS)); mu.mem_write(VTABLE + 0x28, struct.pack('>I', STUB_ROT))
mu.mem_write(BALLOON + 0x28, struct.pack('>I', ENTRIES))

def fpr(n): return struct.unpack('>d', struct.pack('>Q', mu.reg_read(UC_PPC_REG_FPR0 + n)))[0]
def set_fpr(n, v): mu.reg_write(UC_PPC_REG_FPR0 + n, struct.unpack('>Q', struct.pack('>d', v))[0])
rv = lambda p: list(struct.unpack('>3f', mu.mem_read(p, 12)))
FIDX = 256 / (2 * math.pi)
def rotation(x, y, z):
    sx, cx, sy, cy, sz, cz = math.sin(x), math.cos(x), math.sin(y), math.cos(y), math.sin(z), math.cos(z)
    return [[cz * cy, sx * cz * sy - cx * sz, cx * cz * sy + sx * sz],
            [sz * cy, sx * sz * sy + cx * cz, cx * sz * sy - sx * cz],
            [-sy, cy * sx, cy * cx]]

# paired singles (unicorn has none): psq_l, psq_st (qr0 = float), ps_sub, ps_add, ps_muls0
ps1 = {}
replaced = {VEC_MAG, MTX_IDENTITY, SINCOS, ATAN2_FIDX, ROT_XYZ_FIDX, STUB_POS, STUB_ROT}
out = {}
def hook(uc, addr, size, ud):
    r = lambda n: uc.reg_read(UC_PPC_REG_3 + n - 3)
    if addr in replaced:
        if addr == VEC_MAG:
            set_fpr(1, math.sqrt(sum(x * x for x in rv(r(3)))))
        elif addr == MTX_IDENTITY:
            uc.mem_write(r(3), struct.pack('>12f', 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0))
        elif addr == SINCOS:
            x = struct.unpack('>f', uc.mem_read(r(3), 4))[0]
            uc.mem_write(r(4), struct.pack('>ff', math.sin(x), math.cos(x)))
        elif addr == ATAN2_FIDX:
            set_fpr(1, math.atan2(fpr(1), fpr(2)) * FIDX)
        elif addr == ROT_XYZ_FIDX:
            rot = rotation(fpr(1) / FIDX, fpr(2) / FIDX, fpr(3) / FIDX)
            uc.mem_write(r(3), b''.join(struct.pack('>4f', *(row + [0.0])) for row in rot))
        else:
            out['pos' if addr == STUB_POS else 'rot'] = rv(r(4))
        uc.reg_write(UC_PPC_REG_PC, uc.reg_read(UC_PPC_REG_LR))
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
    elif op == 4 and (w >> 1 & 31) in (20, 21):          # ps_sub, ps_add d, a, b
        b = w >> 11 & 31; sign = -1 if (w >> 1 & 31) == 20 else 1
        f = lambda v: struct.unpack('>f', struct.pack('>f', v))[0]
        set_fpr(d, f(fpr(ra) + sign * fpr(b))); ps1[d] = f(ps1.get(ra, 0.0) + sign * ps1.get(b, 0.0))
    elif op == 4 and (w >> 1 & 31) == 12:                # ps_muls0 d, a, c
        c = w >> 6 & 31; f = fpr(c)
        set_fpr(d, struct.unpack('>f', struct.pack('>f', fpr(ra) * f))[0]); ps1[d] = ps1.get(ra, 0.0) * f
    else:
        return
    uc.reg_write(UC_PPC_REG_PC, addr + 4)
mu.hook_add(UC_HOOK_CODE, hook)

a = m.assemble(CODE, lambda x: x)
mu.mem_write(CODE, b''.join(struct.pack('>I', w) for w in a.words()))
site, original, label, link = [h for h in m.HOOKS if h[2] == 'sphere_balloon'][0]
hooked = 18 << 26 | (a.labels[label] - site) & 0x03FFFFFC | int(link)

def square(X, Y):
    an = 2 * math.pi * X / (64 * COUNT); bn = 2 * math.pi * Y / (64 * COUNT)
    return [RADIUS * math.sin(an) * math.cos(bn), RADIUS * math.cos(an) * math.cos(bn), RADIUS * math.sin(bn)]
def fly(start, end, frac, mode, patched):
    """balloon from square start to square end (board coordinates), frac of the way; returns position, rotation"""
    mu.mem_write(GAME_MANAGER + 0x41C, struct.pack('>I', mode))
    mu.mem_write(site, struct.pack('>I', hooked if patched else original)); mu.ctl_remove_cache(site, site + 4)
    for i, (X, Y) in enumerate((start, end)):
        mu.mem_write(G_BOARD + 0x54 * i + 2, struct.pack('>hh', X, Y))
        mu.mem_write(OBJS + 0x100 * i + 0x70, struct.pack('>I', i))
        mu.mem_write(ENTRIES + 16 * i, struct.pack('>I3f', OBJS + 0x100 * i, *square(X, Y)))
    dist = math.dist(square(*start), square(*end))
    total = rf(0x8081BD68) + (rf(0x8081BD9C) if mode else rf(0x8081BDA0)) * dist
    mu.mem_write(BALLOON + 0x6C, struct.pack('>IIIIf', 1, 0, 0, 0, frac * total))   # 0x6C target, 0x70 start
    mu.mem_write(BALLOON + 0x80, b'\0')
    mu.reg_write(UC_PPC_REG_1, STACK); mu.reg_write(UC_PPC_REG_2, 0x80820FA0); mu.reg_write(UC_PPC_REG_13, 0x8081CC80)
    mu.reg_write(UC_PPC_REG_LR, RET); mu.reg_write(UC_PPC_REG_3, BALLOON)
    out.clear()
    mu.emu_start(PROC_MOVE, RET, count=2000000)
    return out['pos'], out['rot']

def angle(u, v):
    c = sum(p * q for p, q in zip(u, v)) / math.sqrt(sum(p * p for p in u) * sum(q * q for q in v))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))
errors = flights = 0
worst_old = worst_new = worst_east = 0.0
S = 64
routes = [((0, 0), (8 * S, 0)), ((-12 * S, 2 * S), (-3 * S, -5 * S)), ((5 * S, -6 * S), (14 * S, 6 * S)),
          ((16 * S, 0), (10 * S, 3 * S)), ((-8 * S, 7 * S), (8 * S, 7 * S)), ((3 * S, 1 * S), (3 * S, -7 * S)),
          ((-15 * S, -4 * S), (2 * S, 4 * S)), ((7 * S, 0), (7 * S, 0) )]
for start, end in routes:
    for frac in (0.0, 0.1, 0.3, 0.5, 0.7, 0.9, 1.0):
        flights += 1
        pos, rot = fly(start, end, frac, 1, True)
        R3 = rotation(*rot); up = [R3[k][1] for k in range(3)]; xaxis = [R3[k][0] for k in range(3)]
        tilt = angle(up, pos); worst_new = max(worst_new, tilt)
        h = math.hypot(pos[0], pos[1])
        east = [pos[1] / h, -pos[0] / h, 0.0]
        off_east = angle(xaxis, east); worst_east = max(worst_east, off_east)
        r = math.sqrt(sum(p * p for p in pos))
        bad = tilt > 0.5 or off_east > 0.5 or r < RADIUS - 1e-3
        if frac == 0.0 and math.dist(pos, square(*start)) > 0.05 * RADIUS:
            bad = True
        if bad:
            errors += 1; print('mode 1', start, end, frac, 'pos', [round(p, 2) for p in pos], 'r', round(r, 2),
                               'tilt', round(tilt, 2), 'off east', round(off_east, 2))
        opos, orot = fly(start, end, frac, 1, False)
        O3 = rotation(*orot)
        worst_old = max(worst_old, angle([O3[k][1] for k in range(3)], opos), angle([O3[k][1] for k in range(3)], pos))
        for mode2 in (2,):
            if fly(start, end, frac, 2, True) != fly(start, end, frac, 2, False):
                errors += 1; print('mode 2 changed', start, end, frac)
print(f'{flights} balloon positions: tilt against the sphere patched at most {worst_new:.2f} degrees '
      f'(x axis off east at most {worst_east:.2f}), original up to {worst_old:.0f} degrees; {errors} errors')
sys.exit(1 if errors or worst_old < 30 else 0)
