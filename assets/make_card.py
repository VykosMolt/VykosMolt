#!/usr/bin/env python3
"""Build the profile README's SVGs.

    python3 assets/make_card.py            hero, banners, pills, cards; stamps ?v= into README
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



def theme(name, red, yellow, probe, wash=None, **grey):
    """Make a theme's colours the current ones; yellow is only for the probe and the results."""
    hue = dict.fromkeys(("research", "building", "upstream", "panel", "pill", "loop"), red)
    hue |= dict(result=yellow, probe=probe, other=grey["MUTED"], off=grey["MUTED"], net=grey["SOFT"])
    globals().update(grey, HUE=hue, THEME=name, WASH=wash)


THEMES = [  # file name ending, red, yellow, yellow for text and lines, glow if not red (pink on white), greys
    dict(name="-light", red="#bf3328", yellow="#e8b008", probe="#8a6500", wash="#c9a24a", BG="#fdfbf9", EDGE="#dfd7d2",
         DIM="#b5aaa5", MUTED="#6b615d", SOFT="#463e3b", FG="#1d1817"),
    dict(name="-dark", red="#ea5549", yellow="#f0c419", probe="#f0c419", BG="#0f0e0e", EDGE="#322e2e",
         DIM="#544d4d", MUTED="#a19997", SOFT="#bdb6b3", FG="#ece7e4"),
]
for t in THEMES:
    theme(**t)
FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
W = 846     # README column on the profile page
PAIR = 412  # two of these and the space between them fit W
FULL = 2 * PAIR + 4

# ── content ────────────────────────────────────────────────────────────────
PANEL = [  # ("h", label, hue) | ("k", key, value) | ("c", value) | ("s",)
    ("h", "jan@github", "panel"),
    ("k", "Role", "ML Researcher / SWE"),
    ("k", "OS", "Arch Linux"),
    ("k", "WM", "Hyprland"),
    ("k", "Editor", "Zed"),
    ("k", "Languages", "Python · C++ · Rust · Java"),
    ("k", "Research", "Looped / recurrent LMs"),
    ("c", "Interpretability"),
    ("c", "Agent learning"),
    ("s",),
    ("h", "Now", "panel"),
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

PILLS = {  # name: (label, hue)
    "email": ("Email", "pill"),
    "linkedin": ("LinkedIn", "pill"),
    "scholar": ("Google Scholar", "pill"),
    "arxiv": ("arXiv", "pill"),
    "hf": ("Hugging Face", "pill"),
}

# text links are always GitHub blue, so these are pictures too
LINKS = {"paper": "paper", "code": "code and results"} | {n: n for n in (
    "odysseus", "winget-pkgs", "heym", "nixpkgs", "PeaZip", "profiler-machine")}

CARDS = {  # name: (hue, kicker, right, title, text)
    "weights": ("research", "WEIGHTS", "Hugging Face", "Ouro-2.6B-RLTT",
                "The looped language model behind Operational Proto-Introspection. Open to download.", FULL, 96),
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


def svg(w, h, body, label, glow=None, defs=""):
    """Dark rounded frame; `glow` washes a hue in from the left edge."""
    wash = ""
    if glow:
        glow = WASH or glow
        defs += (f'<linearGradient id="w"><stop offset="0" stop-color="{glow}" stop-opacity=".16"/>'
                 f'<stop offset=".7" stop-color="{glow}" stop-opacity="0"/></linearGradient>')
        wash = f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="7" fill="url(#w)"/>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h:.0f}" '
            f'viewBox="0 0 {w} {h:.0f}" role="img" aria-label="{escape(label)}" font-family="{FONT}">'
            f'<defs>{defs}</defs>'
            f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1:.0f}" rx="8" fill="{BG}" stroke="{EDGE}"/>'
            f'{wash}{"".join(body)}</svg>\n')


def banner(name, hue, note):
    c = HUE[hue]
    return svg(W, 46, [
        f'<rect x="16" y="13" width="4" height="20" rx="2" fill="{c}"/>',
        T(30, 29, f"~/{name}", c, 17, bold=True),
        T(W - 18, 28, note, MUTED, 12, anchor="end"),
    ], name, glow=c)


def pill(label, hue):
    c, w = HUE[hue], 46 + len(label) * 7.8
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="30" viewBox="0 0 {w:.0f} 30" '
            f'role="img" aria-label="{escape(label)}" font-family="{FONT}">'
            f'<rect x=".5" y=".5" width="{w - 1:.0f}" height="29" rx="14.5" fill="{BG}" stroke="{c}" stroke-opacity=".6"/>'
            f'<circle cx="17" cy="15" r="4.5" fill="{c}"/>{T(30, 19.5, label, FG, 13, bold=True)}</svg>\n')


def link(label):
    w = 28 + len(label) * 7.2
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="26" viewBox="0 0 {w:.0f} 26" '
            f'role="img" aria-label="{escape(label)}" font-family="{FONT}">'
            f'<rect x=".5" y=".5" width="{w - 1:.0f}" height="25" rx="12.5" fill="{BG}" stroke="{DIM}"/>'
            f'{T(w / 2, 17, label, SOFT, 12, anchor="middle")}</svg>\n')


def head(c, kicker, right, width):
    o = [T(20, 27, kicker, c, 11, bold=True)]
    return o + [T(width - 20, 27, right, MUTED, 11, anchor="end")]


def words(title, text, width):
    """Title and text from y=52 on; returns them and the y below."""
    o, y = [], 52
    for s in textwrap.wrap(title, int(width / 8.4)):
        o.append(T(20, y, s, FG, 14, bold=True))
        y += 19
    y += 3
    for s in textwrap.wrap(text, int(width / 7.2)):
        o.append(T(20, y, s, SOFT, 12))
        y += 18
    return o, y


def card(hue, kicker, right, title, text, w=PAIR, h=136):
    c = HUE[hue]
    o, y = words(title, text, w - 40)
    assert y <= h - 2, f"{title}: too long"
    return svg(w, h, [f'<rect x="1" y="12" width="3" height="{h - 24}" rx="1.5" fill="{c}"/>', *head(c, kicker, right, w), *o], title, glow=c)


def paper(kicker, right, title, text, chart):
    """The finding in words on the left, its numbers on the right."""
    c, h, x0, x1 = HUE["research"], 176, 596, FULL - 74
    o, y = words(title, text, 440)
    assert y <= h - 2, f"{title}: too long"
    caption, rows, chance, label = chart
    o += [f'<rect x="1" y="12" width="3" height="{h - 24}" rx="1.5" fill="{c}"/>', *head(c, kicker, right, FULL),
          f'<path d="M486,48V{h - 18}" stroke="{EDGE}"/>', T(506, 58, caption, MUTED, 10.5)]
    top, step = 76, 21 if len(rows) > 2 else 30
    bottom = top + (len(rows) - 1) * step + 14
    for i, (name, v, hue, struck) in enumerate(rows):
        y, col, w = top + i * step, HUE[hue], (x1 - x0) * v / 100
        o += [T(506, y + 11, name, SOFT, 12), f'<rect x="{x0}" y="{y}" width="{x1 - x0}" height="14" rx="3" fill="{EDGE}" fill-opacity=".4"/>']
        o.append(f'<rect x="{x0 + .5}" y="{y + .5}" width="{w - 1:.1f}" height="13" rx="3" fill="{col}" fill-opacity="{".12" if struck else ".9"}"'
                 + (f' stroke="{col}" stroke-dasharray="3 3"/>' if struck else "/>"))
        n = f"{v:.0f}%"
        o.append(T(FULL - 20, y + 12, n, MUTED if struck else FG, 13, bold=not struck, anchor="end"))
        if struck:
            o.append(f'<path d="M{FULL - 21 - len(n) * 7.8:.1f},{y + 7.5}H{FULL - 19}" stroke="{col}" stroke-width="1.5"/>')
    if chance:
        x = x0 + (x1 - x0) * chance / 100
        o += [f'<path d="M{x:.1f},{top - 4}V{bottom + 5}" stroke="{FG}" stroke-dasharray="2 3" stroke-opacity=".8"/>',
              T(x, bottom + 17, label, MUTED, 10.5, anchor="middle")]
    return svg(FULL, h, o, title, glow=c)


def books():
    c, h, w = HUE["building"], 268, 184
    o = [f'<rect x="1" y="12" width="3" height="{h - 24}" rx="1.5" fill="{c}"/>', *head(c, "BOOKS", "HTML", FULL),
         *words("Picture books", "Transformers, iteration, general relativity and string theory. The figures are calculated "
                "in your browser while you read.", FULL - 40)[0]]
    for i, name in enumerate(BOOKS):
        x, jpg = 20 + i * (w + 17.3), base64.b64encode((HERE / "books" / f"{name}{THEME}.jpg").read_bytes()).decode()
        o += [f'<clipPath id="b{i}"><rect x="{x:.1f}" y="106" width="{w}" height="138" rx="5"/></clipPath>',
              f'<image x="{x:.1f}" y="106" width="{w}" height="138" preserveAspectRatio="xMidYMid slice" clip-path="url(#b{i})" href="data:image/jpeg;base64,{jpg}"/>']
    return svg(FULL, h, o, "Picture books", glow=c)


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

    def box(y, label, hue, cls="", x=cx - 78, w=156, h=34):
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
        box(347, "probe", "probe", "g g3", x=20, w=72, h=30),
        # layers
        T(cx, 14, "tokens", HUE["net"], 13, anchor="middle"),
        box(46, "embed", "net"),
        box(152, "norm → attn", "net", "g g1"), add(208),
        box(242, "norm → mlp", "net", "g g2"), add(298),
        f'<circle cx="{cx}" cy="102" r="3.5" fill="{pink}"/><circle cx="{cx}" cy="396" r="3.5" fill="{pink}"/>',
        f'<circle cx="{cx}" cy="362" r="4" fill="{FG}"/>', T(cx + 12, 366, "h", FG, 13), T(cx + 20.5, 370, "k", FG, 10),
        box(428, "unembed", "net"),
        T(cx, 503, "logits", HUE["net"], 13, anchor="middle"),
    ])


DIAG_H = 508
# the dot's 6 s lap is 891 px; each box lights as it passes (attn 7.5%, mlp 17.6%, probe tap 29.2%)
GLOW = "".join(f"@keyframes g{i}{{0%,{p - 5}%,{p + 6}%,100%{{fill-opacity:.1}}{p}%{{fill-opacity:.55}}}}"
               for i, p in ((1, 7.5), (2, 17.6), (3, 29.2)))
STYLE = ("<style>@media (prefers-reduced-motion:no-preference){.flow{animation:flow .9s linear infinite}"
         ".g{animation:6s linear infinite}.g1{animation-name:g1}.g2{animation-name:g2}.g3{animation-name:g3}}"
         "@media (prefers-reduced-motion:reduce){.dot{display:none}}"
         "@keyframes flow{to{stroke-dashoffset:-12}}" + GLOW + "</style>")

FS, LH, COLS, PAD, BAR = 15, 23.25, 44, 24, 34
ADV = FS * 0.6


def hero():
    px, right = W - PAD - COLS * ADV, W - PAD
    o = [f'<circle cx="{20 + 18 * i}" cy="17" r="5.5" fill="{DIM}"/>' for i in range(3)]
    o += [T(W / 2, 21, "jan@github: ~", MUTED, 12, anchor="middle"),
          f'<path d="M1,{BAR}H{W - 1}" stroke="{EDGE}"/>']
    o, top = [], o
    y, hue = BAR + PAD + FS, None
    for kind, *row in PANEL:
        if kind == "s":
            y += LH * 0.5
            continue
        if kind == "h":
            hue = HUE[row[1]]
            assert len(row[0]) + 6 <= COLS, row
            y += LH * 0.4
            o.append(T(px, y, row[0], hue, FS, bold=True))
            o.append(f'<path d="M{px + (len(row[0]) + 2) * ADV:.1f},{y - FS * .34:.1f}H{right}" stroke="{EDGE}" stroke-width="1.5"/>')
        elif kind == "k":
            k, v = row
            dots = COLS - len(k) - len(v) - 2
            assert dots >= 2, f"row does not fit in {COLS} cols: {k}"
            o += [T(px, y, k, hue, FS), T(px + (len(k) + 1) * ADV, y, "." * dots, DIM, FS),
                  T(right, y, v, FG, FS, anchor="end")]
        else:
            o.append(T(right, y, row[0], FG, FS, anchor="end"))
        y += LH
    y -= LH + 14 - FS * .3
    inner = max(y + 14 - BAR - PAD, DIAG_H)
    o = top + [f'<g transform="translate(0,{(inner - (y + 14 - BAR - PAD)) / 2:.1f})">{"".join(o)}</g>']
    ox, oy = (PAD + px - 30) / 2 - 182, BAR + PAD + (inner - DIAG_H) / 2
    o.append(f'<g transform="translate({ox:.1f},{oy:.1f})">{diagram()}</g>')
    return svg(W, BAR + PAD + inner + PAD, o, "Jan Kirin: looped transformer diagram and profile card", defs=STYLE)


# ── upstream: merged pull requests per project, from live data ─────────────
def upstream():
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
    x0, x1 = 240, W - 70
    o = [T(24, 42, str(total), HUE["upstream"], 28, bold=True),
         T(36 + len(str(total)) * 16.8, 40, "pull requests merged upstream", FG, 14),
         T(W - 24, 40, f"{len(top)} projects · {n_open} more open", MUTED, 12, anchor="end")]
    for i, (repo, n) in enumerate(top):
        y, c = 78 + i * 27, HUE["upstream"]
        owner, name = repo.split("/")
        o += [T(24, y, owner + "/", MUTED, 13), T(24 + (len(owner) + 1) * 7.8, y, name, FG, 13),
              f'<rect x="{x0}" y="{y - 10}" width="{x1 - x0}" height="12" rx="6" fill="{EDGE}" fill-opacity=".5"/>',
              f'<rect x="{x0}" y="{y - 10}" width="{max(12, (x1 - x0) * n / top[0][1]):.1f}" height="12" rx="6" fill="{c}"/>',
              T(W - 24, y, str(n), FG, 13, bold=True, anchor="end")]
    return svg(W, 78 + len(top) * 27, o, f"{total} pull requests merged upstream", glow=HUE["upstream"])


if __name__ == "__main__":
    only_upstream, files = sys.argv[1:] == ["upstream"], {}
    for t in THEMES:
        theme(**t)
        new = {"upstream": upstream()} if only_upstream else {"hero": hero(), "c-books": books()}
        if not only_upstream:
            new |= {f"h-{n}": banner(n, *v) for n, v in BANNERS.items()}
            new |= {f"pill-{n}": pill(*v) for n, v in PILLS.items()}
            new |= {f"l-{n}": link(v) for n, v in LINKS.items()}
            new |= {f"c-{n}": card(*v) for n, v in CARDS.items()}
            new |= {f"c-{n}": paper(*v) for n, v in PAPERS.items()}
        files |= {f"{n}{THEME}.svg": s for n, s in new.items()}
    if only_upstream:
        for name, s in files.items():
            (HERE / name).write_text(s)
        sys.exit()
    # GitHub's image proxy caches by URL, so stamp each file's content hash into the README.
    readme = HERE.parent / "README.md"
    txt = readme.read_text()
    for name, s in files.items():
        (HERE / name).write_text(s)
        v = hashlib.sha256(s.encode()).hexdigest()[:8]
        txt = re.sub(rf"assets/{re.escape(name)}(\?v=[0-9a-f]+)?", f"assets/{name}?v={v}", txt)
    readme.write_text(txt)
    print(f"wrote {len(files)} svgs")
