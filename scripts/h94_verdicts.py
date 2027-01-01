"""H94 verdicts: does the run-length result hold when its records are kept.

The thresholds are in the H94 row of docs/experiments.md and were committed
with this file before any of its data existed. H67's results file holds medians
and no per-epoch records, so its figures cannot be recomputed; this run keeps
every record. An arm's figure for a launch is its second epoch (epoch 1), the
epoch the papers quote from H67, a ratio is the ratio of the medians of those
figures across launches, rounded to four decimal places before it meets a bar,
and the sign test pairs the arms within a launch. The median over the three
epochs is printed beside every figure, for comparison, and so is the 200,000
message figure by the count that ran before it, because a short launch may still
feel the one before. Every test uses the contended cells (cached=0) with
128-byte padding and an isb wait.

    python3 -I scripts/h94_verdicts.py [path]

With no path it reads the one results file named *_m4_h94_runlength.txt.
"""

import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COUNTS = ("200000", "1000000", "5000000", "10000000")
LAUNCHES = 20
EPOCHS = 3
CELLS = 13
RECORDS = LAUNCHES * EPOCHS * CELLS * len(COUNTS)   # 3120
SIGN = 17
CLOCK = 2.0
ORDERS = ("acqrel", "seqcst", "fenced")
# The cases of titan-stream.rs in its own order, as (order, pad, cached, wait);
# epoch e starts five cases further on for every epoch before it.
CASES = [(o, b, k, "isb") for o in ORDERS for b in ("128", "64") for k in ("1", "0")] + [("acqrel", "128", "1", "wfe")]
STRIDE = 5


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
    return min(1.0, 2.0 * sum(math.comb(n, i) for i in range(k, n + 1)) / float(2 ** n))


def main():
    if len(sys.argv) > 1:
        path = Path(sys.argv[1])
    else:
        found = sorted((ROOT / "results").glob("*_m4_h94_runlength.txt"))
        if len(found) != 1:
            print(f"expected one *_m4_h94_runlength.txt, found {len(found)}")
            return 2
        path = found[0]
    lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
    recs = [fields(l) for l in lines if l.startswith("st ")]
    recs = [f for f in recs if "order" in f and "msg_cycles" in f]
    before, last = {}, "none"       # launch at 200,000 messages -> the count that ran before it
    for f in (fields(l) for l in lines if l.startswith("st_config ")):
        if f["messages"] == COUNTS[0]:
            before[f["launch"]] = last
        last = f["messages"]
    val = defaultdict(lambda: defaultdict(dict))    # (count, order, cached, metric) -> launch -> epoch -> value
    byepoch = defaultdict(list)                     # (count, order, epoch) -> cycles, contended
    complete = defaultdict(int)
    for f in recs:
        complete[(f["messages"], f["launch"])] += 1
        if f["pad"] != "128" or f["wait"] != "isb":
            continue
        for m in ("msg_cycles", "ns_per_msg", "core_ghz"):
            val[(f["messages"], f["order"], f["cached"], m)][f["launch"]][f["epoch"]] = float(f[m])
        if f["cached"] == "0":
            byepoch[(f["messages"], f["order"], f["epoch"])].append(float(f["msg_cycles"]))
    keys, v = [], {}

    def launch(n, o, m, cached="0"):
        return {l: x["1"] for l, x in val[(n, o, cached, m)].items() if "1" in x}

    def launch3(n, o, m, cached="0"):
        return {l: med(list(x.values())) for l, x in val[(n, o, cached, m)].items()}

    def mid(n, o, m, cached="0"):
        return med(list(launch(n, o, m, cached).values()))

    def mid3(n, o, m, cached="0"):
        return med(list(launch3(n, o, m, cached).values()))

    # (a) guard. The program aborts on a wrong sum, so a complete launch is a correct one.
    problems = []
    if len(recs) != RECORDS:
        problems.append(f"{len(recs)} records, {RECORDS} required")
    for n in COUNTS:
        full = sum(1 for (c, _), k in complete.items() if c == n and k == EPOCHS * CELLS)
        if full != LAUNCHES:
            problems.append(f"{n} messages: {full} complete launches, {LAUNCHES} required")
    ran = defaultdict(list)
    for f in recs:
        ran[(f["messages"], f["launch"], f["epoch"])].append((f["order"], f["pad"], f["cached"], f["wait"]))
    clock = 0
    for f in recs:
        ns, cy, g = (float(f.get(m, "0")) for m in ("ns_per_msg", "msg_cycles", "core_ghz"))
        clock += not (min(ns, cy, g) > 0 and abs(cy / ns / g - 1) < 0.005)
    if clock:
        problems.append(f"{clock} records whose time, cycles and clock do not agree with each other")
    misplaced = sum(got != [CASES[(i + int(e) * STRIDE) % CELLS] for i in range(CELLS)]
                    for (_, _, e), got in ran.items())
    if misplaced:
        problems.append(f"{misplaced} epochs whose records did not run in the program's order")
    holders, shared = defaultdict(set), defaultdict(int)
    for f in recs:
        holders[tuple(sorted((k, x) for k, x in f.items() if k != "launch"))].add(f["launch"])
    for who in holders.values():
        for a in who:
            for b in who:
                shared[(a, b)] += a < b
    copies = sum(1 for c in shared.values() if c >= 3)
    if copies:
        problems.append(f"{copies} pairs of launches share three or more identical records")
    v["a"] = (not problems, "; ".join(problems) if problems else
              f"{len(recs)} records, {LAUNCHES} launches at each of {len(COUNTS)} counts, every record in its "
              "place, no launch copied")
    print(f"file     : {path.name}")
    print(f"records  : {len(recs)}")
    if any(not val[(n, o, "0", "msg_cycles")] for n in COUNTS for o in ORDERS):
        print("a compared cell is missing; no verdict")
        return 2

    print("\nCONTENDED, 128-byte padding: each launch's epoch 1, then the median across launches")
    print(f"  {'messages':>9}  {'order':<8}{'cycles':>9}{'ns':>9}{'GHz':>7}{'median3':>9}   cycles by epoch 0, 1, 2")
    for n in COUNTS:
        for o in ORDERS:
            c, ns, g = (mid(n, o, m) for m in ("msg_cycles", "ns_per_msg", "core_ghz"))
            e = [med(byepoch[(n, o, str(i))]) for i in range(EPOCHS)]
            c3 = mid3(n, o, "msg_cycles")
            print(f"  {n:>9}  {o:<8}{c:>9.2f}{ns:>9.3f}{g:>7.3f}{c3:>9.2f}   " + "  ".join(f"{x:.2f}" for x in e))
            r = mid(n, o, "msg_cycles", "1") if val[(n, o, "1", "msg_cycles")] else float("nan")
            keys.append(f"h94_cell messages={n} order={o} cached=0 pad=128 msg_cycles={c:.3f} "
                        f"ns_per_msg={ns:.3f} core_ghz={g:.3f} epoch0={e[0]:.3f} epoch1={e[1]:.3f} "
                        f"epoch2={e[2]:.3f} median3_cycles={c3:.3f} private_copy_cycles={r:.3f}")

    def cheapest(n, best):
        a = launch(n, best, "msg_cycles")
        out = []
        for o in ORDERS:
            if o == best:
                continue
            b = launch(n, o, "msg_cycles")
            ls = sorted(set(a) & set(b), key=int)
            w = sum(1 for l in ls if a[l] < b[l])
            r = med([b[l] for l in ls]) / med([a[l] for l in ls])
            keys.append(f"h94_pair messages={n} cheaper={best} dearer={o} ratio={r:.4f} wins={w} "
                        f"n={len(ls)} p={sign_p(w, len(ls)):.3g}")
            out.append((o, r, w, len(ls)))
        return all(w >= SIGN for _, _, w, _ in out), "; ".join(
            f"{o} costs {r:.4f} times as much, dearer in {w} of {k} (p={sign_p(w, k):.3g})"
            for o, r, w, k in out)

    ok, text = cheapest("200000", "acqrel")
    v["b"] = (ok, "at 200,000 messages, against acqrel: " + text)
    ok, text = cheapest("10000000", "fenced")
    v["c"] = (ok, "at 10,000,000 messages, against fenced: " + text)
    lo, hi = mid("200000", "acqrel", "core_ghz"), mid("10000000", "acqrel", "core_ghz")
    v["d"] = (round(hi / lo, 4) >= CLOCK, f"acqrel's core clock is {lo:.3f} GHz at 200,000 messages and "
              f"{hi:.3f} at 10,000,000, a factor of {hi / lo:.4f} against a bar of {CLOCK}")
    keys.append(f"h94_clock short_ghz={lo:.3f} long_ghz={hi:.3f} ratio={hi / lo:.4f}")
    v["e"] = (True, "acqrel over fenced at 200,000, 1,000,000, 5,000,000 and 10,000,000 messages: "
              + ", ".join(f"{mid(n, 'acqrel', 'msg_cycles') / mid(n, 'fenced', 'msg_cycles'):.4f}" for n in COUNTS))

    print("\n200,000 MESSAGES BY THE COUNT THAT RAN BEFORE: epoch 1, median across those launches")
    for b in ("none",) + COUNTS[1:]:
        ls = [l for l, x in before.items() if x == b]
        if ls:
            m = {o: med([launch(COUNTS[0], o, "msg_cycles")[l] for l in ls]) for o in ORDERS}
            print(f"  after {b:>9}: {len(ls):>2} launches, " + ", ".join(f"{o} {m[o]:.2f}" for o in ORDERS))
            keys.append(f"h94_before previous={b} launches={len(ls)} " + " ".join(f"{o}={m[o]:.3f}" for o in ORDERS))

    print("\nREGISTERED VERDICTS")
    for k in "abcde":
        ok, text = v[k]
        if k == "e":
            tag = "REPORTED   "
        elif k in "bcd" and not v["a"][0]:
            tag = "NOT USED   "
        else:
            tag = "SUPPORTED  " if ok else "REFUTED    "
        print(f"  ({k}) {tag}{text}")
        keys.append(f"h94_verdict part={k} result={tag.strip().lower().replace(' ', '_')}")
    print("\nDERIVED KEYS")
    print("\n".join(keys))
    return 0


if __name__ == "__main__":
    sys.exit(main())
