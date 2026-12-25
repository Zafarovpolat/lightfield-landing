import json, re, html, os

BASE = os.path.dirname(os.path.abspath(__file__))
SITE = "/home/user/site"
IMGMAP = json.load(open(f"{BASE}/imgmap.json"))

BPS = [
    ("desktop", 1440, 900, 1025, 10**9),
    ("tablet", 1024, 900, 768, 1024),
    ("mobile", 390, 844, 0, 767),
]

# properties that carry no visual information once the box is measured
DROP = {
    "outlineWidth", "outlineStyle", "outlineColor",
    "transformOrigin", "WebkitTextFillColor", "textDecorationColor",
    "transform", "objectPosition", "visibility",
}


def kebab(p):
    return re.sub(r"(?<!^)([A-Z])", r"-\1", p).lower()


def esc(s):
    return html.escape(s, quote=True)


def fix_urls(v):
    def rep(m):
        u = m.group(2)
        return f"url({m.group(1)}{IMGMAP.get(u, u)}{m.group(1)})"
    return re.sub(r"url\((['\"]?)([^'\")]+)\1\)", rep, v)


def px(v):
    return v


def sa(st):
    """escape an inline style string for use inside style="..." """
    return st.replace('"', "&quot;")


class Gen:
    def __init__(self, meta):
        self.meta = meta
        self.header = None
        self.idmap = {}

    def border_w(self, node, side):
        v = node.get("s", {}).get(f"border{side}Width")
        if not v:
            return 0.0
        try:
            return float(v.replace("px", ""))
        except ValueError:
            return 0.0

    def styles(self, node, bl, bt):
        s = node.get("s", {})
        disp = s.get("display", "block")
        txt = node.get("t", "")
        parts = [
            "position:absolute",
            f"left:{(node['x'] - bl):.4f}px",
            f"top:{(node['y'] - bt):.4f}px",
            f"width:{node['w']:.4f}px",
            f"height:{node['h']:.4f}px",
            "margin:0",
            "box-sizing:border-box",
        ]
        # only re-apply the original layout mode when the node carries its own
        # text: children are positioned absolutely anyway, so flex/grid would
        # otherwise fight with the measured boxes.
        if txt and disp in ("flex", "inline-flex", "grid", "inline-grid"):
            parts.append(f"display:{disp}")
            for k in ("flexDirection", "flexWrap", "alignItems", "justifyContent",
                      "alignContent", "placeItems", "placeContent"):
                v = s.get(k)
                if v and v not in ("normal", "stretch", "flex-start", "start"):
                    parts.append(f"{kebab(k)}:{v}")
        else:
            parts.append("display:block")
        for k, v in s.items():
            if k in DROP:
                continue
            if k in ("position", "display"):
                continue
            # a wrapper parked at opacity 0 while its children are visible is a
            # scroll-reveal container: the static rebuild must show it outright
            if k == "opacity" and node.get("tag") in ("div", "section", "article", "main", "ul", "li"):
                try:
                    hidden = float(v) == 0
                except (TypeError, ValueError):
                    hidden = False
                if hidden and any(kk.get("s", {}).get("opacity") != "0" for kk in (node.get("kids") or [])):
                    continue
            parts.append(f"{kebab(k)}:{fix_urls(v)}")
        if node.get("tag") in ("a", "button", "input", "select", "textarea"):
            parts.append("pointer-events:auto")
        return ";".join(parts)

    INLINE_PROPS = ("fontFamily", "fontSize", "fontWeight", "fontStyle", "lineHeight",
                    "letterSpacing", "textAlign", "textTransform", "textDecorationLine",
                    "textDecorationColor", "whiteSpace", "wordBreak", "overflowWrap",
                    "color", "verticalAlign", "fontVariationSettings", "fontFeatureSettings",
                    "backgroundColor", "backgroundImage", "opacity")

    def inline_style(self, node):
        s = node.get("s", {})
        parts = []
        for k in self.INLINE_PROPS:
            v = s.get(k)
            if v is not None:
                parts.append(f"{kebab(k)}:{fix_urls(v)}")
        return ";".join(parts)

    def emit_inline(self, node, out):
        """render a text-bearing inline element as part of the parent text flow"""
        st = self.inline_style(node)
        inner = [esc(node.get("t", ""))]
        for k in node.get("kids", []):
            if k.get("s", {}).get("display", "") in ("inline", "inline-block", "contents"):
                self.emit_inline(k, inner)
        out.append(f'<span style="{sa(st)}">{"".join(inner)}</span>')

    def emit(self, node, bl, bt, depth, out):
        tag = node["tag"]
        st = self.styles(node, bl, bt)

        if tag == "img":
            src = IMGMAP.get(node.get("src", ""), node.get("src", ""))
            out.append(
                f'<img src="{esc(src)}" alt="{esc(node.get("alt",""))}" '
                f'style="{sa(st)}" draggable="false"/>'
            )
            return
        if tag == "mux-player":
            st2 = st + ";object-fit:cover;background:transparent"
            out.append(
                f'<video autoplay loop muted playsinline preload="auto" style="{sa(st2)}">'
                f'<source src="assets/video-world-model.mp4" type="video/mp4"/></video>'
            )
            return
        if tag == "svg":
            inner = node.get("svg", "")
            inner = re.sub(r'\s(width|height)="[^"]*"', "", inner, count=2)
            inner = re.sub(r"<svg", f'<svg style="{sa(st)}"', inner, count=1)
            inner = inner.replace("<svg ", "<svg preserveAspectRatio=\"none\" ", 1)
            out.append(inner)
            return

        kids = node.get("kids", [])
        txt = node.get("t", "")
        seq = node.get("seq")

        if seq:
            flow, blocks = [], []
            for item in seq:
                if "t" in item:
                    flow.append(esc(item["t"]))
                    continue
                child = self.idmap.get(item["k"])
                if child is None:
                    continue
                cdisp = child.get("s", {}).get("display", "")
                if cdisp in ("inline", "inline-block"):
                    self.emit_inline(child, flow)
                else:
                    blocks.append(child)
            body = "".join(flow)
        else:
            body = esc(txt)
            blocks = kids

        # pseudo elements
        for pe in ("before", "after"):
            ps = node.get(pe)
            if not ps:
                continue
            content = ps.get("content", '""')
            if content.startswith('"') and content.endswith('"'):
                content = content[1:-1]
            body += f'<span class="pe" style="{sa(self.pseudo_style(ps))}">{esc(content)}</span>'

        inner = []
        for k in blocks:
            self.emit(k, self.border_w(node, "Left"), self.border_w(node, "Top"), depth + 1, inner)

        out.append(f'<{tag} style="{sa(st)}">{body}{"".join(inner)}</{tag}>')

    def pseudo_style(self, ps):
        parts = ["position:absolute", "left:0", "top:0", "display:block", "box-sizing:border-box"]
        for k, v in ps.items():
            if k == "content":
                continue
            parts.append(f"{kebab(k)}:{fix_urls(v)}")
        return ";".join(parts)

    def run(self, bp):
        meta = json.load(open(f"{BASE}/tree-{bp}.json"))
        tree = meta["tree"]
        self.idmap = {}
        stack = [tree]
        while stack:
            n = stack.pop()
            if not n:
                continue
            if "id" in n:
                self.idmap[n["id"]] = n
            stack.extend(n.get("kids", []))
        W, H, docH = meta["w"], meta["h"], meta["docH"]

        # pull the fixed header out so it can stay pinned while the snapshot zooms
        kids = tree.get("kids", [])
        hdr = None
        rest = []
        for k in kids:
            if k["tag"] == "header" and k.get("s", {}).get("position") == "fixed":
                hdr = k
            else:
                rest.append(k)

        if hdr is not None:
            self.header = hdr

        inner = []
        for k in rest:
            self.emit(k, 0, 0, 1, inner)
        body_style = ";".join(f"{kebab(a)}:{fix_urls(b)}" for a, b in tree.get("s", {}).items()
                              if a not in DROP and a != "position")
        self.snapshot = (
            f'<div class="snap" data-w="{W}" '
            f'style="position:relative;width:{W}px;height:{docH:.4f}px;'
            f'margin:0 auto;box-sizing:border-box;{sa(body_style)}">'
            f'{"".join(inner)}</div>'
        )
        self.w = W

    def header_html(self):
        if not self.header:
            return ""
        h = self.header
        w = h["w"]
        inner = []
        for k in h.get("kids", []):
            self.emit(k, self.border_w(h, "Left"), self.border_w(h, "Top"), 1, inner)
        st = (
            f"position:absolute;left:calc(50% - {w/2:.4f}px);top:{h['y']:.4f}px;"
            f"width:{w:.4f}px;height:{h['h']:.4f}px;margin:0;display:block;box-sizing:border-box;"
            f"z-index:{h.get('s',{}).get('zIndex','50')}"
        )
        return (
            f'<div class="hdr" style="position:absolute;left:0;top:0;'
            f'width:{self.w}px;height:{h["y"]+h["h"]:.4f}px">'
            f'<div style="{sa(st)}">{"".join(inner)}</div></div>'
        )


def main():
    snaps = []
    hdrs = []
    for name, W, H, lo, hi in BPS:
        gg = Gen({})
        gg.run(name)
        snaps.append(f'<div class="snapwrap" data-bp="{name}">{gg.snapshot}</div>')
        hdrs.append(f'<div class="hdrwrap" data-bp="{name}">{gg.header_html()}</div>')

    css = []
    for name, W, H, lo, hi in BPS:
        if lo == 0:
            q = f"@media (max-width: {hi}px)"
        elif hi >= 10**9:
            q = f"@media (min-width: {lo}px)"
        else:
            q = f"@media (min-width: {lo}px) and (max-width: {hi}px)"
        css.append(f"{q}{{.snapwrap[data-bp='{name}']{{display:block}}}}")

        css.append(
            f"{q}{{.snapwrap[data-bp='{name}'] .snap{{zoom:min(1,calc(100vw / {W}))}}}}"
        )
        css.append(f"{q}{{.hdrwrap[data-bp='{name}']{{display:flex}}}}")
        css.append(
            f"{q}{{.hdrwrap[data-bp='{name}'] .hdr{{zoom:min(1,calc(100vw / {W}))}}}}"
        )

    base_css = """
@font-face{font-family:untitledSans;src:url(../assets/fonts/untitled_sans_regular-s.p.1vrs5ijjhln3s.woff2) format("woff2");font-weight:400;font-style:normal;font-display:swap}
@font-face{font-family:untitledSans;src:url(../assets/fonts/untitled_sans_regular_italic-s.p.03qw0lpn--z69.woff2) format("woff2");font-weight:400;font-style:italic;font-display:swap}
@font-face{font-family:untitledSans Fallback;src:local(Arial);ascent-override:95.3%;descent-override:23.49%;line-gap-override:0%;size-adjust:105.15%}
@font-face{font-family:"DM Mono";src:url(../assets/fonts/0d3323de857e1fce-s.p.048ctm9k7u_u3.woff2) format("woff2");font-weight:400;font-style:normal;font-display:swap}
@font-face{font-family:"DM Mono";src:url(../assets/fonts/86fd170c8543a779-s.p.2_s53-223o24o.woff2) format("woff2");font-weight:500;font-style:normal;font-display:swap}
@font-face{font-family:"DM Mono Fallback";src:local(Arial);ascent-override:73.71%;descent-override:23.03%;line-gap-override:0%;size-adjust:134.59%}
@font-face{font-family:Inter;src:url(../assets/fonts/inter-latin.woff2) format("woff2");font-weight:100 900;font-style:normal;font-display:swap}
@font-face{font-family:"Inter Fallback";src:local(Arial);ascent-override:90.44%;descent-override:22.52%;line-gap-override:0%;size-adjust:107.12%}

*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:#f5f5f5;overflow-x:hidden}
.snapwrap{display:none}
.hdrwrap{display:none;position:fixed;left:0;top:0;width:100vw;height:0;pointer-events:none;z-index:60}
.hdrwrap[data-bp]{justify-content:center}

.snap img{max-width:none}
.snap svg{display:block}
.snap a{color:inherit;text-decoration:none}
.snap button{font:inherit;background:none;border:0;padding:0;cursor:pointer}
.snap ul,.snap ol{list-style:none;margin:0;padding:0}
.snap h1,.snap h2,.snap h3,.snap h4,.snap p{margin:0;font-weight:400}
.snap .pe{pointer-events:none}
::selection{background:rgba(128,191,255,.35)}
""" + "\n".join(css)

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>Lightfield — CRM engineered for the future</title>
<link rel="stylesheet" href="css/generated.css"/>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%230d0d0d'/%3E%3C/svg%3E"/>
</head>
<body>
{"".join(hdrs)}
{"".join(snaps)}
<script>
document.querySelectorAll('video').forEach(function(v){{
  v.muted = true;
  var start = function(){{ v.play().catch(function(){{}}); }};
  start();
  v.addEventListener('canplay', start);
  document.addEventListener('visibilitychange', function(){{ if (!document.hidden) start(); }});
}});
</script>
</body>
</html>
"""
    os.makedirs(f"{SITE}/css", exist_ok=True)
    open(f"{SITE}/css/generated.css", "w", encoding="utf-8").write(base_css)
    open(f"{SITE}/index.html", "w", encoding="utf-8").write(doc)
    print("index.html", len(doc), "bytes")
    print("generated.css", len(base_css), "bytes")


main()
