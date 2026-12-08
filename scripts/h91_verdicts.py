"""H91 verdicts: does the central inversion depend on the order the arms run in.

Thresholds were fixed and pushed before this data existed. This file reads the
raw records with its own parsing and its own median, and reports each
registered part without reference to what the manuscript says. The aggregation
is H77's: an arm's figure for a launch is its median over that launch's epochs
in one direction, and a ratio between two arms is the ratio of the medians of
those figures across launches. The sign test pairs the arms within a launch.

    python3 -I scripts/h91_verdicts.py [--emit]
"""

import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = sorted((ROOT / "results").glob("*_m4_h91_orderprobe.txt"))
CORRECT = ("acqrel", "fenced", "fencedload", "fencedstore")
ARMS = CORRECT + ("unordered",)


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


def read(path):
    direction = {}
    recs = []
    for line in path.open(encoding="utf-8", errors="replace"):
        if line.startswith("bd_dir "):
            f = fields(line)
            direction[(f["launch"], f["epoch"])] = f["dir"]
        elif line.startswith("bd "):
            f = fields(line)
            if "order" in f and "msg_cycles" in f:
                recs.append(f)
    return direction, recs


def per_launch(recs, direction, order, cached, want):
    d = defaultdict(list)
    for f in recs:
        if f["order"] == order and f["cached"] == cached and \
                direction.get((f["launch"], f["epoch"])) == want:
            d[f["launch"]].append(float(f["msg_cycles"]))
    return {l: med(v) for l, v in d.items()}


def ratio_test(recs, direction, top, bottom, cached, want):
    a = per_launch(recs, direction, top, cached, want)
    b = per_launch(recs, direction, bottom, cached, want)
    ls = sorted(set(a) & set(b), key=int)
    wins = sum(1 for l in ls if a[l] > b[l])
    r = med([a[l] for l in ls]) / med([b[l] for l in ls])
    return r, wins, len(ls), sign_p(wins, len(ls)), {l: a[l] / b[l] for l in ls}


def main():
    if not FILES:
        print("FAIL: no results/*_m4_h91_orderprobe.txt found")
        return 1
    path = FILES[-1]
    direction, recs = read(path)
    launches = sorted({f["launch"] for f in recs}, key=int)
    v = {}

    # (a) GUARD
    per = defaultdict(lambda: defaultdict(int))
    for (l, e), dr in direction.items():
        per[l][dr] += 1
    first = {}
    for (l, e), dr in direction.items():
        if e == "0":
            first[l] = dr
    arms = {(f["order"], f["cached"]) for f in recs}
    ok = defaultdict(lambda: [0, 0])
    for f in recs:
        ok[f["order"]][0] += int(f.get("sum_ok") == "1")
        ok[f["order"]][1] += 1
    sums_ok = all(ok[o][0] == ok[o][1] for o in CORRECT)
    balanced = all(per[l]["forward"] == 3 and per[l]["reverse"] == 3 for l in launches)
    rev_first = sum(1 for l in launches if first.get(l) == "reverse")
    guard = (len(launches) == 30 and len(recs) == 1800 and len(arms) == 10
             and balanced and rev_first == 15 and sums_ok)
    v["a"] = (guard, f"{len(launches)} launches, {len(recs)} records, {len(arms)} arms, "
              f"three epochs each way in every launch: {balanced}, reversed half first in "
              f"{rev_first} launches (15 required), correct rings "
              f"{', '.join(f'{o} {ok[o][0]}/{ok[o][1]}' for o in CORRECT)}")

    res = {}
    for want in ("forward", "reverse"):
        res[(want, "0")] = ratio_test(recs, direction, "acqrel", "fencedstore", "0", want)
        res[(want, "1")] = ratio_test(recs, direction, "fencedstore", "acqrel", "1", want)

    print(f"file        : {path.name}")
    print(f"launches    : {len(launches)}")
    print()
    print("THE INVERSION IN EACH ORDER, CYCLES PER MESSAGE")
    print(f"  {'order':<9} {'state':<10} {'comparison':<24} {'ratio':>8} {'wins':>8} {'p':>11}")
    for want in ("forward", "reverse"):
        for c, name, comp in (("0", "contended", "acqrel / fencedstore"),
                              ("1", "resident", "fencedstore / acqrel")):
            r, w, n, p, _ = res[(want, c)]
            print(f"  {want:<9} {name:<10} {comp:<24} {r:>8.4f} {w:>5}/{n:<3} {p:>11.3g}")
    print()

    # (b) the inversion survives the reversed order
    r0, w0, n0, p0, _ = res[("reverse", "0")]
    r1, w1, n1, p1, _ = res[("reverse", "1")]
    v["b"] = (guard and r0 >= 2.0 and w0 >= 27 and r1 >= 2.0 and w1 >= 27,
              f"reversed order: contended {r0:.4f} in {w0} of {n0}, resident {r1:.4f} in "
              f"{w1} of {n1} (thresholds 2.0 and 27 of 30 in each state)")

    # (c) THE DECIDING TEST: how far reversing the order moves each ratio
    q = {c: res[("reverse", c)][0] / res[("forward", c)][0] for c in ("0", "1")}
    inside = all(0.90 <= q[c] <= 1.10 for c in q)
    outside = any(q[c] < 0.80 or q[c] > 1.25 for c in q)
    verdict = ("NO CARRY-OVER AT THIS RESOLUTION" if inside else
               "MATERIAL CARRY-OVER" if outside else "UNDECIDED")
    v["c"] = (inside, f"reverse over forward: contended {q['0']:.4f}, resident {q['1']:.4f}; "
              f"band [0.90, 1.10], material outside [0.80, 1.25]: {verdict}")

    # (d) the per-launch direction of the change, reported, not decisive
    dl = {}
    for c in ("0", "1"):
        fw, rv = res[("forward", c)][4], res[("reverse", c)][4]
        ls = sorted(set(fw) & set(rv), key=int)
        up = sum(1 for l in ls if rv[l] > fw[l])
        dl[c] = (up, len(ls), sign_p(up, len(ls)))
    v["d"] = (True, f"launches whose ratio is larger in the reversed order: contended "
              f"{dl['0'][0]} of {dl['0'][1]} (p={dl['0'][2]:.3g}), resident {dl['1'][0]} of "
              f"{dl['1'][1]} (p={dl['1'][2]:.3g}); reported, not a pass or fail")

    if "--emit" in sys.argv:
        for want in ("forward", "reverse"):
            for c, name in (("0", "contended"), ("1", "resident")):
                r, w, n, p, _ = res[(want, c)]
                print(f"h91_inversion order={want} state={name} ratio={r:.4f} wins={w} n={n} p={p:.3g}")
        for c, name in (("0", "contended"), ("1", "resident")):
            print(f"h91_carryover state={name} reverse_over_forward={q[c]:.4f} "
                  f"launches_up={dl[c][0]} n={dl[c][1]} p={dl[c][2]:.3g}")
        for want in ("forward", "reverse"):
            for c in ("0", "1"):
                for o in ARMS:
                    pl = per_launch(recs, direction, o, c, want)
                    print(f"h91_arm order={want} cached={c} arm={o} msg_cycles={med(list(pl.values())):.3f}")
        return 0

    print("REGISTERED VERDICTS")
    for k in "abc":
        okk, why = v[k]
        print(f"  ({k}) {'SUPPORTED' if okk else 'NOT MET  '}  {why}")
    print(f"  (d) REPORTED   {v['d'][1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
