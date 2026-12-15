"""H92 verdicts: does the reversal hold when every epoch lasts at least 200 ms.

Thresholds were fixed and pushed before this data existed. This file reads the
raw records with its own parsing and its own median, and reports each
registered part without reference to what the manuscript says. The aggregation
is H77's: an arm's figure for a launch is its median over that launch's
epochs, and a ratio between two arms is the ratio of the medians of those
figures across launches. The sign test pairs the arms within a launch. Shares
are medians of per-launch ratios, as the manuscript defines them.

    python3 -I scripts/h92_verdicts.py [path] [--emit]

--emit appends the same values as machine-readable h92_ lines to the file.
The registered run printed its verdicts as prose only, and the record-lines
gate requires every results file to carry its hypothesis's derived keys, so
the keys were appended in the commit after the data, computed from the
unchanged records. D98.

With no path it reads the one results file named *_m4_h92_longepoch.txt.
Given a path it reads that file instead, which is how it was checked against
H77 before the run: on results/2026-11-21_m4_h77_cycles.txt it must print
2.5766, 2.7008, 30 of 30 twice, a five-arm spread of 1.1922, and the shares.
"""

import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORRECT = ("acqrel", "fenced", "fencedload", "fencedstore")
ARMS = CORRECT + ("unordered",)
STATES = (("0", "contended"), ("1", "resident"))
MIN_MS = 200.0          # H68's corrected check: every epoch above 200 ms
RATIO = 2.0             # H77's magnitude threshold, unchanged
SIGN = 21               # H77's sign threshold, unchanged, of 30 launches
SPREAD = 1.15           # H77's frequency-spread threshold, unchanged
SHARE = 0.70            # H69's share threshold, unchanged


def fields(line):
    f = {}
    for tok in line.split():
        if "=" in tok:
            k, _, v = tok.partition("=")
            f[k] = v
    return f


def med(xs):
    xs = sorted(xs)
    h = len(xs) // 2
    return xs[h] if len(xs) % 2 else (xs[h - 1] + xs[h]) / 2.0


def sign_p(k, n):
    if n == 0:
        return 1.0
    k = max(k, n - k)
    tail = sum(math.comb(n, i) for i in range(k, n + 1))
    return min(1.0, 2.0 * tail / float(2 ** n))


def main():
    args = [a for a in sys.argv[1:] if a != "--emit"]
    emit = "--emit" in sys.argv[1:]
    E = []
    if args:
        path = Path(args[0])
    else:
        found = sorted((ROOT / "results").glob("*_m4_h92_longepoch.txt"))
        if len(found) != 1:
            print(f"expected one *_m4_h92_longepoch.txt, found {len(found)}")
            return 2
        path = found[0]
    recs = [fields(l) for l in path.open(encoding="utf-8", errors="replace")
            if l.startswith("bd ")]
    recs = [r for r in recs if "order" in r and "msg_cycles" in r]
    cyc = defaultdict(list)     # (launch, cached, order) -> per-epoch cycles
    ns = defaultdict(list)
    ghz = defaultdict(list)     # (cached, order) -> per-epoch GHz, pooled
    ms = defaultdict(list)      # (cached, order) -> per-epoch ms
    bad_sum = defaultdict(int)
    for r in recs:
        k = (r["launch"], r["cached"], r["order"])
        cyc[k].append(float(r["msg_cycles"]))
        ns[k].append(float(r["ns_per_msg"]))
        ghz[(r["cached"], r["order"])].append(float(r["core_ghz"]))
        ms[(r["cached"], r["order"])].append(float(r["epoch_ms"]))
        if r["order"] in CORRECT and r.get("sum_ok") != "1":
            bad_sum[r["order"]] += 1
    launches = sorted({r["launch"] for r in recs}, key=int)
    n = len(launches)
    v = {}
    print(f"file     : {path.name}")
    print(f"launches : {n}")
    print(f"records  : {len(recs)}")

    # (a) guard
    unordered_ok = sum(1 for r in recs if r["order"] == "unordered" and r.get("sum_ok") == "1")
    unordered_n = sum(1 for r in recs if r["order"] == "unordered")
    v["a"] = (n == 30 and len(recs) == 900 and not bad_sum,
              f"{n} launches, {len(recs)} records (30 and 900 required), correct rings failing "
              f"their sum: {sum(bad_sum.values())}; unordered passes {unordered_ok} of {unordered_n}")

    # (b) manipulation check: every epoch of every arm at or above 200 ms
    print("\nEPOCH DURATION, ms: min, median, max")
    short = 0
    for c, name in STATES:
        for o in ARMS:
            xs = ms[(c, o)]
            if not xs:
                continue
            short += sum(1 for x in xs if x < MIN_MS)
            print(f"  {name:9s} {o:12s} {min(xs):9.1f} {med(xs):9.1f} {max(xs):9.1f}")
    compared_short = sum(1 for c, _ in STATES for o in ("acqrel", "fencedstore")
                         for x in ms[(c, o)] if x < MIN_MS)
    E.append(f"h92_epochs min_ms={min(float(x) for c, _ in STATES for o in ARMS for x in ms[(c, o)]):.3f} "
             f"below_200ms={short} compared_below_200ms={compared_short} n={len(recs)}")
    v["b"] = (short == 0,
              f"epochs below {MIN_MS:.0f} ms: {short} of {len(recs)}, of which "
              f"{compared_short} in the compared arms")

    def pair(c, hi, lo):
        a = [med(cyc[(L, c, hi)]) for L in launches]
        b = [med(cyc[(L, c, lo)]) for L in launches]
        r = med(a) / med(b)
        w = sum(1 for x, y in zip(a, b) if x > y)
        an = [med(ns[(L, c, hi)]) for L in launches]
        bn = [med(ns[(L, c, lo)]) for L in launches]
        rn = med(an) / med(bn)
        wn = sum(1 for x, y in zip(an, bn) if x > y)
        return r, w, sign_p(w, n), rn, wn

    # (c) the deciding test, resident
    r1, w1, p1, rn1, wn1 = pair("1", "fencedstore", "acqrel")
    E.append(f"h92_ratio state=resident dearer=fencedstore cheaper=acqrel ratio={r1:.4f} "
             f"wins={w1} n={n} p={p1:.3g} ns_ratio={rn1:.4f} ns_wins={wn1}")
    if not v["b"][0]:
        out = ("NOT A TEST OF LONG EPOCHS: (b) failed, so this run cannot say whether the "
               "resident result holds when every epoch lasts at least 200 ms")
    elif r1 >= RATIO and w1 >= SIGN:
        out = "HOLDS: the resident result holds with every epoch above 200 ms"
    elif r1 >= 1.0 and w1 >= SIGN:
        out = ("DIRECTION HOLDS, MAGNITUDE SHRINKS: the paper must report this ratio beside "
               "2.7008 and limit the magnitude to ten-million-message epochs")
    else:
        out = ("DOES NOT HOLD: the resident half depends on short epochs, and the abstract, "
               "title and conclusion must be narrowed")
    v["c"] = (r1 >= RATIO and w1 >= SIGN,
              f"resident fencedstore over acqrel {r1:.4f} (threshold {RATIO}), dearer in {w1} of {n} "
              f"(threshold {SIGN}), p={p1:.3g}; in nanoseconds {rn1:.4f}, {wn1} of {n}. {out}")

    # (d) contended replication
    r0, w0, p0, rn0, wn0 = pair("0", "acqrel", "fencedstore")
    E.append(f"h92_ratio state=contended dearer=acqrel cheaper=fencedstore ratio={r0:.4f} "
             f"wins={w0} n={n} p={p0:.3g} ns_ratio={rn0:.4f} ns_wins={wn0}")
    v["d"] = (r0 >= RATIO and w0 >= SIGN,
              f"contended acqrel over fencedstore {r0:.4f} (threshold {RATIO}), dearer in {w0} of {n} "
              f"(threshold {SIGN}), p={p0:.3g}; in nanoseconds {rn0:.4f}, {wn0} of {n}")

    # (e) reported: clock spread across the five arms, and the compared pair's clock ratio
    print("\nCORE CLOCK, pooled median GHz")
    worst = 0.0
    for c, name in STATES:
        g = {o: med(ghz[(c, o)]) for o in ARMS if ghz[(c, o)]}
        lo, hi = min(g.values()), max(g.values())
        worst = max(worst, hi / lo)
        pr = max(g["acqrel"], g["fencedstore"]) / min(g["acqrel"], g["fencedstore"])
        E.append(f"h92_freq state={name} spread={hi / lo:.4f} compared_pair={pr:.4f} "
                 + " ".join(f"{o}_ghz={g[o]:.3f}" for o in ARMS if o in g))
        print(f"  {name:9s} " + "  ".join(f"{o} {g[o]:.3f}" for o in ARMS if o in g)
              + f"   five-arm spread {hi / lo:.4f}, compared pair {pr:.4f}")
    v["e"] = (worst <= SPREAD, f"worst five-arm frequency spread {worst:.4f} (H77's threshold {SPREAD}); "
              "reported, not decisive")

    # (f) reported: store-side and load-side shares, contended, medians of per-launch ratios
    S, Lo = [], []
    for L in launches:
        m = {o: med(cyc[(L, "0", o)]) for o in CORRECT}
        d = m["acqrel"] - m["fenced"]
        S.append((m["acqrel"] - m["fencedstore"]) / d)
        Lo.append((m["acqrel"] - m["fencedload"]) / d)
    E.append(f"h92_share side=store share={med(S):.4f} at_or_above_0.70={sum(1 for x in S if x >= SHARE)} n={n}")
    E.append(f"h92_share side=load share={med(Lo):.4f} at_or_above_0.70={sum(1 for x in Lo if x >= SHARE)} n={n}")
    v["f"] = (True, f"contended store-side share {med(S):.4f}, at or above {SHARE} in "
              f"{sum(1 for s in S if s >= SHARE)} of {n}; load-side share {med(Lo):.4f}, at or "
              f"above {SHARE} in {sum(1 for s in Lo if s >= SHARE)} of {n}; reported, not decisive")

    for c, name in STATES:
        for o in ARMS:
            E.append(f"h92_arm state={name} arm={o} "
                     f"msg_cycles={med([med(cyc[(L, c, o)]) for L in launches]):.3f}")
    print("\nREGISTERED VERDICTS")
    for k in "abcdef":
        ok, text = v[k]
        tag = "REPORTED " if k in "ef" else ("SUPPORTED" if ok else "REFUTED  ")
        print(f"  ({k}) {tag}  {text}")
    if emit:
        text = path.read_text(encoding="utf-8")
        if "\nh92_ratio " in text:
            print("derived keys already present; nothing appended")
            return 1
        with path.open("a", encoding="utf-8") as fh:
            fh.write("\nDERIVED KEYS, appended on 2026-12-15 by scripts/h92_verdicts.py --emit in the\n"
                     "commit after the data, from the unchanged records above. The registered run\n"
                     "printed its verdicts as prose only; these lines carry the same values. D98.\n\n")
            fh.write("\n".join(E) + "\n")
        print(f"appended {len(E)} derived key lines to {path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
