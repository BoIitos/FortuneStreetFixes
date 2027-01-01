"""Tests VacantPlotCount: runs Gm::Board::SetAkichiMode of a Boom Street main.dol in unicorn, with the patch.

Usage: test_vacant_count.py <main.dol of Boom Street>   (needs: pip install unicorn)

Place::Init (loads a square from the board file), GetRandom and RecalcAll are replaced by stubs; the
function itself and Place::InitVacant run as in the game.
"""
import os, sys, struct, random
from collections import Counter
here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [here, os.path.join(os.path.dirname(here), 'mod')]
from unicorn import *
from unicorn.ppc_const import *
from offline_check import DolFile
import VacantPlotCount as m

SET_AKICHI_MODE = 0x80084B9C
PLACE_INIT = 0x8008EC24
RECALC_ALL = 0x8007E6E0
LIMIT = 0x5428
CODE = 0x80390000
BOARD = 0x80600000
STACK = 0x80700000
RET = 0x80001800
BLR, LOOP = 0x4E800020, 0x48000000

dol = DolFile(sys.argv[1])
mu = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
mu.mem_map(0x80000000, 0x01000000)
for offset, start, size in dol.sections:
    if size and start < 0x81000000:
        mu.mem_write(start, dol.data[offset:offset + size])


def word(addr, value):
    mu.mem_write(addr, struct.pack('>I', value))


def read(addr):
    return struct.unpack('>i', mu.mem_read(addr, 4))[0]


for addr, orig, new in m.PATCHES:
    assert read(addr) & 0xFFFFFFFF == orig
    word(addr, new)
code = m.assemble(CODE, lambda addr: addr)
for i, w in enumerate(code.words()):
    word(CODE + 4 * i, w)
for addr, orig, label, link in m.HOOKS:
    assert read(addr) & 0xFFFFFFFF == orig
    word(addr, 18 << 26 | (code.labels[label] - addr) & 0x03FFFFFC | int(link))
for stub in (PLACE_INIT, m.GET_RANDOM, RECALC_ALL):
    word(stub, BLR)
word(RET, LOOP)

types = []
rng = random.Random(1)
calls = Counter()


def on_code(uc, addr, size, user):
    if addr == PLACE_INIT:          # r3 = square, r4 = index
        place = uc.reg_read(UC_PPC_REG_3)
        uc.mem_write(place, bytes(m.PLACE_SIZE))
        uc.mem_write(place + m.PLACE_TYPE, bytes([types[uc.reg_read(UC_PPC_REG_4)]]))
        calls['init'] += 1
    elif addr == m.GET_RANDOM:
        n = uc.reg_read(UC_PPC_REG_3)
        assert 0 < n < 0x10000, n
        uc.reg_write(UC_PPC_REG_3, rng.randrange(n))
        calls['random'] += 1


mu.hook_add(UC_HOOK_CODE, on_code, begin=PLACE_INIT, end=PLACE_INIT)
mu.hook_add(UC_HOOK_CODE, on_code, begin=m.GET_RANDOM, end=m.GET_RANDOM)


def run(board_types, mode):
    """Returns (types after SetAkichiMode, vacant count, limit)."""
    types[:] = board_types
    calls.clear()
    mu.mem_write(BOARD, bytes(0x5430))
    word(BOARD + m.PLACE_COUNT, len(board_types))
    for reg in range(14, 32):
        mu.reg_write(UC_PPC_REG_0 + reg, 0xDEAD0000 + reg)
    mu.reg_write(UC_PPC_REG_1, STACK)
    mu.reg_write(UC_PPC_REG_2, 0x80820000)
    mu.reg_write(UC_PPC_REG_3, BOARD)
    mu.reg_write(UC_PPC_REG_4, mode)
    mu.reg_write(UC_PPC_REG_LR, RET)
    mu.emu_start(SET_AKICHI_MODE, RET, count=200000)
    assert mu.reg_read(UC_PPC_REG_PC) == RET
    assert mu.reg_read(UC_PPC_REG_1) == STACK
    for reg in range(14, 32):                         # callee-saved registers restored
        assert mu.reg_read(UC_PPC_REG_0 + reg) == 0xDEAD0000 + reg, reg
    assert calls['init'] == len(board_types)
    after = [mu.mem_read(BOARD + i * m.PLACE_SIZE + m.PLACE_TYPE, 1)[0] for i in range(len(board_types))]
    return after, read(BOARD + m.VACANT), read(BOARD + LIMIT)


SHARE = (0, 20, 50, 100)
checks = 0
for shops, vacant, other in [(36, 0, 12), (36, 6, 12), (36, 12, 12), (60, 0, 20), (60, 4, 20), (100, 0, 20),
                             (10, 0, 4), (0, 8, 4), (24, 24, 8), (8, 20, 4), (1, 0, 0), (0, 0, 5)]:
    layout = [0] * shops + [0x30] * vacant + [0x01] * other     # 0x01: bank, never changed
    for trial in range(30):
        rng.shuffle(layout)
        for mode in range(4):
            after, count, limit = run(layout, mode)
            eligible = shops + vacant
            target = (eligible * SHARE[mode] + 50) // 100
            if mode == m.CAP_MODE:
                target = min(target, m.CAP)
            expected = max(vacant, target)
            assert count == expected, (shops, vacant, mode, count, expected)
            assert sum(t == 0x30 for t in after) == expected
            for before, now in zip(layout, after):
                assert now == before or (before == 0 and now == 0x30), (before, now)
            assert limit == (-1 if expected > 18 else 3), (expected, limit)
            if mode == m.CAP_MODE and vacant <= m.CAP:
                assert limit == 3
            checks += 1

# every shop is equally likely to become a vacant plot
picked = Counter()
layout = [0] * 30 + [0x30] * 5 + [0x01] * 5
runs = 3000
for trial in range(runs):
    after, count, limit = run(layout, 1)          # target round(0.2 * 35) = 7: 2 shops added
    for i, t in enumerate(after):
        if layout[i] == 0 and t == 0x30:
            picked[i] += 1
assert sum(picked.values()) == 2 * runs
mean = 2 * runs / 30
assert all(abs(picked[i] - mean) < 0.3 * mean for i in range(30)), picked
checks += 1
print(f'{checks} checks passed')
