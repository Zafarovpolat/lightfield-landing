import json
from playwright.sync_api import sync_playwright

URL = "https://lightfield.com/"
VIEWPORTS = {"desktop": (1440, 900), "tablet": (1024, 900), "mobile": (390, 844)}

JS = r"""
() => {
  const SKIP = new Set(['SCRIPT','STYLE','NOSCRIPT','LINK','META','HEAD','TEMPLATE','TITLE',
    'PATH','DEFS','CLIPPATH','LINEARGRADIENT','RADIALGRADIENT','STOP','USE','SYMBOL','G',
    'RECT','CIRCLE','ELLIPSE','POLYGON','POLYLINE','LINE','TEXT','TSPAN','MASK','FILTER',
    'FEBLEND','FECOLORMATRIX','FEGAUSSIANBLUR','FEOFFSET','FEMERGE','FEMERGENODE','PATTERN',
    'IMAGE','FOREIGNOBJECT','ANIMATE','ANIMATETRANSFORM']);
  const P = ['display','position','overflow','overflowX','overflowY','opacity','visibility',
    'backgroundColor','backgroundImage','backgroundSize','backgroundPosition','backgroundRepeat',
    'backgroundClip','backgroundOrigin','mixBlendMode','filter','backdropFilter','isolation','zIndex',
    'borderTopLeftRadius','borderTopRightRadius','borderBottomLeftRadius','borderBottomRightRadius',
    'borderTopWidth','borderTopStyle','borderTopColor','borderRightWidth','borderRightStyle','borderRightColor',
    'borderBottomWidth','borderBottomStyle','borderBottomColor','borderLeftWidth','borderLeftStyle','borderLeftColor',
    'boxShadow','outlineWidth','outlineStyle','outlineColor',
    'fontFamily','fontSize','fontWeight','fontStyle','lineHeight','letterSpacing','textAlign',
    'textTransform','textDecorationLine','textDecorationColor','whiteSpace','wordBreak','overflowWrap',
    'color','WebkitTextFillColor','textIndent','verticalAlign','listStyleType','textShadow',
    'objectFit','objectPosition','aspectRatio','pointerEvents','cursor',
    'transform','transformOrigin','clipPath','maskImage',
    'flexDirection','flexWrap','alignItems','justifyContent','alignContent','alignSelf','justifySelf',
    'gap','rowGap','columnGap','gridTemplateColumns','gridTemplateRows','placeItems','placeContent',
    'paddingTop','paddingRight','paddingBottom','paddingLeft'];

  const TRANSPARENT = v => !v || v === 'rgba(0, 0, 0, 0)' || v === 'transparent';

  function effOpacity(el){
    let o = 1, n = el;
    while (n && n.nodeType === 1) {
      const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden') return 0;
      o *= parseFloat(cs.opacity);
      n = n.parentElement;
    }
    return o;
  }

  function keep(p, v, cs){
    if (v === '' || v == null) return false;
    if (p === 'display' && v === 'static') return false;
    if (p === 'position' && v === 'static') return false;
    if (p === 'visibility' && v === 'visible') return false;
    if (p === 'backgroundColor' && TRANSPARENT(v)) return false;
    if (p === 'backgroundImage' && v === 'none') return false;
    if (p === 'backgroundSize' && v === 'auto') return false;
    if (p === 'backgroundPosition' && v === '0% 0%') return false;
    if (p === 'backgroundRepeat' && v === 'repeat') return false;
    if (p === 'boxShadow' && v === 'none') return false;
    if (p === 'textShadow' && v === 'none') return false;
    if (p === 'outlineWidth' && v === '0px') return false;
    if (p === 'filter' && v === 'none') return false;
    if (p === 'backdropFilter' && v === 'none') return false;
    if (p === 'transform' && (v === 'none' || v === 'matrix(1, 0, 0, 1, 0, 0)')) return false;
    if (p === 'clipPath' && v === 'none') return false;
    if (p === 'maskImage' && v === 'none') return false;
    if (p === 'zIndex' && v === 'auto') return false;
    if (p === 'mixBlendMode' && v === 'normal') return false;
    if (p === 'isolation' && v === 'auto') return false;
    if ((p === 'overflow' || p === 'overflowX' || p === 'overflowY') && v === 'visible') return false;
    if (p === 'opacity' && v === '1') return false;
    if (p === 'textIndent' && v === '0px') return false;
    if (p === 'textDecorationLine' && v === 'none') return false;
    if (p === 'aspectRatio' && v === 'auto') return false;
    if (p === 'pointerEvents' && v === 'auto') return false;
    if (p === 'cursor' && v === 'auto') return false;
    if (p === 'verticalAlign' && v === 'baseline') return false;
    if (p === 'listStyleType' && v === 'disc') return false;
    if (p === 'whiteSpace' && v === 'normal') return false;
    if (p === 'wordBreak' && v === 'normal') return false;
    if (p === 'overflowWrap' && v === 'normal') return false;
    if (p === 'textTransform' && v === 'none') return false;
    if (p === 'textAlign' && v === 'start') return false;
    if (p === 'fontStyle' && v === 'normal') return false;
    if (p === 'objectFit' && v === 'fill') return false;
    if (p === 'backgroundClip' && v === 'border-box') return false;
    if (p === 'backgroundOrigin' && v === 'padding-box') return false;
    if (p.startsWith('padding') && v === '0px') return false;
    if (p === 'WebkitTextFillColor' && v === 'rgba(0, 0, 0, 0)') return false;
    if (/Radius$/.test(p) && v === '0px') return false;
    const bs = p.match(/^border(Top|Right|Bottom|Left)(Style|Color)$/);
    if (bs && cs['border' + bs[1] + 'Width'] === '0px') return false;
    if (/^border(Top|Right|Bottom|Left)Width$/.test(p) && v === '0px') return false;
    return true;
  }

  let uid = 0;
  const idOf = new Map();

  function walk(el, parentRect, out) {
    const tag = el.tagName;
    if (SKIP.has(tag)) return;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') return;
    if (cs.display === 'contents') {
      for (const k of el.children) walk(k, parentRect, out);
      return;
    }
    const r = el.getBoundingClientRect();
    if (r.width < 0.5 || r.height < 0.5) return;

    const o = {
      id: ++uid,
      tag: tag.toLowerCase(),
      // fixed/sticky boxes are laid out against the viewport, not the page,
      // so their page coordinates are simply their viewport coordinates
      // only `fixed` boxes are laid out against the viewport; `sticky` still
      // participates in normal flow and must keep page coordinates
      x: +((cs.position === 'fixed') ? r.left : (r.left - parentRect.left)).toFixed(2),
      y: +((cs.position === 'fixed') ? r.top : (r.top - parentRect.top)).toFixed(2),
      w: +r.width.toFixed(2),
      h: +r.height.toFixed(2),
      s: {}, kids: []
    };
    for (const p of P) {
      const v = cs[p];
      if (keep(p, v, cs)) o.s[p] = v;
    }
    idOf.set(el, o.id);
    out.push(o);

    let txt = '';
    for (const n of el.childNodes) if (n.nodeType === 3) txt += n.textContent;
    txt = txt.replace(/[ \t]+/g, ' ').replace(/\n{2,}/g, '\n').trim();
    if (txt) o.t = txt;

    if (tag === 'IMG') { o.src = el.currentSrc || el.src; o.alt = el.alt || ''; }
    if (tag === 'svg') { o.svg = el.outerHTML; }
    if (tag === 'VIDEO') { o.src = el.currentSrc || ''; o.poster = el.poster || ''; }

    for (const pe of ['::before', '::after']) {
      const pc = getComputedStyle(el, pe);
      if (pc.content && pc.content !== 'none' && pc.content !== 'normal') {
        const ps = {};
        for (const p of ['backgroundColor','backgroundImage','width','height','borderRadius',
                         'borderTopWidth','borderTopStyle','borderTopColor','opacity','position',
                         'top','left','right','bottom','content']) {
          if (pc[p] && pc[p] !== 'auto' && pc[p] !== 'none' && !TRANSPARENT(pc[p])) ps[p] = pc[p];
        }
        if (Object.keys(ps).length > 1) o[pe.slice(2)] = ps;
      }
    }

    const myRect = { left: r.left, top: r.top };
    for (const k of el.children) walk(k, myRect, o.kids);

    const seq = [];
    for (const n of el.childNodes) {
      if (n.nodeType === 3) {
        const tx = n.textContent.replace(/[ \t]+/g, ' ').replace(/ ?\n ?/g, '\n').replace(/\n{2,}/g, '\n');
        if (tx.trim()) seq.push({ t: tx });
      } else if (n.nodeType === 1 && n.tagName === 'BR') {
        seq.push({ t: '\n' });
      } else if (n.nodeType === 1) {
        const cid = idOf.get(n);
        if (cid) seq.push({ k: cid });
      }
    }
    if (seq.length > 1) o.seq = seq;
  }

  const out = [];
  walk(document.body, { left: 0, top: -window.scrollY }, out);
  return out.length ? out[0] : null;
}
"""

SCROLL_JS = """async () => {
  const h = document.body.scrollHeight;
  // slow pass so every scroll-reveal animation actually runs to completion.
  // stay at the bottom: scrolling back to the top re-arms the reveal observers
  // and would fade whole sections out again before the tree is measured.
  for (let y = 0; y < h; y += 300) {
    window.scrollTo(0, y);
    await new Promise(r => setTimeout(r, 220));
  }
  // back to the top so scroll-driven transforms (parallax hero) are neutral
  window.scrollTo(0, 0);
  await new Promise(r => setTimeout(r, 2500));
  // settle reveal animations that only animate opacity -- leave anything that
  // moves or scales alone, finishing those would distort the measured layout
  try {
    document.getAnimations().forEach(a => {
      try {
        const frames = a.effect && a.effect.getKeyframes ? a.effect.getKeyframes() : [];
        if (!frames.length) return;
        const props = new Set();
        frames.forEach(f => Object.keys(f).forEach(k => props.add(k)));
        const onlyOpacity = [...props].every(p => p === 'opacity' || p === 'offset' || p === 'easing' || p === 'composite');
        if (onlyOpacity) a.finish();
      } catch (e) {}
    });
  } catch (e) {}
  await new Promise(r => setTimeout(r, 500));
  // elements kept at opacity 0 by a reveal transition would vanish from the
  // static rebuild; pin the animated ones to fully visible
  document.querySelectorAll('*').forEach(el => {
    try {
      const cs = getComputedStyle(el);
      if (parseFloat(cs.opacity) < 0.02 &&
          (cs.animationName !== 'none' || cs.transitionProperty.indexOf('opacity') >= 0)) {
        el.style.opacity = '1';
      }
    } catch (e) {}
  });
  await new Promise(r => setTimeout(r, 400));
}"""


def count(t):
    return 1 + sum(count(k) for k in t.get("kids", []))


with sync_playwright() as pw:
    b = pw.chromium.launch()
    for name, (W, H) in VIEWPORTS.items():
        pg = b.new_page(viewport={"width": W, "height": H})
        pg.goto(URL, wait_until="networkidle", timeout=90000)
        # the hero headline swaps to its final copy ~2s after load; wait it out
        pg.wait_for_timeout(6000)
        pg.evaluate(SCROLL_JS)
        # scroll-reveal animations fade elements in; wait for them to settle
        prev = -1
        for _ in range(8):
            pg.wait_for_timeout(1000)
            cur = pg.evaluate("()=>[...document.querySelectorAll('*')].filter(e=>e.offsetParent!==null && parseFloat(getComputedStyle(e).opacity)>0.5).length")
            if cur == prev:
                break
            prev = cur
        H1 = "()=>{const h=[...document.querySelectorAll('h1')].filter(x=>x.offsetParent!==null)[0];return h?h.textContent:''}"
        tree = pg.evaluate(JS)
        pg.screenshot(path=f"shot-{name}.png", full_page=True)
        docH = pg.evaluate("()=>document.documentElement.scrollHeight")
        json.dump({"w": W, "h": H, "docH": docH, "tree": tree},
                  open(f"tree-{name}.json", "w"))
        print(name, W, "docH", docH, "nodes", count(tree), flush=True)
        pg.close()
    b.close()
