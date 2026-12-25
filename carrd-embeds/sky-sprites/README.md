# Sky drift

The sky is `../7-sky-procedural.html`: a single Carrd Embed, Type **Code**, Style **Hidden** > **Body End**.

Works like the shan-shui generator, with live weather on top.

- **Weather decides what kind of sky it is.** On every load it looks up the visitor's rough location from their IP address with [GeoJS](https://www.geojs.io/) (Hanover, NH if that fails), then asks [Open-Meteo](https://open-meteo.com/) for the weather there, on load and every 15 minutes. Low cloud makes banks, high cloud makes thin veils, and only rain makes dark, raining clouds. Veils hide behind overcast. Stars and meteors need a dark, mostly clear night.
- **The sun and moon** stand still, at the spot the real time at the visitor's location puts them (mirrored south of the equator): from left to right, between the music line and the page titles, and higher in the middle on wide windows. Their place is updated every minute. The moon shows its real phase and is only up when it really would be, give or take an hour. Overcast, rain and snow hide both.
- **Planes** are limited to two on screen, counting the banner plane, and fly at different heights.
- **Geese, hot air balloons and the banner plane** are a second embed, `../8-sky-geese-balloons-banner.html`, that plugs into this one (source: `tools/sky-more.*`). It also goes in a hidden Body End embed, in either order. Geese fly on dry days all year; balloons on fair mornings and evenings. The banner plane flies on the home page in any weather, since it is the only way into the panel: on each load it starts at a random spot between the left edge of the heading and the right end of the music line, and comes back in from the right 3 seconds after it leaves (`REST` in `tools/sky-more.js`). Clicking its banner drops down a small panel under the pause button that explains the sky.
- **The footers** in `/footers` are "Seamless loop" exports from the [shan-shui generator](https://github.com/forrestleung/shan-shui-generator) with its moon, birds and mist left out, since the sky now has its own. They are resized to 3600 x 600 with `cwebp -q 82 -alpha_q 90`. Seeds: home 1798100222259, about 1798100359557, experience 1798100389614, field-notes 1798100396911.
- **Noise decides where things go.** A peak in a noise field grows something there, and each cloud, plane, star, flake and meteor is drawn in the browser, so none repeat. It all drifts at the footer's speed.
- **Resizing the window** keeps the sky where it is: sizes are in `em`, where 1em is the footer strip's height, so everything rescales by itself.
- If the weather can't be reached within 2.5 seconds, it shows a fair sky.

Open-Meteo is free for non-commercial use, needs no key, and its data licence (CC BY 4.0) asks for credit. Each visitor's browser contacts Open-Meteo and GeoJS directly, so both see their IP address. The coordinates sent to Open-Meteo are rounded to about 10 km.

To change the place or the look, edit `PLACE`, `LEVEL`, `GAP` and `ODDS` at the top of `tools/sky-engine.js`, then run `python3 tools/sky-build.py`. Add `?seed=42` to the address to repeat a layout.

The build also writes `contact-sheet.html` here, with every sprite enlarged. It is not kept in git.
