#!/usr/bin/env python3
"""Snapshot the live Carrd site https://forrestleung.com into ../site/.

Re-runnable: every run re-fetches the live HTML and all same-site assets,
Google Fonts CSS + woff2 files, and the Cloudflare email-decode script, then
replaces site/ contents (index.html, .live-raw.html, assets/, cdn-cgi/).

GET requests only. Python 3 stdlib only.

Usage:  python3 tools/snapshot.py [--out DIR]
"""
import argparse
import hashlib
import html
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SITE = "https://forrestleung.com"
HOSTS = ("forrestleung.com", "www.forrestleung.com")
UA = "Mozilla/5.0 site-mirror"
# Google Fonts picks the font format from the User-Agent; a generic modern
# browser UA is needed to get woff2 instead of ttf.
FONTS_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

fetched = []   # (relpath, bytes)
failures = []  # (url, error)


def get(url, ua=UA, attempts=6):
    """GET with retries; rejects truncated bodies (Content-Length mismatch)."""
    last = None
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
                want = r.headers.get("Content-Length")
                if want is not None and r.headers.get("Content-Encoding") in (None, "identity") \
                        and int(want) != len(data):
                    raise IOError(f"short read {len(data)}/{want}")
                return data
        except urllib.error.HTTPError as e:
            if e.code < 500:
                raise
            last = e
        except Exception as e:  # noqa: BLE001  (IncompleteRead, SSL EOF, proxy 502...)
            last = e
        time.sleep(min(1.5 * (i + 1), 6))
    raise last


def write(stage, rel, data):
    path = os.path.join(stage, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    fetched.append((rel, len(data)))


# ---------------------------------------------------------------- reference discovery
# Absolute same-site URLs, tolerating JSON-escaped slashes (https:\/\/...).
ABS_RE = re.compile(r'https?:(?:\\?/){2}(?:www\.)?forrestleung\.com((?:\\?/)[^"\'\s)<>,`]*)')
# Relative asset paths:  assets/...  ./assets/...  /assets/...  /cdn-cgi/scripts/...
REL_RE = re.compile(r'(?<![\w.:/\\-])(?:\./|/)?((?:assets|cdn-cgi/scripts)/[^"\'\s)<>,`?#\\]+)')


def clean_path(p):
    """'\\/assets\\/x.jpg?v=1#a' -> 'assets/x.jpg' (or None if not a file)."""
    p = p.replace("\\/", "/")
    p = re.split(r"[?#]", p, maxsplit=1)[0]
    p = urllib.parse.unquote(html.unescape(p)).lstrip("/")
    if not p or p.endswith("/") or ".." in p.split("/"):
        return None
    if p.startswith("cdn-cgi/l/"):          # email-protection link, not an asset
        return None
    if not re.search(r"\.[A-Za-z0-9]{1,5}$", p.rsplit("/", 1)[-1]):
        return None
    if p.endswith((".html", ".htm")):
        return None
    return p


def find_site_refs(text):
    refs = set()
    for m in ABS_RE.finditer(text):
        p = clean_path(m.group(1))
        if p:
            refs.add(p)
    for m in REL_RE.finditer(text.replace("\\/", "/")):
        p = clean_path(m.group(1))
        if p:
            refs.add(p)
    return refs


CSS_URL_RE = re.compile(r'url\(\s*([\'"]?)([^\'")]+)\1\s*\)')


# ---------------------------------------------------------------- google fonts
GF_RE = re.compile(r'https://fonts\.googleapis\.com/css2?\?[^"\'\s)<>]+')


def mirror_google_fonts(stage, page):
    """Download each Google Fonts stylesheet + woff2s; return {orig_url: local_rel}."""
    mapping = {}
    for raw_url in sorted(set(GF_RE.findall(page))):
        url = html.unescape(raw_url)
        name = "gfonts-" + hashlib.sha1(url.encode()).hexdigest()[:8] + ".css"
        rel = "assets/fonts/" + name
        try:
            css = get(url, FONTS_UA).decode("utf-8")
        except Exception as e:  # noqa: BLE001
            failures.append((url, repr(e)))
            continue

        def repl(m):
            furl = m.group(2)
            if not furl.startswith("https://fonts.gstatic.com/"):
                return m.group(0)
            fpath = urllib.parse.urlparse(furl).path           # /s/raleway/v34/xxx.woff2
            fname = fpath.replace("/s/", "", 1).strip("/").replace("/", "-")
            frel = "assets/fonts/" + fname
            if not os.path.exists(os.path.join(stage, frel)):
                try:
                    write(stage, frel, get(furl, FONTS_UA))
                except Exception as e:  # noqa: BLE001
                    failures.append((furl, repr(e)))
                    return m.group(0)
            return "url(" + fname + ")"

        css = CSS_URL_RE.sub(repl, css)
        write(stage, rel, css.encode("utf-8"))
        mapping[raw_url] = rel
        if raw_url != url:
            mapping[url] = rel
    return mapping


# ---------------------------------------------------------------- rewriting
# Matches tags we must not touch (canonical / og / twitter meta), otherwise an
# absolute same-site URL that points at a mirrored file.
PROTECT_OR_ABS = re.compile(
    r'(<meta\b[^>]*>|<link\b[^>]*rel="canonical"[^>]*>)'
    r'|https?:((?:\\?/){2})(?:www\.)?forrestleung\.com((?:\\?/)[^"\'\s)<>,`]*)'
)


def rewrite_html(page, downloaded, fonts_map):
    def repl(m):
        if m.group(1):
            return m.group(0)
        tail = m.group(3)
        escaped = tail.startswith("\\/")
        p = clean_path(tail)
        if p is None or p not in downloaded:
            return m.group(0)
        rel = tail.lstrip("\\/")          # keep ?v= query so references still work
        return rel
    page = PROTECT_OR_ABS.sub(repl, page)
    # root-relative /assets/... and /cdn-cgi/scripts/... -> relative, so the
    # mirror works when served from a sub-directory (e.g. /site/).
    page = re.sub(r'((?:src|href|data-src|srcset|content)=["\']|url\(["\']?)/((?:assets|cdn-cgi/scripts)/)',
                  r"\1\2", page)
    for orig, rel in sorted(fonts_map.items(), key=lambda kv: -len(kv[0])):
        page = page.replace(orig, rel)
    return page


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "site"))
    args = ap.parse_args()
    out = os.path.abspath(args.out)
    stage = os.path.join(out, ".staging")

    print(f"Fetching {SITE}/ ...")
    try:
        raw = get(SITE + "/")
    except Exception as e:  # noqa: BLE001
        print(f"FATAL: could not fetch live HTML: {e!r}")
        return 2
    page = raw.decode("utf-8")

    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    with open(os.path.join(stage, ".live-raw.html"), "wb") as f:
        f.write(raw)

    # Same-site assets (iterate so CSS files pulling in more url()s are followed).
    todo = sorted(find_site_refs(page))
    downloaded = set()
    while todo:
        rel = todo.pop(0)
        if rel in downloaded:
            continue
        downloaded.add(rel)
        url = SITE + "/" + urllib.parse.quote(rel)
        try:
            data = get(url)
        except Exception as e:  # noqa: BLE001
            prev = os.path.join(out, rel)
            if os.path.isfile(prev):          # keep the previous snapshot's copy
                with open(prev, "rb") as f:
                    write(stage, rel, f.read())
                failures.append((url, repr(e) + " [kept previous copy]"))
            else:
                failures.append((url, repr(e)))
            continue
        write(stage, rel, data)
        if rel.endswith(".css"):
            base = rel.rsplit("/", 1)[0]
            for m in CSS_URL_RE.finditer(data.decode("utf-8", "replace")):
                u = m.group(2)
                if u.startswith("data:") or re.match(r"https?://", u) and not any(h in u for h in HOSTS):
                    continue
                if re.match(r"https?://", u):
                    p = clean_path(urllib.parse.urlparse(u).path)
                else:
                    p = clean_path(urllib.parse.urljoin(base + "/", u))
                if p and p not in downloaded:
                    todo.append(p)

    fonts_map = mirror_google_fonts(stage, page)
    local = rewrite_html(page, downloaded, fonts_map)
    with open(os.path.join(stage, "index.html"), "w", encoding="utf-8") as f:
        f.write(local)

    # Swap staging into place (only the paths this script manages).
    for name in ("index.html", ".live-raw.html", "assets", "cdn-cgi"):
        dst = os.path.join(out, name)
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        elif os.path.exists(dst):
            os.remove(dst)
        src = os.path.join(stage, name)
        if os.path.exists(src):
            os.rename(src, dst)
    shutil.rmtree(stage, ignore_errors=True)

    total = sum(n for _, n in fetched) + len(raw) + len(local.encode())
    print(f"\nWrote {out}/index.html ({len(local.encode()):,} B) and .live-raw.html ({len(raw):,} B)")
    print(f"Fetched {len(fetched)} files:")
    for rel, n in sorted(fetched):
        print(f"  {n:>10,}  {rel}")
    print(f"Total size (incl. HTML): {total:,} B")
    leftover = [m.group(0) for m in re.finditer(r"https?://(?:www\.)?forrestleung\.com/assets/[^\"'\s)]*", local)]
    if leftover:
        print(f"Remaining absolute asset URLs (meta/og only, intentional): {leftover}")
    if failures:
        print(f"\n{len(failures)} FAILURES:")
        for u, e in failures:
            print(f"  {u}  ->  {e}")
        return 1
    print("\nNo failures.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
