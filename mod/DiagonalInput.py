import pycsmm
import os
import struct
from FortuneStreetFixesCommon import Asm, Dol, ha

MODID = __name__

# Boom Street addresses
PROC_KEY = 0x8018F2D4                 # Game::GPProcWalk::InputUI::procVirtualKey   stwu r1, -0x30(r1)
PROC_KEY_NEXT = 0x8018F2D8
PROC_NONE = 0x800972F0                # Game::GameInputUI::procNoneVirtualKey   li r3, 0 (then blr)
WALK_INPUT_VTABLE = 0x8047AB48        # vtable of Game::GPProcWalk::InputUI
GAME_MANAGER_GET = 0x800CC688         # Game::GameManager::Get()
GET_NEXT_DIR_BIT = 0x8007C2D8         # Game::GameTileMap::GetNextDirBit(place, prev)
GET_DIR_PLACE = 0x8007C37C            # Game::GameTileMap::GetDirPlace(place, prev, dir, noBack)
SET_PROC_OK = 0x80096F64              # Game::GameInputUI::SetProcOK(place)
ARROW_SCALE = 0x8011F130              # Game::MoveArrowUI::exec   stfs f24, 0x9C(r1) (scale x, y, z at 0x94)
ARROW_SCALE_NEXT = 0x8011F134
INPUT_HUMAN_VTABLE = 0x80453DB8       # vtable of Game::GameInputHuman
SYNTHES = 0x8017FFF4                  # Game::ButtonHelpUI::Synthes   stwu r1, -0xF0(r1)
SYNTHES_NEXT = 0x8017FFF8

# The four directions of the control pad are single bits. While walking, procVirtualKey puts the held ones
# together to one of eight directions every frame and leaves the square at once if one lies there. With
# squares above, to the right and diagonally between them, "up right" only works when both bits arrive in
# the same frame: one frame earlier, "up" alone already starts to walk.
# When a single direction is held, leads to a square, and a way out diagonally next to it leads to another,
# wait up to WAIT frames for the second direction. If it comes (also when the first one is released in the
# same moment), take the diagonal; after the wait take the straight way. Released earlier, the straight way
# is taken at once, so a short tap is not lost: without any key held the game calls procNoneVirtualKey
# instead, which does nothing, so this is hooked too. All other squares react immediately as before.
WAIT = 5

# On a real Wii Remote the diagonal can still fail, so there is a second way without it: 1 selects one
# of the ways out after the other (clockwise, starting at the top), 2 the other way round, A walks there. None
# of these keys does anything while walking in the original. The selected arrow is drawn larger and the others
# smaller. The control pad works as before and drops the selection. With only one way out, A needs no selection.
KEY_A, KEY_1, KEY_2 = 0x10, 0x100, 0x200     # key data: pressed in this frame
SELECTED_SCALE, OTHER_SCALE = 1.35, 0.65

# Game::GPProcWalk+0x48 holds the last single direction (left 1, right 2, up 4, down 8), 0 when a step
# ends. The original only uses the low 4 bits; here bits 8-11 count the frames (WAIT + 1: time is up) and
# bits 12-15 hold the same direction as in the key data (up 1, down 2, left 4, right 8). Bits 16-19 are the
# selected direction + 1 (0: none); 'selected' in the routines holds a copy for the arrows.
LAST_DIR = 0x48
LIMIT = WAIT + 1
DIRS = {1: 0, 9: 1, 8: 2, 10: 3, 2: 4, 6: 5, 4: 6, 5: 7}     # key bits -> direction, 0 = up, clockwise
GAME_BITS = {1: 4, 2: 8, 4: 1, 8: 2}                         # key bits -> value in LAST_DIR
KEYS_FIRST = 0xA0                     # key data: B (step back) and minus have priority
WALK_STATE = 0x84                     # Game::GPProcWalk: 0 = waits for a direction

# Button help at the bottom of the screen: Game::ButtonHelpUI+0x234 holds one message ID per button (-1: not
# shown). The scene has only three positions; a fourth entry would lie on the first. While walking, the game
# shows minus (view board) and, after the first step, B (back). 1 is added; with a selection, A takes the
# place of minus, which still works; with only one way out, A is shown instead of 1. The walking input sets
# 'help' every frame, Synthes, also called every frame, uses it up. When it finds nothing, walking is over and
# the selection of the arrows is dropped too: they are already open before the next player rolls the dice.
# 'last_help' keeps the entries on the way to the next square.
HELP_ACTIVE, HELP_1, HELP_A, HELP_NO_MINUS = 1, 2, 4, 8
HELP_CHOOSE = HELP_ACTIVE | HELP_1
HELP_SELECTED = HELP_CHOOSE | HELP_A | HELP_NO_MINUS
HELP_SINGLE = HELP_ACTIVE | HELP_A
HELP_BUTTONS = 0x234
BUTTON_1, BUTTON_MINUS, BUTTON_A = 0, 3, 4
MESSAGES = {                          # locale: (1, A)
	'en': ('Choose direction', 'Go'),
	'uk': ('Choose direction', 'Go'),
	'de': ('Richtung wählen', 'Loslaufen'),
	'fr': ('Choisir direction', 'Avancer'),
	'it': ('Scegli direzione', 'Avanza'),
	'su': ('Elegir dirección', 'Avanzar'),
	'jp': ('方向を選ぶ', '進む'),
}

# (Boom Street address, original instruction, hook label, link)
HOOKS = [
	(PROC_KEY, 0x9421FFD0, 'walk_key', False),
	(PROC_NONE, 0x38600000, 'walk_none', False),
	(ARROW_SCALE, 0xD301009C, 'arrow_scale', False),
	(SYNTHES, 0x9421FF10, 'button_help', False),
]


def assemble(base, std, messages=(0x7FFE, 0x7FFF)):
	"""std converts a Boom Street address to this main.dol's address; messages = IDs of the texts for 1 and A."""
	a = Asm(base)

	def table(label, values):
		a.label(label)
		for i in range(0, 16, 4):
			a.emit(int.from_bytes(bytes(values.get(i + k, 0xFF) for k in range(4)), 'big'))
	table('dirs', DIRS)
	table('game_bits', GAME_BITS)
	for label, value in (('selected', 0), ('help', 0), ('last_help', HELP_CHOOSE), ('message_1', messages[0]), ('message_a', messages[1])):
		a.label(label)
		a.emit(value)
	for label, value in (('selected_scale', SELECTED_SCALE), ('other_scale', OTHER_SCALE)):
		a.label(label)
		a.emit(struct.unpack('>I', struct.pack('>f', value))[0])

	def lookup(rd, label, index):
		a.lis(3, ha(a.labels[label]))
		a.addi(3, 3, a.labels[label] & 0xFFFF)
		a.lbzx(rd, 3, index)

	def test_bit(value, index):       # cr0 eq: not set
		a.li(0, 1)
		a.slw(0, 0, index)
		a.and_(0, 0, value)
		a.cmpwi(0, 0)

	def dir_place(reg):               # r3 = square in direction reg, or 0
		a.mr(3, 24)
		a.mr(4, 23)
		a.mr(5, 22)
		a.mr(6, reg)
		a.mr(7, 21)
		a.bl(std(GET_DIR_PLACE))

	# r1 = frame of MoveArrowUI::exec: directions at 0x180, offset of the current one at 0x2E4; f24 = scale.
	# r0, r3, r5, r6 and f0 are free, r4 is an argument of the call that follows.
	a.label('arrow_scale')
	a.emit(0xD301009C)                 # original: stfs f24, 0x9C(r1)
	a.lis(3, ha(a.labels['selected']))
	a.lwz(5, a.labels['selected'] & 0xFFFF, 3)
	a.cmpwi(5, 0)
	a.beq('arrow_scale_done')
	a.lwz(0, 0x2E4, 1)
	a.addi(6, 1, 0x180)
	a.lwzx(6, 6, 0)
	a.addi(6, 6, 1)
	a.cmpw(5, 6)
	a.lis(3, ha(a.labels['selected_scale']))
	a.lfs(0, a.labels['selected_scale'] & 0xFFFF, 3)
	a.beq('arrow_scale_set')
	a.lis(3, ha(a.labels['other_scale']))
	a.lfs(0, a.labels['other_scale'] & 0xFFFF, 3)
	a.label('arrow_scale_set')
	a.fmuls(0, 0, 24)
	a.stfs(0, 0x94, 1)
	a.stfs(0, 0x9C, 1)
	a.label('arrow_scale_done')
	a.b(std(ARROW_SCALE_NEXT))

	# r3 = Game::ButtonHelpUI; r0 and r4-r12 are free
	a.label('button_help')
	a.lis(4, ha(a.labels['help']))
	a.addi(4, 4, a.labels['help'] & 0xFFFF)
	a.lwz(5, 0, 4)                     # r5 = help
	a.li(0, 0)
	a.stw(0, 0, 4)
	a.cmpwi(5, 0)
	a.bne('walking')
	a.stw(0, a.labels['selected'] - a.labels['help'], 4)
	a.label('walking')
	a.li(8, -1)
	for button, message in ((BUTTON_1, 'message_1'), (BUTTON_A, 'message_a')):
		a.lwz(6, a.labels[message] - a.labels['help'], 4)
		a.lwz(7, HELP_BUTTONS + 4 * button, 3)
		a.cmpw(6, 7)
		a.bne(message + '_kept')           # belongs to another window
		a.stw(8, HELP_BUTTONS + 4 * button, 3)
		a.label(message + '_kept')
	for button, message, flag in ((BUTTON_1, 'message_1', HELP_1), (BUTTON_A, 'message_a', HELP_A)):
		a.andi_(0, 5, flag)
		a.beq(message + '_done')
		a.lwz(6, a.labels[message] - a.labels['help'], 4)
		a.stw(6, HELP_BUTTONS + 4 * button, 3)
		a.label(message + '_done')
	a.andi_(0, 5, HELP_NO_MINUS)
	a.beq('button_help_done')
	a.stw(8, HELP_BUTTONS + 4 * BUTTON_MINUS, 3)     # set again by procWalk in every frame
	a.label('button_help_done')
	a.emit(0x9421FF10)                 # original: stwu r1, -0xF0(r1)
	a.b(std(SYNTHES_NEXT))

	# r20 = bits of the ways out, r21 = noBack, r22 = previous square, r23 = square, r24 = Game::GameTileMap
	a.label('context')
	a.mflr(0)
	a.stw(0, 0x2C, 1)
	a.bl(std(GAME_MANAGER_GET))
	a.lwz(3, 0x4A0, 3)                 # Game::GameProgress
	a.lwz(24, 0x284, 3)                # r24 = Game::GameTileMap
	a.li(21, 0)
	a.lwz(0, 0x41C, 3)                 # steps taken
	a.cmpwi(0, 0)
	a.bne('avatar')
	a.li(21, 1)                        # r21 = noBack, as in the original
	a.label('avatar')
	a.lwz(0, 0x408, 3)
	a.slwi(0, 0, 2)
	a.add(3, 3, 0)
	a.lwz(3, 0x288, 3)                 # Game::GameAvatar of the current player
	a.lwz(4, 0x188, 3)                 # its square
	a.lwz(5, 0x19C, 3)                 # the previous one
	a.cmpwi(5, 0)
	a.bne('previous')
	a.mr(5, 4)
	a.label('previous')
	a.lwz(23, 0x70, 4)                 # r23 = square
	a.lwz(22, 0x70, 5)                 # r22 = previous square
	a.mr(3, 24)
	a.mr(4, 23)
	a.mr(5, 22)
	a.bl(std(GET_NEXT_DIR_BIT))
	a.mr(20, 3)                        # r20 = bits of the directions with a way out (the arrows)
	a.lwz(0, 0x2C, 1)
	a.mtlr(0)
	a.blr()

	a.label('original')
	a.emit(0x9421FFD0)                 # original: stwu r1, -0x30(r1)
	a.b(std(PROC_KEY_NEXT))

	# no key held; every GameInputUI without its own function comes here: only the walking one goes on
	a.label('walk_none')
	a.lwz(5, 0, 3)
	a.lis(6, ha(std(WALK_INPUT_VTABLE)))
	a.addi(6, 6, std(WALK_INPUT_VTABLE) & 0xFFFF)
	a.cmpw(5, 6)
	a.beq('walk_key')
	a.li(3, 0)                         # original
	a.blr()

	# r3 = Game::GPProcWalk::InputUI, r4 = key data (bits at +0x10, 0 without a key)
	# returns 1 when the input was handled (only used by the caller of procNoneVirtualKey)
	a.label('walk_key')
	a.mflr(0)
	a.stwu(1, -0x60, 1)                # 0x10: key data for the original, 0x24: square straight ahead,
	                                   # 0x28: selected direction + 1, 0x2C: LR of context
	a.stw(0, 0x64, 1)
	a.stmw(20, 0x30, 1)
	a.mr(31, 3)
	a.lwz(30, 0x10, 4)                 # r30 = keys
	a.lwz(29, 0x40, 3)                 # r29 = Game::GPProcWalk
	a.lwz(28, LAST_DIR, 29)
	a.andi_(0, 28, 0xF)
	a.stw(0, LAST_DIR, 29)             # as the original knows it
	a.srwi(27, 28, 8)
	a.andi_(27, 27, 0xF)               # r27 = frames waited
	a.srwi(26, 28, 12)
	a.andi_(26, 26, 0xF)               # r26 = direction waited with
	a.srwi(0, 28, 16)
	a.stw(0, 0x28, 1)
	a.andi_(0, 30, KEYS_FIRST)
	a.bne('call')
	a.srwi(25, 30, 10)
	a.andi_(25, 25, 0xF)               # r25 = held directions
	a.beq('released')
	a.li(0, 0)
	a.stw(0, 0x28, 1)                  # the control pad drops the selection
	a.addi(3, 25, -1)
	a.and_(0, 25, 3)
	a.cmpwi(0, 0)
	a.bne('call')                      # two directions: no need to wait

	a.bl('context')
	a.cmpw(25, 26)
	a.beq('straight')                  # still the same direction
	a.cmpwi(27, 0)
	a.beq('straight')
	a.cmpwi(27, LIMIT)
	a.li(27, 0)
	a.bge('straight')
	a.or_(5, 25, 26)                   # changed while waiting: the diagonal between both, if there is one
	lookup(6, 'dirs', 5)
	a.cmpwi(6, 0xFF)
	a.beq('straight')
	test_bit(20, 6)
	a.beq('straight')
	a.slwi(5, 26, 10)
	a.or_(30, 30, 5)
	a.b('call')

	a.label('straight')
	lookup(28, 'dirs', 25)             # r28 = direction
	dir_place(28)
	a.stw(3, 0x24, 1)
	a.cmpwi(3, 0)
	a.beq('call')
	for step, following in ((1, 'other_side'), (7, 'call')):
		if step == 7:
			a.label('other_side')
		a.addi(28, 28, step if step == 1 else 6)     # dir + 1, then dir + 7
		a.andi_(28, 28, 7)
		test_bit(20, 28)
		a.beq(following)
		dir_place(28)
		a.cmpwi(3, 0)
		a.beq(following)
		a.lwz(0, 0x24, 1)
		a.cmpw(3, 0)
		a.bne('wait')
	a.b('call')

	a.label('wait')
	a.addi(27, 27, 1)
	lookup(4, 'game_bits', 25)
	a.slwi(28, 25, 12)
	a.or_(28, 28, 4)                   # r28 = new value without the count
	a.cmpwi(27, LIMIT)
	a.bge('time_up')
	a.slwi(0, 27, 8)
	a.or_(0, 28, 0)
	a.stw(0, LAST_DIR, 29)
	a.b('handled')
	a.label('time_up')
	a.stw(30, 0x20, 1)
	a.mr(3, 31)
	a.addi(4, 1, 0x10)
	a.bl('original')
	a.li(0, LIMIT << 8)
	a.or_(0, 28, 0)
	a.stw(0, LAST_DIR, 29)
	a.b('handled')

	a.label('released')
	a.cmpwi(27, 0)
	a.beq('not_waiting')
	a.cmpwi(27, LIMIT)
	a.bge('not_waiting')
	a.li(0, 0)
	a.stw(0, 0x20, 1)                  # no key: the original takes the last direction
	a.mr(3, 31)
	a.addi(4, 1, 0x10)
	a.bl('original')
	a.li(0, 0)
	a.stw(0, LAST_DIR, 29)
	a.b('handled')
	a.label('not_waiting')
	a.andi_(0, 30, KEY_A | KEY_1 | KEY_2)
	a.beq('no_selection')
	a.lwz(0, WALK_STATE, 29)
	a.cmpwi(0, 0)
	a.bne('no_selection')              # on the way to the next square
	a.bl('context')
	a.lwz(28, 0x28, 1)
	a.andi_(0, 30, KEY_1 | KEY_2)
	a.beq('confirm')
	a.li(26, 1)                        # r26 = 1: clockwise, -1: the other way round
	a.andi_(0, 30, KEY_1)
	a.bne('step')
	a.li(26, -1)
	a.cmpwi(28, 0)
	a.bne('step')
	a.li(28, 1)                        # no selection: start before the top
	a.label('step')
	a.addi(28, 28, -1)                 # r28 = direction, -1 without a selection
	a.li(27, 8)
	a.label('next_direction')
	a.add(28, 28, 26)
	a.andi_(28, 28, 7)
	test_bit(20, 28)
	a.bne('select')
	a.addi(27, 27, -1)
	a.cmpwi(27, 0)
	a.bne('next_direction')
	a.li(28, -1)                       # no way out
	a.label('select')
	a.addi(28, 28, 1)
	a.stw(28, 0x28, 1)
	a.b('handled')
	a.label('confirm')
	a.addi(28, 28, -1)
	a.cmpwi(28, 0)
	a.bge('walk')
	a.cmpwi(20, 0)
	a.beq('no_selection')
	a.addi(3, 20, -1)
	a.and_(0, 20, 3)
	a.cmpwi(0, 0)
	a.bne('no_selection')              # more than one way out
	a.li(28, -1)
	a.label('find_direction')
	a.addi(28, 28, 1)
	test_bit(20, 28)
	a.beq('find_direction')
	a.label('walk')
	dir_place(28)
	a.cmpwi(3, 0)
	a.beq('handled')
	a.lwz(4, 0x70, 3)
	a.mr(3, 31)
	a.bl(std(SET_PROC_OK))
	a.b('handled')
	a.label('no_selection')
	a.li(3, 0)
	a.cmpwi(30, 0)
	a.beq('return')                    # no key at all: like procNoneVirtualKey

	a.label('call')
	a.stw(30, 0x20, 1)
	a.mr(3, 31)
	a.addi(4, 1, 0x10)
	a.bl('original')
	a.label('handled')
	a.li(3, 1)
	a.label('return')
	a.lwz(5, 0x28, 1)
	a.slwi(0, 5, 16)
	a.lwz(4, LAST_DIR, 29)
	a.or_(0, 4, 0)
	a.stw(0, LAST_DIR, 29)
	a.lis(4, ha(a.labels['selected']))
	a.stw(5, a.labels['selected'] & 0xFFFF, 4)
	a.lwz(6, 4, 31)                    # Game::GameInputBase of the player
	a.lwz(6, 0, 6)
	a.lis(7, ha(std(INPUT_HUMAN_VTABLE)))
	a.addi(7, 7, std(INPUT_HUMAN_VTABLE) & 0xFFFF)
	a.cmpw(6, 7)
	a.bne('help_done')                 # AI, replay
	a.mr(28, 3)                        # return value
	a.lwz(7, WALK_STATE, 29)
	a.cmpwi(7, 0)
	a.bne('on_the_way')
	a.bl('context')
	a.li(6, HELP_ACTIVE)
	a.cmpwi(20, 0)
	a.beq('help_set')                  # no way out
	a.li(6, HELP_SINGLE)
	a.addi(3, 20, -1)
	a.and_(0, 20, 3)
	a.cmpwi(0, 0)
	a.beq('help_set')
	a.li(6, HELP_CHOOSE)
	a.lwz(5, 0x28, 1)
	a.cmpwi(5, 0)
	a.beq('help_set')
	a.li(6, HELP_SELECTED)
	a.b('help_set')
	a.label('on_the_way')
	a.lis(4, ha(a.labels['last_help']))
	a.lwz(6, a.labels['last_help'] & 0xFFFF, 4)
	a.cmpwi(6, HELP_SELECTED)
	a.bne('help_set')
	a.li(6, HELP_CHOOSE)               # the selection is used up
	a.label('help_set')
	a.lis(4, ha(a.labels['help']))
	a.addi(4, 4, a.labels['help'] & 0xFFFF)
	a.stw(6, 0, 4)
	a.stw(6, a.labels['last_help'] - a.labels['help'], 4)
	a.mr(3, 28)
	a.label('help_done')
	a.lmw(20, 0x30, 1)
	a.lwz(0, 0x64, 1)
	a.mtlr(0)
	a.addi(1, 1, 0x60)
	a.blr()
	return a


class Mod(pycsmm.CSMMMod, pycsmm.GeneralInterface, pycsmm.UiMessageInterface):
	def __init__(self):
		pycsmm.CSMMMod.__init__(self)
		pycsmm.GeneralInterface.__init__(self)
		pycsmm.UiMessageInterface.__init__(self)
		self.messages = (0x7FFE, 0x7FFF)
	def modId(self):
		return MODID
	def priority(self):
		# load late so other main.dol writers do not overwrite the patch
		return -1000
	def allocateUiMessages(self, root, gameInstance, modList):
		self.messages = tuple(gameInstance.nextUiMessageId() for _ in range(2))
	def saveUiMessages(self):
		def save(texts):
			def callback(root, gameInstance, modList, messages):
				for number, text in zip(self.messages, texts):
					messages[number] = text
			return callback
		return {f'files/localize/ui_message.{locale}.csv': save(texts) for locale, texts in MESSAGES.items()}
	def saveFiles(self, root, gameInstance, modList):
		with open(os.path.join(root, 'sys', 'main.dol'), 'r+b') as file:
			dol = Dol(file, gameInstance, MODID)
			dol.install(lambda base, std: assemble(base, std, self.messages), HOOKS)

mod = Mod()
