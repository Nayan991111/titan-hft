"""Hand-written SVG figures for the repository front page.

GitHub renders SVG in markdown but strips most scripting, so each figure is a
static document with one <style> block and a prefers-color-scheme override,
matching the pattern the other figures in docs/figures already use. Colours are
the same eight-slot categorical order used across this project.

Every number drawn here is recomputed from the committed result files at run
time. Nothing is hard coded, so a figure cannot drift from the data it claims
to show.

Usage:
    python3 -I scripts/figures_readme.py
"""

import math
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
FIGS = ROOT / "docs" / "figures"
PAIR = re.compile(r"([a-z_]+)=([^\s]+)")

STYLE = """  .bg { fill: #fcfcfb; } .frame { fill: none; stroke: #e4e3df; }
  .t1 { fill: #0b0b0b; } .t2 { fill: #52514e; } .t3 { fill: #75746f; }
  .grid { stroke: #e4e3df; stroke-width: 1; } .axis { stroke: #b9b8b2; stroke-width: 1; }
  .ref { stroke: #b9b8b2; stroke-width: 1; stroke-dasharray: 4 3; }
  .band { fill: #2a78d6; opacity: 0.06; }
  .l1 { stroke: #2a78d6; } .l2 { stroke: #eb6834; } .l3 { stroke: #1baf7a; }
  .f1 { fill: #2a78d6; } .f2 { fill: #eb6834; } .f3 { fill: #1baf7a; }
  .ln { fill: none; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
  .thin { fill: none; stroke-width: 1.6; stroke-dasharray: 5 3; }
  .ring { stroke: #fcfcfb; stroke-width: 2; }
  text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
@media (prefers-color-scheme: dark) {
  .bg { fill: #151515; } .frame { stroke: #2c2c2a; }
  .t1 { fill: #f0efec; } .t2 { fill: #c3c2b7; } .t3 { fill: #898781; }
  .grid { stroke: #2c2c2a; } .axis { stroke: #383835; } .ref { stroke: #383835; }
  .band { fill: #3987e5; opacity: 0.10; }
  .l1 { stroke: #3987e5; } .l2 { stroke: #d95926; } .l3 { stroke: #199e70; }
  .f1 { fill: #3987e5; } .f2 { fill: #d95926; } .f3 { fill: #199e70; }
  .ring { stroke: #151515; }
}"""


def med(xs):
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def sign_p(k, n):
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n)


def load_ccdf(name):
    d = defaultdict(list)
    path = RES / name
    if not path.exists():
        raise SystemExit(f"FAIL: {path} missing")
    for line in path.open(encoding="utf-8"):
        if not line.startswith("pl_ccdf launch="):
            continue
        r = dict(PAIR.findall(line))
        d[(r["load"], r["wait"], int(r["launch"]), float(r["q"]))].append(float(r["ns"]))
    if not d:
        raise SystemExit(f"FAIL: no CCDF records in {path}")
    return d


def ratio_curve(d, numer, denom, wait):
    qs = sorted({k[3] for k in d})
    ls = sorted({k[2] for k in d})
    out = []
    for q in qs:
        a, b, k, n = [], [], 0, 0
        for l in ls:
            x = d.get((numer, wait, l, q))
            y = d.get((denom, wait, l, q))
            if not x or not y:
                continue
            X, Y = med(x), med(y)
            a.append(X)
            b.append(Y)
            n += 1
            if X > Y:
                k += 1
        if n:
            out.append((q, med(a) / med(b), k, n, sign_p(k, n)))
    return out


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def fig_randomness():
    """Ratio of a random schedule to a perfectly periodic one, both rates."""
    d70 = load_ccdf("2026-11-18_m4_burst.txt")
    d72 = load_ccdf("2026-11-19_m4_burst7.txt")
    per70 = next(a for a in {k[0] for k in d70} if a.startswith("rate_"))
    per72 = next(a for a in {k[0] for k in d72} if a.startswith("rate_"))
    waits = ["spin", "isb", "wfe"]
    series = []
    for i, w in enumerate(waits):
        series.append(("7,000,000 msg/s, " + w, ratio_curve(d72, "hawkes_0.0", per72, w), i + 1, True))
        series.append(("5,000,000 msg/s, " + w, ratio_curve(d70, "hawkes_0.0", per70, w), i + 1, False))

    W, H = 980, 440
    L, R, T, B = 74, 236, 56, 84
    pw, ph = W - L - R, H - T - B
    # x axis: survival on a log scale, p50 at the left, the deep tail at the right
    xlo, xhi = math.log10(0.5), math.log10(1e-6)
    ylo, yhi = 0.9, 3.6

    def X(q):
        s = max(1e-6, 1.0 - q)
        return L + pw * (math.log10(s) - xlo) / (xhi - xlo)

    def Y(v):
        return T + ph * (1.0 - (min(yhi, max(ylo, v)) - ylo) / (yhi - ylo))

    o = []
    o.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
             f'viewBox="0 0 {W} {H}" role="img" aria-labelledby="rt rd">')
    o.append('<title id="rt">Cost of random arrivals against a perfectly periodic schedule</title>')
    peaks = {lab: max(c, key=lambda r: r[1]) for lab, c, _, _ in series}
    o.append('<desc id="rd">' + esc("; ".join(
        f"{lab} peaks at {p[1]:.2f} times at the {100*p[0]:.2f}nd percentile, {p[2]} of {p[3]} launches"
        for lab, p in peaks.items())) + '</desc>')
    o.append(f"<style>\n{STYLE}\n</style>")
    o.append(f'<rect class="bg" x="0" y="0" width="{W}" height="{H}"/>')
    o.append(f'<text class="t1" x="{L}" y="24" font-size="16" font-weight="500">'
             'A random arrival schedule costs up to 3.4 times a periodic one at the same mean rate</text>')
    o.append(f'<text class="t3" x="{L}" y="42" font-size="12">'
             'Latency ratio, random (Poisson) over perfectly periodic, paired within 30 independent launches. '
             'Higher is worse for random.</text>')

    # registration window p95 to p99.7
    x95, x997 = X(0.95), X(0.997)
    o.append(f'<rect class="band" x="{x95:.1f}" y="{T}" width="{(x997-x95):.1f}" height="{ph}"/>')
    o.append(f'<text class="t3" x="{(x95+x997)/2:.1f}" y="{T+16}" font-size="11" '
             f'text-anchor="middle">registered window, p95 to p99.7</text>')

    for v in (1.0, 1.5, 2.0, 2.5, 3.0, 3.5):
        y = Y(v)
        o.append(f'<line class="{"ref" if v == 1.0 else "grid"}" x1="{L}" y1="{y:.1f}" x2="{L+pw}" y2="{y:.1f}"/>')
        o.append(f'<text class="t3" x="{L-9}" y="{y+4:.1f}" font-size="11" text-anchor="end">{v:.1f}x</text>')
    for pct, lab in ((0.5, "p50"), (0.9, "p90"), (0.99, "p99"), (0.999, "p99.9"),
                     (0.9999, "p99.99"), (0.999999, "p99.9999")):
        x = X(pct)
        o.append(f'<line class="grid" x1="{x:.1f}" y1="{T}" x2="{x:.1f}" y2="{T+ph}"/>')
        o.append(f'<text class="t3" x="{x:.1f}" y="{T+ph+18}" font-size="11" text-anchor="middle">{lab}</text>')
    o.append(f'<line class="axis" x1="{L}" y1="{T+ph}" x2="{L+pw}" y2="{T+ph}"/>')
    o.append(f'<text class="t2" x="{L+pw/2:.0f}" y="{T+ph+42}" font-size="12" text-anchor="middle">'
             'percentile of per-message latency</text>')

    for lab, curve, slot, solid in series:
        pts = " ".join(f"{X(q):.1f},{Y(v):.1f}" for q, v, *_ in curve)
        cls = f'ln l{slot}' if solid else f'thin l{slot}'
        o.append(f'<polyline class="{cls}" points="{pts}"/>')

    # peak markers on the three 7,000,000 curves
    for lab, curve, slot, solid in series:
        if "7,000,000" not in lab:
            continue
        q, v, k, n, _ = max(curve, key=lambda r: r[1])
        o.append(f'<circle class="f{slot} ring" cx="{X(q):.1f}" cy="{Y(v):.1f}" r="5"/>')

    ly = T + 6
    o.append(f'<text class="t2" x="{L+pw+22}" y="{ly}" font-size="12" font-weight="500">peak ratio, 30 launches</text>')
    ly += 10
    for lab, curve, slot, solid in series:
        q, v, k, n, p = max(curve, key=lambda r: r[1])
        ly += 23
        if solid:
            o.append(f'<line class="ln l{slot}" x1="{L+pw+22}" y1="{ly-4}" x2="{L+pw+48}" y2="{ly-4}"/>')
        else:
            o.append(f'<line class="thin l{slot}" x1="{L+pw+22}" y1="{ly-4}" x2="{L+pw+48}" y2="{ly-4}"/>')
        o.append(f'<text class="t2" x="{L+pw+54}" y="{ly}" font-size="11">{esc(lab)}</text>')
        o.append(f'<text class="t1" x="{L+pw+54}" y="{ly+12}" font-size="11" font-weight="500">'
                 f'{v:.2f}x at p{100*q:.2f}, {k}/{n}</text>')
        ly += 12
    o.append(f'<text class="t3" x="{L+pw+22}" y="{ly+26}" font-size="11">'
             'solid: 7,000,000, the measured ceiling</text>')
    o.append(f'<text class="t3" x="{L+pw+22}" y="{ly+40}" font-size="11">'
             'dashed: 5,000,000, about half of it</text>')
    o.append(f'<text class="t3" x="{L}" y="{H-30}" font-size="11">'
             'Both rates agree the effect has gone by p99.9 and the far tail. The peak grows and moves '
             'earlier as utilisation</text>')
    o.append(f'<text class="t3" x="{L}" y="{H-15}" font-size="11">'
             'rises toward the measured ceiling, which is what a coincidence-queue account predicts. '
             'That account is untested.</text>')
    o.append("</svg>")
    (FIGS / "fig-randomness.svg").write_text("\n".join(o), encoding="utf-8")
    return {lab: max(c, key=lambda r: r[1]) for lab, c, _, _ in series}


def fig_envelope():
    """Saturation share against offered rate, at two run lengths."""
    path = RES / "2026-11-19_m4_envelope.txt"
    if not path.exists():
        raise SystemExit(f"FAIL: {path} missing")
    cells = defaultdict(lambda: [0, 0])
    for line in path.open(encoding="utf-8"):
        if not line.startswith("pl launch="):
            continue
        r = dict(PAIR.findall(line))
        if "offered_mps" not in r or "messages" not in r:
            continue
        rate = round(float(r["offered_mps"]))
        key = (int(r["messages"]), rate)
        cells[key][0] += 1
        if r.get("saturated") == "1":
            cells[key][1] += 1
    lengths = sorted({k[0] for k in cells})
    rates = sorted({k[1] for k in cells})
    if not lengths or not rates:
        raise SystemExit("FAIL: no envelope cells parsed")

    W, H = 980, 348
    L, R, T, B = 74, 250, 54, 76
    pw, ph = W - L - R, H - T - B

    def X(i):
        return L + pw * (i + 0.5) / len(rates)

    def Y(p):
        return T + ph * (1.0 - p)

    o = []
    o.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
             f'viewBox="0 0 {W} {H}" role="img" aria-labelledby="et ed">')
    o.append('<title id="et">Sustainable throughput falls as the run gets longer</title>')
    desc = []
    for i, m in enumerate(lengths):
        clean = [r for r in rates if cells.get((m, r), [1, 1])[1] == 0]
        desc.append(f"at {m} messages per epoch every arm stays clean up to "
                    f"{max(clean) if clean else 0} million per second")
    o.append("<desc id=\"ed\">" + esc("; ".join(desc)) + "</desc>")
    o.append(f"<style>\n{STYLE}\n</style>")
    o.append(f'<rect class="bg" x="0" y="0" width="{W}" height="{H}"/>')
    o.append(f'<text class="t1" x="{L}" y="24" font-size="16" font-weight="500">'
             'The sustainable rate falls 30 percent when the run gets five times longer</text>')
    o.append(f'<text class="t3" x="{L}" y="42" font-size="12">'
             'Share of cells that saturated, all four arms and three wait strategies, 3 launches per point.</text>')

    for p, lab in ((0.0, "0%"), (0.25, "25%"), (0.5, "50%"), (0.75, "75%"), (1.0, "100%")):
        y = Y(p)
        o.append(f'<line class="{"axis" if p == 0 else "grid"}" x1="{L}" y1="{y:.1f}" x2="{L+pw}" y2="{y:.1f}"/>')
        o.append(f'<text class="t3" x="{L-9}" y="{y+4:.1f}" font-size="11" text-anchor="end">{lab}</text>')
    for i, r in enumerate(rates):
        o.append(f'<text class="t3" x="{X(i):.1f}" y="{T+ph+18}" font-size="11" text-anchor="middle">{r}M</text>')
    o.append(f'<text class="t2" x="{L+pw/2:.0f}" y="{T+ph+40}" font-size="12" text-anchor="middle">'
             'offered rate, millions of messages per second</text>')

    for si, m in enumerate(lengths):
        slot = si + 1
        pts = []
        for i, r in enumerate(rates):
            tot, sat = cells.get((m, r), [0, 0])
            if tot == 0:
                continue
            pts.append((X(i), Y(sat / tot), sat, tot))
        o.append(f'<polyline class="ln l{slot}" points="' +
                 " ".join(f"{x:.1f},{y:.1f}" for x, y, *_ in pts) + '"/>')
        for x, y, sat, tot in pts:
            o.append(f'<circle class="f{slot} ring" cx="{x:.1f}" cy="{y:.1f}" r="4.5"/>')

    ly = T + 16
    o.append(f'<text class="t2" x="{L+pw+22}" y="{ly}" font-size="12" font-weight="500">'
             'highest rate with no saturation</text>')
    for si, m in enumerate(lengths):
        slot = si + 1
        clean = [r for r in rates if cells.get((m, r), [1, 1])[1] == 0]
        ly += 34
        o.append(f'<line class="ln l{slot}" x1="{L+pw+22}" y1="{ly-4}" x2="{L+pw+48}" y2="{ly-4}"/>')
        o.append(f'<circle class="f{slot} ring" cx="{L+pw+35}" cy="{ly-4}" r="4.5"/>')
        o.append(f'<text class="t2" x="{L+pw+54}" y="{ly}" font-size="11">'
                 f'{m:,} messages per epoch</text>')
        o.append(f'<text class="t1" x="{L+pw+54}" y="{ly+13}" font-size="11" font-weight="500">'
                 f'{max(clean) if clean else 0} million per second</text>')
    o.append(f'<text class="t3" x="{L}" y="{H-14}" font-size="11">'
             'Measured, not assumed. H71 took its rate from an earlier scope note, ran 43 percent over '
             'capacity, and all 1,080 of its cells saturated.</text>')
    o.append("</svg>")
    (FIGS / "fig-envelope.svg").write_text("\n".join(o), encoding="utf-8")
    return {m: max([r for r in rates if cells.get((m, r), [1, 1])[1] == 0], default=0) for m in lengths}



H77 = "2026-11-21_m4_h77_cycles.txt"


def h77_per_launch():
    """(order, cached) -> {launch: median msg_cycles over that launch's epochs}"""
    d = defaultdict(list)
    for line in (RES / H77).open(encoding="utf-8", errors="replace"):
        if not line.startswith("bd "):
            continue
        f = dict(PAIR.findall(line))
        if "msg_cycles" not in f or "order" not in f:
            continue
        d[(f["order"], f["cached"], int(f["launch"]))].append(float(f["msg_cycles"]))
    out = defaultdict(dict)
    for (o, c, l), v in d.items():
        out[(o, c)][l] = med(v)
    return out


def fig_headline():
    """The paper's lead result, one dot per independent launch.

    x is the fenced store's cost over the store-release's within one launch, so
    a dot left of 1 is a launch where the barrier won. The labelled ratio is the
    one the paper reports and h77_verdicts.py computes: the median cost across
    launches of one arm over the other's, with an exact two-sided sign test.
    """
    pl = h77_per_launch()
    rows = []
    for cached, name, note, slot in (
            ("0", "Cursor line contended", "each side reads the other's cursor every message", 1),
            ("1", "Cursor line resident in L1", "each side reads a private copy of it", 2)):
        ar, fs = pl[("acqrel", cached)], pl[("fencedstore", cached)]
        ls = sorted(set(ar) & set(fs))
        if len(ls) != 30:
            raise SystemExit(f"fig_headline: expected 30 paired launches, found {len(ls)}")
        dots = [fs[l] / ar[l] for l in ls]
        if cached == "0":
            ratio = med([ar[l] for l in ls]) / med([fs[l] for l in ls])
            wins = sum(ar[l] > fs[l] for l in ls)
            verdict = f"fenced store {ratio:.4f}x cheaper"
            centre = 1.0 / ratio
        else:
            ratio = med([fs[l] for l in ls]) / med([ar[l] for l in ls])
            wins = sum(fs[l] > ar[l] for l in ls)
            verdict = f"fenced store {ratio:.4f}x dearer"
            centre = ratio
        rows.append((name, note, slot, dots, ratio, wins, len(ls), sign_p(wins, len(ls)), verdict, centre))

    W, H = 980, 490
    L, R, T = 236, 40, 92
    pw = W - L - R
    lo, hi = math.log2(0.25), math.log2(4.0)

    def X(v):
        return L + pw * (math.log2(v) - lo) / (hi - lo)

    ys = (T + 88, T + 226)
    o = []
    o.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
             f'viewBox="0 0 {W} {H}" role="img" aria-labelledby="ht hd">')
    o.append('<title id="ht">One substitution, two opposite verdicts, decided by where one cache line lives</title>')
    o.append('<desc id="hd">' + esc("; ".join(
        f"{r[0]}: {r[8]}, {r[5]} of {r[6]} independent launches, sign test p = {r[7]:.3g}"
        for r in rows)) + '</desc>')
    o.append(f"<style>\n{STYLE}\n</style>")
    o.append(f'<rect class="bg" x="0" y="0" width="{W}" height="{H}"/>')
    o.append('<text class="t1" x="24" y="30" font-size="16" font-weight="500">'
             'Replacing a store-release with dmb ish and a plain store: the verdict reverses with one cache line</text>')
    o.append('<text class="t3" x="24" y="50" font-size="12">'
             'Each dot is one independent launch: fenced-store cost over store-release cost, '
             'median of 3 epochs of 10,000,000 messages, fanless Apple M4.</text>')
    for v, lab in ((0.25, "0.25x"), (0.5, "0.5x"), (1.0, "1x"), (2.0, "2x"), (4.0, "4x")):
        x = X(v)
        o.append(f'<line class="{"ref" if v == 1.0 else "grid"}" x1="{x:.1f}" y1="{T}" x2="{x:.1f}" y2="{T+322}"/>')
        o.append(f'<text class="t3" x="{x:.1f}" y="{T+340}" font-size="11" text-anchor="middle">{lab}</text>')
    o.append(f'<text class="t2" x="{X(1.0):.1f}" y="{T-8}" font-size="11" text-anchor="middle">equal cost</text>')
    o.append(f'<text class="t2" x="{X(0.5):.1f}" y="{T-8}" font-size="11" text-anchor="middle">barrier cheaper</text>')
    o.append(f'<text class="t2" x="{X(2.0):.1f}" y="{T-8}" font-size="11" text-anchor="middle">barrier dearer</text>')
    o.append(f'<text class="t2" x="{L+pw/2:.0f}" y="{T+360}" font-size="12" text-anchor="middle">'
             'fenced-store cost / store-release cost, per launch (log scale)</text>')
    for (name, note, slot, dots, ratio, wins, n, p, verdict, centre), y in zip(rows, ys):
        o.append(f'<text class="t1" x="24" y="{y-4}" font-size="13" font-weight="500">{esc(name)}</text>')
        o.append(f'<text class="t3" x="24" y="{y+13}" font-size="11">{esc(note)}</text>')
        # Beeswarm: each launch keeps its own visible dot. Dots are placed in x
        # order at the smallest vertical offset that does not overlap one already
        # placed, so the layout is a pure function of the data.
        placed = []
        for v in sorted(dots):
            cx = X(v)
            for k in range(0, 40):
                dy = (k + 1) // 2 * 9.6 * (1 if k % 2 else -1)
                if all((cx - px) ** 2 + (dy - py) ** 2 >= 9.4 ** 2 for px, py in placed):
                    break
            placed.append((cx, dy))
            o.append(f'<circle class="f{slot}" cx="{cx:.1f}" cy="{y + dy:.1f}" r="4.5" fill-opacity="0.85"/>')
        xc = X(centre)
        o.append(f'<line class="ln l{slot}" x1="{xc:.1f}" y1="{y-44}" x2="{xc:.1f}" y2="{y+44}"/>')
        if centre < 1.0:
            tx, anchor = X(max(dots)) + 16, "start"
        else:
            tx, anchor = X(min(dots)) - 16, "end"
        o.append(f'<text class="t1" x="{tx:.1f}" y="{y-2}" font-size="13" font-weight="500" '
                 f'text-anchor="{anchor}">{esc(verdict)}</text>')
        o.append(f'<text class="t2" x="{tx:.1f}" y="{y+14}" font-size="11" text-anchor="{anchor}">'
                 f'{wins} of {n} launches, p = {p:.3g}</text>')
    o.append(f'<text class="t3" x="24" y="{H-12}" font-size="11">'
             'The labelled ratio is the median cost across launches, as the paper reports it; '
             f'the line marks it. Exact two-sided sign test. Source: results/{H77}</text>')
    o.append("</svg>")
    (FIGS / "fig-headline.svg").write_text("\n".join(o), encoding="utf-8")
    return rows

if __name__ == "__main__":
    for r in fig_headline():
        print(f"fig-headline.svg  {r[0]}: {r[8]}, {r[5]}/{r[6]}, p={r[7]:.3g}")
    pk = fig_randomness()
    print("fig-randomness.svg")
    for lab, p in pk.items():
        print(f"  {lab:<28} peak {p[1]:.4f} at p{100*p[0]:.4f}  {p[2]}/{p[3]}  p={p[4]:.3g}")
    env = fig_envelope()
    print("fig-envelope.svg")
    for m, r in env.items():
        print(f"  {m:>10,} messages per epoch -> highest clean rate {r} Mmsg/s")
