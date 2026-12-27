#!/usr/bin/env python3
"""Build the profile README's SVGs.

    python3 assets/make_card.py            everything but the chart below; stamps ?v= into README
    python3 assets/make_card.py upstream   merged-PR chart from live data (needs an authenticated gh)
"""
import base64
import hashlib
import re
import subprocess
import sys
import textwrap
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).parent
USER = "VykosMolt"
FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"


def dark():
    red, orange, yellow, purple, pink = "#f85149", "#f0883e", "#e3b341", "#ab7df8", "#f778ba"
    return dict(BG="#0d1117", EDGE="#30363d", DIM="#484f58", MUTED="#9198a1", SOFT="#b7bfc8", FG="#f0f6fc",
                HUE=dict(research=purple, building=pink, upstream=orange, panel=purple, now=pink,
                         attn=pink, mlp=orange, loop=purple, probe=yellow,
                         opi=purple, rpe=pink, jlens=orange, weights=yellow),
                DOTS=[purple, pink, orange, yellow], LOOPS=[purple, pink, orange, yellow], LIGHTS=[pink, orange, yellow],
                PROJECTS=[purple, pink, red, orange, yellow])


def light():
    red, orange, yellow = "#cf222e", "#bc4c00", "#9a6700"  # dark enough for text on white
    red2, orange2, amber2, yellow2 = "#e5534b", "#ec7a35", "#e6932a", "#e0ac1f"  # bars
    return dict(BG="#ffffff", EDGE="#d1d9e0", DIM="#afb8c1", MUTED="#59636e", SOFT="#424a53", FG="#1f2328",
                HUE=dict(research=red, building=orange, upstream=yellow, panel=red, now=orange,
                         attn=orange, mlp=orange, loop=red, probe=yellow,
                         opi=red, rpe="#c93c16", jlens=orange, weights=yellow),
                DOTS=[red, orange, orange, yellow], LOOPS=[yellow2, amber2, orange2, red2], LIGHTS=[red2, orange2, yellow2],
                PROJECTS=[red2, orange2, yellow2])


def theme(colours, phone):
    """Make one theme and size the current one. Greys and backgrounds are GitHub's."""
    globals().update(colours(), THEME=colours.__name__, PHONE=phone)
    HUE.update(io=SOFT)
    # W: README column on the profile page; two PAIRs and the space between them fit it
    globals().update(dict(W=360, PAIR=360, FULL=360) if phone else dict(W=846, PAIR=412, FULL=828))


theme(dark, False)

# ── content ────────────────────────────────────────────────────────────────
PANEL = [  # ("h", label, hue) | ("k", key, value) | ("c", value) | ("s",)
    ("h", "johann@github", "panel"),
    ("k", "Role", "ML Researcher / SWE"),
    ("k", "OS", "Arch Linux"),
    ("k", "WM", "Hyprland"),
    ("k", "Editor", "Zed"),
    ("k", "Languages", "Python · C++ · Rust · Java"),
    ("k", "Research", "Looped / recurrent LMs"),
    ("c", "Interpretability"),
    ("c", "Agent learning"),
    ("s",),
    ("h", "Now", "now"),
    ("k", "Learning", "Rust"),
    ("k", "Looking into", "Blood and Rattle"),
    ("c", "two new systems languages"),
    ("k", "Reading about", "Sleeper loopers"),
    ("c", "looped models that sleep"),
]

BANNERS = {  # name: (hue, note)
    "research": ("research", "looped language models · reading vs. controlling"),
    "building": ("building", "outside research"),
    "upstream": ("upstream", "patches sent where the code lives"),
}

PILLS = {
    "email": "Email",
    "scholar": "Google Scholar",
    "arxiv": "arXiv",
    "hf": "Hugging Face",
}

# text links are always GitHub blue, so these are pictures too
LINKS = ["odysseus", "winget-pkgs", "heym", "nixpkgs", "PeaZip", "profiler-machine"]
PAPER_LINKS = {"paper": "paper", "code": "code and results"}  # one pair per paper, in its colour

CARDS = {  # name: (hue, kicker, right, title, text)
    "pluton": ("building", "APP", "Kotlin", "Pluton",
               "Learn French with a black cat, from A1 to C1. Runs in the browser, and your "
               "progress stays on your device."),
    "dotfiles": ("building", "CONFIG", "Lua", "dotfiles",
                 "My Hyprland desktop, and the older setups before it."),
}

# name: (kicker, right, title, text, caption of the figure); the figure is the function fig_<name>
PAPERS = {
    "opi": ("PAPER", "arXiv:2607.18553", "Operational Proto-Introspection in Looped Language Models",
            "Before a looped model has stated its answer, a probe on its hidden states can partly tell "
            "whether it will be right. How good a finished answer is becomes readable mostly with the "
            "second loop. Steering the model with any of this didn't work.",
            "a probe picks the best answer, early layer"),
    "rpe": ("PAPER", "arXiv:2604.09870", "Reading Human Preference from Looped Transformer Internal States",
            "Can a small probe on a frozen model tell which of two replies a person preferred? Yes, but "
            "only a little. Version 1 said 95%, because the better reply was always shown first. The "
            "corrected number is 65%.",
            "the evaluator picks the preferred reply"),
    "jlens": ("PAPER", "manuscript", "J-Lens in Ouro",
              "A lens shows which words a model is heading for halfway through. On the last of Ouro's four "
              "passes, Anthropic's J-Lens finds the unspoken step of a question far more often than the "
              "usual logit lens. On the first three passes the same lens is worse.",
              "J-Lens against the logit lens, in points"),
    "weights": ("WEIGHTS", "Hugging Face", "Ouro-2.6B-RLTT",
                "The looped language model behind Operational Proto-Introspection. Open to download.",
                "48 layers, run four times per token"),
}
OPI, OPI_CHANCE = [40.3, 56.1, 62.7, 61.4], 28.2
RPE, RPE_V1 = 64.7, 95.2
JLENS = [-6.5, -8.6, -11.1, 23.2]

BOOKS = ["again", "free-fall", "red-thread", "quintic"]


# ── primitives ─────────────────────────────────────────────────────────────
def T(x, y, s, fill, fs=13, bold=False, anchor=None):
    """Monospace text pinned to a 0.6em grid, whatever font the viewer has."""
    a = ' font-weight="600"' if bold else ""
    a += f' text-anchor="{anchor}"' if anchor else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" fill="{fill}" font-size="{fs}"{a} '
            f'textLength="{len(s) * fs * 0.6:.1f}">{escape(s)}</text>')


def svg(w, h, body, label, defs="", frame=6):
    """See-through, with GitHub's own border; `frame` is the corner radius, 0 for no border."""
    box = f'<rect x=".5" y=".5" width="{w - 1:.0f}" height="{h - 1:.0f}" rx="{frame}" fill="none" stroke="{EDGE}"/>' if frame else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" '
            f'viewBox="0 0 {w:.0f} {h:.0f}" role="img" aria-label="{escape(label)}" font-family="{FONT}">'
            f'<defs>{defs}</defs>{box}{"".join(body)}</svg>\n')


def squares(x, y, width, n, most, colour):
    """One square per pull request, like the contribution graph."""
    step = width / most  # ponytail: squares get tiny past ~100 merged in one project; group them then
    size = min(step * .84, 12)
    return "".join(f'<rect x="{x + i * step:.1f}" y="{y}" width="{size:.1f}" height="{size:.1f}" rx="{size / 7:.1f}" '
                   + (f'fill="{colour}"/>' if i < n else f'fill="{EDGE}" fill-opacity=".55"/>') for i in range(most))


def banner(name, hue, note):
    o = [f'<rect x="1" y="9" width="4" height="22" rx="2" fill="{HUE[hue]}"/>', T(16, 27, name.capitalize(), FG, 20, bold=True),
         f'<path d="M0,43.5H{W}" stroke="{EDGE}"/>']
    if not PHONE:
        o.append(T(W - 2, 26, note, MUTED, 12, anchor="end"))
    return svg(W, 44, o, name, frame=0)


def pill(label, dot):
    return svg(46 + len(label) * 7.8, 30, [f'<circle cx="17" cy="15" r="4.5" fill="{dot}"/>',
                                           T(30, 19.5, label, FG, 13, bold=True)], label, frame=14.5)


def link(label, hue=None):
    w = 28 + len(label) * 7.2
    if not hue:
        return svg(w, 26, [T(w / 2, 17, label, SOFT, 12, anchor="middle")], label, frame=12.5)
    c = HUE[hue]  # 8 clear px on top, so it can sit right under its card
    return svg(w, 34, [f'<rect x=".5" y="8.5" width="{w - 1:.1f}" height="25" rx="12.5" fill="{c}" fill-opacity=".1" '
                       f'stroke="{c}" stroke-opacity=".6"/>', T(w / 2, 25, label, FG, 12, anchor="middle")], label, frame=0)


def words(title, text, width):
    """Title and text from y=52 on; returns them and the y below."""
    big, small = (15, 13) if PHONE else (14, 12)
    o, y = [], 52
    for s in textwrap.wrap(title, int(width / big / .6)):
        o.append(T(20, y, s, FG, big, bold=True))
        y += big + 5
    y += 3
    for s in textwrap.wrap(text, int(width / small / .6)):
        o.append(T(20, y, s, SOFT, small))
        y += small + 6
    return o, y


def box(w, h, hue, kicker, right, title, body):
    c = HUE[hue]
    return svg(w, h, [f'<rect x="1" y="12" width="3" height="{h - 24}" rx="1.5" fill="{c}"/>', T(20, 27, kicker, c, 11, bold=True),
                      T(w - 20, 27, right, MUTED, 11, anchor="end"), *body], title)


def card(hue, kicker, right, title, text):
    w = PAIR
    o, y = words(title, text, w - 40)
    h = y + 4 if PHONE else 136
    assert y <= h - 2, f"{title}: too long"
    return box(w, h, hue, kicker, right, title, o)


# Figures are 302 wide; y counts from the caption's baseline. Each returns its shapes and its height.
def fig_opi(c):
    """The probe's hit rate climbing over the loops."""
    base, xs = 90, [34, 116, 198, 280]
    y = lambda v: base - v * .92
    line = "M" + "L".join(f"{x},{y(v):.1f}" for x, v in zip(xs, OPI, strict=True))
    stops = "".join(f'<stop offset="{i / 3:.2f}" stop-color="{q}"/>' for i, q in enumerate(LOOPS))
    o = [f'<linearGradient id="g" gradientUnits="userSpaceOnUse" x1="{xs[0]}" x2="{xs[-1]}" y1="0" y2="0">{stops}</linearGradient>',
         f'<path d="{line}L{xs[-1]},{base}H{xs[0]}Z" fill="url(#g)" fill-opacity=".16"/>',
         f'<path d="M0,{base}H302" stroke="{EDGE}"/>',
         f'<path d="M0,{y(OPI_CHANCE):.1f}H302" stroke="{MUTED}" stroke-dasharray="2 3"/>',
         T(302, y(OPI_CHANCE) + 12, "chance", MUTED, 10, anchor="end"),
         f'<path d="{line}" fill="none" stroke="url(#g)" stroke-width="3" stroke-linejoin="round"/>']
    for i, (x, v) in enumerate(zip(xs, OPI)):
        o += [f'<circle cx="{x}" cy="{y(v):.1f}" r="5" fill="{LOOPS[i]}" stroke="{BG}" stroke-width="2"/>',
              T(x, y(v) - 10, f"{v:.0f}%", FG, 13, bold=True, anchor="middle"),
              T(x, base + 16, f"loop {i + 1}", SOFT, 11, anchor="middle")]
    return o, 106


def fig_rpe(c):
    """Version 1's number falling back to the corrected one, on a scale from 50 to 100%."""
    x, y = lambda v: 14 + (v - 50) * 5.5, 60
    lo, a, b, hi = x(50), x(RPE), x(RPE_V1), x(100)
    return [
        f'<path d="M{lo},{y}H{hi}" stroke="{EDGE}" stroke-width="6" stroke-linecap="round"/>',
        f'<path d="M{lo},{y}H{a:.1f}" stroke="{c}" stroke-width="6" stroke-linecap="round"/>',
        f'<path d="M{lo},{y - 12}V{y + 12}" stroke="{FG}" stroke-dasharray="2 3"/>',
        f'<path d="M{b:.1f},{y - 13}C{b - 30:.1f},{y - 36} {a + 38:.1f},{y - 36} {a + 9:.1f},{y - 13}" fill="none" '
        f'stroke="{MUTED}" stroke-width="1.5" stroke-dasharray="4 4"/>',
        f'<path d="M{a + 5:.1f},{y - 9}l9.5,-1.5l-5.5,-6.5Z" fill="{MUTED}"/>',
        f'<circle cx="{b:.1f}" cy="{y}" r="7" fill="{BG}" stroke="{MUTED}" stroke-width="1.5" stroke-dasharray="3 2"/>',
        f'<circle cx="{a:.1f}" cy="{y}" r="8" fill="{c}" stroke="{BG}" stroke-width="2"/>',
        T(lo, y + 28, "coin", MUTED, 10.5, anchor="middle"), T(lo, y + 41, "flip", MUTED, 10.5, anchor="middle"),
        T(a, y + 30, f"{RPE:.0f}%", FG, 15, bold=True, anchor="middle"), T(a, y + 45, "version 3", SOFT, 11, anchor="middle"),
        T(b, y + 29, f"{RPE_V1:.0f}%", MUTED, 13, anchor="middle"),
        f'<path d="M{b - 14:.1f},{y + 24.5}H{b + 14:.1f}" stroke="{MUTED}" stroke-width="1.5"/>',
        T(b, y + 45, "version 1", MUTED, 11, anchor="middle")], 106


def fig_jlens(c):
    """Better or worse than the logit lens, pass by pass."""
    zero, o = 66, []
    for i, v in enumerate(JLENS):
        x, h, up = 14 + i * 62, abs(v) * 1.6, v > 0
        o += [f'<rect x="{x}" y="{zero - h if up else zero:.1f}" width="40" height="{h:.1f}" rx="3" fill="{c if up else DIM}"/>',
              T(x + 20, zero - h - 6 if up else zero + h + 13, f"{'+' if up else '−'}{abs(v)}", FG if up else SOFT, 13,
                bold=True, anchor="middle"),
              T(x + 20, zero + 14 if up else zero - 7, f"pass {i + 1}", SOFT, 11, anchor="middle")]
    return o + [f'<path d="M0,{zero}H302" stroke="{FG}" stroke-dasharray="2 3" stroke-opacity=".8"/>',
                T(302, zero - 6, "logit", MUTED, 10, anchor="end"), T(302, zero + 13, "lens", MUTED, 10, anchor="end")], 106


def fig_weights(c):
    o = []
    for i, q in enumerate(LOOPS):
        x = i * 76 + 8
        o += [f'<rect x="{x}" y="12" width="58" height="26" rx="5" fill="{q}" fill-opacity=".18" stroke="{q}" stroke-width="1.5"/>',
              T(x + 29, 29.5, f"loop {i + 1}", FG, 11, anchor="middle")]
        if i:
            o.append(f'<path d="M{x - 15},25h9m-4,-4l4,4l-4,4" fill="none" stroke="{MUTED}" stroke-width="1.5"/>')
    return o, 38


def paper(name, kicker, right, title, text, caption):
    """The finding in words, its figure on a tinted panel beside it, or below it on a phone."""
    o, y = words(title, text, FULL - 40 if PHONE else 440)
    c = HUE[name]
    fig, tall = globals()[f"fig_{name}"](c)
    x, top, z = (20, y + 22, 320 / 302) if PHONE else (506, 52, 1)
    h = round(max(top + tall * z + 18, y + 2))
    r, b = FULL - 1, h - 1
    if PHONE:
        edge, area = f"M1,{y - 4}H{r}", f"M1,{y - 4}H{r}V{b - 5}Q{r},{b} {r - 5},{b}H6Q1,{b} 1,{b - 5}Z"
    else:
        edge, area = f"M486,1V{b}", f"M486,1H{r - 5}Q{r},1 {r},6V{b - 5}Q{r},{b} {r - 5},{b}H486Z"
    return box(FULL, h, name, kicker, right, title, [
        f'<path d="{area}" fill="{c}" fill-opacity=".07"/><path d="{edge}" stroke="{EDGE}"/>', *o,
        T(x, top, caption, MUTED, 11.5 if PHONE else 10.5),
        f'<g transform="translate({x},{top}) scale({z:.3f})">{"".join(fig)}</g>'])


def books():
    o, y = words("Picture books", "Transformers, iteration, general relativity and string theory. The figures are calculated "
                 "in your browser while you read.", FULL - 40)
    cols, gap = (2, 12) if PHONE else (4, 17.3)
    w = (FULL - 40 - gap * (cols - 1)) / cols
    ph, y = w * .75, y - 5
    for i, name in enumerate(BOOKS):
        x, y0 = 20 + i % cols * (w + gap), y + i // cols * (ph + gap)
        jpg = base64.b64encode((HERE / "books" / f"{name}-{THEME}.jpg").read_bytes()).decode()
        o += [f'<clipPath id="b{i}"><rect x="{x:.1f}" y="{y0:.1f}" width="{w:.1f}" height="{ph:.1f}" rx="5"/></clipPath>',
              f'<image x="{x:.1f}" y="{y0:.1f}" width="{w:.1f}" height="{ph:.1f}" preserveAspectRatio="xMidYMid slice" '
              f'clip-path="url(#b{i})" href="data:image/jpeg;base64,{jpg}"/>']
    return box(FULL, round(y0 + ph + 20), "building", "BOOKS", "HTML", "Picture books", o)


# ── hero: looped-transformer diagram + fetch panel ─────────────────────────
def diagram():
    """One shared block applied K times; a probe taps the state between passes."""
    cx, lx = 150, 306  # trunk, loop return
    line = lambda d, c=MUTED, extra="": (
        f'<path d="{d}" fill="none" stroke="{c}" stroke-width="1.5" stroke-linecap="round"{extra}/>')
    tip = lambda x, y, d, c=MUTED: '<path d="M{},{}L{},{}L{},{}Z" fill="{}"/>'.format(*{
        "d": (x - 4.5, y - 7, x + 4.5, y - 7, x, y),
        "l": (x + 7, y - 4.5, x + 7, y + 4.5, x, y),
        "r": (x - 7, y - 4.5, x - 7, y + 4.5, x, y)}[d], c)

    def node(y, label, hue, cls="", x=cx - 78, w=156, h=34):
        c = HUE[hue]
        return (f'<rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{c}" '
                f'fill-opacity=".1" stroke="{c}" stroke-width="1.5"/>'
                + T(x + w / 2, y + h / 2 + 4.5, label, c, 13, anchor="middle"))

    def add(y):  # residual add
        return (f'<circle cx="{cx}" cy="{y}" r="10" fill="{BG}" stroke="{SOFT}" stroke-width="1.5"/>'
                + line(f"M{cx - 5},{y}H{cx + 5}M{cx},{y - 5}V{y + 5}", SOFT))

    def skip(y0, y1):  # residual path around a sublayer
        return (line(f"M{cx},{y0}H74Q62,{y0} 62,{y0 + 12}V{y1 - 12}Q62,{y1} 74,{y1}H{cx - 12}", DIM)
                + tip(cx - 10, y1, "r", DIM))

    pink, loop = HUE["loop"], f"V396H{lx - 12}Q{lx},396 {lx},384V114Q{lx},102 {lx - 12},102"
    return "".join([
        f'<rect x="46" y="124" width="208" height="214" rx="10" fill="none" stroke="{DIM}" stroke-dasharray="3 5"/>',
        T(246, 142, "shared weights", MUTED, 10.5, anchor="end"),
        # trunk
        line(f"M{cx},22V46M{cx},80V152M{cx},186V198M{cx},218V242M{cx},276V288M{cx},308V428M{cx},462V486"),
        *(tip(cx, y, "d") for y in (46, 152, 242, 428, 486)),
        skip(138, 208), skip(228, 298),
        # recurrence
        line(f"M{cx},396{loop}H{cx + 8}", pink, ' class="flow" stroke-dasharray="6 6"'),
        tip(cx + 4, 102, "l", pink),
        T(lx + 12, 254, "× K", pink, 14, bold=True),
        f'<g class="dot"><circle r="9" fill="{pink}" fill-opacity=".3"/><circle r="4" fill="#fff"/>'
        f'<animateMotion dur="6s" repeatCount="indefinite" path="M{cx},102{loop}Z"/></g>',
        # probe tap
        line(f"M{cx - 5},362H99", HUE["probe"]), tip(92, 362, "l", HUE["probe"]),
        node(347, "probe", "probe", "g g3", x=20, w=72, h=30),
        # layers
        T(cx, 14, "tokens", HUE["io"], 13, anchor="middle"),
        node(46, "embed", "io"),
        node(152, "norm → attn", "attn", "g g1"), add(208),
        node(242, "norm → mlp", "mlp", "g g2"), add(298),
        f'<circle cx="{cx}" cy="102" r="3.5" fill="{pink}"/><circle cx="{cx}" cy="396" r="3.5" fill="{pink}"/>',
        f'<circle cx="{cx}" cy="362" r="4" fill="{FG}"/>', T(cx + 12, 366, "h", FG, 13), T(cx + 20.5, 370, "k", FG, 10),
        node(428, "unembed", "io"),
        T(cx, 503, "logits", HUE["io"], 13, anchor="middle"),
    ])


DIAG_H = 508
# the dot's 6 s lap is 891 px; each box lights as it passes (attn 7.5%, mlp 17.6%, probe tap 29.2%)
GLOW = "".join(f"@keyframes g{i}{{0%,{p - 5}%,{p + 6}%,100%{{fill-opacity:.1}}{p}%{{fill-opacity:.55}}}}"
               for i, p in ((1, 7.5), (2, 17.6), (3, 29.2)))
STYLE = ("<style>@media (prefers-reduced-motion:no-preference){.flow{animation:flow .9s linear infinite}"
         ".g{animation:6s linear infinite}.g1{animation-name:g1}.g2{animation-name:g2}.g3{animation-name:g3}}"
         "@media (prefers-reduced-motion:reduce){.dot{display:none}}"
         "@keyframes flow{to{stroke-dashoffset:-12}}" + GLOW + "</style>")

COLS, BAR = 44, 34


def hero():
    fs, lh, pad = (12.5, 21, 15) if PHONE else (15, 23.25, 24)
    adv = fs * .6
    px, right = W - pad - COLS * adv, W - pad
    top = [f'<circle cx="{20 + 18 * i}" cy="17" r="5.5" fill="{c}"/>' for i, c in enumerate(LIGHTS)]
    top += [T(W / 2, 21, "johann@github: ~", MUTED, 12, anchor="middle"), f'<path d="M1,{BAR}H{W - 1}" stroke="{EDGE}"/>']
    o, y, hue = [], BAR + pad + fs, None
    for kind, *row in PANEL:
        if kind == "s":
            y += lh * 0.5
            continue
        if kind == "h":
            hue = HUE[row[1]]
            assert len(row[0]) + 6 <= COLS, row
            y += lh * 0.4
            o.append(T(px, y, row[0], hue, fs, bold=True))
            o.append(f'<path d="M{px + (len(row[0]) + 2) * adv:.1f},{y - fs * .34:.1f}H{right}" stroke="{EDGE}" stroke-width="1.5"/>')
        elif kind == "k":
            k, v = row
            dots = COLS - len(k) - len(v) - 2
            assert dots >= 2, f"row does not fit in {COLS} cols: {k}"
            o += [T(px, y, k, hue, fs), T(px + (len(k) + 1) * adv, y, "." * dots, DIM, fs),
                  T(right, y, v, FG, fs, anchor="end")]
        else:
            o.append(T(right, y, row[0], FG, fs, anchor="end"))
        y += lh
    y += fs * .3 - lh  # below the last line
    if PHONE:  # diagram under the panel
        z = .85
        o.append(f'<path d="M{pad},{y + 20:.1f}H{right}" stroke="{EDGE}"/>'
                 f'<g transform="translate({W / 2 - 184 * z:.1f},{y + 42:.1f}) scale({z})">{diagram()}</g>')
        return svg(W, y + 42 + DIAG_H * z + pad, top + o, "Johann Kirin: profile card and looped transformer diagram", defs=STYLE)
    inner = max(y - BAR - pad, DIAG_H)
    o = top + [f'<g transform="translate(0,{(inner - (y - BAR - pad)) / 2:.1f})">{"".join(o)}</g>']
    ox, oy = (pad + px - 30) / 2 - 182, BAR + pad + (inner - DIAG_H) / 2
    o.append(f'<g transform="translate({ox:.1f},{oy:.1f})">{diagram()}</g>')
    return svg(W, BAR + pad + inner + pad, o, "Johann Kirin: looped transformer diagram and profile card", defs=STYLE)


# ── upstream: merged pull requests per project, from live data ─────────────
def merged_prs():
    q = ('query($endCursor:String){user(login:"%s"){pullRequests(first:100,after:$endCursor){'
         'nodes{state baseRepository{nameWithOwner}} pageInfo{hasNextPage endCursor}}}}' % USER)
    out = subprocess.run(
        ["gh", "api", "graphql", "--paginate", "-f", f"query={q}", "--jq",
         '.data.user.pullRequests.nodes[] | select(.baseRepository) | "\\(.state) \\(.baseRepository.nameWithOwner)"'],
        check=True, capture_output=True, text=True).stdout
    prs = [l.split() for l in out.splitlines()]
    prs = [(s, r) for s, r in prs if not r.startswith(USER + "/")]
    merged = Counter(r for s, r in prs if s == "MERGED")
    if not merged:
        raise SystemExit("no merged pull requests returned; keeping the old chart")
    n_open = sum(s == "OPEN" for s, _ in prs)
    total, top = sum(merged.values()), merged.most_common()
    return total, n_open, top


def upstream(total, n_open, top):
    pad = 20 if PHONE else 24
    note = f"{len(top)} projects · {n_open} more open"
    o = [T(pad, 42, str(total), HUE["upstream"], 28, bold=True),
         T(pad + 12 + len(str(total)) * 16.8, 40, "pull requests merged upstream", FG, 13 if PHONE else 14),
         T(pad, 64, note, MUTED, 12) if PHONE else T(W - pad, 40, note, MUTED, 12, anchor="end")]
    first, step = (92, 40) if PHONE else (78, 27)
    for i, (repo, n) in enumerate(top):
        y, c = first + i * step, PROJECTS[min(i, len(PROJECTS) - 1)]
        owner, name = repo.split("/")
        o += [T(pad, y, owner + "/", MUTED, 13), T(pad + (len(owner) + 1) * 7.8, y, name, FG, 13),
              squares(pad, y + 9, W - 2 * pad, n, top[0][1], c) if PHONE else squares(240, y - 10, W - 310, n, top[0][1], c),
              T(W - pad, y, str(n), FG, 13, bold=True, anchor="end")]
    return svg(W, first + len(top) * step - 6 * PHONE, o, f"{total} pull requests merged upstream")


if __name__ == "__main__":
    prs = merged_prs() if sys.argv[1:] == ["upstream"] else None
    files = {}
    for phone in (False, True):
        for colours in (dark, light):
            theme(colours, phone)
            if prs:
                new = {"upstream": upstream(*prs)}
            else:
                new = {"hero": hero(), "c-books": books()}
                new |= {f"h-{n}": banner(n, *v) for n, v in BANNERS.items()}
                new |= {f"c-{n}": card(*v) for n, v in CARDS.items()}
                new |= {f"p-{n}": paper(n, *v) for n, v in PAPERS.items()}
            if not prs and not phone:  # small enough for phones already
                new |= {f"pill-{n}": pill(v, dot) for (n, v), dot in zip(PILLS.items(), DOTS, strict=True)}
                new |= {f"l-{n}": link(n) for n in LINKS}
                new |= {f"l-{k}-{n}": link(v, n) for n in PAPERS if n != "weights" for k, v in PAPER_LINKS.items()}
            files |= {f"{n}{'-phone' * phone}-{THEME}.svg": s for n, s in new.items()}
    readme = HERE.parent / "README.md"
    txt = readme.read_text()
    for name, s in files.items():
        (HERE / "svg" / name).write_text(s)
        if not prs:  # browsers keep pictures by address, so stamp each one's content hash into the README
            v = hashlib.sha256(s.encode()).hexdigest()[:8]
            txt = re.sub(rf"assets/svg/{re.escape(name)}(\?v=[0-9a-f]+)?", f"assets/svg/{name}?v={v}", txt)
    readme.write_text(txt)
    print(f"wrote {len(files)} svgs")
