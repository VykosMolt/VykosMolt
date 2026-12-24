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
                         attn=pink, mlp=orange, loop=purple, probe=yellow, result=orange),
                DOTS=[purple, pink, orange, yellow], LOOPS=[purple, pink, orange, yellow], LIGHTS=[pink, orange, yellow],
                PROJECTS=[purple, pink, red, orange, yellow])


def light():
    red, orange, yellow = "#cf222e", "#bc4c00", "#9a6700"  # dark enough for text on white
    red2, orange2, amber2, yellow2 = "#e5534b", "#ec7a35", "#e6932a", "#e0ac1f"  # bars
    return dict(BG="#ffffff", EDGE="#d1d9e0", DIM="#afb8c1", MUTED="#59636e", SOFT="#424a53", FG="#1f2328",
                HUE=dict(research=red, building=orange, upstream=yellow, panel=red, now=orange,
                         attn=orange, mlp=orange, loop=red, probe=yellow, result=orange2),
                DOTS=[red, orange, orange, yellow], LOOPS=[yellow2, amber2, orange2, red2], LIGHTS=[red2, orange2, yellow2],
                PROJECTS=[red2, orange2, yellow2])


def theme(colours, phone):
    """Make one theme and size the current one. Greys and backgrounds are GitHub's."""
    globals().update(colours(), THEME=colours.__name__, PHONE=phone)
    HUE.update(other=DIM, off=MUTED, io=SOFT)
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
LINKS = {"paper": "paper", "code": "code and results"} | {n: n for n in (
    "odysseus", "winget-pkgs", "heym", "nixpkgs", "PeaZip", "profiler-machine")}

CARDS = {  # name: (hue, kicker, right, title, text)
    "weights": ("research", "WEIGHTS", "Hugging Face", "Ouro-2.6B-RLTT",
                "The looped language model behind Operational Proto-Introspection. Open to download.", True),
    "pluton": ("building", "APP", "Kotlin", "Pluton",
               "Learn French with a black cat, from A1 to C1. Runs in the browser, and your "
               "progress stays on your device."),
    "dotfiles": ("building", "CONFIG", "Lua", "dotfiles",
                 "My Hyprland desktop, and the older setups before it."),
}

# name: (kicker, right, title, text, chart); chart is (caption, rows, chance, chance label), a row is (label, percent, hue, struck out)
PAPERS = {
    "opi": ("PAPER", "arXiv:2607.18553", "Operational Proto-Introspection in Looped Language Models",
            "Before a looped model has stated its answer, a probe on its hidden states can partly tell "
            "whether it will be right. How good a finished answer is becomes readable mostly with the "
            "second loop. Steering the model with any of this didn't work.",
            ("a probe picks the best answer, early layer",
             [("loop 1", 40.3, "result", False), ("loop 2", 56.1, "result", False),
              ("loop 3", 62.7, "result", False), ("loop 4", 61.4, "result", False)], 28.2, "chance")),
    "rpe": ("PAPER", "arXiv:2604.09870", "Reading Human Preference from Looped Transformer Internal States",
            "Can a small probe on a frozen model tell which of two replies a person preferred? Yes, but "
            "only a little. Version 1 said 95%, because the better reply was always shown first. The "
            "corrected number is 65%.",
            ("the evaluator picks the preferred reply",
             [("version 1", 95.2, "off", True), ("version 3", 64.7, "result", False)], 50, "coin flip")),
    "jlens": ("PAPER", "manuscript", "J-Lens in Ouro",
              "A lens shows which words a model is heading for halfway through. On the last of Ouro's four "
              "passes, Anthropic's J-Lens finds the unspoken step of a question far more often than the "
              "usual logit lens. On the first three passes the same lens is worse.",
              ("the lens finds the unspoken step, last pass",
               [("J-Lens", 37.9, "result", False), ("logit lens", 14.4, "other", False)], None, "")),
}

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


def bar(x, y, width, share, colour):
    return (f'<rect x="{x}" y="{y}" width="{width}" height="14" rx="3" fill="{EDGE}" fill-opacity=".45"/>'
            f'<rect x="{x}" y="{y}" width="{width * share:.1f}" height="14" rx="3" fill="{colour}"/>')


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


def link(label):
    w = 28 + len(label) * 7.2
    return svg(w, 26, [T(w / 2, 17, label, SOFT, 12, anchor="middle")], label, frame=12.5)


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


def card(hue, kicker, right, title, text, full=False):
    w = FULL if full else PAIR
    o, y = words(title, text, w - 40)
    h = y + 4 if PHONE or full else 136
    assert y <= h - 2, f"{title}: too long"
    return box(w, h, hue, kicker, right, title, o)


def paper(kicker, right, title, text, chart):
    """The finding in words, its numbers beside it, or below it on a phone."""
    o, y = words(title, text, FULL - 40 if PHONE else 440)
    caption, rows, chance, label = chart
    step = 21 if len(rows) > 2 else 30
    if PHONE:
        x, x0, x1, top, fs = 20, 112, 292, y + 32, 12
        o.append(f'<path d="M20,{y - 4}H{FULL - 20}" stroke="{EDGE}"/>')
    else:
        x, x0, x1, top, fs = 506, 596, FULL - 74, 76, 10.5
        o.append(f'<path d="M486,48V158" stroke="{EDGE}"/>')
    bottom = top + (len(rows) - 1) * step + 14
    h = bottom + (32 if chance else 18) if PHONE else 176
    assert y <= h - 2, f"{title}: too long"
    o.append(T(x, top - 18 + 2 * PHONE, caption, MUTED, fs))
    for i, (name, v, hue, struck) in enumerate(rows):
        y, n = top + i * step, f"{v:.0f}%"
        o.append(T(x, y + 11, name, SOFT, 12))
        if struck:
            o += [f'<rect x="{x0 + .5}" y="{y + .5}" width="{(x1 - x0) * v / 100 - 1:.1f}" height="13" rx="3" fill="{MUTED}" '
                  f'fill-opacity=".1" stroke="{MUTED}" stroke-dasharray="3 3"/>', T(FULL - 20, y + 12, n, MUTED, 13, anchor="end"),
                  f'<path d="M{FULL - 21 - len(n) * 7.8:.1f},{y + 7.5}H{FULL - 19}" stroke="{MUTED}" stroke-width="1.5"/>']
        else:
            o += [bar(x0, y, x1 - x0, v / 100, LOOPS[i] if len(rows) == len(LOOPS) else HUE[hue]),
                  T(FULL - 20, y + 12, n, FG, 13, bold=True, anchor="end")]
    if chance:
        x = x0 + (x1 - x0) * chance / 100
        o += [f'<path d="M{x:.1f},{top - 4}V{bottom + 5}" stroke="{FG}" stroke-dasharray="2 3" stroke-opacity=".8"/>',
              T(x, bottom + 17, label, MUTED, fs, anchor="middle")]
    return box(FULL, h, "research", kicker, right, title, o)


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
                new |= {f"c-{n}": paper(*v) for n, v in PAPERS.items()}
            if not prs and not phone:  # small enough for phones already
                new |= {f"pill-{n}": pill(v, dot) for (n, v), dot in zip(PILLS.items(), DOTS, strict=True)}
                new |= {f"l-{n}": link(v) for n, v in LINKS.items()}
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
