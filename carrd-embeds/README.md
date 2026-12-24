# Carrd Embeds

These are the A/B test winners, ready to paste. Portfolio, the About board and Field Notes are final. Experience is still being decided (five designs tied at 5★ in round 6), and Home is set aside. Each file is one complete embed: a `<div>`, a `<style>` and a `<script>`. All of its CSS is scoped to the file's own class, so it won't change anything else on the page.

| File | Section | Where it goes on forrestleung.com | Result |
|---|---|---|---|
| `1-experience-bento-board.html` | Experience | Experience, in place of the role lists (`text20`, `text01`, `text03`, `text26` inside `container06`). Place it just after `divider20` and hide those four, plus the intro paragraph (`text11`) and the hatched divider (`divider20`) above it. | **Pick for Experience** (Bento Board, refined) |
| `2-portfolio-outline.html` | Portfolio | Experience, right under "Portfolio", in place of the project list (`text31`). Hide the small "projects" heading (`text23`). | **Final** (an outline tree by area; click a project for its full write-up) |
| `3-about-board-stamp-ledger.html` | About | About, in place of the music/books/papers board (`embed13`) **below** the travel stamps. Keep the stamps. | Not used: replaced by `3-about-columns-list.html` |
| `3-about-travel-photos.html` | About | In place of the code in your existing "Travel add-on" embed (it starts `/* Travel add-on: polaroids drop...`). Keep the stamps embed and the photo list as they are. | **Final** (five stamps per row; large polaroids in a new random layout each time) |
| `3-about-columns-list.html` | About | About, in place of the music/books/papers board (`embed13`) **below** the travel stamps. Keep the stamps. | **Final** (Reading, Watching, Listening) |
| `4-field-notes-blog.html` | Field Notes | Field Notes, in place of the code inside the existing diary embed (`embed06`). Hide the striped lines above and below it (`divider08`, `divider18`). | **Final** (Index: titles on the left, the chosen post on the right. The title list builds itself. To add a post, copy a whole `po` block and put it above the newest one) |
| `5-field-notes-reading-list.html` | Field Notes | Field Notes, in place of the code inside the existing reading list embed (`embed01`) | **Final** (looks the same; fixes two pages showing at once) |
| `4-field-notes-cards-topic-lines.html` | Field Notes | Not used: Field Notes keeps the live reading list. Its Portfolio version is in `old/`. | Set aside |

The sky (`7-…`, `8-…`) is described in `sky-sprites/README.md`. `9-site-fixes.html` and `site-fixes/` hold the audit fixes; see `site-fixes/README.md`.

Earlier winners that have since been replaced are kept in `old/`.

### Notes for these two

- **Stamp Ledger** borrows the stamp shape from your travel-stamps embed (`--tgt-paper-shape`, `--tgt-edge-shape`), so keep that embed on the page. If it were removed, the small stamps would fall back to plain grey squares.
- **Stamp Ledger** carries its own copy of your board list (`window.TG_ITEMS`) at the top of the file. Before pasting, copy your current list from the old board embed over it, including any `link:"..."` lines; a link adds a "Listen ↗ / Find It ↗ / Read It ↗" link to that entry.
- **Field Notes**: each pick's topics are the last item in its line (`[1,2]` means Security and Society, counting from 0 in the `T` list). I grouped them myself, so change any that don't fit.

## How to add one in Carrd

1. Open the site in the Carrd editor and go to the section.
2. Click **+** → **Embed** and place it where the old content was.
3. Set **Type** to **Code** and **Style** to **Inline**.
4. Paste the whole file into **Code**.
5. Hide or delete the old element it replaces.
6. Click **Publish changes** and check the live page on desktop and phone.

## Before pasting an edited embed

Run `python3 tools/carrd-safe.py carrd-embeds/<file>` first. Carrd cuts an embed off at 16,384 characters, joins script lines (so a `//` comment swallows the rest), and reads tag-like text in scripts as real tags, which can break every page. `2-portfolio-outline.html` is a compacted build of `ideas/08-portfolio-trees/b.html`, which is the readable copy.

## Notes

- Photos load from `/assets/images/...`, the same paths your Carrd site already serves, so nothing needs to be uploaded.
- Animations start when the section scrolls into view, so they work in Carrd's hash-routed sections (#about, #experience, #field-notes).
- If someone's device has reduced motion turned on, the animations are skipped.
