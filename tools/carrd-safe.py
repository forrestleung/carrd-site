# Makes the script in an inline Carrd embed safe to publish, then checks it.
#   python3 tools/carrd-safe.py carrd-embeds/4-field-notes-blog.html ...
# Carrd puts scripts of hidden pages in <unloaded-script>, which browsers read as normal HTML, and joins their lines.
# It also cuts an embed off at 16,384 characters.
# So a script must hold no tag-like text, no HTML codes such as &lt; and no // comments.
import re, sys

def safe(js):
    out, i, prev = [], 0, "("
    while i < len(js):
        c = js[i]
        if c in "\"'`" or (c == "/" and js[i+1] not in "/*" and prev in "(,=:[!&|?{};"):
            j, cls = i + 1, False
            while js[j] != c or cls:
                if js[j] == "\\": j += 1
                elif c == "/" and js[j] in "[]": cls = js[j] == "["
                j += 1
            t = js[i:j+1]
            out.append(t.replace("<", "\\x3c").replace("&", "\\x26")); prev = c; i = j + 1; continue
        if js.startswith("//", i):
            i = js.index("\n", i); continue
        if js.startswith("/*", i):
            i = js.index("*/", i) + 2; continue
        if c == "<" and not js[i+1] in " =": out.append("< ")
        elif js.startswith("&&", i): out.append("&& "); i += 2; prev = "&"; continue
        else: out.append(c)
        if not c.isspace(): prev = c
        i += 1
    return "".join(out)

if __name__ == "__main__":
    for f in sys.argv[1:]:
        s = open(f).read()
        s = re.sub(r"(<script>)(.*?)(</script>)", lambda m: m[1] + safe(m[2]) + m[3], s, flags=re.S)
        for js in re.findall(r"<script>(.*?)</script>", s, re.S):
            assert not re.search(r"<[A-Za-z/!?]|&#?\w+;?", js), f
        assert len(s) < 16000, "%s is %d characters; Carrd cuts it off at 16,384" % (f, len(s))
        open(f, "w").write(s); print("safe:", f, len(s))
