# A Gallery of Us · 我們走過的每一天

A private 3D gallery (Three.js) of our photos from 2020 to 2026: a dark, gently curving museum hall with spotlit frames, a polished floor, depth of field, bloom and film grain. Scrolling walks you down the hall and pauses at every photograph.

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

## Controls

Scroll or swipe to walk · arrow keys / space jump photo to photo · click a photo to walk to it.

## Credits

Three.js (MIT) and its post-processing addons, self-hosted in `assets/`. Hit effects: AICDE FX (MIT).
