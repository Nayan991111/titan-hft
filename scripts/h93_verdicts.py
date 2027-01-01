"""H93 verdicts: do the four short sweeps hold when every epoch lasts 200 ms.

The thresholds are in the H93 row of docs/experiments.md and were committed
with this file before any of its data existed. This file reads the raw records
with its own parsing, its own median and its own exact two-sided sign test,
and shares no code with the harness or with the scripts of the earlier sweeps.

The aggregation is H77's: an arm's figure for a launch is its median over that
launch's epochs, a ratio between two arms is the ratio of the medians of those
figures across launches, and the sign test pairs the arms within a launch. The
earlier sweeps printed medians pooled over all epochs, so the pooled ratio is
printed beside it, for comparison only. Square brackets hold a 95 percent
bootstrap interval over launches, 10,000 resamples with a fixed seed.

Every deciding count and ratio is computed twice, with all records and with the
first record of every process left out, and has to meet its bar both times. The
first record of a process differs from its cell's later ones: in the H85 file
it lowers the denominator of the step, and leaving it out takes that step from
2.3397 to 1.5229.

    python3 -I scripts/h93_verdicts.py [path]
    python3 -I scripts/h93_verdicts.py --check-old

With no path it reads the one results file named *_m4_h93_longsweeps.txt.
--check-old runs the same parsing and arithmetic on the committed files of
H81 to H85, H88 and H90 to H92 and fails unless it reproduces the figures the
register and the papers print for them, and every figure and both lines that
the H93 row quotes from them. It needs no H93 data.
"""

import math
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
SWEEPS = {"capfine": 10, "padsweep": 8, "ordsweep": 6, "waitsweep": 8}   # cells
LAUNCHES = 20
EPOCHS = 4
MESSAGES = "30000000"
RECORDS = LAUNCHES * EPOCHS * sum(SWEEPS.values())   # 2560
MIN_MS = 200.0     # H68's corrected check
SIGN = 17          # of 20 launches: H84 (b), H85 (b)
RATIO = 2.0        # H77's magnitude, and H85's bar for the step
BAND = 1.25        # H85 (c) and H88 (c)
GROUP = 0.90       # H90 (b): at or above, the load's ordering is not the lever
APART = 0.50       # H90 (b): at or below, it is
# Part (i). D28's relation between writebacks and cycles as two lines, which say
# nothing about which side is the cause. Both were fitted on 30 December 2026 to
# published records and are fixed here; --check-old fits them again. LINE:
# cycles against writebacks per message over the 24 contended cells of H81 to
# H85 with a correct ring, eight-byte slots and 16 slots or more. EIGHT: the
# same over acqrel's 120 epochs at 8 slots of eight bytes in H84 and H85.
LINE = (-12.3, 215.1)
EIGHT = (19.4, 182.1)
OFF = 0.25         # each old file is predicted from the other four within this
ONE, HALF, NEAR = 0.90, 0.60, (0.45, 0.60)
CLOSE = 15         # of the 17 cells
SHARE = 0.90       # of the epochs at 8 slots
EACH = 0.75        # writebacks per message from which an epoch counts as one hand-over for each message
ACQ, FEN, SEQ = "acqrel", "fencedstore", "seqcst"
WAITS = ("spin", "isb", "yield", "wfe")
# The cases of each sweep in the harness's case order (titan-barrier.rs main),
# as (order, cap, slot_bytes, wait, cached), to check that the records of every
# epoch ran in the order its bd_dir line names.
CASES = {
    "capfine": [(o, c, "8", "isb", "0") for o in (ACQ, FEN) for c in ("2", "4", "8", "16", "1024")],
    "padsweep": [(o, c, b, "isb", "0") for o in (ACQ, FEN) for b in ("8", "128") for c in ("8", "16")],
    "ordsweep": [(o, "1024", "8", "isb", k) for k in ("0", "1") for o in (ACQ, SEQ, FEN)],
    "waitsweep": [(o, "1024", "8", w, "0") for o in (ACQ, FEN) for w in WAITS],
}


# The committed files that --check-old reads, and the sweep each one holds.
OLD = {"H81": ("2026-11-22_m4_h81_viol_consumer.txt", "orders"),
       "H82": ("2026-11-22_m4_h82_waitsweep.txt", "waitsweep"),
       "H83": ("2026-11-22_m4_h83_capsweep.txt", "capsweep"),
       "H84": ("2026-11-22_m4_h84_capfine.txt", "capfine"),
       "H85": ("2026-11-27_m4_h85_padsweep.txt", "padsweep"),
       "H88": ("2026-11-23_m4_h88_waitstalls.txt", "waitsweep"),
       "H90": ("2026-11-25_m4_h90_ordsweep.txt", "ordsweep"),
       "H91": ("2026-12-08_m4_h91_orderprobe.txt", "orders"),
       "H92": ("2026-12-15_m4_h92_longepoch.txt", "orders")}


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


def r4(x):
    """A ratio as printed, four decimal places; every bar is applied to this."""
    return round(x, 4)


def sign_p(k, n):
    if n == 0:
        return 1.0
    k = max(k, n - k)
    return min(1.0, 2.0 * sum(math.comb(n, i) for i in range(k, n + 1)) / float(2 ** n))


def interval(a, b, ls):
    """95 percent bootstrap interval over launches for a ratio of medians.
    Uses random() alone, whose sequence for a seed is the same in every Python."""
    rng, n, out = random.Random(93), len(ls), []
    for _ in range(10000):
        s = [ls[int(rng.random() * n)] for _ in ls]
        out.append(med([a[l] for l in s]) / med([b[l] for l in s]))
    out.sort()
    return out[249], out[9749]


def read(path, sweep=None):
    """Records and directions. Older files carry no sweep= and some no launch=
    or cap=; for those the sweep is given, a launch is a bd_config block, and
    the capacity is the harness's fixed 1024. Every record gets its place in its
    epoch, so that the first record of a process can be told from the rest."""
    recs, direction, block, place = [], {}, 0, defaultdict(int)
    for line in path.open(encoding="utf-8", errors="replace"):
        if line.startswith("bd_config "):
            block += 1
        elif line.startswith("bd_dir "):
            f = fields(line)
            direction[(f.get("sweep", sweep), f["launch"], f["epoch"])] = f["dir"]
        elif line.startswith("bd "):
            f = fields(line)
            if "order" not in f or "msg_cycles" not in f:
                continue
            f.setdefault("sweep", sweep)
            f.setdefault("launch", str(block))
            f.setdefault("cap", "1024")
            f.setdefault("slot_bytes", "8")
            at = (f["sweep"], f["launch"], f["epoch"])
            f["first"] = f["epoch"] == "0" and place[at] == 0
            place[at] += 1
            recs.append(f)
    return recs, direction


class Table:
    """Per-launch medians of one sweep, optionally of one arm order, and
    optionally without the first record of every process or, with drop="epoch",
    without its whole first epoch."""

    def __init__(self, recs, direction, sweep, want=None, drop=False):
        self.v = defaultdict(lambda: defaultdict(list))
        for f in recs:
            if f["sweep"] != sweep or f["cached"] != "0" or (drop and f["first"]) \
                    or (drop == "epoch" and f["epoch"] == "0"):
                continue
            if want and direction.get((sweep, f["launch"], f["epoch"])) != want:
                continue
            cell = (f["order"], f["cap"], f["slot_bytes"], f["wait"])
            for m in ("msg_cycles", "ns_per_msg", "core_ghz", "epoch_ms",
                      "msg_l1d_writeback", "msg_l1d_refill"):
                if m in f:
                    self.v[(cell, m)][f["launch"]].append(float(f[m]))

    def per_launch(self, cell, m):
        return {l: med(x) for l, x in self.v[(cell, m)].items()}

    def pooled(self, cell, m):
        return med([x for xs in self.v[(cell, m)].values() for x in xs])

    def compare(self, top, bottom, m="msg_cycles"):
        """Ratio top over bottom, launches in which top is dearer, launches,
        and the per-launch ratios."""
        a, b = self.per_launch(top, m), self.per_launch(bottom, m)
        ls = sorted(set(a) & set(b), key=int)
        if not ls:
            return None
        r = med([a[l] for l in ls]) / med([b[l] for l in ls])
        return r, sum(1 for l in ls if a[l] > b[l]), len(ls), [a[l] / b[l] for l in ls]


def cell(order, cap="1024", slot="8", wait="isb"):
    return (order, cap, slot, wait)


def straight(points):
    """Least squares line through (x, y) points: intercept and slope."""
    n = len(points)
    mx, my = sum(x for x, _ in points) / n, sum(y for _, y in points) / n
    b = sum((x - mx) * (y - my) for x, y in points) / sum((x - mx) ** 2 for x, _ in points)
    return my - b * mx, b


def off(line, x, y):
    """How far y lies from the line at x, as a fraction of the line."""
    return y / (line[0] + line[1] * x) - 1


def corr(points):
    """Pearson's r of (x, y) points."""
    n = len(points)
    mx, my = sum(x for x, _ in points) / n, sum(y for _, y in points) / n
    return (sum((x - mx) * (y - my) for x, y in points)
            / math.sqrt(sum((x - mx) ** 2 for x, _ in points) * sum((y - my) ** 2 for _, y in points)))


def printed(tab):
    """Figures that the register and the papers already print for four old files."""
    want = []
    t = tab("H84")
    for cap, a, f, cheaper in (("2", 153.838, 165.898, 20), ("4", 91.997, 86.072, 6),
                               ("8", 63.972, 76.105, 13), ("16", 173.725, 71.194, 0),
                               ("1024", 219.433, 85.340, 0)):
        want.append((f"H84 capacity {cap} acqrel", t.pooled(cell(ACQ, cap), "msg_cycles"), a, 3))
        want.append((f"H84 capacity {cap} fencedstore", t.pooled(cell(FEN, cap), "msg_cycles"), f, 3))
        c = t.compare(cell(ACQ, cap), cell(FEN, cap))
        want.append((f"H84 capacity {cap} acqrel cheaper in", c[2] - c[1], cheaper, 0))
    t = tab("H85")
    for slot, ratio, dearer, reach in (("8", 2.0902, 18, 12), ("128", 1.0057, 15, 0)):
        hi, lo = cell(ACQ, "16", slot), cell(ACQ, "8", slot)
        want.append((f"H85 step, slot {slot}, pooled",
                     t.pooled(hi, "msg_cycles") / t.pooled(lo, "msg_cycles"), ratio, 4))
        c = t.compare(hi, lo)
        want.append((f"H85 step, slot {slot}, dearer at 16 in", c[1], dearer, 0))
        want.append((f"H85 step, slot {slot}, at or above 2.0 in",
                     sum(1 for x in c[3] if x >= RATIO), reach, 0))
    t = tab("H90")
    want.append(("H90 seqcst over acqrel, pooled",
                 t.pooled(cell(SEQ), "msg_cycles") / t.pooled(cell(ACQ), "msg_cycles"), 0.9873, 4))
    want.append(("H90 fencedstore over acqrel, pooled",
                 t.pooled(cell(FEN), "msg_cycles") / t.pooled(cell(ACQ), "msg_cycles"), 0.4369, 4))
    c = t.compare(cell(SEQ), cell(ACQ))
    want.append(("H90 seqcst cheaper in", c[2] - c[1], 16, 0))
    want.append(("H90 launches", c[2], 30, 0))
    t = tab("H88")
    for w, ratio in (("spin", 0.4161), ("isb", 0.3849), ("yield", 0.3945), ("wfe", 0.4532)):
        want.append((f"H88 fencedstore over acqrel, {w}, pooled",
                     t.pooled(cell(FEN, wait=w), "msg_cycles")
                     / t.pooled(cell(ACQ, wait=w), "msg_cycles"), ratio, 4))
    return want


def two_kinds(epochs):
    """The two kinds of epoch, at or above EACH writebacks per message and below: the
    number of each and their medians. Nothing is concluded about the clock from them."""
    out = []
    for name, full in ((f"at or above {EACH} writebacks", True), ("below", False)):
        part = [f for f in epochs if (float(f["msg_l1d_writeback"]) >= EACH) == full]
        mid = lambda m: med([float(f[m]) for f in part])
        out.append(f"{name} {len(part)} epochs" + ("" if not part else
                   f", medians {mid('msg_cycles'):.1f} cycles, {mid('epoch_ms'):.1f} ms, {mid('core_ghz'):.3f} GHz, "
                   f"{med([100 * float(f['invol_switches']) / float(f['epoch_ms']) for f in part]):.2f} "
                   "involuntary switches per 100 ms"))
    return "; ".join(out)


def quoted(old, tab):
    """Every figure that the H93 row quotes from the old records, in the row's order."""
    v = lambda fs, m: [float(f[m]) for f in fs]
    wb = lambda f: float(f["msg_l1d_writeback"])
    recs = lambda *hs: [f for h in hs for f in old[h][0]]
    four, c2 = recs("H84", "H85", "H88", "H90"), (cell(ACQ, "2"), cell(FEN, "2"))
    few = min(v([f for f in four if f["cached"] == "0"], "msg_cycles"))
    fast = max(v(four, "core_ghz"))
    want = [("the longest epoch of the four files, ms", max(v(four, "epoch_ms")), 132.723, 3),
            ("H91, acqrel over fencedstore, reversed", tab("H91", "reverse").compare(cell(ACQ), cell(FEN))[0], 2.4537, 4),
            ("the same, forward", tab("H91", "forward").compare(cell(ACQ), cell(FEN))[0], 2.5683, 4),
            ("H84, 2 slots, cycles", tab("H84").compare(*c2)[0], 0.8968, 4),
            ("H84, 2 slots, nanoseconds", tab("H84").compare(*c2, "ns_per_msg")[0], 0.9125, 4)]
    for name, drop, exp in (("all records", False, 2.3397), ("first record left out", True, 1.5229)):
        want.append((f"H85 step, slot 8, {name}",
                     tab("H85", None, drop).compare(cell(ACQ, "16"), cell(ACQ, "8"))[0], exp, 4))
    _, dear, n, _ = tab("H84", None, True).compare(*c2, "ns_per_msg")
    want += [("H84, 2 slots, launches with acqrel cheaper in nanoseconds, first record left out", n - dear, 16, 0),
             ("the fewest cycles of a contended epoch in the four files", few, 36.663, 3),
             ("their fastest clock, GHz", fast, 4.421, 3),
             ("thirty million such messages at that clock, ms", int(MESSAGES) * few / fast / 1e6, 248.8, 1)]

    # The two kinds of epoch at 8 slots, and the clocks of the two arms in long epochs.
    eight = [f for f in recs("H84", "H85") if f["cached"] == "0"
             and (f["order"], f["cap"], f["slot_bytes"]) == (ACQ, "8", "8")]
    one, less = [f for f in eight if wb(f) >= EACH], [f for f in eight if wb(f) < EACH]
    t1, t2 = v(one, "epoch_ms"), v(less, "epoch_ms")
    long = {o: [f for f in recs("H92") if f["cached"] == "0" and f["order"] == o] for o in (ACQ, FEN)}
    want += [("acqrel's epochs at 8 slots", len(eight), 120, 0),
             ("of them at or above 0.75 writebacks", len(one), 26, 0), ("their median cycles", med(v(one, "msg_cycles")), 186.5, 1),
             ("of them below 0.75", len(less), 94, 0), ("their median cycles", med(v(less, "msg_cycles")), 61.6, 1),
             ("shortest of the 26, ms", min(t1), 75.2, 1), ("longest of the 26, ms", max(t1), 94.9, 1),
             ("shortest of the 94, ms", min(t2), 19.4, 1), ("longest of the 94, ms", max(t2), 78.2, 1),
             ("median clock of the 26, GHz", med(v(one, "core_ghz")), 4.178, 3),
             ("median clock of the 94, GHz", med(v(less, "core_ghz")), 3.867, 3),
             ("H92, shortest contended epoch of the two arms, s", min(v(long[ACQ] + long[FEN], "epoch_ms")) / 1000, 3.877, 3),
             ("H92, contended, median clock of acqrel, GHz", med(v(long[ACQ], "core_ghz")), 4.149, 3),
             ("the same of fencedstore", med(v(long[FEN], "core_ghz")), 4.330, 3)]

    # Part (i): the private copies of H81, the two lines, and what each can test.
    for o, exp in ((ACQ, 0.0012), (FEN, 0.0020)):
        want.append((f"H81, private copies, writebacks per message, {o}",
                     med([wb(f) for f in recs("H81") if f["cached"] == "1" and f["order"] == o]), exp, 4))
    cells, small = {}, {}
    for h in ("H81", "H82", "H83", "H84", "H85"):
        t = tab(h)
        for c in sorted({c for c, _ in t.v}):
            if c[0] != "unordered" and c[2] == "8":
                (cells if int(c[1]) >= 16 else small)[(h,) + c] = tuple(
                    med(list(t.per_launch(c, m).values())) for m in ("msg_l1d_writeback", "msg_cycles"))
    worst = 0
    for h in {k[0] for k in cells}:
        line = straight([p for k, p in cells.items() if k[0] != h])
        worst = max([worst] + [100 * abs(off(line, *p)) for k, p in cells.items() if k[0] == h])
    a, b = straight(list(cells.values()))
    pts = [(wb(f), float(f["msg_cycles"])) for f in eight]
    c, d = straight(pts)
    under, over = [p for p in cells.values() if p[0] < HALF], [p for p in cells.values() if p[0] > EACH]
    top = [p for p in cells.values() if p[0] > ONE]
    mid = lambda ps, i: sum(p[i] for p in ps) / len(ps)
    two = [100 * off(LINE, *p) for k, p in small.items() if k[2] == "2"]
    want += [("old cells behind the first line", len(cells), 24, 0),
             ("first line, intercept", a, LINE[0], 1), ("first line, slope", b, LINE[1], 1),
             ("worst percent when each file is predicted from the other four", worst, 24.9, 1),
             ("second line, intercept", c, EIGHT[0], 1), ("second line, slope", d, EIGHT[1], 1),
             ("old epochs within 25 percent of it", sum(abs(off(EIGHT, *p)) <= OFF for p in pts), 119, 0),
             ("cells with 2 slots, nearest to the first line, percent above", min(two), 47, 0),
             ("cells with 2 slots, farthest, percent above", max(two), 76, 0),
             ("old cells with 2, 4 or 8 slots", len(small), 10, 0),
             ("of them more than 25 percent above the first line", sum(off(LINE, *p) > OFF for p in small.values()), 10, 0),
             ("of the 24, below 0.60 writebacks", len(under), 12, 0), ("of the 24, above 0.75", len(over), 12, 0),
             ("slope between the means of the two groups", (mid(over, 1) - mid(under, 1)) / (mid(over, 0) - mid(under, 0)), 218.5, 1),
             ("of the 24, above 0.90", len(top), 10, 0), ("slope among them", straight(top)[1], -21.3, 1),
             ("r among them", corr(top), -0.01, 2),
             ("fewest writebacks of an old epoch at 8 slots", min(w for w, _ in pts), 0.125, 3),
             ("most", max(w for w, _ in pts), 0.980, 3)]
    return [("row: " + n, *rest) for n, *rest in want]


def check_old():
    """The same code on the files whose figures are already printed."""
    old = {h: read(RES / name, sweep) for h, (name, sweep) in OLD.items()}
    tab = lambda h, way=None, drop=False: Table(*old[h], OLD[h][1], way, drop)
    first, second = printed(tab), quoted(old, tab)
    want, bad = first + second, 0
    for name, got, exp, places in want:
        ok = round(got, places) == round(exp, places)
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {name}: {got:.{places}f} (printed {exp})")
    print(f"{len(want) - bad} of {len(want)} figures reproduced from the earlier files: {len(first)} already "
          f"printed and {len(second)} that the H93 row quotes")
    return 1 if bad else 0


def copied(recs):
    """Pairs of launches that share three or more identical records. One shared
    record can be chance; a launch copied under another number shares them all."""
    holders, shared = defaultdict(set), defaultdict(int)
    for f in recs:
        holders[tuple(sorted((k, x) for k, x in f.items() if k not in ("launch", "first")))].add(f["launch"])
    for who in holders.values():
        for a in who:
            for b in who:
                shared[(a, b)] += a < b
    return sum(1 for c in shared.values() if c >= 3)


def guard(recs, direction, tabs):
    """Part (a). Returns what is wrong, in words; nothing wrong is an empty list."""
    problems = []
    if len(recs) != RECORDS:
        problems.append(f"{len(recs)} records, {RECORDS} required")
    seen = defaultdict(int)
    for f in recs:
        seen[(f["sweep"], f["launch"])] += 1
    for s, cells in SWEEPS.items():
        full = sum(1 for (sw, _), n in seen.items() if sw == s and n == cells * EPOCHS)
        if full != LAUNCHES:
            problems.append(f"{s} has {full} complete launches, {LAUNCHES} required")
    wrong = sum(1 for f in recs if f.get("sum_ok") != "1")
    if wrong:
        problems.append(f"{wrong} records with a wrong sum")
    other = sum(1 for f in recs if f.get("messages") != MESSAGES)
    if other:
        problems.append(f"{other} records with another message count than {MESSAGES}")
    foot = sum(1 for f in recs if int(f.get("slot_footprint", "-1")) != int(f["cap"]) * int(f["slot_bytes"]))
    if foot:
        problems.append(f"{foot} records whose footprint is not capacity times slot size")
    clock = 0
    for f in recs:
        ns, ms, cy, g = (float(f.get(m, "0")) for m in ("ns_per_msg", "epoch_ms", "msg_cycles", "core_ghz"))
        clock += not (min(ns, ms, cy, g) > 0 and abs(ns * int(f["messages"]) / 1e6 / ms - 1) < 0.001
                      and abs(cy / ns / g - 1) < 0.005)
    if clock:
        problems.append(f"{clock} records whose time, cycles and clock do not agree with each other")
    halves, begins = defaultdict(int), defaultdict(int)
    for (s, _, e), way in direction.items():
        halves[(s, way)] += 1
        begins[(s, way)] += e == "0"
    for s in SWEEPS:
        for way in ("forward", "reverse"):
            if halves[(s, way)] != LAUNCHES * EPOCHS // 2:
                problems.append(f"{s} has {halves[(s, way)]} epochs in {way} order, "
                                f"{LAUNCHES * EPOCHS // 2} required")
            if begins[(s, way)] != LAUNCHES // 2:
                problems.append(f"{s} has {begins[(s, way)]} launches that begin in {way} order, "
                                f"{LAUNCHES // 2} required")
    ran = defaultdict(list)
    for f in recs:
        ran[(f["sweep"], f["launch"], f["epoch"])].append(
            (f["order"], f["cap"], f["slot_bytes"], f["wait"], f["cached"]))
    misplaced = 0
    for (s, l, e), got in ran.items():
        cases, k = CASES.get(s, []), int(e)
        back = direction.get((s, l, e)) == "reverse"
        m = len(cases)
        want = [cases[((m - 1 - i if back else i) + k * 3) % m] for i in range(m)] if m else None
        misplaced += got != want
    if misplaced:
        problems.append(f"{misplaced} epochs whose records did not run in the order their bd_dir line names")
    copies = copied(recs)
    if copies:
        problems.append(f"{copies} pairs of launches share three or more identical records")
    for s in SWEEPS:
        t = tabs[s, None]
        for c in sorted({c for c, _ in t.v}):
            for m in ("msg_l1d_writeback", "msg_l1d_refill"):
                if not t.v[(c, m)] or t.pooled(c, m) <= 0:
                    problems.append(f"{s} {c} has no {m}")
    return problems


def pair(tabs, s, top, bottom):
    """Everything about one comparison: the whole run, then each arm order."""
    t = tabs[s, None]
    r, dear, n, per = t.compare(top, bottom)
    rn, dear_ns, _, per_ns = t.compare(top, bottom, "ns_per_msg")
    fwd, rev = (tabs[s, way].compare(top, bottom) for way in ("forward", "reverse"))
    g = [med(list(t.per_launch(c, "core_ghz").values())) for c in (top, bottom)]
    x, y = t.per_launch(top, "msg_cycles"), t.per_launch(bottom, "msg_cycles")
    lo, hi = interval(x, y, sorted(set(x) & set(y), key=int))
    return {"r": r4(r), "dear": dear, "cheap": sum(1 for q in per if q < 1), "n": n, "per": per,
            "rn": r4(rn), "dear_ns": dear_ns, "cheap_ns": sum(1 for q in per_ns if q < 1),
            "f": r4(fwd[0]), "b": r4(rev[0]), "lo": lo, "hi": hi, "clock": max(g) / min(g),
            "f_cheap": sum(1 for q in fwd[3] if q < 1), "b_cheap": sum(1 for q in rev[3] if q < 1),
            "inv": r4(1 / r), "pooled": t.pooled(top, "msg_cycles") / t.pooled(bottom, "msg_cycles")}


# Every comparison the verdicts use: its sweep, the cell on top, the cell below.
PAIRS = {f"cap{c}": ("capfine", cell(ACQ, c), cell(FEN, c)) for c in ("2", "4", "8", "16", "1024")}
PAIRS.update({f"step{b}": ("padsweep", cell(ACQ, "16", b), cell(ACQ, "8", b)) for b in ("8", "128")})
PAIRS.update(load=("ordsweep", cell(SEQ), cell(ACQ)), store=("ordsweep", cell(ACQ), cell(FEN)))
PAIRS.update({w: ("waitsweep", cell(ACQ, wait=w), cell(FEN, wait=w)) for w in WAITS})


def judge(tabs):
    """The five deciding parts on one set of tables. Every ratio is rounded to
    the four places it is printed with before it meets its bar."""
    p = {k: pair(tabs, *x) for k, x in PAIRS.items()}
    ok, text = {}, {}

    q = p["cap2"]
    ok["c"] = min(q["cheap"], q["cheap_ns"], q["f_cheap"], q["b_cheap"]) >= SIGN
    text["c"] = (f"2 slots, acqrel over fencedstore {q['r']:.4f} [{q['lo']:.4f}, {q['hi']:.4f}], cheaper in "
                 f"{q['cheap']} of {q['n']} launches in cycles, {q['cheap_ns']} in nanoseconds ({q['rn']:.4f}), "
                 f"{q['f_cheap']} in the forward order alone ({q['f']:.4f}), {q['b_cheap']} in the reversed "
                 f"order alone ({q['b']:.4f})")

    a, b = p["step8"], p["step128"]
    inside = sum(1 for x in b["per"] if r4(1 / BAND) <= r4(x) <= BAND)
    ok["d1"], ok["d2"], ok["d3"] = a["dear"] >= SIGN, a["r"] >= RATIO, inside >= SIGN
    ok["d"] = ok["d1"] and ok["d2"] and ok["d3"]
    text["d"] = (f"16 slots over 8, acqrel: eight-byte slots {a['r']:.4f} [{a['lo']:.4f}, {a['hi']:.4f}], dearer in "
                 f"{a['dear']} of {a['n']}; 128-byte slots {b['r']:.4f}, inside {BAND} in {inside} of {b['n']}")

    a, b = p["cap16"], p["cap1024"]
    ok["e1"], ok["e2"] = a["dear"] >= SIGN, b["dear"] >= SIGN and b["r"] >= RATIO
    ok["e"] = ok["e1"] and ok["e2"]
    text["e"] = (f"acqrel over fencedstore, 16 slots {a['r']:.4f}, dearer in {a['dear']} of {a['n']}; 1024 slots "
                 f"{b['r']:.4f} [{b['lo']:.4f}, {b['hi']:.4f}], dearer in {b['dear']} of {b['n']}")

    a, b = p["load"], p["store"]
    ok["load"] = "same" if a["r"] >= GROUP else "lever" if a["r"] <= APART else "graded"
    ok["store"] = b["inv"] <= APART and b["dear"] >= SIGN
    ok["f"] = ok["load"] == "same" and ok["store"]
    text["f"] = (f"seqcst over acqrel {a['r']:.4f} [{a['lo']:.4f}, {a['hi']:.4f}], dearer in {a['dear']} of {a['n']}, "
                 f"forward {a['f']:.4f}, reversed {a['b']:.4f}; fencedstore over acqrel {b['inv']:.4f}, cheaper in "
                 f"{b['dear']} of {b['n']}")

    fit = r4(max(p["spin"]["r"], p["isb"]["r"]) / min(p["spin"]["r"], p["isb"]["r"]))
    ok["waits"] = [w for w in WAITS if p[w]["dear"] >= SIGN]
    ok["fit"] = fit <= BAND
    ok["g"] = len(ok["waits"]) == len(WAITS) and ok["fit"]
    text["g"] = ("fencedstore over acqrel, cheaper in: " + ", ".join(
        f"{w} {p[w]['inv']:.4f} in {p[w]['dear']} of {p[w]['n']}" for w in WAITS)
        + f"; spin against isb {fit:.4f}")
    return ok, text, p


def account(tabs):
    """Part (i) on one set of tables: what the writebacks of the consumer, the
    times its own cursor line leaves its cache, say about the cost."""
    hand = lambda s, c: tabs[s, None].per_launch(c, "msg_l1d_writeback")
    ok, text = {}, {}
    n = {(o, c): sum(1 for w in hand("capfine", cell(o, c)).values() if (w >= ONE if o == ACQ else w <= HALF))
         for o in (ACQ, FEN) for c in ("16", "1024")}
    ok["i1"] = min(n.values()) >= SIGN
    text["i1"] = (f"acqrel at or above {ONE:.2f} at 16 slots in {n[ACQ, '16']}, at 1024 in {n[ACQ, '1024']}; "
                  f"fencedstore at or below {HALF:.2f} at 16 in {n[FEN, '16']}, at 1024 in {n[FEN, '1024']} launches")
    two = {o: sum(1 for w in hand("capfine", cell(o, "2")).values() if NEAR[0] <= w <= NEAR[1]) for o in (ACQ, FEN)}
    ok["i2"] = min(two.values()) >= SIGN
    text["i2"] = f"2 slots, between {NEAR[0]} and {NEAR[1]:.2f}: acqrel in {two[ACQ]}, fencedstore in {two[FEN]} launches"
    far = {}
    for s in SWEEPS:
        t = tabs[s, None]
        for c in {c[:4] for c in CASES[s] if c[4] == "0" and int(c[1]) >= 16 and c[2] == "8"}:
            far[(s,) + c] = off(LINE, *(med(list(t.per_launch(c, m).values())) for m in
                                        ("msg_l1d_writeback", "msg_cycles")))
    order = sorted(far, key=lambda k: (-abs(far[k]), k))
    out = [k for k in order if abs(far[k]) > OFF]
    ok["i3"] = len(far) - len(out) >= CLOSE
    text["i3"] = (f"{len(far) - len(out)} of {len(far)} cells within {100 * OFF:.0f} percent of {LINE[0]} + {LINE[1]} x "
                  "writebacks; " + ("outside" if out else "farthest") + ": "
                  + ", ".join(f"{' '.join(k)} {100 * far[k]:+.1f} percent" for k in (out or order[:1])))
    ep, each = {}, {}
    for s, o in (("capfine", ACQ), ("padsweep", ACQ), ("capfine", FEN), ("padsweep", FEN)):
        t, c = tabs[s, None], cell(o, "8")
        ep[s, o] = [p for l in t.v[(c, "msg_cycles")]
                    for p in zip(t.v[(c, "msg_l1d_writeback")][l], t.v[(c, "msg_cycles")][l])]
        each[s, o] = f"{sum(w >= EACH for w, _ in ep[s, o])} of {len(ep[s, o])}"
    both = ep["capfine", ACQ] + ep["padsweep", ACQ]
    near = sum(1 for p in both if abs(off(EIGHT, *p)) <= OFF)
    ok["i4"] = near >= SHARE * len(both)
    text["i4"] = (f"8 slots, {near} of acqrel's {len(both)} epochs within {100 * OFF:.0f} percent of {EIGHT[0]} + "
                  f"{EIGHT[1]} x writebacks; epochs at or above {EACH} writebacks: acqrel "
                  f"{each['capfine', ACQ]} and {each['padsweep', ACQ]}, fencedstore {each['capfine', FEN]} and "
                  f"{each['padsweep', FEN]}; their writebacks run from {min(w for w, _ in both):.3f} to "
                  f"{max(w for w, _ in both):.3f}")
    ok["i"] = all(ok.values())
    return ok, text


def follows(k, x, y):
    """The consequence the row fixes, from the two ways of computing. x has all
    records, y leaves the first record of every process out."""
    if k == "c":
        return ("the two-slot sentence stays, with this run's figures" if x["c"] and y["c"] else
                "the two-slot sentence is withdrawn")
    if k == "d":
        if not (x["d1"] and y["d1"]):
            return "the step and the statement about padding are withdrawn"
        size = ("the step stands at 2.0 or more" if x["d2"] and y["d2"] else
                "the step stands in direction and the papers print the smaller of the two factors, say that the "
                "2.0 registered in H85 was not reached, and stop calling the step sharp")
        return size + ("; padding nearly removes it" if x["d3"] and y["d3"] else
                       "; the statement about padding is withdrawn")
    if k == "e":
        return ("16 slots " + ("stand" if x["e1"] and y["e1"] else "are withdrawn") + "; 1024 slots "
                + ("agree with the headline" if x["e2"] and y["e2"] else
                   "disagree with the headline, and the papers print both"))
    if k == "f":
        load = {"same": "the ordering of the load is not what the comparison is about",
                "lever": "the ordering of the load accounts for the difference",
                "graded": "cost is graded with ordering strength"}
        a = load[x["load"]] if x["load"] == y["load"] else "the two ways of computing disagree about the load, and no statement about it is made"
        return a + ("" if x["store"] and y["store"] else "; the fenced store misses its bar, and the papers print the ratio found")
    both = [w for w in WAITS if w in x["waits"] and w in y["waits"]]
    a = "all four waits show it" if len(both) == len(WAITS) else "the papers name the waits that show it: " + (", ".join(both) or "none")
    return a + ("" if x["fit"] and y["fit"] else "; the size depends on the wait, and the papers say so")


def main():
    args = sys.argv[1:]
    if "--check-old" in args:
        return check_old()
    if args:
        path = Path(args[0])
    else:
        found = sorted(RES.glob("*_m4_h93_longsweeps.txt"))
        if len(found) != 1:
            print(f"expected one *_m4_h93_longsweeps.txt, found {len(found)}")
            return 2
        path = found[0]
    recs, direction = read(path)
    print(f"file     : {path.name}")
    print(f"records  : {len(recs)}")
    sets = {}
    for drop in (False, True):
        sets[drop] = {(s, way): Table(recs, direction, s, way, drop)
                      for s in SWEEPS for way in (None, "forward", "reverse")}
    keys = []

    # (a) guard
    problems = guard(recs, direction, sets[False])
    if any(not sets[drop][s, way].v[(c[:4], "msg_cycles")] for drop in sets for s in SWEEPS
           for way in (None, "forward", "reverse") for c in CASES[s] if c[4] == "0"):
        print("a compared cell is missing; no verdict")
        for x in problems:
            print("  " + x)
        return 2

    print("\nCONTENDED CELLS: per-launch medians, then their median across launches")
    print(f"  {'sweep':<10}{'arm':<13}{'cap':>5}{'slot':>5}  {'wait':<6}{'cycles':>9}{'ns':>8}"
          f"{'GHz':>7}{'wrbk':>8}{'refill':>8}{'shortest ms':>13}")
    short = {}
    for s in SWEEPS:
        t = sets[False][s, None]
        short[s] = 0
        for c in sorted((c[:4] for c in CASES[s] if c[4] == "0"), key=lambda c: (c[0], int(c[2]), int(c[1]), c[3])):
            q = {m: med(list(t.per_launch(c, m).values())) for m in
                 ("msg_cycles", "ns_per_msg", "core_ghz", "msg_l1d_writeback", "msg_l1d_refill")}
            ms = [x for xs in t.v[(c, "epoch_ms")].values() for x in xs]
            short[s] += sum(1 for x in ms if x < MIN_MS)
            print(f"  {s:<10}{c[0]:<13}{c[1]:>5}{c[2]:>5}  {c[3]:<6}{q['msg_cycles']:>9.3f}"
                  f"{q['ns_per_msg']:>8.3f}{q['core_ghz']:>7.3f}{q['msg_l1d_writeback']:>8.4f}"
                  f"{q['msg_l1d_refill']:>8.4f}{min(ms):>13.3f}")
            keys.append(f"h93_cell sweep={s} order={c[0]} cap={c[1]} slot_bytes={c[2]} wait={c[3]} "
                        f"msg_cycles={q['msg_cycles']:.3f} pooled_cycles={t.pooled(c, 'msg_cycles'):.3f} "
                        f"ns_per_msg={q['ns_per_msg']:.3f} core_ghz={q['core_ghz']:.3f} "
                        f"writeback={q['msg_l1d_writeback']:.4f} refill={q['msg_l1d_refill']:.4f} "
                        f"shortest_ms={min(ms):.3f}")

    # (c) to (g), twice: with all records, and with the first record of every process left out
    x, xt, xp = judge(sets[False])
    y, yt, yp = judge(sets[True])
    for name, p in (("kept", xp), ("left_out", yp)):
        for label, q in p.items():
            keys.append(f"h93_pair compare={label} first_records={name} ratio={q['r']:.4f} ci95_low={q['lo']:.4f} "
                        f"ci95_high={q['hi']:.4f} top_dearer={q['dear']} top_cheaper={q['cheap']} n={q['n']} "
                        f"p={sign_p(q['dear'], q['n']):.3g} ns_ratio={q['rn']:.4f} ns_top_dearer={q['dear_ns']} "
                        f"ns_top_cheaper={q['cheap_ns']} forward_ratio={q['f']:.4f} forward_top_cheaper={q['f_cheap']} "
                        f"reverse_ratio={q['b']:.4f} reverse_top_cheaper={q['b_cheap']} "
                        f"clock_ratio={q['clock']:.4f} pooled_ratio={q['pooled']:.4f}")

    print("\nREGISTERED VERDICTS")

    def tell(k, tag, *lines):
        print(f"  ({k}) {tag}")
        for line in lines:
            print(f"      {line}")
        keys.append(f"h93_verdict part={k} result={tag.lower().replace(' ', '_')}")

    tell("a", "REFUTED" if problems else "SUPPORTED", *(problems or [
        f"{len(recs)} records, {LAUNCHES} launches of each sweep, half of the epochs in each arm order, the reversed "
        "half first in half of the launches, every record in its place, no launch copied, every sum correct"]))
    tell("b", "SUPPORTED" if not any(short.values()) else "REFUTED",
         "contended epochs below 200 ms: " + ", ".join(f"{s} {short[s]}" for s in SWEEPS))
    needs = {"c": "capfine", "d": "padsweep", "e": "capfine", "f": "ordsweep", "g": "waitsweep"}
    late = {(s, None): Table(recs, direction, s, None, "epoch") for s in SWEEPS}
    u, ut = account(sets[False])
    z, zt = account(sets[True])
    for k, s in needs.items():
        used = not problems and not short[s]
        tell(k, ("SUPPORTED" if x[k] and y[k] else "REFUTED") if used else "NOT USED",
             "all records     : " + xt[k], "first left out  : " + yt[k],
             "what follows    : " + (follows(k, x, y) if used else "nothing; (a) or (b) failed for this sweep"))
    small = []
    for c in ("4", "8"):
        a, b = xp[f"cap{c}"], yp[f"cap{c}"]
        clear = any(min(a[w], b[w]) >= SIGN for w in ("dear", "cheap"))
        small.append(f"{c} slots {a['r']:.4f} and {b['r']:.4f}, acqrel dearer in {a['dear']} and {b['dear']} of {a['n']}"
                     + ("" if clear else ", no sign claimed"))
    kinds = [f"acqrel at {label}, its two kinds of epoch: " + two_kinds(
        [f for f in recs if f["sweep"] in sweeps and f["cached"] == "0"
         and (f["order"], f["cap"], f["slot_bytes"], f["wait"]) == cell(ACQ, cap)])
        for label, cap, sweeps in (("8 slots", "8", ("capfine", "padsweep")),
                                   ("1024 slots", "1024", ("capfine", "ordsweep", "waitsweep")))]
    tell("h", "REPORTED", "; ".join(small),
         "1024 slots with isb, acqrel over fencedstore, in three sweeps: capfine "
         f"{xp['cap1024']['r']:.4f}, ordsweep {xp['store']['r']:.4f}, waitsweep {xp['isb']['r']:.4f}",
         "clock ratio of each compared pair: " + ", ".join(f"{k} {q['clock']:.4f}" for k, q in xp.items()),
         "the same ratios with the first epoch of every launch left out: " + ", ".join(
             f"{k} {r4(late[s, None].compare(top, low)[0]):.4f}" for k, (s, top, low) in PAIRS.items()), *kinds)
    used = not problems and not any(short.values())
    held = u["i"] and z["i"]
    tell("i", ("SUPPORTED" if held else "REFUTED") if used else "NOT USED",
         *(f"{q} {'holds' if u[q] and z[q] else 'fails'}: {ut[q]}" + ("" if zt[q] == ut[q] else f" | first left out: {zt[q]}")
           for q in ("i1", "i2", "i3", "i4")),
         "what follows    : " + ("nothing; (a) or (b) failed" if not used else
                                 "the second line is stated as a relation that predicted new epochs over the range of "
                                 "writebacks that (i4) prints, the first line's "
                                 "cells as having stayed at its two levels, its slope as not tested, neither as a cause, "
                                 "and for 8 slots the share of epochs with a hand-over for each message stands "
                                 "beside the factor of (d)"
                                 if held else
                                 "the line stays an exploratory note on the old files, which names what failed: "
                                 + ", ".join(q for q in ("i1", "i2", "i3", "i4") if not (u[q] and z[q]))))
    print("\nDERIVED KEYS")
    print("\n".join(keys))
    return 0


if __name__ == "__main__":
    sys.exit(main())
