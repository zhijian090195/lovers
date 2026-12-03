# A Gallery of Us · 我們走過的每一天

A private 3D gallery (Three.js) of our photos from 2020 to 2026: a gently curving museum hall modelled and lit in Blender (Cycles-baked light), spotlit frames, a polished floor, depth of field, bloom and film grain, and an original lyrical piano piece. Scrolling walks you down the hall and pauses at every photograph.

## Run locally

Any static server works, for example:

```bash
npx serve .            # or: python3 -m http.server 1747
```

Then open the printed address. Opening `index.html` directly from disk will not work (ES modules need a server).

## Change the content

Everything is in `window.SHOWROOM_CONFIG` at the top of `index.html`:

- `photos`: `{ src, date, title }` for each picture, in order. Put the images in `assets/photos/`.
- `chapters`: where each chapter starts (`from` = photo index), its name, light colour and fog colour. `arch: "torii"` gives that chapter a lacquered torii gate.
- `dwellMs`: how long the walk pauses at each photo.
- `fxStyle`: `"luxe"` (fine gold shimmer), `"comic"` (AICDE FX bursts) or `"off"`.

## Rebuild the hall in Blender

The hall geometry and its lighting are baked by `blender/build_hall.py` (Blender 4+/5, Cycles):

```bash
/Applications/Blender.app/Contents/MacOS/Blender -b -P blender/build_hall.py -- --samples 512 --res 2048
python3 blender/to_webp.py assets/hall
```

It writes `assets/hall/hall.glb` and one lightmap per section (`lm_XX.webp`). If you change the photos' shapes, run
`python3 -c "from PIL import Image; import json,glob; json.dump([list(Image.open(f).size) for f in sorted(glob.glob('assets/photos/p*.webp'))], open('blender/photos.json','w'))"` first.
The hall's dimensions must match the constants at the top of the hall section in `index.html`.
If the baked files are missing the page falls back to a simpler real-time hall.

## Music

`assets/music.js` plays an original piano piece (D-flat major, 66 bpm) with self-hosted Salamander piano samples.
It starts on the first click, tap or key press (browsers block sound before that); the Sound button toggles it.
Set `music: false` in the config to remove it.

## Controls

Scroll or swipe to walk · arrow keys / space jump photo to photo · click a photo to walk to it.

## Credits

See `ASSET-LICENSES.md`.
