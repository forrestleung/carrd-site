#!/usr/bin/env python3
"""A/B variant manager for the Carrd site mirror.

Layout (relative to the repo root, i.e. the parent of tools/):
    site/index.html              baseline "A": pristine live snapshot, never hand-edited
    site/assets/...
    variants/<name>/index.html   editable copy
    variants/<name>/assets  ->   ../../site/assets (symlink)
    variants.json                list of variants

Commands:
    variant.py new <name> [--from site|<variant>]
    variant.py list
    variant.py diff <name> [--against site|<variant>] [-v] [--json]
    variant.py export <name> [--against site|<variant>]

Carrd model used by diff/export:
  * Components are elements whose class contains "<kind>-component" and that
    have an id (text31, embed12, buttons01, ...). Sections are <section
    id="*-section">. Each is compared on its *own* markup, with nested
    components replaced by placeholders, so a change is attributed to the
    innermost component only.
  * Inline embed code is the inner HTML of <div id="embedNN"
    class="embed-component ...">. Carrd stores <script> tags inside embeds as
    <unloaded-script> (its loader swaps them back at runtime); export reverses
    that.
  * Head custom code = top-level <head> nodes after Carrd's <noscript> block.
    Body-end custom code = top-level <body> nodes after Carrd's main script.
    These come from hidden Head / Body End embeds; block boundaries between
    separate embeds are not recoverable from the HTML, so they are diffed and
    exported per top-level node.
"""

import argparse
import datetime as _dt
import difflib
import html
import json
import os
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(os.environ.get("PW_ROOT") or Path(__file__).resolve().parent.parent)
SITE = ROOT / "site"
VARIANTS = ROOT / "variants"
MANIFEST = ROOT / "variants.json"

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
        "meta", "param", "source", "track", "wbr", "keygen"}
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
COMPONENT_CLASS_RE = re.compile(r"(?:^|\s)([a-z]+)-component(?:\s|$)")


# --------------------------------------------------------------------------
# HTML -> tree with exact source offsets
# --------------------------------------------------------------------------

class Node:
    def __init__(self, tag, attrs, start, start_end, parent):
        self.tag = tag
        self.attrs = attrs
        self.start = start          # offset of '<'
        self.start_end = start_end  # offset just past the start tag
        self.inner_end = None       # offset of the end tag (inner content stops)
        self.end = None             # offset just past the end tag
        self.children = []
        self.parent = parent

    def get(self, name, default=None):
        return self.attrs.get(name, default)


class _TreeBuilder(HTMLParser):
    # Treat Carrd's <unloaded-script> as raw text, like <script>.
    CDATA_CONTENT_ELEMENTS = tuple(HTMLParser.CDATA_CONTENT_ELEMENTS) + ("unloaded-script",)

    def __init__(self, src):
        super().__init__(convert_charrefs=True)
        self.src = src
        self.line_starts = [0]
        for m in re.finditer("\n", src):
            self.line_starts.append(m.end())
        self.root = Node("#document", {}, 0, 0, None)
        self.root.end = len(src)
        self.stack = [self.root]

    def _offset(self):
        line, col = self.getpos()
        return self.line_starts[line - 1] + col

    def _close_tag_end(self, start):
        gt = self.src.find(">", start)
        return len(self.src) if gt < 0 else gt + 1

    def handle_starttag(self, tag, attrs):
        start = self._offset()
        text = self.get_starttag_text() or ""
        node = Node(tag, {k: (v if v is not None else "") for k, v in attrs},
                    start, start + len(text), self.stack[-1])
        self.stack[-1].children.append(node)
        if tag in VOID:
            node.end = node.start_end
            node.inner_end = node.start_end
        else:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        start = self._offset()
        text = self.get_starttag_text() or ""
        node = Node(tag, {k: (v if v is not None else "") for k, v in attrs},
                    start, start + len(text), self.stack[-1])
        node.end = node.start_end
        node.inner_end = node.start_end
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        start = self._offset()
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                end = self._close_tag_end(start)
                # implicitly close anything left open inside it
                for j in range(len(self.stack) - 1, i, -1):
                    n = self.stack[j]
                    n.end = start
                    n.inner_end = start
                node = self.stack[i]
                node.end = end
                node.inner_end = start
                del self.stack[i:]
                return
        # stray end tag: ignore

    def finish(self):
        self.close()
        for n in self.stack[1:]:
            n.end = len(self.src)
            n.inner_end = len(self.src)
        self.stack = [self.root]
        return self.root


def parse(src):
    b = _TreeBuilder(src)
    b.feed(src)
    return b.finish()


def walk(node):
    stack = [node]
    while stack:
        n = stack.pop()
        yield n
        stack.extend(reversed(n.children))


def find_first(node, tag):
    for n in walk(node):
        if n.tag == tag:
            return n
    return None


# --------------------------------------------------------------------------
# Carrd page model
# --------------------------------------------------------------------------

class Unit:
    """A diffable piece of the page."""

    def __init__(self, key, kind, label, src, own, node=None, parent=None,
                 prev=None, region=None):
        self.key = key          # stable id (component id) or positional key
        self.kind = kind        # text/embed/buttons/... or head/body-end/carrd
        self.label = label      # human description
        self.src = src          # exact outer source
        self.own = own          # source with nested units replaced
        self.node = node
        self.parent = parent    # key of enclosing section/component
        self.prev = prev        # key of previous sibling unit (for "add after")
        self.region = region


def _component_kind(node):
    if not node.get("id"):
        return None
    m = COMPONENT_CLASS_RE.search(node.get("class") or "")
    if m:
        return m.group(1)
    if node.tag == "section" and node.get("id", "").endswith("-section"):
        return "section"
    return None


def _splice(src, start, end, holes):
    """Return src[start:end] with each (s, e, label) hole replaced."""
    out, pos = [], start
    for s, e, label in sorted(holes):
        if s < pos:
            continue
        out.append(src[pos:s])
        out.append("<!--@%s-->" % label)
        pos = e
    out.append(src[pos:end])
    return "".join(out)


def _is_carrd_noscript(node, src):
    return node.tag == "noscript" and ".site-main" in src[node.start:node.end]


def _is_carrd_main_script(node, src):
    if node.tag != "script":
        return False
    body = src[node.start_end:node.inner_end]
    return ("unloaded-script" in body or "addEventListener" in body[:200]) and \
        "$body" in body[:2000]


class Page:
    def __init__(self, path):
        self.path = Path(path)
        with open(self.path, encoding="utf-8", newline="") as f:
            self.src = f.read()
        self.root = parse(self.src)
        self.components = {}     # key -> Unit (ordered)
        self.head_blocks = []    # Units
        self.body_end_blocks = []
        self.carrd_head = None   # Unit
        self.carrd_body = None   # Unit
        self._build()

    # ---- helpers
    def s(self, a, b):
        return self.src[a:b]

    def _build(self):
        src = self.src
        head = find_first(self.root, "head")
        body = find_first(self.root, "body")
        holes_head, holes_body = [], []

        # ---- head custom code: top-level nodes after Carrd's <noscript>
        if head is not None:
            kids = head.children
            cut = None
            for i, n in enumerate(kids):
                if _is_carrd_noscript(n, src):
                    cut = i
            if cut is None:
                # fallback: after the first big Carrd reset stylesheet
                for i, n in enumerate(kids):
                    if n.tag == "style" and src[n.start_end:n.start_end + 40].lstrip().startswith("html,body"):
                        cut = i
                        break
            custom = kids[cut + 1:] if cut is not None else []
            for i, n in enumerate(custom, 1):
                u = Unit("head-%d" % i, "head", "head custom code #%d %s" % (i, _preview(src, n)),
                         src[n.start:n.end], src[n.start:n.end], n, region="head")
                self.head_blocks.append(u)
                holes_head.append((n.start, n.end, u.key))

        # ---- body-end custom code: top-level nodes after Carrd's main script
        if body is not None:
            kids = body.children
            cut = None
            for i, n in enumerate(kids):
                if _is_carrd_main_script(n, src):
                    cut = i
            custom = kids[cut + 1:] if cut is not None else []
            for i, n in enumerate(custom, 1):
                u = Unit("body-end-%d" % i, "body-end",
                         "body-end custom code #%d %s" % (i, _preview(src, n)),
                         src[n.start:n.end], src[n.start:n.end], n, region="body-end")
                self.body_end_blocks.append(u)
                holes_body.append((n.start, n.end, u.key))

            # ---- components & sections
            self._collect_components(body, None, holes_body)

        if head is not None:
            self.carrd_head = Unit("carrd-head", "carrd", "Carrd-generated <head> (styles, meta)",
                                   src[head.start:head.end],
                                   _splice(src, head.start, head.end, holes_head), head)
        if body is not None:
            self.carrd_body = Unit("carrd-body", "carrd",
                                   "Carrd-generated page skeleton (wrappers, icon sprite, scripts)",
                                   src[body.start:body.end],
                                   _splice(src, body.start, body.end, holes_body), body)

    def _collect_components(self, node, parent_key, parent_holes):
        """Find topmost components under node; recurse into each."""
        prev_key = [None]

        def visit(n):
            kind = _component_kind(n)
            if kind:
                key = n.get("id")
                if key in self.components:  # duplicate id: disambiguate
                    k, i = key, 2
                    while "%s~%d" % (k, i) in self.components:
                        i += 1
                    key = "%s~%d" % (k, i)
                self.components[key] = None   # reserve slot: keep document order
                holes = []
                if kind != "embed":   # never look for components inside embed code
                    self._collect_components(n, key, holes)
                own = _splice(self.src, n.start, n.end, holes)
                u = Unit(key, kind, "%s %s" % (kind, key), self.src[n.start:n.end], own, n,
                         parent=parent_key, prev=prev_key[0])
                self.components[key] = u
                parent_holes.append((n.start, n.end, key))
                prev_key[0] = key
                return
            for c in n.children:
                visit(c)

        for c in node.children:
            visit(c)

    # ---- per-unit extraction
    def inner(self, unit):
        n = unit.node
        return self.src[n.start_end:n.inner_end]


def _preview(src, node, width=48):
    body = src[node.start_end:node.inner_end] if node.end != node.start_end else ""
    body = re.sub(r"\s+", " ", body).strip()
    attrs = ""
    if node.get("src"):
        attrs = ' src="%s"' % node.get("src")
    p = "<%s%s> %s" % (node.tag, attrs, body)
    return p if len(p) <= width else p[:width - 1] + "…"


# --------------------------------------------------------------------------
# Diff
# --------------------------------------------------------------------------

class Change:
    def __init__(self, status, unit, old=None, note=""):
        self.status = status   # changed / added / removed
        self.unit = unit       # unit in B (or A for removed)
        self.old = old         # unit in A
        self.note = note

    @property
    def pasteable(self):
        if self.status == "removed":
            return False
        k = self.unit.kind
        return k in ("embed", "text", "head", "body-end")

    def to_json(self):
        u = self.unit
        return {"status": self.status, "key": u.key, "kind": u.kind,
                "label": u.label, "parent": u.parent, "after": u.prev,
                "pasteable": self.pasteable, "note": self.note,
                "whitespace_only": self.whitespace_only()}

    def whitespace_only(self):
        if self.status != "changed":
            return False
        norm = lambda s: re.sub(r"\s+", " ", s).strip()  # noqa: E731
        return norm(self.unit.own) == norm(self.old.own)


def _seq_diff(a_units, b_units):
    out = []
    sm = difflib.SequenceMatcher(None, [u.src for u in a_units], [u.src for u in b_units],
                                 autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        a_part, b_part = a_units[i1:i2], b_units[j1:j2]
        for k in range(max(len(a_part), len(b_part))):
            if k < len(a_part) and k < len(b_part):
                out.append(Change("changed", b_part[k], a_part[k]))
            elif k < len(b_part):
                out.append(Change("added", b_part[k]))
            else:
                out.append(Change("removed", a_part[k]))
    return out


def diff_pages(a, b):
    changes = []
    # components, in B's document order, then A-only ones
    for key, ub in b.components.items():
        ua = a.components.get(key)
        if ua is None:
            changes.append(Change("added", ub))
        elif ua.own != ub.own:
            note = ""
            if _strip_holes(ua.own) == _strip_holes(ub.own):
                ka, kb = _holes(ua.own), _holes(ub.own)
                common_a = [k for k in ka if k in kb]
                common_b = [k for k in kb if k in ka]
                if common_a == common_b:
                    note = "structure only: follows from the ADDED/REMOVED children (%s)" % \
                        ", ".join([k for k in kb if k not in ka] + [k for k in ka if k not in kb])
                else:
                    note = "children reordered: move them in the Carrd editor"
            changes.append(Change("changed", ub, ua, note))
    for key, ua in a.components.items():
        if key not in b.components:
            changes.append(Change("removed", ua))
    changes += _seq_diff(a.head_blocks, b.head_blocks)
    changes += _seq_diff(a.body_end_blocks, b.body_end_blocks)
    for name in ("carrd_head", "carrd_body"):
        ua, ub = getattr(a, name), getattr(b, name)
        if ua is not None and ub is not None and ua.own != ub.own:
            changes.append(Change("changed", ub, ua, "not pasteable: Carrd generates this from "
                                  "design/settings; replicate the change in the Carrd editor"))
    return changes


def _holes(s):
    return re.findall(r"<!--@([^>]*)-->", s)


def _strip_holes(s):
    return re.sub(r"<!--@[^>]*-->", "", s)


def _tokenize(s):
    """Split long one-line HTML/CSS/JS into diffable lines."""
    s = s.replace("\r\n", "\n")
    parts = re.split(r"(?<=[>;}{])|\n", s)
    return [p for p in (x.strip() for x in parts) if p]


def unit_diff(old, new, a_label, b_label, context=1):
    lines = difflib.unified_diff(_tokenize(old), _tokenize(new), a_label, b_label,
                                 n=context, lineterm="")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Export
# --------------------------------------------------------------------------

UNLOADED_OPEN = re.compile(r"<unloaded-script\b", re.I)
UNLOADED_CLOSE = re.compile(r"</unloaded-script\s*>", re.I)


_UNLOCAL = None


def unlocalize(code):
    """Undo tools/snapshot.py's local-mirror rewrites so pasted code points at
    the real URLs again: local Google Fonts CSS -> fonts.googleapis.com, and
    asset paths that were absolute on the live site -> https://forrestleung.com/...
    Built from site/.live-raw.html, the untouched copy of the live page."""
    global _UNLOCAL
    if _UNLOCAL is None:
        import hashlib
        pairs = {}
        raw_path = SITE / ".live-raw.html"
        raw = raw_path.read_text("utf-8") if raw_path.exists() else ""
        for url in set(re.findall(r'https://fonts\.googleapis\.com/css2?\?[^"\'\s)<>]+', raw)):
            name = "gfonts-" + hashlib.sha1(html.unescape(url).encode()).hexdigest()[:8] + ".css"
            pairs["assets/fonts/" + name] = url
        for m in set(re.findall(r'https?://(?:www\.)?forrestleung\.com/((?:assets|cdn-cgi/scripts)/[^"\'\s)<>,`]+)', raw)):
            pairs.setdefault(m, "https://forrestleung.com/" + m)
        _UNLOCAL = sorted(pairs.items(), key=lambda kv: -len(kv[0]))
    for local, orig in _UNLOCAL:
        code = re.sub(r'(?<![\w/.:-])' + re.escape(local), lambda _m, o=orig: o, code)
    return code


def embed_paste_code(page, unit):
    """The code the user pastes into a Carrd Embed (inline) component."""
    code = page.inner(unit)
    code = UNLOADED_OPEN.sub("<script", code)
    code = UNLOADED_CLOSE.sub("</script>", code)
    return unlocalize(code)


class _TextMarkup(HTMLParser):
    """Rendered Carrd text component HTML -> Carrd text-editor markup."""

    SIMPLE = {"strong": "**", "b": "**", "em": "__", "i": "__", "mark": "==",
              "s": "~~", "del": "~~", "strike": "~~", "code": "`"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.paras = []
        self.cur = []
        self.in_p = False
        self.links = []          # stack of (href, start_index_in_cur)
        self.raw_stack = []      # tags emitted verbatim
        self.warnings = []
        self.skip_space = False
        self.saw_p = False
        self.new_tab_links = 0

    def _emit(self, s):
        self.cur.append(s)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "span" and (a.get("class") or "").split() == ["p"]:
            self._flush()
            self.in_p = True
            self.saw_p = True
            self.raw_stack.append(None)
            return
        if tag == "br":
            self._emit("\n")
            self.skip_space = True
            return
        if tag in self.SIMPLE and not attrs:
            self._emit(self.SIMPLE[tag])
            self.raw_stack.append(tag)
            return
        if tag == "a":
            extra = {k: v for k, v in a.items() if k not in ("href", "target", "rel")}
            if extra:
                self.warnings.append("link has attributes Carrd markup can't express: %s" % extra)
            if a.get("target") == "_blank":
                self.new_tab_links += 1
            self.links.append((a.get("href", ""), len(self.cur)))
            self._emit("[")
            self.raw_stack.append("a")
            return
        # unsupported: keep verbatim and warn
        raw = self.get_starttag_text()
        self._emit(raw)
        self.raw_stack.append("raw:" + tag)
        self.warnings.append("raw HTML %s kept verbatim (Carrd text markup has no equivalent; "
                             "recreate with the editor's formatting tools)" % raw)

    def handle_startendtag(self, tag, attrs):
        if tag == "br":
            self.handle_starttag(tag, attrs)
        else:
            self._emit(self.get_starttag_text())
            self.warnings.append("raw HTML %s kept verbatim" % self.get_starttag_text())

    def handle_endtag(self, tag):
        if tag == "br":
            return
        if not self.raw_stack:
            return
        top = self.raw_stack.pop()
        if top is None:
            self._flush()
            self.in_p = False
        elif top == "a":
            href, _ = self.links.pop() if self.links else ("", 0)
            self._emit("](%s)" % href)
        elif top.startswith("raw:"):
            self._emit("</%s>" % top[4:])
        else:
            self._emit(self.SIMPLE[top])

    def handle_data(self, data):
        if self.skip_space:
            if data[:1] in (" ", "\n", "\t"):
                data = data[1:]
            self.skip_space = False
        self._emit(data)

    def _flush(self):
        text = "".join(self.cur)
        if text.strip() or self.saw_p:
            if text != "" or not self.paras:
                self.paras.append(text)
        self.cur = []

    def result(self):
        self.close()
        self._flush()
        return "\n\n".join(p for p in self.paras if p != "" or len(self.paras) == 1)


def text_paste_code(page, unit):
    p = _TextMarkup()
    p.feed(page.inner(unit))
    text = p.result()
    warns = list(dict.fromkeys(p.warnings))
    if p.new_tab_links:
        warns.append("%d link(s) open in a new tab on the rendered page; [text](url) markup "
                     "may not carry that, so check link targets after pasting" % p.new_tab_links)
    return text, warns


# --------------------------------------------------------------------------
# Filesystem / manifest
# --------------------------------------------------------------------------

def page_path(name):
    if name in ("site", "a", "A", "baseline"):
        return SITE / "index.html"
    return VARIANTS / name / "index.html"


def display(name):
    return "site" if name in ("site", "a", "A", "baseline") else "variants/%s" % name


def die(msg, code=1):
    print("error: " + msg, file=sys.stderr)
    sys.exit(code)


def load_page(name):
    p = page_path(name)
    if not p.is_file():
        if name in ("site", "a", "A", "baseline"):
            die("%s not found. Run `python3 tools/snapshot.py` to mirror the live site first." % p)
        die("%s not found. Known variants: %s" % (p, ", ".join(v["name"] for v in scan_variants()) or "(none)"))
    return Page(p)


def scan_variants():
    old = {}
    if MANIFEST.is_file():
        try:
            for v in json.loads(MANIFEST.read_text("utf-8")).get("variants", []):
                old[v.get("name")] = v
        except (ValueError, AttributeError):
            pass
    out = []
    if VARIANTS.is_dir():
        for d in sorted(VARIANTS.iterdir()):
            if d.is_dir() and (d / "index.html").is_file() and NAME_RE.match(d.name):
                prev = old.get(d.name, {})
                out.append({"name": d.name, "path": "variants/%s/index.html" % d.name,
                            "from": prev.get("from", "site"),
                            "created": prev.get("created")})
    return out


def write_manifest():
    data = {
        "_comment": "Generated by tools/variant.py; Do not hand-edit.",
        "baseline": {"name": "site", "path": "site/index.html"},
        "variants": scan_variants(),
        "updated": _dt.datetime.now().isoformat(timespec="seconds"),
    }
    tmp = MANIFEST.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", "utf-8")
    os.replace(tmp, MANIFEST)
    return data


def _record_from(name, src):
    data = json.loads(MANIFEST.read_text("utf-8")) if MANIFEST.is_file() else {}
    vs = [v for v in data.get("variants", []) if v.get("name") != name]
    vs.append({"name": name, "path": "variants/%s/index.html" % name, "from": src,
               "created": _dt.datetime.now().isoformat(timespec="seconds")})
    data["variants"] = vs
    MANIFEST.write_text(json.dumps(data, indent=2) + "\n", "utf-8")


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------

def cmd_new(args):
    name = args.name
    if not NAME_RE.match(name) or name.lower() in ("site", "a", "baseline", "assets"):
        die("invalid variant name %r (use letters, digits, . _ -; not 'site')" % name)
    src_name = args.src or "site"
    src = page_path(src_name)
    if not src.is_file():
        die("source %s not found" % src)
    dest = VARIANTS / name
    if dest.exists():
        die("%s already exists" % dest)
    dest.mkdir(parents=True)
    shutil.copy2(src, dest / "index.html")
    # Share the baseline's assets (and any other top-level files) via
    # relative symlinks so relative URLs resolve exactly as on site/.
    linked = []
    entries = {"assets"}
    if SITE.is_dir():
        entries |= {p.name for p in SITE.iterdir() if not p.name.startswith(".")}
    for entry in sorted(entries - {"index.html"}):
        os.symlink(os.path.join("..", "..", "site", entry), dest / entry)
        linked.append(entry)
    _record_from(name, "site" if src_name in ("site", "a", "A", "baseline") else src_name)
    write_manifest()
    print("created %s/index.html (from %s)" % (display(name), display(src_name)))
    print("symlinked: %s" % ", ".join(linked))
    print("edit it, then: python3 tools/variant.py diff %s" % name)


def cmd_list(args):
    data = write_manifest()
    base = SITE / "index.html"
    print("site            baseline A  %s" % ("" if base.is_file() else "(missing: run tools/snapshot.py)"))
    a = Page(base) if base.is_file() else None
    for v in data["variants"]:
        summary = ""
        if a is not None:
            try:
                ch = diff_pages(a, Page(ROOT / v["path"]))
                summary = "%d change%s vs site" % (len(ch), "" if len(ch) == 1 else "s")
                keys = [c.unit.key for c in ch][:6]
                if keys:
                    summary += ": " + ", ".join(keys) + (" …" if len(ch) > 6 else "")
            except Exception as e:  # keep listing even if one file is broken
                summary = "unreadable: %s" % e
        print("%-15s from %-8s %s" % (v["name"], v["from"], summary))


STATUS = {"changed": "CHANGED", "added": "ADDED  ", "removed": "REMOVED"}


def _where(c):
    u = c.unit
    if u.kind in ("head", "body-end", "carrd"):
        return ""
    bits = []
    if u.parent:
        bits.append("in " + u.parent)
    if c.status == "added":
        bits.append("after " + u.prev if u.prev else "first child")
    return " (" + ", ".join(bits) + ")" if bits else ""


def _action(c):
    u = c.unit
    if c.status == "removed":
        return "delete it in Carrd"
    if u.kind == "embed":
        return "paste carrd-export/%s.html into the Embed" % u.key
    if u.kind == "text":
        return "paste carrd-export/%s.html into the Text component" % u.key
    if u.kind in ("head", "body-end"):
        return "paste carrd-export/%s.html into the hidden %s embed" % (
            u.key, "Head" if u.kind == "head" else "Body End")
    if u.kind == "carrd":
        return c.note
    if c.note.startswith("structure only"):
        return "no extra action: " + c.note
    return "edit in the Carrd editor (%s)" % (c.note or "not a code component")


def cmd_diff(args):
    a_name = args.against or "site"
    a, b = load_page(a_name), load_page(args.name)
    changes = diff_pages(a, b)
    if args.json:
        print(json.dumps({"a": display(a_name), "b": display(args.name),
                          "changes": [c.to_json() for c in changes]}, indent=2))
        return
    print("%s  vs  %s" % (display(args.name), display(a_name)))
    if not changes:
        print("  no changes")
        return
    for c in changes:
        u = c.unit
        ws = "  [whitespace only]" if c.whitespace_only() else ""
        print("  %s %-12s %s%s%s" % (STATUS[c.status], u.key, u.label if u.kind in ("head", "body-end", "carrd") else u.kind,
                                      _where(c), ws))
        print("          -> %s" % _action(c))
        if args.verbose and c.status == "changed":
            d = unit_diff(c.old.own, u.own, "%s:%s" % (display(a_name), u.key),
                          "%s:%s" % (display(args.name), u.key))
            print("\n".join("          " + line for line in d.splitlines()))
    n_paste = sum(1 for c in changes if c.pasteable)
    print("%d change%s, %d pasteable. Run: python3 tools/variant.py export %s" % (
        len(changes), "" if len(changes) == 1 else "s", n_paste, args.name))


def cmd_export(args):
    a_name = args.against or "site"
    a, b = load_page(a_name), load_page(args.name)
    changes = diff_pages(a, b)
    out = VARIANTS / args.name / "carrd-export"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    notes = ["Carrd paste blocks for %s (compared against %s)" % (display(args.name), display(a_name)),
             "Generated %s by tools/variant.py export. Each <id>.html is the complete" %
             _dt.datetime.now().isoformat(timespec="seconds"),
             "content for that Carrd component: select all in the component's code box and",
             "replace it with the file's contents.", ""]
    written = []
    for c in changes:
        u = c.unit
        tag = "%s %s" % (c.status.upper(), u.key)
        if c.status == "removed":
            notes += [tag, "  Delete this component in Carrd (%s)." % u.label, ""]
            continue
        if u.kind == "embed":
            code = embed_paste_code(b, u)
            (out / (u.key + ".html")).write_text(code, "utf-8")
            written.append(u.key + ".html")
            notes.append("%s  -> %s.html  (Embed, Type: Code, inline)" % (tag, u.key))
            if c.status == "added":
                notes.append("  New component: add an Embed %s%s." % (
                    "inside " + u.parent if u.parent else "", ", after " + u.prev if u.prev else ""))
        elif u.kind == "text":
            text, warns = text_paste_code(b, u)
            (out / (u.key + ".html")).write_text(text, "utf-8")
            written.append(u.key + ".html")
            notes.append("%s  -> %s.html  (Text component: Carrd editor markup, not HTML;"
                         " ** bold, __ italic, == highlight, [text](url), blank line = paragraph)" % (tag, u.key))
            for w in warns:
                notes.append("  warning: " + w)
            if c.status == "added":
                notes.append("  New component: add a Text %s%s." % (
                    "inside " + u.parent if u.parent else "", ", after " + u.prev if u.prev else ""))
        elif u.kind in ("head", "body-end"):
            fname = u.key + ".html"
            (out / fname).write_text(unlocalize(u.src), "utf-8")
            written.append(fname)
            notes.append("%s  -> %s  (%s)" % (tag, fname, u.label))
            notes.append("  Lives in a hidden Embed with Placement: %s. If that embed holds other"
                         % ("Head" if u.kind == "head" else "Body End"))
            notes.append("  blocks too, see %s-all.html for the full region and keep its neighbours." % u.kind)
        else:
            notes.append("%s  (%s) not pasteable: %s" % (tag, u.label if u.kind == "carrd" else u.kind,
                                                       c.note or "edit it in the Carrd editor"))
        if c.status == "changed":
            d = unit_diff(c.old.own, u.own, "A", "B")
            if d:
                notes += ["  " + line for line in d.splitlines()[:80]]
                if len(d.splitlines()) > 80:
                    notes.append("  ... (diff truncated; run variant.py diff -v)")
        notes.append("")
    for region, blocks in (("head", b.head_blocks), ("body-end", b.body_end_blocks)):
        if any(c.unit.kind == region and c.status != "removed" for c in changes):
            (out / ("%s-all.html" % region)).write_text(unlocalize("".join(x.src for x in blocks)), "utf-8")
            written.append("%s-all.html" % region)
    if not changes:
        notes.append("No changes: nothing to paste.")
    (out / "README.txt").write_text("\n".join(notes) + "\n", "utf-8")
    print("wrote %s/" % out.relative_to(ROOT))
    for w in written + ["README.txt"]:
        print("  " + w)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new", help="create variants/<name> from site or another variant")
    p.add_argument("name")
    p.add_argument("--from", dest="src", default="site", help="site (default) or a variant name")
    p.set_defaults(fn=cmd_new)
    p = sub.add_parser("list", help="list variants (and refresh variants.json)")
    p.set_defaults(fn=cmd_list)
    p = sub.add_parser("diff", help="report changed Carrd components")
    p.add_argument("name")
    p.add_argument("--against", default="site")
    p.add_argument("-v", "--verbose", action="store_true", help="show markup diffs")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_diff)
    p = sub.add_parser("export", help="write carrd-export/<id>.html paste blocks")
    p.add_argument("name")
    p.add_argument("--against", default="site")
    p.set_defaults(fn=cmd_export)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
