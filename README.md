# carrd-site: local A/B harness for forrestleung.com (Carrd)

## Layout

```
site/                  baseline "A": pristine live snapshot. Never hand-edit.
  index.html, assets/, cdn-cgi/
variants/<name>/       editable copies ("B", "C", ...)
  index.html           edit this
  assets -> ../../site/assets   symlink, so relative paths and #hash nav work
  carrd-export/        generated paste blocks (see Export)
variants.json          list of variants (written by variant.py)
tools/snapshot.py      mirrors the live site into site/
tools/variant.py       new / list / diff / export
tools/serve.py         local server (proxy + no-cache)
```

## Serve

```
python3 tools/serve.py
```
(or the `carrd-site` config in `.claude/launch.json`), then open
http://localhost:8770/ — that is the local copy of your site (same #about, #experience ... links as live).
A variant is at http://localhost:8770/variants/<name>/.

Use `serve.py`, not plain `python3 -m http.server`: the now-playing widget's
Spotify worker only answers forrestleung.com, so `serve.py` fetches it on the
page's behalf (`/__proxy/spotify`) and injects a small fetch shim into the HTML
it serves. Files on disk are untouched, so diffs and Carrd exports stay clean.
It also disables caching so a plain reload shows your edits.

It also adds the procedural sky (`carrd-embeds/7-…` and `8-…`, plus the images in
`footers/`) to the root page as it serves it, so `site/` stays a clean copy of live.
Set `SKY = False` in `serve.py` to see the page without it. After the sky is
published in Carrd and `snapshot.py` is run, it is left alone automatically.
Rebuild the sky with `python3 tools/sky-build.py`.

## Make a variant

```
python3 tools/variant.py new b                # copy of site/
python3 tools/variant.py new c --from b       # copy of another variant
python3 tools/variant.py list                 # variants + change summary
```
Edit `variants/b/index.html`. Carrd components are the elements with ids like
`text31`, `embed12`, `buttons01`. Inside embeds, scripts appear as
`<unloaded-script>` (Carrd swaps them in at runtime). Plain `<script>` works too.

## Diff

```
python3 tools/variant.py diff b               # which components changed vs site
python3 tools/variant.py diff b -v            # with markup diffs
python3 tools/variant.py diff c --against b   # variant vs variant
```
Changes count against the innermost component. Head custom code and body-end
custom code (hidden Head or Body End embeds) are listed as numbered blocks.
Changes to Carrd-generated code and to non-code components (buttons, images,
containers) are reported, but they have to be made in the Carrd editor.

## Export for Carrd

```
python3 tools/variant.py export b
```
This writes `variants/b/carrd-export/`:
- `<embedId>.html`: the full code to paste into that Embed (its inner HTML, with
  `<unloaded-script>` turned back into `<script>`).
- `<textId>.html`: Carrd text markup (`**bold**`, `__italic__`, `==mark==`,
  `[text](url)`, blank line between paragraphs), rebuilt as closely as possible
  from the rendered HTML.
- `head-N.html` / `body-end-N.html`: changed custom-code blocks, plus
  `*-all.html` with the whole region, in case one embed holds several blocks.
- `README.txt`: what to paste where, warnings, and the components to change by
  hand.

## After publishing in Carrd

Re-baseline so `site/` matches live again:
```
python3 tools/snapshot.py
python3 tools/variant.py diff b     # should now be empty (or show what's left)
```
