"""Tests MiniMapScale: the hook in Game::MiniMapMap::Refresh, in unicorn.

Usage: test_minimap_scale.py <main.dol of Boom Street>   (needs: pip install unicorn)
Runs the hook routine for boards of several sizes and checks grid and drawn chip size, that the chip
sizes in texels stay and that the int-to-float helper double of Refresh (0x40(r1), high word 0x43300000)
is left intact.
"""
import os, sys, struct
here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [here, os.path.join(os.path.dirname(here), 'mod')]
from unicorn import *
from unicorn.ppc_const import *
import MiniMapScale as m

dol = open(sys.argv[1], 'rb').read()
CODE, MAP, PANE, STACK = 0x81200000, 0x81300000, 0x81310000, 0x81700000
mu = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
mu.mem_map(0x80000000, 0x01800000)
offs = struct.unpack('>18I', dol[0:72]); addrs = struct.unpack('>18I', dol[72:144]); sizes = struct.unpack('>18I', dol[144:216])
for o, a, s in zip(offs, addrs, sizes):
    if s: mu.mem_write(a, dol[o:o+s])
mu.reg_write(UC_PPC_REG_MSR, mu.reg_read(UC_PPC_REG_MSR) | 0x2000)   # FPU on
a = m.assemble(CODE, lambda x: x)
mu.mem_write(CODE, b''.join(struct.pack('>I', w) for w in a.words()))
mu.mem_write(MAP + m.DRAW_PANE, struct.pack('>I', PANE))


def run(width, height, small, grid, chip, sizes):
    mu.mem_write(PANE + m.SMALL, bytes([small]))
    mu.mem_write(PANE + m.GRID, struct.pack('>ii', grid, chip))
    mu.mem_write(PANE + 0xE4, struct.pack('>4f', *sizes))
    mu.mem_write(PANE + m.SQUARES, struct.pack('>2f', width, height))
    mu.mem_write(STACK + 0x40, struct.pack('>II', 0x43300000, 0))
    mu.reg_write(UC_PPC_REG_1, STACK); mu.reg_write(UC_PPC_REG_2, 0x80820FA0); mu.reg_write(UC_PPC_REG_25, MAP)
    mu.emu_start(a.labels['mini_map_fit'], m.REFRESH_SIZE_NEXT, count=10000)
    g, c = struct.unpack('>ii', mu.mem_read(PANE + m.GRID, 8))
    return g, c, struct.unpack('>4f', mu.mem_read(PANE + 0xE4, 16)), struct.unpack('>I', mu.mem_read(STACK + 0x40, 4))[0]


SMALL_16_9 = (10, 12, (8.0, 10.0, 10.0, 12.0))
cases = [   # name, width, height, small, expected grid
    ('Earth 31 x 16', 31.0, 16.0, 1, 6),
    ('train 19 x 6 (original, widest)', 19.0, 6.0, 1, 10),
    ('colony 13 x 15 (original, highest)', 13.0, 15.0, 1, 10),
    ('galaxy1 19 x 19', 19.0, 19.0, 1, 8),
    ('very wide 100 x 4', 100.0, 4.0, 1, 4),
    ('normal size 10 x 10', 10.0, 10.0, 0, 12),
]
errors = 0
for name, w, h, small, want in cases:
    grid0, chip0, sizes0 = SMALL_16_9 if small else (12, 14, (9.0, 12.0, 11.0, 14.0))
    g, c, sz, magic = run(w, h, small, grid0, chip0, sizes0)
    ok = g == want and c == (chip0 * g + grid0 // 2) // grid0 and all(abs(x - y) < 1e-6 for x, y in zip(sz, sizes0)) \
        and magic == 0x43300000
    if small and g < grid0:
        ok = ok and (w + 3) * g <= 22 * 10 + 1e-6 and (h + 3) * g <= 18 * 10 + 1e-6 or g == m.MIN_GRID
    print(f'{name:36} grid {g:2} chip {c:2} sizes {[round(x, 2) for x in sz]} {"ok" if ok else "ERROR"}')
    errors += not ok
print(f'{errors} errors')
sys.exit(1 if errors else 0)
