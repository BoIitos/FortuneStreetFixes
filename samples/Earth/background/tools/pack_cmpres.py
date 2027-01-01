"""pack_cmpres.py <in.brres> <out.cmpres> [model ...]: compress a BRRES as .cmpres (LZ77 type 0x11),
check that the given models exist and that the round trip gives the same file."""
import sys
from brres import lz11_compress, lz11_decompress, brres_entries
d = open(sys.argv[1], 'rb').read()
entries = brres_entries(d)
models = dict(entries.get('3DModels(NW4R)', []))
missing = [m for m in sys.argv[3:] if m not in models]
assert not missing, f'models missing: {missing}'
c = lz11_compress(d)
assert lz11_decompress(c) == d
open(sys.argv[2], 'wb').write(c)
print(f'{len(d)} -> {len(c)} bytes; models {sorted(models)}; textures {sorted(n for n, _ in entries.get("Textures(NW4R)", []))}')
