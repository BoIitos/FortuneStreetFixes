import struct, sys

def lz11_decompress(d):
    assert d[0] == 0x11
    size = d[1] | d[2] << 8 | d[3] << 16; p = 4
    if size == 0: size = struct.unpack('<I', d[4:8])[0]; p = 8
    out = bytearray()
    while len(out) < size:
        flags = d[p]; p += 1
        for bit in range(8):
            if len(out) >= size: break
            if not flags & (0x80 >> bit):
                out.append(d[p]); p += 1; continue
            b = d[p]; ind = b >> 4
            if ind == 0:
                n = ((b & 0xF) << 4 | d[p+1] >> 4) + 0x11; disp = ((d[p+1] & 0xF) << 8 | d[p+2]) + 1; p += 3
            elif ind == 1:
                n = ((b & 0xF) << 12 | d[p+1] << 4 | d[p+2] >> 4) + 0x111; disp = ((d[p+2] & 0xF) << 8 | d[p+3]) + 1; p += 4
            else:
                n = ind + 1; disp = ((b & 0xF) << 8 | d[p+1]) + 1; p += 2
            for _ in range(n): out.append(out[-disp])
    return bytes(out)

def be16(d, o): return struct.unpack('>H', d[o:o+2])[0]
def be32(d, o): return struct.unpack('>I', d[o:o+4])[0]
def bes32(d, o): return struct.unpack('>i', d[o:o+4])[0]
def name_at(d, o):  # BRRES names: pointer to string, length stored before
    e = d.index(b'\0', o); return d[o:e].decode('ascii', 'replace')

def group(d, off):
    """index group at off: returns list of (name, data offset)"""
    total = be32(d, off); n = be32(d, off + 4); res = []
    for i in range(1, n + 1):
        e = off + 8 + 16 * i
        nm = bes32(d, e + 8); da = bes32(d, e + 12)
        res.append((name_at(d, off + nm), off + da))
    return res

def brres_entries(d):
    assert d[:4] == b'bres'
    root = be16(d, 0xC)
    assert d[root:root+4] == b'root'
    out = {}
    for folder, off in group(d, root + 8):
        out[folder] = group(d, off)
    return out

if __name__ == '__main__':
    raw = open(sys.argv[1], 'rb').read()
    d = lz11_decompress(raw) if raw[0] == 0x11 else raw
    if len(sys.argv) > 2: open(sys.argv[2], 'wb').write(d)
    for folder, items in brres_entries(d).items():
        print(folder, len(items))
        for nm, off in items:
            print('   ', nm, hex(off), d[off:off+4], be32(d, off + 4))

def mdl0_sections(d, off):
    ver = be32(d, off + 8); n = {8: 11, 9: 11, 10: 14, 11: 14}[ver]
    secs = [bes32(d, off + 0x10 + 4 * i) for i in range(n)]
    return ver, [off + s if s else 0 for s in secs]

def vertex_boxes(d, off):
    ver, secs = mdl0_sections(d, off)
    res = []
    if not secs[2]: return res
    for nm, vo in group(d, secs[2]):
        comp = be32(d, vo + 0x14); fmt = be32(d, vo + 0x18); cnt = be16(d, vo + 0x1E)
        mn = struct.unpack('>3f', d[vo + 0x20:vo + 0x2C]); mx = struct.unpack('>3f', d[vo + 0x2C:vo + 0x38])
        res.append((nm, cnt, fmt, mn, mx))
    return res

def lz11_compress(d):
    """LZ77 type 0x11 (as .cmpres): greedy matches, window 4096, length 3..0x10110"""
    n = len(d)
    out = bytearray([0x11, n & 0xFF, n >> 8 & 0xFF, n >> 16 & 0xFF]) if n < 1 << 24 else bytearray([0x11, 0, 0, 0]) + struct.pack('<I', n)
    heads = {}; p = 0
    while p < n:
        flag_pos = len(out); out.append(0); flags = 0
        for bit in range(8):
            if p >= n: break
            best_len = best_disp = 0
            if p + 3 <= n:
                key = d[p:p + 3]
                for q in reversed(heads.get(key, [])[-32:]):
                    if p - q > 4096: break
                    l = 3; m = min(0x10110, n - p)
                    while l < m and d[q + l] == d[p + l]: l += 1
                    if l > best_len: best_len, best_disp = l, p - q
                    if l == m: break
            if best_len >= 3:
                flags |= 0x80 >> bit; disp = best_disp - 1
                if best_len <= 0x10:
                    out += bytes([(best_len - 1) << 4 | disp >> 8, disp & 0xFF])
                elif best_len <= 0x110:
                    l = best_len - 0x11; out += bytes([l >> 4, (l & 0xF) << 4 | disp >> 8, disp & 0xFF])
                else:
                    l = best_len - 0x111; out += bytes([0x10 | l >> 12, l >> 4 & 0xFF, (l & 0xF) << 4 | disp >> 8, disp & 0xFF])
                step = best_len
            else:
                out.append(d[p]); step = 1
            for k in range(p, min(p + step, n - 2)):
                heads.setdefault(d[k:k + 3], []).append(k)
            p += step
        out[flag_pos] = flags
    while len(out) % 4: out.append(0)
    return bytes(out)
