import pycsmm
import os
import math
import struct
from FortuneStreetFixesCommon import Asm, Dol, ha

MODID = __name__

# Boom Street addresses
CALC_TILE_POS_BOTH = 0x8007CF08      # Game::GameTileMap::CalcTilePos, looping mode 1   fmuls f4, f2, f4
CALC_UP_FLIP = 0x8008D628             # Game::GameBcamera::calcUpVector   ble 0x8008D668 (no flip)
CALC_UP_FLIP_NEXT = 0x8008D62C        # the flip: up = -target
CALC_UP_FLIP_DONE = 0x8008D668
GAME_MANAGER_GET = 0x800CC688         # Game::GameManager::Get()
LOOPING_MODE = 0x41C                  # Game::GameManager: looping mode
REFRESH_ROTATE_STEP = 0x80088AE8      # Game::GameTile::RefreshRotate   lfs f0, pi/2 (half step)
TILE_ROTATE_SNAP = 0x800C2C3C         # Game::GameProgress::procTileRotate   li r5, 0 (fade the turn in)
TILE_ROTATE_KEEP = 0x800C2C84         # Game::GameProgress::procTileRotate   bl GameTile::SetOfsRot
TILE_ROTATE_RESTORE = 0x800C2970      # Game::GameProgress::RestoreTileRotate   bl GameTile::SetOfsRot
CURSOR_FOLLOW = 0x8009A9DC            # Game::TileCursorUI::exec, modes 0 and 1   psq_l f0, 0x34(r31), 0, qr0
CURSOR_FOLLOW_NEXT = 0x8009A9E0
CURSOR_TARGET = 0x34                  # Game::TileCursorUI: target position
CURSOR_POS = 0x58                     # Game::TileCursorUI: position
CURSOR_ROT = 0x64                     # Game::TileCursorUI: rotation (Euler angles)
CURSOR_NORMALIZE_BOTH = 0x8009A248    # Game::TileCursorUI::normalizePos, mode 1   b 0x8009A288 (cylinder angle)
CURSOR_NORMALIZE_FRAME = 0x8009A360   # rotation x at 0x40(r1), then the frame is rebuilt around the new up axis
CURSOR_FADE = 0x8009ACD0              # Game::TileCursorUI::exec   lwz r0, 0x30(r31) (fade rotation to the target square)
CURSOR_FADE_NEXT = 0x8009ACD4
CURSOR_NORMALIZE_CALL = 0x8009AD6C    # mr r3, r31; bl normalizePos
CURSOR_FLATTEN = 0x8009AD74           # lfs f0, 0.0 (then rotation y and z = 0)
CURSOR_FLATTEN_NEXT = 0x8009AD84
CURSOR_FORWARD = 0x8009A4D0           # normalizePos   addi r3, r1, 0x78 (0x78: up, 0x90: projected forward axis)
CURSOR_FORWARD_NEXT = 0x8009A4D4
PS_VEC_NORMALIZE = 0x802C4C80
BALLOON_POSTURE = 0x801848AC          # Game::Balloon::procMove, looping modes   bl Util::CalcTilePostureOnCylinder
CALC_POSTURE_CYLINDER = 0x801CE734    # Util::CalcTilePostureOnCylinder(MTX34 &, VEC3 &)
GAME_PROGRESS_GET = 0x800BBA5C        # Game::GameProgress::Get()
TILE_MAP = 0x284                      # Game::GameProgress: Game::GameTileMap
RADIUS = 0x78                         # Game::GameTileMap: radius, padding, verticalSquareCount
COUNT = 0x80
SIN = 0x8030A99C
COS = 0x8030A494

# Looping mode 1 ("Both" in CSMM; GameManager+0x41C, from the board file header) is not used by any
# board of the original game. Game::GameTileMap::CalcTilePos places square (X, Y) there with the angles
# a = 2 pi X / (64 N) and b = 2 pi Y / (64 N) (N = verticalSquareCount) at
#   R * (sin a, cos a cos b, sin b)
# but rotates it by Rz(-a) Rx(b), whose up axis is (sin a cos b, cos a cos b, sin b). The positions do not
# form a surface that matches the rotation, so squares off the row Y = 0 and the column X = 0 are turned
# against their neighbours, up to more than 90 degrees. Multiply x by cos b as well: the squares then lie
# on a sphere of radius R, each one tangent to it, and its local axes point at its neighbours.
# Vanilla code; only custom boards with looping mode 1 use it. A sphere cannot hold a grid that wraps in
# both directions: X wraps after N columns, Y must stay within -N/4 to N/4 (see tools/check_looping.py).
#
# Game::GameBcamera::calcUpVector(up, camera, target) uses the target as the up vector in looping modes
# and turns it round when the x component of camera x target is positive. That only fits the cylinder of
# mode 2 (axis x): on the sphere the x component is -cos a times the camera offset, so the picture turns
# upside down whenever the target lies more than 90 degrees away from the column X = 0, and on the columns
# at exactly 90 degrees rounding noise decides. On a sphere around the origin the target itself is the
# right up vector: skip the turn in mode 1. Mode 2 is unchanged.
#
# The camera follows the rotation of the square the current player stands on (GameChara takes it from the
# square, GameBcamera from the chara). In mode 1, GameProgress::procTileRotate turns every square about
# its up axis each frame so that it faces the same way as the current player's square
# (GameTile::RefreshRotate), but only in steps of 180 degrees. A pole has no north: its square keeps the
# direction of column X = 0, so stepping onto it from another column turns the camera by 90 degrees, and
# the next step down looks like left or right. Use steps of 90 degrees instead: the pole then takes the
# direction of the way the player comes from before he steps onto it, the squares beyond the pole follow
# it, and the camera keeps its direction over the pole. Arrows and control pad use the same rotation.
# RefreshRotate rounds (yaw + pi/2) / pi to whole steps of pi: load pi/4 and pi/2 instead.
#
# While a player moves, procTileRotate and RestoreTileRotate (GPProcWalk) also set the turn of the
# square he stands on to the turn his starting square had (MemoryTileRotate). That value belongs to the
# axes of the starting square: beyond a pole it undoes the turn of the next square (180 degrees on the
# same column, 90 on the neighbouring ones), and the camera turns with it. Drop both calls. They kept the
# reference square from turning itself while its own turn was still fading in; let RefreshRotate set the
# turn at once instead (procTileRotate passes snap = true), so the square the camera follows always has
# a whole step. Outside mode 1 the turn of every square stays 0, so the calls only wrote 0 over 0 there.
#
# Game::TileCursorUI::exec moves the square cursor (choosing a shop, a square to warp to, ...) by a part
# of (target - position) and puts it back on the surface (normalizePos). Mode 2 uses
# Util::InterpolationCylinder instead, mode 1 the straight line. When the target lies exactly opposite
# on the sphere (on Satellite two squares 8 columns apart), that line runs through the centre and the
# projection brings the cursor back to where it was: it never arrives, and the game waits forever
# (seen when the AI chose a shop to invest in). In mode 1, when position and target are nearly
# opposite, first move the cursor a little along the surface (by 0.05 x position x (1, 1, 1)).
#
# normalizePos then puts the cursor back on the sphere and rebuilds its axes: up along the position, the
# old forward axis projected onto the surface. Before that it sets rotation x from atan(y / z), the angle
# about the cylinder axis x, also in mode 1. Moving east or west the cursor then tilts, its marker no
# longer lies on the squares, and since the control pad moves it along its own axes it gets stuck after
# a few squares. In mode 1, keep rotation x and go on with rebuilding the axes.
# exec itself only allows a turn about x as well: before normalizePos it fades the rotation per Euler
# angle towards that of the target square and sets y and z to 0, after it sets y and z to 0 again. In
# mode 1 skip both, so the axes are carried along the sphere (also over the poles) by normalizePos alone.
# Carried along a circle of latitude, the axes turn away from north by (longitude) x sin(latitude) (on
# a circle at 45 degrees by 64 degrees over a quarter), and the camera, which follows the cursor, turns
# with them. So snap the carried forward axis to the nearest direction of the grid there (south, north,
# east or west); next to a pole, where the grid has no direction, keep it. Over a pole the snap goes to
# the opposite direction by itself, so the axes stay continuous.
#
# The warp balloon (Game::Balloon::procMove) flies between two squares on the flat board (x, height, z)
# with x = X / 6.4 and z = Y / 6.4, and in both looping modes turns that point into position and rotation
# with Util::CalcTilePostureOnCylinder: radius R + height about the x axis, angle 2 pi z / (10 x 16), turned
# about x only. On the sphere that is the place and tilt of a cylinder: off the column X = 0 the balloon
# floats beside the squares and leans over, by up to 90 degrees. In mode 1, compute it for the sphere as
# CalcTilePos does for a square (a = 2 pi x / (10 N), b = 2 pi z / (10 N)): position (R + height) times the
# up axis (sin a cos b, cos a cos b, sin b), rotation Rz(-a) Rx(b). procMove takes the Euler angles from
# that matrix itself. Mode 2 still calls the original.

# (Boom Street address, original instruction, hook label, link)
HOOKS = [
	(CALC_TILE_POS_BOTH, 0xEC820132, 'sphere_x', True),
	(CALC_UP_FLIP, 0x40810040, 'sphere_up', False),
	(CURSOR_FOLLOW, 0xE01F0034, 'sphere_cursor', False),
	(CURSOR_NORMALIZE_BOTH, 0x48000040, 'sphere_cursor_axes', False),
	(CURSOR_FADE, 0x801F0030, 'sphere_cursor_fade', False),
	(CURSOR_FLATTEN, 0xC00289D8, 'sphere_cursor_flat', False),
	(CURSOR_FORWARD, 0x38610078, 'sphere_cursor_grid', False),
	(BALLOON_POSTURE, 0x48049E89, 'sphere_balloon', True),
]
PI_HALF = 0x80819804                  # sdata2 floats; RefreshRotate loads them relative to r2
PI = 0x80819800
PI_QUARTER = 0x8081A950


def lfs_sda2(frt, addr, orig_addr, orig_word):
	"""lfs from r2 like orig_word, but of addr; both lie in the same section, so this holds in every version."""
	disp = (orig_word & 0xFFFF) - (orig_word & 0x8000) * 2 + addr - orig_addr
	return 48 << 26 | frt << 21 | 2 << 16 | disp & 0xFFFF


# (Boom Street address, original, patched)
PATCHES = [
	(REFRESH_ROTATE_STEP, 0xC0028864, lfs_sda2(0, PI_QUARTER, PI_HALF, 0xC0028864)),      # lfs f0, pi/4
	(REFRESH_ROTATE_STEP + 8, 0xC0628860, lfs_sda2(3, PI_HALF, PI, 0xC0628860)),         # lfs f3, pi/2
	(TILE_ROTATE_SNAP, 0x38A00000, 0x38A00001),                                          # li r5, 1
	(TILE_ROTATE_KEEP, 0x4BFC519D, 0x60000000),                                          # nop
	(TILE_ROTATE_RESTORE, 0x4BFC54B1, 0x60000000),                                       # nop
]
POS_X = 0x5C                          # stack: position x (R sin a until scaled by R later)


def assemble(base, std):
	"""std converts a Boom Street address to this main.dol's address."""
	a = Asm(base)

	# constants first, so their address is known while assembling
	a.label('opposite')
	a.emit(struct.unpack('>I', struct.pack('>f', 0.98))[0])     # nearly opposite: p.t < -0.98 p.p
	a.label('nudge')
	a.emit(struct.unpack('>I', struct.pack('>f', 0.05))[0])
	a.label('pole')
	a.emit(struct.unpack('>I', struct.pack('>f', 1e-4))[0])      # cos(latitude)^2 below this: at a pole
	a.label('tenth_turn')
	a.emit(struct.unpack('>I', struct.pack('>f', 2 * math.pi / 10))[0])

	# f4 = cos b, f2 = cos a; f0 is loaded again right after the hook
	a.label('sphere_x')
	a.lfs(0, POS_X, 1)
	a.fmuls(0, 0, 4)
	a.stfs(0, POS_X, 1)
	a.fmuls(4, 2, 4)                  # original: y = cos a * cos b
	a.blr()

	# cr0 = x of camera x target compared with 0; r3 and r0 are free, LR is saved by calcUpVector
	a.label('sphere_up')
	a.ble('sphere_up_keep')           # original: no turn
	a.bl(std(GAME_MANAGER_GET))
	a.lwz(0, LOOPING_MODE, 3)
	a.cmpwi(0, 1)
	a.beq('sphere_up_keep')
	a.b(std(CALC_UP_FLIP_NEXT))
	a.label('sphere_up_keep')
	a.b(std(CALC_UP_FLIP_DONE))

	# r31 = Game::TileCursorUI; r0, r3 and f0-f5 are set again after the hook, LR is saved by exec
	a.label('sphere_cursor')
	a.bl(std(GAME_MANAGER_GET))
	a.lwz(0, LOOPING_MODE, 3)
	a.cmpwi(0, 1)
	a.bne('sphere_cursor_done')
	a.lfs(0, CURSOR_POS, 31)
	a.lfs(1, CURSOR_POS + 4, 31)
	a.lfs(2, CURSOR_POS + 8, 31)
	a.lfs(3, CURSOR_TARGET, 31)
	a.fmuls(3, 3, 0)
	a.lfs(4, CURSOR_TARGET + 4, 31)
	a.fmadds(3, 4, 1, 3)
	a.lfs(4, CURSOR_TARGET + 8, 31)
	a.fmadds(3, 4, 2, 3)               # f3 = p.t
	a.fmuls(4, 0, 0)
	a.fmadds(4, 1, 1, 4)
	a.fmadds(4, 2, 2, 4)               # f4 = p.p
	a.lis(3, ha(a.labels['opposite']))
	a.lfs(5, a.labels['opposite'] & 0xFFFF, 3)
	a.fmadds(3, 4, 5, 3)               # p.t + 0.98 p.p
	a.fsubs(4, 4, 4)
	a.fcmpo(3, 4)
	a.bge('sphere_cursor_done')
	a.lis(3, ha(a.labels['nudge']))
	a.lfs(5, a.labels['nudge'] & 0xFFFF, 3)
	for k, (i, j) in enumerate(((1, 2), (2, 0), (0, 1))):    # p += 0.05 (p x (1, 1, 1))
		a.fsubs(3, i, j)
		a.fmuls(3, 3, 5)
		a.fadds(3, k, 3)
		a.stfs(3, CURSOR_POS + 4 * k, 31)
	a.label('sphere_cursor_done')
	a.emit(0xE01F0034)                 # original: psq_l f0, 0x34(r31), 0, qr0
	a.b(std(CURSOR_FOLLOW_NEXT))

	# r31 = Game::TileCursorUI, mode 1 only (the hook is on its branch); f0 is loaded again afterwards
	a.label('sphere_cursor_axes')
	a.lfs(0, CURSOR_ROT, 31)
	a.stfs(0, 0x40, 1)
	a.b(std(CURSOR_NORMALIZE_FRAME))

	# r31 = Game::TileCursorUI; r0 and r3 are set again on both paths, LR is saved by exec
	a.label('sphere_cursor_fade')
	a.bl(std(GAME_MANAGER_GET))
	a.lwz(0, LOOPING_MODE, 3)
	a.cmpwi(0, 1)
	a.beq('sphere_cursor_fade_skip')
	a.lwz(0, 0x30, 31)                 # original
	a.b(std(CURSOR_FADE_NEXT))
	a.label('sphere_cursor_fade_skip')
	a.b(std(CURSOR_NORMALIZE_CALL))

	a.label('sphere_cursor_flat')
	a.bl(std(GAME_MANAGER_GET))
	a.lwz(0, LOOPING_MODE, 3)
	a.cmpwi(0, 1)
	a.beq('sphere_cursor_flat_skip')
	a.emit(0xC00289D8)                 # original: lfs f0, 0.0 (r2 relative)
	a.stfs(0, CURSOR_ROT + 8, 31)
	a.stfs(0, CURSOR_ROT + 4, 31)
	a.label('sphere_cursor_flat_skip')
	a.lwz(30, 0x48, 31)                # original: r30 = Game::GameTileMap
	a.b(std(CURSOR_FLATTEN_NEXT))

	# normalizePos: u = up (unit) at 0x78(r1), f = forward (unit) at 0x90(r1); LR is saved by normalizePos.
	# east E = (u.y, -u.x, 0), south S = E x u = (-u.x u.z, -u.y u.z, u.x^2 + u.y^2), both of length cos(lat)
	a.label('sphere_cursor_grid')
	a.bl(std(GAME_MANAGER_GET))
	a.lwz(0, LOOPING_MODE, 3)
	a.cmpwi(0, 1)
	a.bne('sphere_cursor_grid_done')
	a.lfs(0, 0x78, 1)
	a.lfs(1, 0x7C, 1)
	a.lfs(2, 0x80, 1)
	a.fmuls(3, 0, 0)
	a.fmadds(3, 1, 1, 3)               # f3 = u.x^2 + u.y^2
	a.lis(3, ha(a.labels['pole']))
	a.lfs(4, a.labels['pole'] & 0xFFFF, 3)
	a.fcmpo(3, 4)
	a.blt('sphere_cursor_grid_done')
	a.lfs(5, 0x90, 1)
	a.lfs(6, 0x94, 1)
	a.lfs(7, 0x98, 1)
	a.fmuls(8, 5, 1)
	a.fmuls(9, 6, 0)
	a.fsubs(8, 8, 9)                   # f8 = f.E
	a.fmuls(9, 5, 0)
	a.fmadds(9, 6, 1, 9)
	a.fmuls(9, 9, 2)
	a.fmuls(10, 7, 3)
	a.fsubs(9, 10, 9)                  # f9 = f.S
	a.fsubs(4, 4, 4)                   # f4 = 0
	a.fabs(10, 8)
	a.fabs(11, 9)
	a.fcmpo(11, 10)
	a.blt('sphere_cursor_grid_east')
	a.fmuls(12, 0, 2)
	a.fneg(12, 12)
	a.fmuls(13, 1, 2)
	a.fneg(13, 13)
	a.fmr(10, 3)                       # S
	a.fcmpo(9, 4)
	a.b('sphere_cursor_grid_sign')
	a.label('sphere_cursor_grid_east')
	a.fmr(12, 1)
	a.fneg(13, 0)
	a.fmr(10, 4)                       # E
	a.fcmpo(8, 4)
	a.label('sphere_cursor_grid_sign')
	a.bge('sphere_cursor_grid_store')
	a.fneg(12, 12)
	a.fneg(13, 13)
	a.fneg(10, 10)
	a.label('sphere_cursor_grid_store')
	a.stfs(12, 0x90, 1)
	a.stfs(13, 0x94, 1)
	a.stfs(10, 0x98, 1)
	a.addi(3, 1, 0x90)
	a.addi(4, 1, 0x90)
	a.bl(std(PS_VEC_NORMALIZE))
	a.label('sphere_cursor_grid_done')
	a.addi(3, 1, 0x78)                 # original
	a.b(std(CURSOR_FORWARD_NEXT))

	# called instead of Util::CalcTilePostureOnCylinder(r3 = matrix, r4 = flat position), same interface
	a.label('sphere_balloon')
	a.mflr(0)
	a.stwu(1, -0x50, 1)
	a.stw(0, 0x54, 1)
	a.stw(31, 0x4C, 1)
	a.stw(30, 0x48, 1)
	a.stfd(31, 0x40, 1)
	a.stfd(30, 0x38, 1)
	a.stfd(29, 0x30, 1)
	a.mr(30, 3)
	a.mr(31, 4)
	a.bl(std(GAME_MANAGER_GET))
	a.lwz(0, LOOPING_MODE, 3)
	a.cmpwi(0, 1)
	a.beq('sphere_balloon_sphere')
	a.mr(3, 30)
	a.mr(4, 31)
	a.bl(std(CALC_POSTURE_CYLINDER))   # original
	a.b('sphere_balloon_done')
	a.label('sphere_balloon_sphere')
	a.bl(std(GAME_PROGRESS_GET))
	a.lwz(3, TILE_MAP, 3)
	a.lfs(0, RADIUS, 3)
	a.lfs(1, 4, 31)
	a.fadds(31, 0, 1)                  # f31 = R + height
	a.lfs(0, COUNT, 3)
	a.lis(4, ha(a.labels['tenth_turn']))
	a.lfs(1, a.labels['tenth_turn'] & 0xFFFF, 4)
	a.fdivs(1, 1, 0)                   # 2 pi / (10 N)
	a.lfs(0, 0, 31)
	a.fmuls(30, 0, 1)                  # f30 = a
	a.lfs(0, 8, 31)
	a.fmuls(29, 0, 1)                  # f29 = b
	for reg, func, off in ((30, SIN, 0x10), (30, COS, 0x14), (29, SIN, 0x18), (29, COS, 0x1C)):
		a.fmr(1, reg)
		a.bl(std(func))
		a.frsp(1, 1)
		a.stfs(1, off, 1)
	a.lfs(0, 0x10, 1)                  # sin a
	a.lfs(1, 0x14, 1)                  # cos a
	a.lfs(2, 0x18, 1)                  # sin b
	a.lfs(3, 0x1C, 1)                  # cos b
	a.stfs(1, 0x00, 30)                # x axis (cos a, -sin a, 0)
	a.fneg(5, 0)
	a.stfs(5, 0x10, 30)
	a.li(0, 0)
	a.stw(0, 0x20, 30)
	a.fmuls(5, 0, 3)                   # y axis (sin a cos b, cos a cos b, sin b), position along it
	a.stfs(5, 0x04, 30)
	a.fmuls(5, 5, 31)
	a.stfs(5, 0x0C, 30)
	a.fmuls(5, 1, 3)
	a.stfs(5, 0x14, 30)
	a.fmuls(5, 5, 31)
	a.stfs(5, 0x1C, 30)
	a.stfs(2, 0x24, 30)
	a.fmuls(5, 2, 31)
	a.stfs(5, 0x2C, 30)
	a.fmuls(5, 0, 2)                   # z axis (-sin a sin b, -cos a sin b, cos b)
	a.fneg(5, 5)
	a.stfs(5, 0x08, 30)
	a.fmuls(5, 1, 2)
	a.fneg(5, 5)
	a.stfs(5, 0x18, 30)
	a.stfs(3, 0x28, 30)
	a.label('sphere_balloon_done')
	a.lfd(29, 0x30, 1)
	a.lfd(30, 0x38, 1)
	a.lfd(31, 0x40, 1)
	a.lwz(30, 0x48, 1)
	a.lwz(31, 0x4C, 1)
	a.lwz(0, 0x54, 1)
	a.mtlr(0)
	a.addi(1, 1, 0x50)
	a.blr()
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
