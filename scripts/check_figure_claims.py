"""Independently recompute every number the figures assert, and fail on a mismatch.

The figure generators and this checker do not share a line of analysis code.
The generators take the median across epochs, then the median across launches,
through figures_readme.ratio_curve. This file re-reads the raw records and
computes the same quantities with its own parsing, its own median and its own
exact binomial, so an error has to occur twice, in two different ways, to
survive.

Checked here:
  the peak ratio, its percentile and its sign count, for every rate and wait;
  the clustering ratio at p99.9;
  the number of registered rows, verdicted rows and rows recording a refutation;
  the number of measured records;
  and that each of those appears literally in the SVG that claims it.

Usage:
    python3 -I scripts/check_figure_claims.py
"""

import math
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
FIGS = ROOT / "docs" / "figures"
DOC = ROOT / "docs" / "experiments.md"
TEX = ROOT / "docs" / "paper" / "main.tex"

RUNS = {"5M": "2026-11-18_m4_burst.txt", "7M": "2026-11-19_m4_burst7.txt"}
WAITS = ("spin", "isb", "wfe")


def read(path):
    """Own parser: split on whitespace, split each token on the first '='."""
    out = defaultdict(list)
    for line in (RES / path).open(encoding="utf-8", errors="replace"):
        if not line.startswith("pl_ccdf "):
            continue
        f = {}
        for tok in line.split():
            if "=" in tok:
                k, _, v = tok.partition("=")
                f[k] = v
        if not {"load", "wait", "launch", "q", "ns"} <= f.keys():
            continue
        out[(f["load"], f["wait"], int(f["launch"]), float(f["q"]))].append(float(f["ns"]))
    return out


def middle(xs):
    """Own median."""
    xs = sorted(xs)
    h = len(xs) // 2
    return xs[h] if len(xs) % 2 else (xs[h - 1] + xs[h]) / 2


def two_sided(k, n):
    """Own exact binomial, p = 1/2, computed from the tail that k sits in."""
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(k, n + 1))
    return min(1.0, 2.0 * tail / float(2 ** n))


def contrast(d, top, bottom, wait):
    rows = []
    launches = sorted({k[2] for k in d})
    for q in sorted({k[3] for k in d}):
        hi, lo, wins, n = [], [], 0, 0
        for l in launches:
            a = d.get((top, wait, l, q))
            b = d.get((bottom, wait, l, q))
            if not a or not b:
                continue
            A, B = middle(a), middle(b)
            hi.append(A)
            lo.append(B)
            n += 1
            wins += A > B
        if n:
            rows.append((q, middle(hi) / middle(lo), wins, n, two_sided(wins, n)))
    return rows


def main():
    problems = []
    abstract = (FIGS / "fig-abstract.svg").read_text(encoding="utf-8")
    method = (FIGS / "fig-method.svg").read_text(encoding="utf-8")
    randomness = (FIGS / "fig-randomness.svg").read_text(encoding="utf-8")

    peaks = {}
    for tag, fname in RUNS.items():
        d = read(fname)
        if not d:
            problems.append(f"{fname}: no CCDF records read")
            continue
        per = next(a for a in {k[0] for k in d} if a.startswith("rate_"))
        for w in WAITS:
            c = contrast(d, "hawkes_0.0", per, w)
            pk = max(c, key=lambda r: r[1])
            peaks[(tag, w)] = pk
            txt = f"{pk[1]:.2f}x at p{100 * pk[0]:.2f}, {pk[2]}/{pk[3]}"
            if txt not in randomness:
                problems.append(f"fig-randomness.svg does not state '{txt}' for {tag} {w}")
        if tag == "7M":
            qs = sorted({k[3] for k in d})
            q999 = min(qs, key=lambda q: abs(q - 0.999))
            cl = next(r for r in contrast(d, "hawkes_0.8", "hawkes_0.0", "spin") if r[0] == q999)

    # fig-headline.svg leads the front page with the paper's headline: the
    # fenced store against the store-release, contended and resident, one dot
    # per launch. Recomputed here from the raw records with this file's own
    # parser and median, then required both in the figure and in the run's own
    # derived line, so figure, file and paper cannot disagree.
    headline = FIGS / "fig-headline.svg"
    h77 = "2026-11-21_m4_h77_cycles.txt"
    if not headline.exists():
        problems.append("fig-headline.svg is missing")
    else:
        hsvg = headline.read_text(encoding="utf-8")
        cyc = defaultdict(list)
        own = (RES / h77).read_text(encoding="utf-8", errors="replace")
        for ln in own.splitlines():
            if not ln.startswith("bd "):
                continue
            f = {}
            for tok in ln.split():
                if "=" in tok:
                    k, _, v = tok.partition("=")
                    f[k] = v
            if "msg_cycles" in f:
                cyc[(f["order"], f["cached"], f["launch"])].append(float(f["msg_cycles"]))
        for cached, word, top, bottom in (("0", "cheaper", "acqrel", "fencedstore"),
                                          ("1", "dearer", "fencedstore", "acqrel")):
            ls = sorted({k[2] for k in cyc if k[1] == cached})
            a = [middle(cyc[(top, cached, l)]) for l in ls]
            b = [middle(cyc[(bottom, cached, l)]) for l in ls]
            wins = sum(x > y for x, y in zip(a, b))
            r = middle(a) / middle(b)
            p_ = two_sided(wins, len(ls))
            state = "contended" if cached == "0" else "resident"
            for frag in (f"fenced store {r:.4f}x {word}", f"{wins} of {len(ls)} launches, p = {p_:.3g}"):
                if frag not in hsvg:
                    problems.append(f"fig-headline.svg does not state '{frag}' for {state}")
            derived = f"h77_inversion state={state} ratio={r:.4f} wins={wins} n={len(ls)}"
            if derived not in own:
                problems.append(f"{h77} has no line '{derived}'; figure and run disagree")
            if hsvg.count("<circle") != 60:
                problems.append(f"fig-headline.svg draws {hsvg.count('<circle')} dots for 60 launches")
                break

    hero = peaks[("7M", "spin")]
    for frag in (f"{hero[1]:.2f}x", f"p{100 * hero[0]:.2f}, {hero[2]}/{hero[3]} launches"):
        if frag not in abstract:
            problems.append(f"fig-abstract.svg does not state '{frag}'")
    for frag in (f"{cl[1]:.2f}x", f"p99.9, {cl[2]}/{cl[3]} launches"):
        if frag not in abstract:
            problems.append(f"fig-abstract.svg does not state '{frag}'")

    # Recounted here independently of the generator. Only H rows are
    # pre-registered; E rows are exploratory. The verdict is read from the
    # Status column (the third cell), never from a word anywhere in the row,
    # because evidence and notes mention "refuted" and "failed" in passing.
    # A row records a refutation when its Status names a refuted or not
    # supported part. D91: the earlier count took 100 rows, 94 verdicted and
    # 48 refuted from whole-row word matches.
    text = DOC.read_text(encoding="utf-8")
    status = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) > 4 and re.fullmatch(r"H\d+[a-c]?", cells[1]):
            status[cells[1]] = cells[3].lower()
    rows = len(status)
    outcome = re.compile(r"supported|refuted|confirmed|inconclusive|invalid|confound"
                         r"|not established|not testable|not evaluated|unevaluable")
    verdicted = sum(1 for v in status.values() if outcome.search(v))
    refuted = sum(1 for v in status.values() if re.search(r"\brefuted\b|\bnot supported\b", v))

    # Records as the manuscripts count them (scripts/check_record_lines.py).
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from check_record_lines import PREFIXES, KV
    recs = 0
    for f in sorted(RES.glob("*.txt")):
        for ln in f.open(encoding="utf-8", errors="replace"):
            if ln.split(" ", 1)[0] in PREFIXES and KV.search(ln):
                recs += 1

    claim = (f"{rows} hypotheses registered, {verdicted} with a recorded outcome, "
             f"{refuted} of them recording a refutation, from {recs:,} measured records")
    if claim not in method:
        problems.append(f"fig-method.svg does not state: {claim}")
    if f"{rows} pre-registered" not in abstract or f"hypotheses; {refuted} record" not in abstract:
        problems.append(f"fig-abstract.svg does not state '{rows} pre-registered hypotheses; {refuted} record a refutation'")

    # hypotheses.svg is on the repository's front page and was not covered by
    # any check. It sat at 76 hypotheses with 24 pending while the register
    # held 94 rows with two pending, because nothing compared the two. D48.
    # The count is recomputed here from the register and from the figure's
    # own rendered text, so the figure cannot drift again without this
    # failing. Only the total is checked: the breakdown is the generator's
    # classification, and duplicating that logic here would make this a
    # second copy of the thing it is meant to audit rather than a check on it.
    # The register holds hypothesis rows and exploratory calibrations. The
    # figure draws the hypotheses only, so it is compared against that count
    # and not against the total, which is what `rows` carries.
    hrows = sum(
        1 for ln in DOC.read_text(encoding="utf-8").splitlines()
        for q in [[c.strip() for c in ln.split("|")]]
        if len(q) > 4 and re.fullmatch(r"H\S+", q[1]))
    hyp_svg = FIGS / "hypotheses.svg"
    if not hyp_svg.exists():
        problems.append("hypotheses.svg is missing")
    else:
        hyp = hyp_svg.read_text(encoding="utf-8")
        if f"{hrows} hypotheses so far" not in hyp:
            problems.append(
                f"hypotheses.svg does not state '{hrows} hypotheses so far'; "
                f"regenerate it with scripts/figures.py")
        drawn = len(re.findall(r">H\d+[a-z]?<", hyp))
        if drawn != hrows:
            problems.append(
                f"hypotheses.svg draws {drawn} cards for {hrows} register "
                f"rows; one of them is being dropped silently")

    # The manuscript states the register's size in words, not numerals, so
    # check_provenance.py never saw it: that gate reads numbers. main.tex
    # claimed "Ninety-three hypothesis rows" in two places while the register
    # held 94 and the gated figure drew 94, so the paper contradicted its own
    # front-page figure for as long as both existed. D49. The spelled-out form
    # is reconstructed from the register and required to appear, and the stale
    # one is forbidden, so prose and register cannot drift apart again.
    _ONES = ("", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
    _TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty",
             6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}

    def _spell(n: int) -> str:
        if not 20 <= n <= 99:
            raise SystemExit(f"FAIL: register size {n} outside the range this gate spells")
        tens, ones = divmod(n, 10)
        return _TENS[tens] + (f"-{_ONES[ones]}" if ones else "")

    want = _spell(hrows)
    tex = TEX.read_text(encoding="utf-8")
    stated = re.findall(r"([A-Za-z]+(?:-[a-z]+)?) hypothesis rows", tex)
    if not stated:
        problems.append("main.tex states no spelled-out hypothesis row count")
    for s in stated:
        if s.lower() != want:
            problems.append(
                f"main.tex says '{s} hypothesis rows' but the register holds "
                f"{hrows}; it should read '{want.capitalize()}'")

    print(f"peak, 7,000,000 spin : {hero[1]:.4f} at p{100 * hero[0]:.4f}, "
          f"{hero[2]}/{hero[3]}, p={hero[4]:.3g}")
    print(f"clustering at p99.9  : {cl[1]:.4f}, {cl[2]}/{cl[3]}, p={cl[4]:.3g}")
    print(f"rows / verdicted / refuted : {rows} / {verdicted} / {refuted}")
    print(f"measured records     : {recs:,}")
    if problems:
        print()
        for p in problems:
            print("FAIL: " + p)
        return 1
    print("PASS: every number on the figures reproduces from an independent recomputation")
    return 0


if __name__ == "__main__":
    sys.exit(main())
