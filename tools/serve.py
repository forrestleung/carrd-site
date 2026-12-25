#!/usr/bin/env python3
"""Local dev server for carrd-site.

    python3 tools/serve.py [port]        (default 8770)

Serves this folder like `python -m http.server`, plus two dev-only extras so the
local copy behaves like forrestleung.com:

0. Serves site/ (the local copy) at the root: http://localhost:8770/
1. Proxy for APIs that only answer forrestleung.com (CORS). The now-playing
   widget fetches the Spotify worker; the browser blocks that from localhost.
   This server fetches it server-side and returns it from /__proxy/<name>.
2. A tiny fetch() shim injected into every HTML page it serves, which reroutes
   those API URLs to the proxy. The files on disk are never changed, so
   `tools/variant.py diff/export` and the Carrd paste blocks stay clean.

3. The procedural sky, added to the root page as it is served: the two sky embeds
   and the footers drawn without suns, clouds and birds. site/ itself stays a clean copy
   of the live site. Set SKY = False to see the page without it.

Also sends no-store headers so edits show up on a plain reload.
"""
import http.server
import os
import re
import socketserver
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# name -> upstream origin. Add more here if another embed calls a locked-down API.
PROXIES = {
    "spotify": "https://spotify.fleung48.workers.dev",
}

SHIM = (
    "<script>/* injected by tools/serve.py (local only, not part of the site) */"
    "(function(){var P=%s,f=window.fetch;window.fetch=function(i,o){"
    "if(typeof i==='string'){for(var k in P){if(i.indexOf(P[k])===0){i='/__proxy/'+k+i.slice(P[k].length);break;}}}"
    "return f.call(this,i,o);};})();</script>"
) % ("{" + ",".join('"%s":"%s"' % kv for kv in PROXIES.items()) + "}")


SKY = True
SKY_EMBEDS = ("7-sky-procedural.html", "8-sky-geese-balloons-banner.html", "9-site-fixes.html")
ABOUT = "Forrest Leung is a computer science graduate student at Dartmouth, interested in how data and AI shape society."
# Fixes that are made in the Carrd editor on the live site: (what live has now, what it becomes). Once live has one, it no longer matches here.
FIXES = [
    # the project pages load when opened, not on every visit, and have a name for screen readers
    ('<iframe src="https://forrestleung.github.io/redesign-project/', '<iframe loading="lazy" title="Dartmouth shuttle map redesign" src="https://forrestleung.github.io/redesign-project/'),
    ('<iframe src="https://forrestleung.github.io/behind-the-wap/', '<iframe loading="lazy" title="Behind the WAP" src="https://forrestleung.github.io/behind-the-wap/'),
    ('<iframe src="https://forrestleung.github.io/PLTR-', '<iframe loading="lazy" title="PLTR investment thesis, April 2026" src="https://forrestleung.github.io/PLTR-'),
    ("pointer-events: none; opacity: .55; transition: opacity 1.5s ease-in-out; background", "pointer-events: none; opacity: .4; transition: opacity 1.5s ease-in-out; background"),   # fainter footer, same as the sky
    ("flex-shrink: 0; width: 100%; height: var(--h);", "flex-shrink: 0; align-self: flex-start; width: calc(100% + var(--h) * 6); height: var(--h);"),   # the mountains slide as one picture instead of being repainted every frame
    ("to { background-position: calc(var(--h) * -6) 100%; }", "to { transform: translateX(calc(var(--h) * -6)); }"),
    ("#fieldnotes-section", "#field-notes-section"),                      # the footer code's typo
    ('<img src="assets/images/image02.jpg?v=90b039c9" alt=""', '<img src="assets/images/image02.jpg?v=90b039c9" alt="Portrait of Forrest Leung"'),
    ('content="Personal Site!"', 'content="%s"' % ABOUT),
    ("Here&#39;s an periodically", "Here&#39;s a periodically"),
    (".exb .t h4{", ".exb .t h3{"), (".exb .t.top h4{", ".exb .t.top h3{"), (".exb .t.old h4{", ".exb .t.old h3{"),
    ("\\x3ch4>'", "\\x3ch3>'"), ("\\x3c/h4>", "\\x3c/h3>"),
]
FOOTERS = {3: "home", 4: "about", 5: "experience", 6: "field-notes"}


def with_sky(page, extra=""):
    """The page (text) with the sky and fixes embeds before </body>, the retouched footers, and FIXES."""
    parts = []
    for name in SKY_EMBEDS:
        with open(os.path.join(ROOT, "carrd-embeds", name), encoding="utf-8") as fh:
            parts.append(fh.read())
    for old, new in FIXES:
        page = page.replace(old, new)
    for n, name in FOOTERS.items():
        page = re.sub(r"assets/images/image0%d\.png(\?v=\w+)?" % n, "/footers/%s.webp" % name, page)
    i = page.rindex("</body>")
    return page[:i] + "".join(parts) + extra + page[i:]


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        if "/__proxy/" in (args[0] if args else "") or (len(args) > 1 and str(args[1])[0] in "45"):
            super().log_message(fmt, *args)

    def translate_path(self, path):
        # The site lives in site/; serve it at the root so http://localhost:8770/
        # is the local copy itself. Anything not found at the root (assets/,
        # cdn-cgi/, ...) falls back to site/. variants/<name>/ still work as-is.
        clean = path.split("?", 1)[0].split("#", 1)[0]
        if clean in ("", "/", "/index.html"):
            return os.path.join(ROOT, "site", "index.html")
        p = super().translate_path(path)
        if not os.path.exists(p):
            alt = os.path.join(ROOT, "site", os.path.relpath(p, ROOT))
            if os.path.exists(alt):
                return alt
        return p

    def do_GET(self):
        if self.path.startswith("/__proxy/"):
            return self.proxy()
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            index = os.path.join(path, "index.html")
            if os.path.exists(index) and self.path.split("?")[0].endswith("/"):
                path = index
        if path.endswith(".html") and os.path.isfile(path):
            return self.send_html(path)
        return super().do_GET()

    def do_POST(self):
        # The ideas ranking page saves your votes here so they survive and can be read back.
        if self.path.split("?")[0] != "/__ideas/results":
            self.send_error(404)
            return
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 200_000:
            self.send_error(413)
            return
        body = self.rfile.read(n)
        try:
            import json
            json.loads(body)
        except ValueError:
            self.send_error(400, "not JSON")
            return
        with open(os.path.join(ROOT, "ideas", "results.json"), "wb") as fh:
            fh.write(body)
        self.send_response(204)
        self.end_headers()

    def send_html(self, path):
        with open(path, "rb") as fh:
            body = fh.read()
        if SKY and path == os.path.join(ROOT, "site", "index.html") and b'class="sky"' not in body:
            try:
                body = with_sky(body.decode("utf-8")).encode("utf-8")
            except (OSError, ValueError) as e:     # e.g. the sky isn't built: serve the plain page
                print("sky not added:", e)
        low = body[:4000].lower()
        i = low.find(b"<head")
        if i != -1:
            j = body.find(b">", i) + 1
            body = body[:j] + SHIM.encode() + body[j:]
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def proxy(self):
        rest = self.path[len("/__proxy/"):]
        name, _, tail = rest.partition("/")
        name, q, query = name.partition("?")
        origin = PROXIES.get(name)
        if not origin:
            self.send_error(404, "unknown proxy")
            return
        url = origin + ("/" + tail if tail else "") + (("?" + query) if q else "")
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 local-dev",
            # The worker answers its own site; tell it where the page "is".
            "Origin": "https://forrestleung.com",
            "Referer": "https://forrestleung.com/",
        })
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                data, status = r.read(), r.status
                ctype = r.headers.get("Content-Type", "application/json")
        except urllib.error.HTTPError as e:
            data, status, ctype = e.read(), e.code, e.headers.get("Content-Type", "text/plain")
        except Exception as e:  # network down etc.
            data, status, ctype = str(e).encode(), 502, "text/plain"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8770
    print("Local copy of forrestleung.com at http://localhost:%d  (variants at /variants/<name>/)" % port)
    Server(("", port), Handler).serve_forever()
