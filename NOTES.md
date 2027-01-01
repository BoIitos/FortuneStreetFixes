# Working notes

Handover notes for continuing this work, also in a new Claude Code session. The README describes the fixes. This file holds what is needed to continue: state, methods and conventions.

## Conventions

- Answer in German unless the user writes English. Repository files stay in English.
- Commit or push only when asked. The user usually commits.
- The user tests in Dolphin and reports results. Do not call a fix confirmed before that.
- Never commit game files, `main.dol` files or decompiled game code. Mods contain patches only.

## Workspace

Expected next to each other, paths differ per machine:

- `FortuneStreetFixes`: this repository, used as a CSMM modpack.
- `boom-street-decomp`: decompilation project for PAL ST7P01. Game code is not decompiled, but the disassembly in `build/ST7P01/asm` and the symbols in `config/ST7P01/symbols.txt` are the main reference. Build it to get `build/`; it needs the game image in `orig/`.
- `csmm`: CSMM source (csmm-qt). Useful files: `lib/gameinstance.cpp` (address tables), `lib/mods/modloader.cpp`, `lib/importexportutils.cpp`, `lib/configuration.cpp`.
- CSMM 7.4.0 install with `csmmpython` and `wit`.
- Test modpack with the maps `glitch86`-`glitch88`, `large`, `max_paths` and `Borg`. `max_paths` has 128 squares and theme DragonQuest (today `FeelFree` in `samples/`).
- A patched `main.dol` of the US version (`ST7E01`) from Fortune Street 2. It is useful for checking addresses, but it is not an original file.

## Open points

- **Fix 8 (model heap):** confirmed: an autopilot game of 802 rounds on `max_paths` with the Mario Character Pack finished without a crash, and the breakpoints for a failed fallback and for fix 9 never hit. History: a 4 MB heap removed the crash but hung before the title screen with the pack; 3.25 MB started but later crashed. Now the heap stays at 3 MB and `Resource::Model::Obj::init` retries with `Memory::Wii::Allocator()` when `Construct` returns NULL. The first crash read in `exec` without a write in `Open` first, which is not explained yet.
  Measured with the Mario Character Pack on `max_paths` (logging breakpoint on the fallback path, `r4` = requested size, `r7`/`r10` = free block at the end of the model heap, which ends at 0x935E0010): each selector opening falls back for about 40-55 panels of 0x1B20 bytes (about 340 KiB). The count varies with fragmentation. The free block at the end shrank twice early (0x5A0, 0x480 bytes, probably board models) and then stayed at 0xDB0 over four openings, so no leak in the model heap. A second model of 0x1E100 bytes (about 120 KiB) also falls back: the star animation on Boon and Boom squares. The fallback models come from MEM1 and their addresses are reused across openings, so they are freed; the task heap was never needed.
- **Hang before Memory Blocks (fix 11, confirmed):** in an autopilot game after 545 rounds (FeelFree, Mario Character Pack, wolfs_ai_mod, cswt) the minigame title stayed up forever. `Game::GameManager::exec` waited in state 9 (+0x4CC = 9, handler at 0x800D1498) for `Resource::Async::IsReady` on GameManager+0x21C + 8 × kind (kind +0x218 = 1, `game/mg_block.brres`). The `Resource::Async` had +0xC = NULL: the first `File::Async::Access::Read` (0x8000A39C) in `Resource::Async::Async` (0x800511B0) failed because the read buffer (task heap, `File::Allocator::Default`, tag `FILE`) found no free block, and the game never retries. Memory dumps (`tools/heapdump.py`): the task heap had 6.25 MB free in 994 blocks, the largest 2.53 MB. Between the free blocks lay one 2.5 MB `TNMB` block: the font vector of a `Scene::Layout::ResourceHolder` (owner 0x8159B860 in both dumps, vector at +0xBC) with 101,984 copies of the same `{shared_ptr<FontHolder>, empty FontRefLink}`, appended by `Scene::Layout::Manager::SetExtraFont`. After 25 rounds of a new game it held 4,179 entries and the task heap had 42 free blocks, the largest 6.63 MB. Fix 11 skips duplicate appends. If the hang comes back: `Memory::Heap::Malloc` falls back from the MEM1 heap to the task heap, but not the other way round; the MEM1 heap had a free block of 4.28 MB, so a reverse fallback would be the next step. To check the fix, dump memory after many rounds and look at the vector size at ResourceHolder+0xC0. With fix 11, after 244 rounds: 10 entries, task heap 8.62 MB free in 32 blocks, largest 6.63 MB (same as after 25 rounds without the fix). `TNMB` grew from 17,762 to 18,287 blocks between round 25 and 244, but its bytes fell slightly; a later dump should show whether that is noise. It was: after 470 rounds 17,923 blocks, at the end of the game (486 rounds) 13,763; the font vectors stayed at 9-10 entries and the largest free block of the task heap at 6.6 MB. The game ended at 486 rounds without a hang, so no game has passed 545 rounds yet, but the heap shows no growth that could lead there.
- **Possible leak:** it is not checked whether `ChanceCardSelector::Close` frees everything. A crash that returns much later would point to a leak or steady growth. Two clean games of more than 300 rounds speak against a large leak.
- **Heap fill level:** never measured directly. The cause is derived from code and registers.
- **Selector tiles:** `r20` was 60 in the crash, the tile count was not confirmed (probably 64), and the user saw a complete selection after ignoring the exceptions. This is unexplained.
- **Both crashes happened on square 6 of `max_paths`** (spade suit square). `Open` does not depend on the square as far as read, so this may be chance.
- **Optional hardening:** skip tiles in `ChanceCardSelector::exec` when `GetResMatChan` returns NULL, so a full heap no longer crashes. Not implemented, because it would hide the warning.
- **Fortune Street:** patch sites match in the patched US `main.dol`, not tested in game. Itadaki Street is only checked by calculation.
- **Real hardware:** nothing has been tested there.
- **More than 12 districts:** judged not worthwhile. It touches about 277 stock accesses, 89 area base references, 67 places with stride 0x78, save format, UI and possibly CSMM.

## Findings not in the README

Memory:

- `Memory::Wii::Allocator()`: `Memory::Heap` in MEM1. `ScnRoot` of the board scene comes from here.
- `Memory::Wii::Allocator4NW()`: separate expanded heap in MEM2, used only by `Resource::Model::Obj::init`. `Memory::Init` sets its size. The task heap gets the rest of MEM2.
- The main stack is 128 KB (0x8081F018-0x8083F018).

`Gm::Area` (0x78 bytes, 12 at `g_board`+0x2A00):

| Offset | Content |
|---|---|
| 0x00 | Stock price related value |
| 0x04 | id |
| 0x08-0x0F | Shop squares (maximum 8) |
| 0x10 | Shop count |
| 0x14-0x63 | Table of 20 values, read by `CalcSellStockLimit`. 0x14 + 4 × player is the stock that player holds in the district (`GPProcStock::ProcSell` uses it as the sell maximum, capped at 999) |
| 0x64, 0x68, 0x6C | Values used for prices; 0x68 is the current stock price as used in `BuyStock`, 0x6C its previous value |
| 0x74 | Stock traded this turn |

`Gm::Player` (0x4DC bytes, array at `g_board`+0x2FA0, `g_board` = 0x8054D018): completed turns at 0x404 (`Gm::Board::GetAroundTurn` returns the minimum over active players, +0x470 != 0 and +0x464 <= 0, as the completed rounds; `tools/heapdump.py` prints it), stock counters at 0x414-0x443, 4 bytes per district.

`Game::AreaUI`: `UIAreaShopStatus` boxes were at +0x4C (0x48 bytes each, layout pointer at box+0x34), layout at +0x34, game manager at +0x30, `UIPlayerStock` x4 at +0x1FC. The boxes now live at +0xB08.

`ChanceCardSelector`: tile pointers at +0x2C + 4i, grid size +0x148 x +0x14C. Tile +0x14 is the `Resource::Model::Obj`; its +0x50 is the `ResMdl`, its +0x54 the `ScnMdl`. The panels come from `game/ui_game_chance_panel.cmpres` (`obj_ui_panel`, or `obj_ui_panel_b` for theme 1), material `MT_panel`.

Layouts: pane name at +0xC, translate at +0x24, scale at +0x3C, size at +0x44. Header: file size at 0x8, section count at 0xE. The legend window `w_01` is right aligned (base position 5). `ui_game_018_scene.brlyt` is identical in PAL and US, in all language archives.

CSMM:

- User mods are imported with the modpack directory on `sys.path`, so `FortuneStreetFixesCommon.py` can be imported. Changing it needs a CSMM restart, because only the mods themselves are reloaded.
- `mapList.yaml` entries may point to a `.zip` or directly to a `.yaml`. A direct `.yaml` needs all files next to it. `.background.zip` and `.music.zip` are only read for `.zip` maps.
- The mapper is `standard = boom - delta`. Data addresses in generated code must go through `std()`, otherwise they are PAL only. Expected instructions that contain data addresses must be computed from the mapped address.
- Landing directly on a suit square always opens the venture card selection.

Looping (GameManager+0x41C, from the board file header at 0x2A; CSMM: 0 None, 1 Both, 2 Vertical):

- Parameters come from `GetMapGalaxyParam` (map table entry +0x2C; CSMM `MapGalaxyParamTable`, written only when the yaml has a `looping:` section): radius, horizontalPadding, verticalSquareCount at `GameTileMap`+0x78/+0x7C/+0x80. Without them: 30, 1, 16. Original values: StarShip Mario 28/1.05/16, EggPlanet 26/1/16, Easy versions 32/1.2/16 and 23/1/14.
- Mode 2 (cylinder): x = 10X/64·padding, (y, z) = R·(cos b, sin b), rotation (b, 0, 0). Mode 1: see fix 13. `galaxy1.frb`/`o_galaxy1.frb` (unused) are the only original boards with mode 1.
- `GetTileDir` rejects neighbours more than 96 map units (15 world units) away in local x or z; in looping modes it mirrors them instead (wrap across the seam).
- Camera: `GameBoard::Get()` (0x80817818) +0x90 is the `Scene::Camera::forGame::Obj`, target at +0x44, position at +0x50. `GameBcamera::procInterpolation` calls `calcUpVector(up, camera, target)`. `GameManager::Get()`+0x41C is the looping mode (procVirtualKey reads another object at +0x4A0 first).
- Unlocking: `MapIconButton::SetMap` locks a board ("???") when `GameSequenceDataAdapter::IsMapReleased(map index)` is false (save data bit per slot, indices 21-41 map to 0-20). CSMM keeps the slot's unlockId when a map replaces another one, so a new map in a locked slot cannot be played until the slot is unlocked.
- `GameProgress::procTileRotate` (each frame, mode 1 only) transforms (0, 1, 12) by the rotation of the current player's square (or the square cursor) and passes it to `GameTileMap::RefreshRotate`. `GameTile::RefreshRotate` turns each square about its up axis by 0 or 180 degrees (90-degree steps with `LoopingSphere`) to face like that square; the turn is faded in through +0xC0..+0xD4 (`SetOfsRot`/`GetOfsRot` = +0xCC). `MemoryTileRotate` stores the turn of the current player's square per player (GameProgress+0x2284C + 16 × player: flag; +0x22850: turn); `procTileRotate` (progress states 3-9) and `RestoreTileRotate` (GPProcWalk) write it back to the square he stands on. `LoopingSphere` removes both writes and lets `procTileRotate` snap the turn. `GameChara` takes its posture from `GameTile::GetViewRot` (scene object +0x2C, including that turn) and interpolates it per Euler component while walking (`Util::FadeAngle`); `GameBcamera::exec` builds the camera frame from the chara posture (+0x214).
- `Game::TileCursorUI` (GameProgress+0x2FC): +0x30 target square, +0x34 target position, +0x58 position, +0x64 rotation, +0x4C open. `IsFollowEnd` waits until |target − position| < 1. `normalizePos` puts the position onto the sphere (mode 1) or the cylinder (mode 2, x kept), then rebuilds the axes: up along the position, forward = the old forward axis projected (in mode 2 after setting rotation x from the cylinder angle; `LoopingSphere` skips that in mode 1). `exec` fades the rotation towards the target square (+0x30) and sets rotation y and z to 0 before and after `normalizePos` (cylinder only); `LoopingSphere` skips both in mode 1 and snaps the forward axis to the grid (0x8009A4D0; plain parallel transport turns it on circles of latitude). Unit tests of `normalizePos` alone miss that: test the part of `exec` from 0x8009ACD0 to 0x8009AD84. `getInputVector` moves the cursor along its own x and z axes in looping modes.
- A hang with PC in `SelectThread` means all threads wait; the main thread then usually sits in `VIWaitForRetrace` (frame loop) and the game logic is stuck in a state. List the threads from the active thread queue at 0x800000DC (`OSThread`: context SRR0 at +0x198, LR at +0x84, r1 at +0x4, state at +0x2C8, next active thread at +0x2FC) and walk the stack.
- `GameTile::exec` turns base and animated rotation into Euler angles at +0xB4 (Atan2), which `GetTileDir` uses.

Mini map: `Game::MiniMapMap` (+0x50 DrawPane: +0xD8 small size, +0xDC grid in pixels (also the drawn chip size), +0xE0 drawn size of the larger chips, +0xE4..+0xF0 chip sizes in texels of the chip texture (DrawSelf picks the chip from them; scaling them breaks the chips), +0xF4/+0xF8 board size in squares, +0xFC/+0x100 board size in pixels). `Refresh` stores the board's squares at +0x30 (6 bytes each) and sets the sizes; `DrawPane::DrawSelf` and `MiniMapUI::GetTilePos` read them.

Custom backgrounds (the Earth board uses its own background `Earth`, own content only):

- CSMM wants `<name>.cmpres`, `<name>.scene`, `ui_menu_<name>_a/b/c.png` (turnlot, 853 x 448) next to the map yaml (or in `<name>.background.zip`), and `mapIcon`/`bgmId` in the yaml, since a non-vanilla background has no defaults. Vanilla turnlot images are TPLs in `files/game/game_turnlot_bgNNN.arc` (`wimgt decode` gives PNGs).
- `.cmpres` is a BRRES compressed with LZ77 (type 0x11; 0x10 works too). `.scene` is YAML-like text: Root with SetupFlag, FogSetting, BloomSetting, Dof2Setting, LightSetting (eight Light2, two AmbLight2) and TLItemRoot groups with TLModel entries (`EntryDraw`, optional `TLMover` with Trans/Rot/Scale). Scene units are board units. Original scenes also have `V_INTRO1` (intro camera, SCN0) and some `LV1`-`LV3`/`V_MOVEn` groups.
- `Earth`: a BRRES built in BrawlCrate from three unit spheres made by scripts (sky: a cube puffed up to a sphere, facing inwards, each face showing a generated seamless 1024 x 1024 star tile 2 x 2 times; Earth and Moon from NASA maps, public domain; textures CMPR, imported separately; sky material without lighting). The scene (also generated) scales the sky to 800, the Earth to 53 (squares at 54) and puts the Moon (radius 35) about 614 away, farther than any camera, so it never stands between camera and Earth; no fog, depth of field without blur. `V_INTRO1` plays an own SCN0 camera (`bigglobe_cam_intro01`, 1800 frames): it flies from 270 to 200 away and from 56 to 38 degrees north and back, swaying sideways, with Europe in the middle and the Moon top right. `SetupFlag.UseDof2` must stay 1: `GameManager::SceneCBRebuild` reads `Dof2::ScnDof2::m_current` without a check (crash at 0x800D2184 with 0). Lights keep the values of the original boards. Turnlot images are rendered by the same script.
- Intro camera (`V_INTRO1`, TLCameraAnim with an SCN0 camera): the game ignores the SCN0 aim and always looks at the board centre, but it uses twist. The camera keeps world y as up, and the board's north pole is at -z, so a camera north of the Earth shows it upside down; twist 180 puts north on top.
- GX textures are at most 1024 x 1024: a 2048-wide texture shows in Dolphin as stretched texels and stripes.
- The sources of `Earth` (BrawlCrate BRRES, textures and the scripts for models, sky, scene, turnlot images, icon, intro camera and packing) are in `samples/Earth/background/`, see its README. `make.bat` leaves that folder out of `Earth.zip`.

## Debugging in Dolphin

- Crash reports give `PC`. Find the function with a search for the address in `build/ST7P01/asm`, then the callers.
- The warning blocks the debugger. Use an instruction breakpoint on the crashing address with a condition such as `r4 == 0`, so registers are still intact.
- For a leaf function `LR` gives the caller.
- The Dolphin title shows `ST7P02` for CSMM builds of the PAL game.
- A Dolphin exception on a low address means a NULL pointer plus a field offset.

## Tools

See the comments in each script. All run with plain Python unless noted.

- `tools/offline_check.py`: compares all patch sites with a `main.dol` and runs the mods with a simulated mapper, for Boom Street, Fortune Street or Itadaki Street.
- `tools/test_ai_distance.py`: compares the BFS with the original function in unicorn, on a `main.dol` without `AiPathing`.
- `tools/u8.py <arc> <output dir> <name filter>`: extracts files from a U8 archive.
- `tools/brlyt.py <file>`: dumps the panes of a layout.
- `tools/pycsmm.py`: stub of the CSMM Python module for running mods outside CSMM.
- `tools/heapdump.py <dump dir> [suffix] [suffix B]`: free memory, largest free blocks and usage by tag of the task heap and the MEM1 heap in Dolphin dumps (`mem1<suffix>.raw`, `mem2<suffix>.raw`); with two suffixes it compares two dumps.
- `tools/check_looping.py <board.yaml|.frb> [radius] [count] [padding]`: places the squares of a board like `CalcTilePos` (mode 1 with `LoopingSphere`) and reports overlaps, squares beyond the poles and waypoint targets without a direction or in the same direction (`GetTileDir`). The original boards with mode Vertical pass.
- `tools/test_balloon_sphere.py <main.dol>`: unicorn test of `Game::Balloon::procMove` in mode 1 (warp balloon on the Earth board's sphere) and mode 2; emulates `psq_l`, `psq_st`, `ps_add`, `ps_sub`, `ps_muls0` and replaces `PSVECMag`, `PSMTXIdentity`, `Atan2FIdx`, `MTX34RotXYZFIdx` in Python. The model's `SetPos`/`SetRot` (vtable +0x20/+0x28) are stubs that record the values.
- `Util::CalcTilePostureOnCylinder` (balloon in both looping modes, overview camera) has N = 16 built in (angle π z / 80) and ignores `horizontalPadding`: on a mode 2 board with other values the balloon would not follow the squares either. Not changed.
- `tools/test_looping_sphere.py <main.dol>`: unicorn test of `CalcTilePos` in mode 1. It emulates the paired-single instructions of that function (`psq_l`, `psq_st`, `ps_muls0`) in a code hook.
- `testiso.bat`: builds `Samples.zip`, extracts the original ISO, saves with `csmm save --modpack <modlist.txt> --descCfg <mapList.yaml>` (the CLI reads the map list in the same format as Quick Setup) and packs `test.iso`. Paths at the top are for this machine.
- `tools/test_diagonal_input.py <main.dol>`: unicorn test of `DiagonalInput`: key sequences frame by frame against `procVirtualKey`/`procNoneVirtualKey` of the walking window.
- Walking input: `GameInputHuman::getInputProc` collects the keys into bits (data +0x10): pressed up/down/left/right 0x1/2/4/8, A 0x10, B 0x20, plus 0x40, minus 0x80, 1 0x100, 2 0x200; the same order from 0x400 for held and 0x100000 for repeat; swing 0x40000000. While walking only the held directions, B (step back) and minus are used; A, plus, 1 and 2 are free in the original (`DiagonalInput` uses A, 1 and 2). Without any key, `procNoneVirtualKey` is called instead of `procVirtualKey` (also while the AI thinks).
- Button help: `Game::ButtonHelpUI` (GameProgress+0x3A0) holds one message ID per button at +0x234 (-1: not shown); buttons 0-5 are 1, 2, plus, minus, A, B (`ChangeBtn`/`UnRequestBtn`). `Synthes` (0x8017FFF4, every frame) shows them from left to right. `ui_game_002_scene.brlyt` has six positions, but `n_03`-`n_05` lie on `n_00`, so only three entries are usable.
- `tools/test_minimap_scale.py <main.dol>`: unicorn test of the `MiniMapScale` routine (grid, chip sizes, int-to-float helper at 0x40(r1) left intact).
- `tools/test_dir_place.py <main.dol>`: unicorn test of `BranchDirections` (`GetDirPlace` with random branches, original against patched). It replaces `SinCos`, `PSMTXInverse` and `PSMTXMultVec` in Python, because unicorn has no paired singles. The same approach runs game code on a Dolphin dump: map `mem1.raw` at 0x80000000 and `mem2.raw` at 0x90000000, set r2 = 0x80820FA0, r13 = 0x8081CC80 and MSR.FP. After patching code in unicorn, call `ctl_remove_cache`.
- `tools/test_font_leak.py`, `tools/test_number_limit.py`: unicorn tests of the routines of `LayoutFontLeak` and `AiNumberInput` (`pip install unicorn`).

Python pitfalls on Windows: paths with non-ASCII characters may fail as arguments under Git Bash, so copy such files first or use PowerShell. Remove `__pycache__` after running mods from a modpack directory.
