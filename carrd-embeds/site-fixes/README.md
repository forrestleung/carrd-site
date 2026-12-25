# Site fixes, 2026-12-23

Fixes for the ten issues in the design audit. The local site (http://localhost:8770/) already has all of them. To put them on the live site, do these in the Carrd editor.

## Paste

| File | Where |
|---|---|
| `../7-sky-procedural.html`, `../8-sky-geese-balloons-banner.html` | One new embed each: Type Code, Style Hidden > Body End |
| `../9-site-fixes.html` | New embed: Type Code, Style Hidden > Body End, after those two |
| `../1-experience-bento-board.html` | Replaces the code in the Experience board embed |
| `shuttle-map.html`, `behind-the-wap.html`, `pltr-thesis.html` | Each replaces the code in that project page's embed |
| `footer.html` | Replaces the code in the footer embed (`.site-wrapper::after`) |

## Change by hand

- The four footer loops are uploaded on the `#storage` page. `footer.html` uses `image06` for Home, `image05` for About Me, `image04` for Experience and `image03` for Field Notes.
- Field Notes: "Here's an periodically updated list" becomes "Here's a periodically updated list".

## Good to know

- `9-site-fixes.html` finds things by Carrd's own ids (`container01`, `icons02`, `buttons01` and so on). If you delete and remake one of those elements, its id can change and that fix stops applying.
- Carrd can shrink a picture when it is uploaded (once to 1380 x 230, which looked blurry). Check that the loops are still 2304 x 384 on the live site. After replacing one, raise the `?v=` number in `footer.html`, or browsers keep showing the old one.
- Pausing removes the moving background specks, because they are a self-animating picture that can't be frozen.
- In `tools/serve.py`, `FIXES` holds the by-hand changes for the local copy.
- `footer.html` slides the mountains as one picture, so the browser no longer repaints them on every frame.
- The mountains, sky, plane, pause button and music line wait for each other (1.5 seconds at most) and fade in together. The last song is kept in the visitor's browser (`localStorage`), so return visits don't wait for Spotify.
