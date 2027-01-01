"""Tests BranchDirections: Game::GameTileMap::GetDirPlace with and without the patch, in unicorn.

Usage: test_dir_place.py <main.dol of Boom Street> [tests]   (needs: pip install unicorn)
Builds random branches (up to 4 neighbours in the 8 directions around one square) and checks:
- patched: a neighbour exactly in the chosen direction is always returned;
- patched and original agree whenever no neighbour lies exactly in that direction (fallbacks unchanged);
- the original returns a diagonal neighbour in at least one case (the bug is reproduced).
SinCos, PSMTXInverse and PSMTXMultVec use paired singles, which unicorn lacks; they are replaced in Python.
"""
import os, sys, struct, math, random
here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [here, os.path.join(os.path.dirname(here), 'mod')]
from unicorn import *
from unicorn.ppc_const import *
import BranchDirections as m

dol = open(sys.argv[1], 'rb').read()
test_count = int(sys.argv[2]) if len(sys.argv) > 2 else 2000

G_BOARD = 0x8054D018
TILEMAP = 0x81000000
TILES = 0x81001000
VECTOR = 0x81100000
RET = 0x80001800
STACK = 0x81700000
SINCOS, INVERSE, MULTVEC = 0x8000E3F4, 0x802C3F90, 0x802C49C0
GET_DIR_PLACE = 0x8007C37C
SQUARE = 64                     # distance between neighbours in the map file; 10 world units
STEPS = [(0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)]   # EN_DIRNUM 0-7

mu = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
mu.mem_map(0x80000000, 0x01800000)
offs = struct.unpack('>18I', dol[0:72]); addrs = struct.unpack('>18I', dol[72:144]); sizes = struct.unpack('>18I', dol[144:216])
for o, a, s in zip(offs, addrs, sizes):
    if s: mu.mem_write(a, dol[o:o+s])
mu.mem_write(RET, struct.pack('>I', 0x48000000))  # b .
mu.reg_write(UC_PPC_REG_MSR, mu.reg_read(UC_PPC_REG_MSR) | 0x2000)   # FPU on
original = {addr: bytes(mu.mem_read(addr, 4)) for addr, _, _ in m.PATCHES}

rf = lambda a: struct.unpack('>f', mu.mem_read(a, 4))[0]
wf = lambda a, v: mu.mem_write(a, struct.pack('>f', v))
def matrix(a):
    v = [rf(a + 4 * i) for i in range(12)]
    return [v[0:4], v[4:8], v[8:12]]
def inverse(mx):
    r = [row[:3] for row in mx]; t = [row[3] for row in mx]
    det = (r[0][0] * (r[1][1] * r[2][2] - r[1][2] * r[2][1]) - r[0][1] * (r[1][0] * r[2][2] - r[1][2] * r[2][0])
           + r[0][2] * (r[1][0] * r[2][1] - r[1][1] * r[2][0]))
    c = [[0.0] * 3 for _ in range(3)]
    for i in range(3):
        for j in range(3):
            mi = [[r[y][x] for x in range(3) if x != i] for y in range(3) if y != j]
            c[i][j] = (-1) ** (i + j) * (mi[0][0] * mi[1][1] - mi[0][1] * mi[1][0]) / det
    return [c[i] + [-sum(c[i][k] * t[k] for k in range(3))] for i in range(3)]
def hook(uc, addr, size, ud):
    r = lambda n: uc.reg_read(UC_PPC_REG_3 + n - 3)
    if addr == SINCOS:
        x = rf(r(3)); wf(r(4), math.sin(x)); wf(r(4) + 4, math.cos(x))
    elif addr == INVERSE:
        for i, v in enumerate(sum(inverse(matrix(r(3))), [])): wf(r(4) + 4 * i, v)
        uc.reg_write(UC_PPC_REG_3, 1)
    elif addr == MULTVEC:
        mx = matrix(r(3)); v = [rf(r(4) + 4 * i) for i in range(3)] + [1.0]
        for i in range(3): wf(r(5) + 4 * i, sum(mx[i][k] * v[k] for k in range(4)))
    uc.reg_write(UC_PPC_REG_PC, uc.reg_read(UC_PPC_REG_LR))
for a in (SINCOS, INVERSE, MULTVEC):
    mu.hook_add(UC_HOOK_CODE, hook, begin=a, end=a)

def setup(neighbours, prev):
    """Square 0 in the middle, neighbours = {square: direction}; waypoints lead from prev (or anywhere) to all."""
    places = bytearray(9 * 0x54)
    for i in range(9):
        places[i * 0x54 + 8: i * 0x54 + 24] = b'\xff' * 16
    # without prev: one waypoint from square 8 (no neighbour), so GetNextPlace(prev = 0) returns all of them
    for k, e in enumerate([prev if prev is not None else 8]):
        dests = [n for n in neighbours if n != e]
        places[8 + 4 * k] = e
        for q, d in enumerate(dests): places[9 + 4 * k + q] = d
    mu.mem_write(G_BOARD, bytes(places))
    pos = {0: (0, 0)}
    pos.update({n: (STEPS[d][0] * SQUARE, STEPS[d][1] * SQUARE) for n, d in neighbours.items()})
    for i in range(9):
        tile = TILES + i * 0x100
        mu.mem_write(tile, bytes(0x100))
        x, z = pos.get(i, (5000, 5000))
        for k, v in enumerate((x * 10 / SQUARE, 0.0, z * 10 / SQUARE)): wf(tile + 0x84 + 4 * k, v)
        mu.mem_write(VECTOR + 4 * i, struct.pack('>I', tile))
    mu.mem_write(TILEMAP + 0x28, struct.pack('>III', G_BOARD, VECTOR, 9))

def call(*args):
    mu.reg_write(UC_PPC_REG_1, STACK); mu.reg_write(UC_PPC_REG_2, 0x80820FA0); mu.reg_write(UC_PPC_REG_13, 0x8081CC80)
    mu.reg_write(UC_PPC_REG_LR, RET)
    for i, v in enumerate(args): mu.reg_write(UC_PPC_REG_3 + i, v & 0xFFFFFFFF)
    mu.emu_start(GET_DIR_PLACE, RET, count=100000)
    tile = mu.reg_read(UC_PPC_REG_3)
    return None if tile == 0 else (tile - TILES) // 0x100

def patch(on):
    for addr, _, new in m.PATCHES:
        mu.mem_write(addr, struct.pack('>I', new) if on else original[addr])
    mu.ctl_remove_cache(m.PATCHES[0][0], m.PATCHES[-1][0] + 4)   # drop translated code

def main():
    rng = random.Random(1)
    errors = bug = checks = 0
    for t in range(test_count):
        dirs = rng.sample(range(8), rng.randrange(1, 5))
        neighbours = {i + 1: d for i, d in enumerate(dirs)}
        prev = rng.choice([None] + list(neighbours)) if len(dirs) < 4 else rng.choice(list(neighbours))
        setup(neighbours, prev)
        by_dir = {d: n for n, d in neighbours.items()}
        for d in range(8):
            for no_back in (0, 1):
                args = (TILEMAP, 0, prev if prev is not None else 0, d, no_back)
                patch(False); ro = call(*args)
                patch(True); rn = call(*args)
                checks += 1
                exact = by_dir.get(d)
                # the way back is only in the table without no_back
                if exact is not None and (exact != prev or not no_back):
                    if rn != exact:
                        errors += 1; print('patched misses exact direction', neighbours, prev, d, no_back, rn)
                    if ro != exact: bug += 1
                elif rn != ro and exact is None:
                    errors += 1; print('fallback changed', neighbours, prev, d, no_back, ro, rn)
    print(f'{checks} calls, {errors} errors, original took a neighbouring direction in {bug} cases')
    sys.exit(1 if errors or not bug else 0)


if __name__ == '__main__':
    main()
