import pycsmm
import os
import struct
from FortuneStreetFixesCommon import Asm, Dol, ha

MODID = __name__

# Boom Street addresses
REFRESH_SIZE = 0x800B0A50            # Game::MiniMapMap::Refresh   lwz r3, 0x50(r25) (pane size from here on)
REFRESH_SIZE_NEXT = 0x800B0A54

# Game::MiniMapMap::Refresh (mini map in game and in the board selection) measures the board in squares
# (width at DrawPane+0xF4, height at +0xF8) and knows two sizes: up to 12 squares a grid of 12 pixels,
# from 13 squares on a grid of 10 (DrawPane+0xD8 = 1). The pane is then (squares + 3) x grid large. The
# largest original boards are 19 squares wide and 15 high; wider custom boards (a planet of 32 columns)
# leave the frame of the board selection and cover much of the screen in game. For the small size, make
# the grid smaller so that the pane stays within (19 + 3) x (15 + 3) grids of 10: the grid (+0xDC, whole
# pixels, at least 4), which is also the size a chip is drawn with, and the drawn size of the larger chips
# (+0xE0) shrink by the same factor. +0xE4..+0xF0 are the size of a chip in texels of the chip texture
# (DrawSelf divides them by the texture size to pick the chip): they stay. Every user of the mini map
# (DrawPane::DrawSelf, MiniMapUI::GetTilePos) reads these fields, so pieces and players stay in place.
# Boards up to the size of the original ones are unchanged.
DRAW_PANE = 0x50                      # Game::MiniMapMap: DrawPane
SMALL = 0xD8                          # DrawPane: small size (byte)
GRID = 0xDC                           # DrawPane: grid in pixels (int)
CHIP = 0xE0                           # DrawPane: drawn size of the larger chips in pixels (int)
CHIP_TEXELS = (0xE4, 0xE8, 0xEC, 0xF0) # DrawPane: chip sizes in texels (float), not changed
SQUARES = 0xF4                        # DrawPane: width, height in squares (float)
FIT_WIDTH, FIT_HEIGHT, MARGIN, BASE_GRID, MIN_GRID = 22.0, 18.0, 3.0, 10, 4

# (Boom Street address, original instruction, hook label, link)
HOOKS = [
	(REFRESH_SIZE, 0x80790050, 'mini_map_fit', False),
]


def assemble(base, std):
	"""std converts a Boom Street address to this main.dol's address."""
	a = Asm(base)
	f = lambda v: struct.unpack('>I', struct.pack('>f', v))[0]
	a.label('consts')
	for v in (MARGIN, FIT_WIDTH, FIT_HEIGHT, float(BASE_GRID), 1.0):
		a.emit(f(v))
	c = lambda i: (a.labels['consts'] + 4 * i) & 0xFFFF

	# r25 = Game::MiniMapMap; r0, r3, r4, r5 and f0-f5 are set again after the hook. 0x40(r1) holds the
	# double 0x43300000_xxxxxxxx that Refresh uses for int to float; fctiwz below overwrites it, so its
	# high word is written back.
	a.label('mini_map_fit')
	a.lwz(3, DRAW_PANE, 25)
	a.lbz(0, SMALL, 3)
	a.cmpwi(0, 0)
	a.beq('mini_map_fit_done')
	a.lis(4, ha(a.labels['consts']))
	a.lfs(5, c(0), 4)                  # 3
	a.lfs(0, SQUARES, 3)
	a.fadds(0, 0, 5)                   # width + 3
	a.lfs(1, SQUARES + 4, 3)
	a.fadds(1, 1, 5)                   # height + 3
	a.lfs(2, c(1), 4)
	a.fdivs(0, 2, 0)                   # 22 / (width + 3)
	a.lfs(2, c(2), 4)
	a.fdivs(1, 2, 1)                   # 18 / (height + 3)
	a.fcmpo(0, 1)
	a.blt('mini_map_fit_min')
	a.fmr(0, 1)
	a.label('mini_map_fit_min')        # f0 = factor
	a.lfs(2, c(4), 4)
	a.fcmpo(0, 2)
	a.bge('mini_map_fit_done')         # fits already
	a.lfs(2, c(3), 4)
	a.fmuls(0, 0, 2)
	a.fctiwz(0, 0)
	a.stfd(0, 0x40, 1)
	a.lwz(0, 0x44, 1)                  # r0 = grid
	a.cmpwi(0, MIN_GRID)
	a.bge('mini_map_fit_grid')
	a.li(0, MIN_GRID)
	a.label('mini_map_fit_grid')
	a.stw(0, GRID, 3)
	a.lwz(5, CHIP, 3)                  # chip = (chip * grid + 5) / 10
	a.mullw(5, 5, 0)
	a.addi(5, 5, BASE_GRID // 2)
	a.li(4, BASE_GRID)
	a.divw(5, 5, 4)
	a.stw(5, CHIP, 3)
	a.lis(4, 0x4330)                   # restore the high word of Refresh's int-to-float double
	a.stw(4, 0x40, 1)
	a.label('mini_map_fit_done')
	a.lwz(3, DRAW_PANE, 25)            # original
	a.b(std(REFRESH_SIZE_NEXT))
	return a


class Mod(pycsmm.CSMMMod, pycsmm.GeneralInterface):
	def __init__(self):
		pycsmm.CSMMMod.__init__(self)
		pycsmm.GeneralInterface.__init__(self)
	def modId(self):
		return MODID
	def priority(self):
		# load late so other main.dol writers do not overwrite the patch
		return -1000
	def saveFiles(self, root, gameInstance, modList):
		with open(os.path.join(root, 'sys', 'main.dol'), 'r+b') as file:
			dol = Dol(file, gameInstance, MODID)
			dol.install(assemble, HOOKS)

mod = Mod()
