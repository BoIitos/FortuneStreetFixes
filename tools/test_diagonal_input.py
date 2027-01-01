"""Tests DiagonalInput: Game::GPProcWalk::InputUI::procVirtualKey and procNoneVirtualKey, in unicorn.

Usage: test_diagonal_input.py <main.dol of Boom Street>   (needs: pip install unicorn)
Plays key sequences frame by frame on a square with given ways out (BranchDirections applied) and checks in
which frame the game reacts and where to; the original runs for comparison. SetProcOK, SetProcCancelKey and
SetProcAct are replaced and recorded. Also the selection with 1, 2 and A, the size of the arrows and the button help; set-up and matrix functions come from test_dir_place.py.
"""
import os, sys, struct
import test_dir_place as t
import DiagonalInput as m
from unicorn import *
from unicorn.ppc_const import *

mu = t.mu
CODE, INPUT, DATA, WALK = 0x81200000, 0x81300000, 0x81300100, 0x81300200
MANAGER, PROGRESS, AVATAR = 0x81310000, 0x81320000, 0x81330000
OK, CANCEL, ACT = 0x80096F64, 0x80096FE4, 0x80097068
w32 = lambda addr, v: mu.mem_write(addr, struct.pack('>I', v & 0xFFFFFFFF))
r32 = lambda addr: struct.unpack('>I', mu.mem_read(addr, 4))[0]
code = m.assemble(CODE, lambda x: x)
mu.mem_write(CODE, b''.join(struct.pack('>I', w) for w in code.words()))
t.patch(True)
w32(0x8081794C, MANAGER); w32(MANAGER + 0x4A0, PROGRESS)
w32(PROGRESS + 0x284, t.TILEMAP); w32(PROGRESS + 0x408, 0); w32(PROGRESS + 0x288, AVATAR)
HUMAN, AI, HELP = 0x81340000, 0x81340100, 0x81350000
w32(HUMAN, m.INPUT_HUMAN_VTABLE); w32(AI, 0x80400000)
w32(INPUT, m.WALK_INPUT_VTABLE); w32(INPUT + 4, HUMAN); w32(INPUT + 0x40, WALK)

result = []
def record(uc, addr, size, ud):
    place = uc.reg_read(UC_PPC_REG_4)
    result.append(place if addr == OK else 'back' if addr == CANCEL else 'menu')
    uc.reg_write(UC_PPC_REG_PC, uc.reg_read(UC_PPC_REG_LR))
for addr in (OK, CANCEL, ACT):
    mu.hook_add(UC_HOOK_CODE, record, begin=addr, end=addr)

UP, DOWN, LEFT, RIGHT, B, MINUS, SWING, A, ONE, TWO = 0x400, 0x800, 0x1000, 0x2000, 0x20, 0x80, 0x40000000, 0x10, 0x100, 0x200
SAVED = [UC_PPC_REG_0 + n for n in range(14, 32)]
def play(neighbours, prev, keys, patched, steps=1):
    """neighbours = {square: direction}; returns (frame, square / 'back' / 'menu') of the first reaction, or None"""
    for site, original, label, link in m.HOOKS:
        w32(site, 18 << 26 | (code.labels[label] - site) & 0x03FFFFFC if patched else original)
        mu.ctl_remove_cache(site, site + 4)
    t.setup(neighbours, prev)
    for i in range(9): w32(t.TILES + i * 0x100 + 0x70, i)
    w32(AVATAR + 0x188, t.TILES); w32(AVATAR + 0x19C, t.TILES + prev * 0x100 if prev else 0)
    w32(PROGRESS + 0x41C, steps); w32(WALK + 0x48, 0)
    for frame, held in enumerate(keys):
        mu.mem_write(DATA, bytes(0x18)); w32(DATA + 0x10, held)
        mu.reg_write(UC_PPC_REG_1, t.STACK); mu.reg_write(UC_PPC_REG_2, 0x80820FA0); mu.reg_write(UC_PPC_REG_13, 0x8081CC80)
        for k, reg in enumerate(SAVED): mu.reg_write(reg, 0x1000 + k)
        mu.reg_write(UC_PPC_REG_LR, t.RET); mu.reg_write(UC_PPC_REG_3, INPUT); mu.reg_write(UC_PPC_REG_4, DATA)
        result.clear()
        mu.emu_start(m.PROC_KEY if held else m.PROC_NONE, t.RET, count=200000)
        assert mu.reg_read(UC_PPC_REG_1) == t.STACK and [mu.reg_read(r) for r in SAVED] == [0x1000 + k for k in range(18)]
        if result:
            if not held: assert mu.reg_read(UC_PPC_REG_3) == 1      # otherwise the caller drops the input
            assert len(result) == 1
            return frame, result[0]
        if not held: assert mu.reg_read(UC_PPC_REG_3) == 0 or patched
    return None

errors = 0
def check(name, want, got):
    global errors
    if want != got:
        errors += 1; print('ERROR', name, 'expected', want, 'got', got)
W = m.WAIT
three = {1: 0, 2: 1, 3: 2}               # squares above, above right, right
check('original: up one frame early', (0, 1), play(three, None, [UP, UP | RIGHT], False))
check('original: both at once', (0, 2), play(three, None, [UP | RIGHT], False))
for n in range(1, W + 1):
    check(f'up {n} frames early', (n, 2), play(three, None, [UP] * n + [UP | RIGHT] * 3, True))
    check(f'right {n} frames early', (n, 2), play(three, None, [RIGHT] * n + [UP | RIGHT] * 3, True))
    check(f'rolled over after {n}', (n, 2), play(three, None, [UP] * n + [RIGHT] * 3, True))
    check(f'tap of {n}', (n, 1), play(three, None, [UP] * n + [0] * 3, True))
    check(f'tap of {n}, swinging', (n, 1), play(three, None, [UP] * n + [SWING] * 3, True))
    check(f'B while waiting {n}', (n, 'back'), play(three, None, [UP] * n + [UP | B], True))
    check(f'minus while waiting {n}', (n, 'menu'), play(three, None, [UP] * n + [UP | MINUS], True))
check('both at once', (0, 2), play(three, None, [UP | RIGHT], True))
check('up held', (W, 1), play(three, None, [UP] * 20, True))
check('right held', (W, 3), play(three, None, [RIGHT] * 20, True))
check('no key', None, play(three, None, [0] * 5, True))
check('up, then left, no diagonal between', (3, 5), play({1: 0, 2: 1, 5: 6}, None, [UP] * 3 + [LEFT] * 20, True))
check('the same, with a diagonal beside left', (3 + W, 5), play({1: 0, 2: 1, 5: 6, 6: 5}, 1, [UP] * 3 + [LEFT] * 20, True))
# way back above, way out diagonally: "up" waits before going back
check('up is the way back', (W, 'back'), play({1: 0, 2: 1}, 1, [UP] * 20, True))
check('up right beside the way back', (2, 2), play({1: 0, 2: 1}, 1, [UP] * 2 + [UP | RIGHT], True))
# 1 and 2 select, A confirms
selected = lambda: r32(code.labels['selected'])
def select(name, neighbours, prev, keys, want, want_selected=None):
    check(name, want, play(neighbours, prev, keys, True))
    if want_selected is not None: check(name + ' (arrow)', want_selected, selected())
select('A without a selection', three, None, [A, 0, A], None, 0)
select('1 once', three, None, [ONE, 0, 0], None, 1)
select('1 three times', three, None, [ONE, 0, ONE, 0, SWING, ONE, 0], None, 3)
select('1 goes round', three, None, [ONE, 0] * 4, None, 1)
select('1 three times, no pause', three, None, [ONE, ONE, 0], None, 2)
for n in (1, 2, 3):
    select(f'1 {n} times, A', three, None, [ONE, 0] * n + [0] * 30 + [A], (2 * n + 30, n))
select('2 once', three, None, [TWO, 0], None, 3)
select('2 four times', three, None, [TWO, 0] * 4, None, 3)
select('1, 1, 2, A', three, None, [ONE, ONE, TWO, 0, A], (4, 1))
select('2, one way', {1: 7}, None, [TWO, 0, TWO], None, 8)
select('2, up only', {1: 0}, None, [TWO, 0, TWO], None, 1)
select('plus does nothing', three, None, [0x40, 0], None, 0)
select('A, only one way', {1: 7}, None, [0, A], (1, 1))
select('A, only one way beside the way back', {1: 0, 2: 3}, 1, [A], (0, 2))
select('A, two ways beside the way back', {1: 0, 2: 3, 3: 5}, 1, [A], None, 0)
select('selection dropped by the control pad', {1: 0, 2: 1}, None, [ONE, DOWN, 0, A], None, 0)
select('control pad with a selection', three, None, [ONE, 0, UP | RIGHT], (2, 2))
select('step back with a selection', three, None, [ONE, 0, B], (2, 'back'))
select('way back is not offered', {1: 0, 2: 1}, 1, [ONE, 0, ONE, 0], None, 2)
select('only one way, across the wrap', {1: 7}, None, [ONE, 0, ONE, 0, A], (4, 1))
play(three, None, [ONE, 0], True); play(three, None, [0], True)
check('selection gone after a step', 0, selected())
# button help: 1 while walking, A instead of minus with a selection, nothing for the AI and after walking
def help_after(keys, before=(-1, -1, -1, 5, -1, 6), state=0, who=HUMAN, ways=three):
    w32(INPUT + 4, who); play(ways, None, keys, True); w32(INPUT + 4, HUMAN)
    if state:
        w32(WALK + m.WALK_STATE, state)
        mu.reg_write(UC_PPC_REG_1, t.STACK); mu.reg_write(UC_PPC_REG_LR, t.RET); mu.reg_write(UC_PPC_REG_3, INPUT); mu.reg_write(UC_PPC_REG_4, DATA)
        mu.emu_start(m.PROC_NONE, t.RET, count=10000); w32(WALK + m.WALK_STATE, 0)
    return synthes(before)
def synthes(before):
    for i, v in enumerate(before): w32(HELP + m.HELP_BUTTONS + 4 * i, v)
    mu.reg_write(UC_PPC_REG_1, t.STACK); mu.reg_write(UC_PPC_REG_3, HELP)
    mu.emu_start(m.SYNTHES, m.SYNTHES_NEXT, count=100)
    assert mu.reg_read(UC_PPC_REG_3) == HELP and mu.reg_read(UC_PPC_REG_1) == t.STACK - 0xF0
    return struct.unpack('>6i', mu.mem_read(HELP + m.HELP_BUTTONS, 24))
M1, MA = r32(code.labels['message_1']), r32(code.labels['message_a'])
check('help while walking', (M1, -1, -1, 5, -1, 6), help_after([0]))
check('help with a selection', (M1, -1, -1, -1, MA, 6), help_after([ONE, 0]))
check('help on the way', (M1, -1, -1, 5, -1, 6), help_after([ONE, 0], state=2))
check('help after dropping the selection', (M1, -1, -1, 5, -1, 6), help_after([ONE, DOWN, 0], (M1, -1, -1, 5, MA, 6)))
check('help, only one way', (-1, -1, -1, 5, MA, 6), help_after([0], ways={1: 0}))
check('help on the way, only one way', (-1, -1, -1, 5, MA, 6), help_after([0], state=2, ways={1: 0}))
check('help on a single way, 1 pressed', (-1, -1, -1, 5, MA, 6), help_after([ONE, 0], ways={1: 0}))
help_after([ONE, 0]); check('arrow while walking', 1, selected())
synthes([-1] * 6); check('arrow after walking', 0, selected())
check('help after walking', (-1, -1, -1, 5, -1, 6), synthes((M1, -1, -1, 5, MA, 6)))
check('help of another window', (7, 8, -1, 5, 9, 6), synthes((7, 8, -1, 5, 9, 6)))
check('help for the AI', (-1, -1, -1, 5, -1, 6), help_after([0], who=AI))
# arrows: selected one larger, others smaller, all unchanged without a selection
def arrow(direction, sel):
    w32(code.labels['selected'], sel); frame = t.STACK
    w32(frame + 0x2E4, 8); w32(frame + 0x188, direction)
    mu.mem_write(frame + 0x94, struct.pack('>3f', 2.0, 1.0, 0.0))
    mu.reg_write(UC_PPC_REG_1, frame); mu.reg_write(UC_PPC_REG_FPR0 + 24, struct.unpack('>Q', struct.pack('>d', 2.0))[0])
    mu.emu_start(m.ARROW_SCALE, m.ARROW_SCALE_NEXT, count=100)
    return [round(v, 4) for v in struct.unpack('>3f', mu.mem_read(frame + 0x94, 12))]
check('arrow, no selection', [2.0, 1.0, 2.0], arrow(1, 0))
check('arrow, selected', [2 * m.SELECTED_SCALE, 1.0, 2 * m.SELECTED_SCALE], arrow(1, 2))
check('arrow, another selected', [2 * m.OTHER_SCALE, 1.0, 2 * m.OTHER_SCALE], arrow(1, 1))
# all four diagonals, both orders
PAD = {0: UP, 2: RIGHT, 4: DOWN, 6: LEFT}
for diagonal in (1, 3, 5, 7):
    p, q = diagonal - 1, (diagonal + 1) % 8
    for first, second in ((p, q), (q, p)):
        check(f'diagonal {diagonal}', (2, 2), play({1: p, 2: diagonal, 3: q}, None, [PAD[first]] * 2 + [PAD[first] | PAD[second]], True))
# everywhere else nothing changes: every set of ways out, every single direction held or tapped
same = waited = 0
for bits in range(1, 256):
    dirs = [d for d in range(8) if bits >> d & 1]
    if len(dirs) > 4: continue
    neighbours = {i + 1: d for i, d in enumerate(dirs)}
    prevs = [None] + ([1] if len(dirs) > 1 else [])
    for prev in prevs:
        if prev is None and len(dirs) == 4: continue       # one waypoint leads to three squares at most
        for d, key in PAD.items():
            old, new = play(neighbours, prev, [key] * 12, False), play(neighbours, prev, [key] * 12, True)
            # squares of the diagonal ways out beside d; without a square straight ahead the original may turn
            # to one of them (no need to wait) or, between two of them, to another square (wait as well)
            beside = {n for n, e in neighbours.items() if n != prev and e in ((d + 1) % 8, (d + 7) % 8)}
            wait = old and beside - {old[1]}
            want = (W, old[1]) if wait else old
            check(f'{neighbours} from {prev}, direction {d}', want, new)
            same += not wait; waited += bool(wait)
# other input windows share procNoneVirtualKey
w32(INPUT, 0x80400000); result.clear()
mu.reg_write(UC_PPC_REG_LR, t.RET); mu.reg_write(UC_PPC_REG_3, INPUT); mu.reg_write(UC_PPC_REG_4, DATA)
mu.emu_start(m.PROC_NONE, t.RET, count=1000)
check('other window without a key', (0, []), (mu.reg_read(UC_PPC_REG_3), result))
print(f'{same} cases without and {waited} with a diagonal way out next to the direction, {errors} errors')
sys.exit(1 if errors else 0)
