import pycsmm
import os
import struct

MODID = __name__

# District overview with the stock prices (Game::AreaUI, ui_game_018_scene.brlyt in game_board*.arc): the
# district names are the rows of a menu, one ui_game_018c.brlyt per row, linked to n_b_01-05. Each row is a
# button p_w_00 of 90 units (top left origin at n_b, x = -48, so -48 .. 42) with the name in t_tag01_b, a text
# box of 75 units scaled by 1.2 (90 units), centered. Longer names wrap and no longer fit the row ("Nordwest-
# afrika" is 106 units in the game font).
# The price and player columns follow right of the names up to x = 281 (AreaUI::Open sets the x of n_00 by the
# number of players, 0 with four), and only about +-284 are visible in 4:3, so the column can only grow to the
# left: the mini map is centered at x = -194 and at most 220 units wide (MiniMapScale), so it ends at -84.
# Widen the rows, their text box and the background window w_00 by 32 units to the left, and center the
# scroll arrows above them again. The font stays as it is. The layouts are the same in all language archives.
WIDEN = 32.0
SCENE_LAYOUT = 'arc/blyt/ui_game_018_scene.brlyt'
ROW_LAYOUT = 'arc/blyt/ui_game_018c.brlyt'
TEXT_SCALE = 1.2                      # t_tag01_b

TRANSLATE_X = 0x24                    # pane: translate x (float)
WIDTH = 0x44                          # pane: size width (float)

# (layout, pane name, field, original value, new value)
CHANGES = [
	(SCENE_LAYOUT, b'n_b', TRANSLATE_X, -48.0, -48.0 - WIDEN),                    # rows start further left
	(SCENE_LAYOUT, b'w_00', TRANSLATE_X, -3.0, -3.0 - WIDEN / 2),                 # background window
	(SCENE_LAYOUT, b'w_00', WIDTH, 94.0, 94.0 + WIDEN),
	(SCENE_LAYOUT, b'n_arrow01', TRANSLATE_X, -3.0, -3.0 - WIDEN / 2),            # scroll arrows
	(SCENE_LAYOUT, b'n_arrow02', TRANSLATE_X, -3.0, -3.0 - WIDEN / 2),
	(ROW_LAYOUT, b'p_w_00', WIDTH, 90.0, 90.0 + WIDEN),                           # row button
	(ROW_LAYOUT, b'p_w_01', WIDTH, 90.0, 90.0 + WIDEN),                           # its top and bottom line
	(ROW_LAYOUT, b'p_w_02', WIDTH, 90.0, 90.0 + WIDEN),
	(ROW_LAYOUT, b't_tag01_b', WIDTH, 75.0, 75.0 + WIDEN / TEXT_SCALE),           # name
]
PANES = (b'pan1', b'pic1', b'txt1', b'wnd1', b'bnd1')


def change_layout(data, layout):
	"""Returns the brlyt with the CHANGES of this layout applied (absolute values, so applying twice is fine)."""
	data = bytearray(data)
	found = set()
	o = 0x10
	for _ in range(struct.unpack('>H', data[0xE:0x10])[0]):
		size = struct.unpack('>I', data[o + 4:o + 8])[0]
		if data[o:o + 4] in PANES:
			name = bytes(data[o + 0xC:o + 0x1C]).split(b'\0')[0]
			for target, pane, field, orig, new in CHANGES:
				if target == layout and pane == name:
					current = struct.unpack_from('>f', data, o + field)[0]
					if abs(current - orig) > 0.01 and abs(current - new) > 0.01:
						raise RuntimeError(f'{MODID}: unexpected value {current} in {layout} {name.decode()} (expected {orig})')
					struct.pack_into('>f', data, o + field, new)
					found.add((pane, field))
		o += size
	missing = [pane.decode() for target, pane, field, _, _ in CHANGES if target == layout and (pane, field) not in found]
	if missing:
		raise RuntimeError(f'{MODID}: {layout} has no pane {", ".join(missing)}')
	return bytes(data)


def modify_board_arc(root, gameInstance, modList, extractedPath):
	for layout in (SCENE_LAYOUT, ROW_LAYOUT):
		path = os.path.join(extractedPath, layout)
		with open(path, 'rb') as f:
			data = f.read()
		with open(path, 'wb') as f:
			f.write(change_layout(data, layout))


class Mod(pycsmm.CSMMMod, pycsmm.ArcFileInterface):
	def __init__(self):
		pycsmm.CSMMMod.__init__(self)
		pycsmm.ArcFileInterface.__init__(self)
	def modId(self):
		return MODID
	def modifyArcFile(self):
		arcs = {}
		for locale in pycsmm.FS_LOCALES:
			upper = pycsmm.localeToUpper(locale)
			arc = f'files/game/lang{upper}/game_board_{upper}.arc' if upper else 'files/game/game_board.arc'
			arcs[arc] = modify_board_arc
		return arcs

mod = Mod()
