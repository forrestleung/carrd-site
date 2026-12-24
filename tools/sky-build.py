#!/usr/bin/env python3
"""Build the procedural sky: tools/sky-engine.js + .css -> one Carrd embed, and the local preview.
    python3 tools/sky-build.py
"""
import re, subprocess, sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
js = (TOOLS / "sky-engine.js").read_text()
def strip(js):                                  # comments and indents stay in the source
    js = re.sub(r"(?m)^\s*//.*\n", "", js)
    js = re.sub(r"(?m) +// .*$", "", js)
    return re.sub(r"(?m)^\s+", "", js)
js = strip(js)
js = re.sub(r'n: "[^"]+", z:', "z:", js)        # plane names are only for reading the source

def tighten(js):
    """Drop spaces around punctuation, outside strings, to fit Carrd's limit. (The engine has no regex literals.)"""
    out, i = [], 0
    while i < len(js):
        c = js[i]
        if c in "\"'`":
            j = i + 1
            while js[j] != c: j += 2 if js[j] == "\\" else 1
            out.append(js[i:j + 1]); i = j + 1; continue
        if c == " ":
            a, b = out[-1][-1], js[i + 1]
            word = lambda x: x.isalnum() or x in "_$"
            if not (word(a) and word(b)) and not (a == b and a in "+-") and a != "&": i += 1; continue
        out.append(c); i += 1
    return re.sub(r"([;{,(])\n", r"\1", "".join(out))      # fewer lines; Carrd joins them anyway

js = tighten(js)
more = strip((TOOLS / "sky-more.js").read_text())
out, out2 = ROOT / "carrd-embeds" / "7-sky-procedural.html", ROOT / "carrd-embeds" / "8-sky-geese-balloons-banner.html"
out2.write_text("%s<style>\n%s</style>\n<script>\n%s</script>\n" % ((TOOLS / "sky-more.html").read_text(), (TOOLS / "sky-more.css").read_text(), tighten(more)))
fixes = ROOT / "carrd-embeds" / "9-site-fixes.html"       # edited by hand
out.write_text('<div class="sky" aria-hidden="true"></div>\n<style>\n%s</style>\n<script>\n%s</script>\n' % ((TOOLS / "sky-engine.css").read_text(), js))
subprocess.run([sys.executable, str(TOOLS / "carrd-safe.py"), str(out), str(out2), str(fixes)], check=True)   # the preview runs this same safe version
for f in (out, out2, fixes):
    final = re.search(r"<script>(.*?)</script>", f.read_text(), re.S)[1]
    for text in (final, final.replace("\n", " ")):     # Carrd joins lines, so it must also work as one
        subprocess.run(["node", "--check", "-"], input=text, text=True, check=True)

site, preview = ROOT / "site" / "index.html", ROOT / "variants" / "sky" / "index.html"
if site.exists() and preview.parent.exists():
    sys.path.insert(0, str(TOOLS))
    from serve import with_sky                      # the same sky that serve.py adds to http://localhost:8770/
    preview.write_text(with_sky(site.read_text(), (TOOLS / "sky-preview.html").read_text()))
    print("preview: http://localhost:8770/variants/sky/")

# contact sheet: the same two scripts, through sky.kit and skyMore
read = lambda f: (TOOLS / f).read_text()
sheet = read("sky-sheet.html").replace("SKY_CSS", read("sky-engine.css") + read("sky-more.css")).replace("TOW", read("sky-more.html")).replace("ENGINE", read("sky-engine.js") + read("sky-more.js"))
(ROOT / "carrd-embeds" / "sky-sprites" / "contact-sheet.html").write_text(sheet)
print("contact sheet: http://localhost:8770/carrd-embeds/sky-sprites/contact-sheet.html")
