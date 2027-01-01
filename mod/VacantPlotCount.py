import pycsmm
import os
from FortuneStreetFixesCommon import Asm, Dol

MODID = __name__

# Boom Street addresses
AKICHI_ROLL = 0x80084C44              # Gm::Board::SetAkichiMode   li r3, 100 (roll for this square)
AKICHI_ROLL_DONE = 0x80084C60         # after the roll: count the square
AKICHI_LIMIT = 0x80084CF0             # lwz r0, vacant count (then the limit per building type)
AKICHI_LIMIT_NEXT = 0x80084CF4
GET_RANDOM = 0x8008E6C0               # Gm::Random::GetRandom(n): 0 .. n - 1
INIT_VACANT = 0x8008F0F8              # Gm::Place::InitVacant()

# Gm::Board::SetAkichiMode(mode) runs when a new game starts and turns squares into vacant plots: for every
# shop and every vacant plot of the board file it rolls GetRandom(100) and makes the square a vacant plot if
# the roll is below 0, 20, 50 or 100 (mode 0-3, table at 0x80411BB8). Vacant plots of the board file stay
# vacant anyway, so on a board that has some already the setting adds just as many on top. With more than 18
# vacant plots (Board+0x541C) every building type can be built any number of times (Board+0x5428 = -1, shown
# as infinite), otherwise 3 times; with mode 1 that happens by chance on larger boards.
# Instead, the roll is skipped and the share applies to all shops and vacant plots together: the target is
# round(share x (shops + vacant plots)), with mode 1 at most 18. The vacant plots of the board file count
# towards it, and exactly the missing number of shops is picked at random (each set of shops equally likely).
# A board with more vacant plots than the target keeps them. Mode 0 adds none, mode 3 turns every shop into
# a vacant plot, as before.
CAP_MODE, CAP = 1, 18
PLACE_SIZE = 0x54                     # Gm::Place
PLACE_TYPE = 0x4D                     # Gm::Place: square type (0 shop, 0x30 vacant plot, 0x31-0x37 built on)
PLACE_COUNT = 0x5414                  # Gm::Board: number of squares (the squares start at Board+0)
ELIGIBLE = 0x5418                     # Gm::Board: shops and vacant plots, counted by the loop
VACANT = 0x541C                       # Gm::Board: vacant plots, counted by the loop
SHARES = 0x8                          # stack of SetAkichiMode: copy of the share table, r27 = mode * 4

# (Boom Street address, original, patched)
PATCHES = [
	(AKICHI_ROLL, 0x38600064, 0x48000000 | (AKICHI_ROLL_DONE - AKICHI_ROLL)),   # b AKICHI_ROLL_DONE
]

# (Boom Street address, original instruction, hook label, link)
HOOKS = [
	(AKICHI_LIMIT, 0x801C541C, 'vacant_count', False),
]


def assemble(base, std):
	"""std converts a Boom Street address to this main.dol's address."""
	a = Asm(base)

	# after the loop over all squares: r28 = Gm::Board, r27 = mode * 4, the share table at SHARES(r1).
	# r27 and r29-r31 are restored by SetAkichiMode itself and no longer used after the hook.
	a.label('vacant_count')
	a.addi(3, 1, SHARES)
	a.lwzx(3, 3, 27)                   # share in percent
	a.lwz(4, ELIGIBLE, 28)
	a.mullw(3, 3, 4)
	a.addi(3, 3, 50)
	a.li(4, 100)
	a.divw(29, 3, 4)                   # r29 = target
	a.cmpwi(27, CAP_MODE * 4)
	a.bne('vacant_count_target')
	a.cmpwi(29, CAP)
	a.ble('vacant_count_target')
	a.li(29, CAP)
	a.label('vacant_count_target')
	a.lwz(0, VACANT, 28)
	a.subf(29, 0, 29)                  # r29 = vacant plots still to add
	a.cmpwi(29, 0)
	a.ble('vacant_count_done')
	a.lwz(3, ELIGIBLE, 28)
	a.subf(27, 0, 3)                   # r27 = shops not looked at yet
	a.mr(31, 28)                       # r31 = square
	a.lwz(30, PLACE_COUNT, 28)         # r30 = squares left
	a.cmpwi(30, 0)
	a.ble('vacant_count_done')
	a.label('vacant_count_loop')
	a.lbz(0, PLACE_TYPE, 31)
	a.cmpwi(0, 0)
	a.bne('vacant_count_next')
	a.mr(3, 27)
	a.bl(std(GET_RANDOM))
	a.addi(27, 27, -1)
	a.cmpw(3, 29)
	a.bge('vacant_count_next')         # picked with chance (still to add) / (shops left)
	a.mr(3, 31)
	a.bl(std(INIT_VACANT))
	a.lwz(3, VACANT, 28)
	a.addi(3, 3, 1)
	a.stw(3, VACANT, 28)
	a.addi(29, 29, -1)
	a.cmpwi(29, 0)
	a.beq('vacant_count_done')
	a.label('vacant_count_next')
	a.addi(31, 31, PLACE_SIZE)
	a.addi(30, 30, -1)
	a.cmpwi(30, 0)
	a.bgt('vacant_count_loop')
	a.label('vacant_count_done')
	a.lwz(0, VACANT, 28)               # original
	a.b(std(AKICHI_LIMIT_NEXT))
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
			dol.patch(PATCHES)
			dol.install(assemble, HOOKS)

mod = Mod()
