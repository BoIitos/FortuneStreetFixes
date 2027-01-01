"""Tests DistrictNameColumn on the original layouts: alone, twice, together with EightShopDistricts (both
orders), and that a layout changed by something else is refused.

Usage: test_district_name_column.py <folder with an extracted game_board_XX.arc>   (the folder that holds arc/)
"""
import os, sys, struct, shutil, tempfile
here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [here, os.path.join(os.path.dirname(here), 'mod')]
import DistrictNameColumn as m
import EightShopDistricts as shops

src = sys.argv[1]
MINIMAP_RIGHT = -194.0 + 110.0        # largest mini map with MiniMapScale


def panes(path):
    """name -> (translate x, width) for all panes of a layout."""
    data = open(path, 'rb').read()
    result = {}
    o = 0x10
    for _ in range(struct.unpack('>H', data[0xE:0x10])[0]):
        size = struct.unpack('>I', data[o + 4:o + 8])[0]
        if data[o:o + 4] in m.PANES:
            name = bytes(data[o + 0xC:o + 0x1C]).split(b'\0')[0]
            result[name] = (struct.unpack_from('>f', data, o + m.TRANSLATE_X)[0], struct.unpack_from('>f', data, o + m.WIDTH)[0])
        o += size
    return result


def check(folder, with_shops):
    scene = panes(os.path.join(folder, m.SCENE_LAYOUT))
    row = panes(os.path.join(folder, m.ROW_LAYOUT))
    layouts = {m.SCENE_LAYOUT: scene, m.ROW_LAYOUT: row}
    for layout, pane, field, orig, new in m.CHANGES:
        value = layouts[layout][pane][0 if field == m.TRANSLATE_X else 1]
        assert abs(value - new) < 0.01, (layout, pane, field, value, new)
    left, width = scene[b'n_b'][0], row[b'p_w_00'][1]
    assert abs(left + width - 42.0) < 0.01                                  # right edge of the rows unchanged
    assert abs(scene[b'w_00'][0] - (left + width / 2)) < 0.01               # background centered on the rows
    assert scene[b'n_arrow01'][0] == scene[b'n_arrow02'][0] == scene[b'w_00'][0]
    assert scene[b'w_00'][0] - scene[b'w_00'][1] / 2 >= MINIMAP_RIGHT       # clear of the mini map
    assert abs(row[b't_tag01_b'][1] * m.TEXT_SCALE - width) < 0.01          # text box as wide as the row
    if with_shops:
        assert b'n_shop08' in scene and abs(scene[b'n_sub'][0] - shops.SHOP_LEGEND_X) < 0.01


def prepared():
    tmp = tempfile.mkdtemp()
    shutil.copytree(os.path.join(src, 'arc'), os.path.join(tmp, 'arc'))
    return tmp


checks = 0
for order in ('alone', 'twice', 'shops first', 'names first'):
    tmp = prepared()
    try:
        if order == 'shops first':
            shops.modify_shop_layout(None, None, [], tmp)
        m.modify_board_arc(None, None, [], tmp)
        if order == 'twice':
            m.modify_board_arc(None, None, [], tmp)
        if order == 'names first':
            shops.modify_shop_layout(None, None, [], tmp)
        check(tmp, 'first' in order)
        checks += 1
    finally:
        shutil.rmtree(tmp)

tmp = prepared()
try:
    path = os.path.join(tmp, m.ROW_LAYOUT)
    data = bytearray(open(path, 'rb').read())
    o = data.index(b'pic1')                                                 # first picture pane: p_w_00
    assert data[o + 0xC:o + 0x12] == b'p_w_00'
    struct.pack_into('>f', data, o + m.WIDTH, 100.0)
    open(path, 'wb').write(data)
    try:
        m.modify_board_arc(None, None, [], tmp)
        raise AssertionError('changed layout was not refused')
    except RuntimeError as e:
        assert 'unexpected value' in str(e), e
    checks += 1
finally:
    shutil.rmtree(tmp)
print(f'{checks} checks passed')
