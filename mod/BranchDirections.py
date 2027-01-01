import pycsmm
import os
from FortuneStreetFixesCommon import Dol

MODID = __name__

# Boom Street addresses
GET_DIR_PLACE_EXACT = 0x8007C4A0      # Game::GameTileMap::GetDirPlace   lwzx r0, r3, r0 (table[dir])

# Game::GameTileMap::GetDirPlace(place, prev, dir, noBack) picks the square for a direction at a branch.
# It writes every next square into a table of 8 directions (GetTileDir) and takes table[dir]. Then it
# looks at the two neighbouring directions dir +- 1 and, if exactly one of them is set, takes that one,
# without checking whether table[dir] was already found (the step for dir +- 2 does check). So when a
# square lies exactly in the chosen direction and another one diagonally next to it, the diagonal one wins.
# Both the input (GPProcWalk::InputUI::procVirtualKey) and the arrows (MoveArrowUI::exec, one arrow per
# direction) use the function: several arrows point at the same square and look like one, and some
# squares can only be reached with a neighbouring direction. Vanilla code; custom boards with squares at
# 45 degree steps around a branch show it.
# Return as soon as table[dir] is set; the fallbacks for empty directions stay unchanged.
PATCHES = [
	(GET_DIR_PLACE_EXACT + 0x0, 0x7C03002E, 0x7FE3002E),  # lwzx r0, r3, r0  -> lwzx r31, r3, r0 (empty: -1)
	(GET_DIR_PLACE_EXACT + 0x4, 0x2C000000, 0x2C1F0000),  # cmpwi r0, 0      -> cmpwi r31, 0
	(GET_DIR_PLACE_EXACT + 0x8, 0x41800008, 0x40800114),  # blt +8           -> bge 0x8007C5BC (return tile r31)
	(GET_DIR_PLACE_EXACT + 0xC, 0x7C1F0378, 0x60000000),  # mr r31, r0       -> nop
]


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
			dol.patch(PATCHES)

mod = Mod()
