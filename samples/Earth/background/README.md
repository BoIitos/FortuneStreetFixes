# Earth background

Sources of the `Earth` background (star sky, Earth and Moon, intro camera). Everything here is own content;
`make.bat` leaves this folder out of `Earth.zip`. The finished files are one level up:
`Earth.cmpres`, `Earth.scene`, `Earth.png` (map icon) and `ui_menu_earth_a/b/c.png` (turnlot images).
The models and the camera inside keep the names of the board's first version (`bigglobe_sky`, `bigglobe_earth`,
`bigglobe_moon`, `bigglobe_cam_intro01`); `Earth.scene` refers to them by these names.

## Contents

| File | What it is |
|---|---|
| `brawlcrate/earth.brres` | The BRRES as saved in BrawlCrate: models `bigglobe_sky`, `bigglobe_earth`, `bigglobe_moon`, their CMPR textures and the camera animation `bigglobe_cam_intro01`. |
| `brawlcrate/earth.png` | Earth texture, 1024 x 512, equirectangular. |
| `brawlcrate/moon.png` | Moon texture, 1024 x 512, equirectangular. |
| `tools/make_space.py` | Earth and Moon models (COLLADA), textures, `Earth.scene`, turnlot images and map icon. |
| `tools/make_sky.py` | Star sky: a cube puffed up to a sphere, facing inwards, with a seamless 1024 x 1024 star tile. |
| `tools/make_intro_scn0.py` | Intro camera as a standalone SCN0 for BrawlCrate. |
| `tools/pack_cmpres.py` | Compresses the BRRES to `.cmpres` (LZ77 type 0x11) and checks it. |
| `tools/brres.py` | LZ77 and BRRES helpers used by `pack_cmpres.py`. |

Python 3 with Pillow. Generated files (`build/`) are not kept in the repository: the scripts give the same
files again.

## Texture sources (public domain)

- Earth: NASA Visible Earth, Blue Marble Next Generation, December 2004 with topography
  (`world.topo.200412.3x5400x2700.jpg`, https://visibleearth.nasa.gov/).
- Moon: Wikimedia Commons, `File:Moon_texture.jpg` (NASA, public domain).

Both were scaled to 1024 x 512 (GX textures are at most 1024 x 1024).

## Making changes

Run in this folder:

```
python tools/make_space.py brawlcrate/earth.png brawlcrate/moon.png build
python tools/make_sky.py build
python tools/make_intro_scn0.py build/bigglobe_cam_intro01.scn0
```

Only run the scripts for what you change. The values are at the top of each script: sizes and the Moon's
place in `make_space.py` (`EARTH_SCALE`, `SKY_SCALE`, `MOON_*`, turnlot views `VIEWS`), the flight in
`make_intro_scn0.py` (`camera()`, `TWIST`).

1. If a model or the camera changed: open `brawlcrate/earth.brres` in BrawlCrate and use Replace on the
   changed entry with the file from `build/` (models: Model Version 11, keep the texture name; textures: CMPR).
   Save.
2. Pack:
   ```
   python tools/pack_cmpres.py brawlcrate/earth.brres build/Earth.cmpres bigglobe_sky bigglobe_earth bigglobe_moon
   ```
3. Copy what changed from `build/` one level up: `Earth.cmpres`, `Earth.scene`, `Earth.png`,
   `ui_menu_earth_a/b/c.png`.
4. Build a test ISO with `testiso.bat` in the repository root.

## Things to know

- The board's poles lie on z (north at -z), the bank's column on +y. The Earth's meridian 10 degrees east lies
  on the bank's column (`LON_AT_BANK`).
- `SetupFlag.UseDof2` in the scene must stay 1, otherwise the game crashes at 0x800D2184.
- In the intro the game ignores the aim of the SCN0 camera and looks at the centre, but it uses twist. The
  camera keeps world y as up, so seen from the north the Earth is upside down without twist 180.
- The Moon stays farther away than any camera (about 614, the cameras at most 270), so it never stands between
  camera and Earth.
