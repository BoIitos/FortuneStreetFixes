"""Checks the square layout of a looping board, as the game places it.

Usage: check_looping.py <board.frb | board.yaml> [radius] [verticalSquareCount] [horizontalPadding]

With a .yaml, the .frb (frbFile1) and the looping parameters are taken from it; numbers on the command
line override them. The looping mode comes from the board file header, as in the game: 0 none, 2 Vertical
(cylinder, original boards), 1 Both (sphere, needs the LoopingSphere mod). Without a looping section in
the yaml, CSMM writes no parameters and the game uses radius 30, padding 1 and 16 squares per loop.

Reports:
- mode 1: squares beyond the poles (Y outside -N/4 to N/4 with N = verticalSquareCount, Y in units of 64);
  they would lie on the far side of the sphere, on top of other squares;
- squares closer than OVERLAP to each other (they overlap);
- for every square, the direction (as GetTileDir computes it, 0 up to 7 up-left) of each square a waypoint
  leads to: none (too far away or on the same spot), mirrored (in looping modes, more than 96 map units
  = 15 world units away in local x or z), or two squares in the same direction (one arrow is lost and
  only one of them can be chosen with the control pad).
Only the original rotation of each square is used. In mode 1 the game turns squares about their up axis
to face the current player's square (GameTile::RefreshRotate, steps of 90 degrees with LoopingSphere);
that turns all directions of a square by the same amount, so the result stays valid.
"""
import os, re, sys, math, struct

OVERLAP = 8.0         # world units; a square is about 10 wide (64 map units on a flat board)
DIRS = ['up', 'up-right', 'right', 'down-right', 'down', 'down-left', 'left', 'up-left', 'none']


def read_yaml(path):
    text = open(path, encoding='utf-8').read()
    frb = re.search(r'^frbFile1:\s*(\S+)', text, re.M)
    params = {}
    block = re.search(r'^looping:\s*\n((?:[ \t]+.*\n?)*)', text, re.M)
    if block:
        for key in ('mode', 'radius', 'horizontalPadding', 'verticalSquareCount'):
            v = re.search(rf'^\s+{key}:\s*(\S+)', block.group(1), re.M)
            if v: params[key] = v.group(1)
    return os.path.join(os.path.dirname(path), frb.group(1) + '.frb'), params


def read_frb(path):
    d = open(path, 'rb').read()
    mode = struct.unpack('>H', d[0x2A:0x2C])[0]
    count = struct.unpack('>H', d[0x3C:0x3E])[0]
    squares = []
    for i in range(count):
        o = 0x40 + i * 0x20
        x, y = struct.unpack('>hh', d[o + 2:o + 6])
        ways = [tuple(b for b in d[o + 8 + 4 * k:o + 12 + 4 * k]) for k in range(4)]
        squares.append((x, y, [w for w in ways if w[0] != 0xFF], d[o + 1]))
    return mode, squares


def rotation(x, y, z):
    """Rz Ry Rx, as GetTileDir builds it."""
    sx, cx, sy, cy, sz, cz = math.sin(x), math.cos(x), math.sin(y), math.cos(y), math.sin(z), math.cos(z)
    return [[cz * cy, sx * cz * sy - cx * sz, cx * cz * sy + sx * sz],
            [sz * cy, sx * sz * sy + cx * cz, cx * sz * sy - sx * cz],
            [-sy, cy * sx, cy * cx]]


def place(mode, x, y, radius, count, padding):
    """CalcTilePos: position and rotation of a square; mode 1 with the LoopingSphere patch."""
    a = math.pi * (x / 64) / (count / 2)
    b = math.pi * (y / 64) / (count / 2)
    if mode == 1:
        return [radius * math.sin(a) * math.cos(b), radius * math.cos(a) * math.cos(b), radius * math.sin(b)], (b, 0, -a)
    if mode == 2:
        return [10 * x / 64 * padding, radius * math.cos(b), radius * math.sin(b)], (b, 0, 0)
    return [10 * x / 64, 0.0, 10 * y / 64], (0, 0, 0)


far_away = []


def tile_dir(mode, p, rot, q):
    """GetTileDir: direction of q seen from a square at p with rotation rot. In looping modes a square more
    than 96 map units away in local x or z is taken as lying across the seam and its direction mirrored;
    such cases are collected in far_away."""
    m = rotation(*rot)
    v = [q[k] - p[k] for k in range(3)]
    lx = sum(m[k][0] * v[k] for k in range(3))
    lz = sum(m[k][2] * v[k] for k in range(3))
    dx, dz = int(64 * lx / 10), int(64 * lz / 10)
    if abs(dx) > 96 or abs(dz) > 96:
        if mode not in (1, 2):
            return 8
        far_away.append((dx, dz))
        if dx == 0: dz = -dz
        elif dz == 0: dx = -dx
        else: dz, dx = -dz, 0
    if dx == 0 and dz == 0: return 8
    if dx == 0: return 4 if dz >= 0 else 0
    if dz == 0: return 2 if dx >= 0 else 6
    if dz < 0: return 1 if dx > 0 else 7
    return 3 if dx > 0 else 5


def main():
    path = sys.argv[1]
    params = {}
    if path.lower().endswith('.yaml'):
        path, params = read_yaml(path)
    mode, squares = read_frb(path)
    radius = float(sys.argv[2]) if len(sys.argv) > 2 else float(params.get('radius', 30))
    count = float(sys.argv[3]) if len(sys.argv) > 3 else float(params.get('verticalSquareCount', 16))
    padding = float(sys.argv[4]) if len(sys.argv) > 4 else float(params.get('horizontalPadding', 1))
    names = {0: 'none', 1: 'Both (sphere)', 2: 'Vertical (cylinder)'}
    print(f'{os.path.basename(path)}: {len(squares)} squares, looping mode {mode} {names.get(mode, "?")}, '
          f'radius {radius:g}, verticalSquareCount {count:g}, horizontalPadding {padding:g}')
    yaml_mode = params.get('mode')
    if mode and not params and not sys.argv[2:]:
        print('  note: no looping parameters given, the game uses the defaults above')
    if yaml_mode and {'Both': 1, 'Vertical': 2}.get(yaml_mode) != mode:
        print(f'  note: the yaml says mode {yaml_mode}, the board file header says {mode}; the game uses the header')
    problems = 0

    placed = [place(mode, x, y, radius, count, padding) for x, y, _, _ in squares]
    if mode == 1:
        limit = count / 4
        for i, (x, y, _, _) in enumerate(squares):
            if abs(y / 64) > limit + 1e-6:
                problems += 1
                print(f'  square {i} (Y {y / 64:g}): beyond the pole, |Y| must be at most {limit:g}')
        print(f'  horizontal loop: {count:g} columns; spacing at Y = 0: {2 * math.pi * radius / count:.1f}, '
              f'vertical spacing: {2 * math.pi * radius / count:.1f}')
    elif mode == 2:
        print(f'  vertical loop: {count:g} rows, spacing {2 * math.pi * radius / count:.1f}; horizontal spacing {10 * padding:.1f}')

    for i in range(len(squares)):
        for j in range(i + 1, len(squares)):
            dist = math.dist(placed[i][0], placed[j][0])
            if dist < OVERLAP:
                problems += 1
                print(f'  squares {i} and {j}: {dist:.1f} apart, they overlap')

    for i, (x, y, ways, _) in enumerate(squares):
        targets = sorted({t for w in ways for t in w if t != 0xFF} | {w[0] for w in ways})
        seen = {}
        for t in targets:
            if t >= len(squares):
                continue
            far_away.clear()
            d = tile_dir(mode, placed[i][0], placed[i][1], placed[t][0])
            far = math.dist(placed[i][0], placed[t][0])
            if far_away:
                problems += 1
                print(f'  square {i} -> {t}: {far:.1f} apart, more than 96 map units in local x or z '
                      f'{far_away[0]}; the game mirrors the direction ({DIRS[d]})')
            if d == 8:
                problems += 1
                print(f'  square {i} -> {t}: no direction ({far:.1f} apart)')
                continue
            if d in seen:
                problems += 1
                print(f'  square {i}: {seen[d]} and {t} both lie {DIRS[d]}')
            seen[d] = t
    print('no problems found' if not problems else f'{problems} problems')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
