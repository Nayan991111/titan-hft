<p align="center">
  <img src="docs/figures/fig-headline.svg" alt="The headline result, one dot per independent launch. With every core reading the other's cursor on every message, a store-release costs 2.5766 times as many cycles per message as dmb ish and a plain store; with each core keeping a private copy of the other's cursor, the barrier costs 2.7008 times as many as the store-release. 30 of 30 launches each way, exact sign test p = 1.86e-09. Fanless Apple M4, 10,000,000 messages per epoch." width="100%">
</p>

<h1 align="center">Titan</h1>

<p align="center">
  <b>When a Barrier Is Cheaper Than a Release Store: Inter-Core Message Passing on an Apple M4</b><br>
  A cycle-level measurement study in Rust. Both replications behind the headline were registered on GitHub before they ran,<br>
  and a script refuses the paper if a decimal number in it cannot be traced to a committed file.
</p>

<p align="center">
  <a href="docs/paper/short.pdf"><img src="https://img.shields.io/badge/paper-PDF%2C%204%20pages-1f6feb" alt="Paper: PDF, 4 pages"></a>
  <a href="https://doi.org/10.5281/zenodo.24490480"><img src="https://img.shields.io/badge/software-10.5281%2Fzenodo.24490480-1f6feb" alt="Software DOI 10.5281/zenodo.24490480"></a>
  <a href="https://github.com/Nayan991111/titan-hft/actions/workflows/ci.yml"><img src="https://github.com/Nayan991111/titan-hft/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="docs/experiments.md"><img src="https://img.shields.io/badge/predictions-registered-2a78d6" alt="Registered predictions"></a>
  <img src="https://img.shields.io/badge/Apple%20M4-macOS%20arm64-555" alt="Platform: Apple M4, macOS arm64">
  <img src="https://img.shields.io/badge/Rust-1.92-b7410e" alt="Rust 1.92">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0ca30c" alt="License: MIT"></a>
</p>

<p align="center">
  <a href="#the-result">Result</a> &nbsp;·&nbsp;
  <a href="#what-else-holds-and-where-it-stops">Limits</a> &nbsp;·&nbsp;
  <a href="#reproduce-it">Reproduce</a> &nbsp;·&nbsp;
  <a href="#check-the-paper-against-its-data">Checks</a> &nbsp;·&nbsp;
  <a href="#papers">Papers</a> &nbsp;·&nbsp;
  <a href="#cite">Cite</a> &nbsp;·&nbsp;
  <a href="docs/experiments.md">Predictions</a> &nbsp;·&nbsp;
  <a href="docs/defects.md">Defects</a>
</p>

## The result

Two cores pass messages through a single-producer single-consumer ring. After
each message a core advances its position counter, its *cursor*, and that
store must be ordered after its slot access, or the other core can read a
message before it is written or overwrite one before it is read. ARMv8 offers
two common ways to order it. The two arms compared here differ only in how the
cursor is published:

| arm | publishes its cursor with | in the Rust source |
|---|---|---|
| acquire-release | a store-release, `stlr` or `stlur` | a `Release` store |
| fenced store | a full barrier then a plain store, `dmb ish` ; `str` | `fence(SeqCst)` then a `Relaxed` store |

Both arms read the other core's cursor with an acquire load. The instructions
are read from a committed disassembly of the ring's resident entry points,
not assumed. The barrier orders more, so
the release is usually expected to cost less. On a fanless Apple M4 which one
costs less depends on how the cursor line is shared:

| sharing regime | the cheaper arm | replication 1: 10,000,000 messages per epoch | replication 2: 200,000,000, every epoch at least 200 ms |
|---|---|---|---|
| **contended:** each core reads the other's cursor on every message | fenced store | **2.5766x**, 30 of 30 launches | **2.5048x**, 30 of 30 launches |
| **resident:** each core keeps a private copy of the other's cursor | acquire-release | **2.7008x**, 30 of 30 launches | **2.6665x**, 30 of 30 launches |

Cycles per message on the consuming core, from its performance counters. Each
launch runs all five arms for 3 epochs and is one paired comparison; the ratio
divides each arm's median over the 30 launches. Every row is an exact
two-sided sign test over launches at p = 1.86e-9; launches run in sequence on
one machine, so that is read as a count of agreement, not a calibrated
probability. Both replications were registered, thresholds and analysis
pushed, before they ran, by GitHub's own push record. The second exists because the first ran
its resident epochs for at most 64 ms, below the 200 ms this project had
found the clock needs to settle; it lengthened every epoch twentyfold and
changed nothing else in the protocol. Sources:
[`2026-11-21_m4_h77_cycles.txt`](results/2026-11-21_m4_h77_cycles.txt),
recomputed by [`scripts/h77_verdicts.py`](scripts/h77_verdicts.py), and
[`2026-12-15_m4_h92_longepoch.txt`](results/2026-12-15_m4_h92_longepoch.txt),
recomputed by [`scripts/h92_verdicts.py`](scripts/h92_verdicts.py).

### What else holds, and where it stops

* **Not the clock.** Between the two compared arms the core clock differs by a
  factor of 1.0086 contended and 1.0611 resident in the first replication, and
  1.0436 and 1.0857 in the second. In nanoseconds the ratios are 2.5238 and
  2.5174 ([`2026-11-20_m4_barrier_raw.txt`](results/2026-11-20_m4_barrier_raw.txt))
  and 2.6170 and 2.4675 in the second. The first replication's registered
  check that all five arms run within a factor of 1.15 failed, at 1.1922,
  from the unordered arm's short epochs; with every epoch above 200 ms it
  passes, at 1.0973.
* **It is the store.** Fencing only the publishing store reproduces the
  contended saving: its share of the saving from fencing both sides is 1.0702,
  meeting the 0.70 bound fixed before the run in 30 of 30 launches. The load
  side's share is 0.2797, meeting it in 0 of 30
  ([`2026-11-17_m4_barrier.txt`](results/2026-11-17_m4_barrier.txt), a run
  whose per-epoch records were not kept). The second replication's records
  give 1.0402, 30 of 30, and 0.3281, 0 of 30.
* **The ordering, capacity and padding sweeps below ran 2,000,000 messages per epoch**, so their epochs were
  shorter than 200 ms: their directions are measured, but not at the epoch
  lengths the clock needs to settle.
* **Not the acquire.** Contended, at 2,000,000 messages, strengthening the load from
  `ldapr` to `ldar` gives a ratio of 0.9873, cheaper in only 16 of 30 launches
  (p = 0.8555), while changing the store gives 0.4369
  ([`2026-11-25_m4_h90_ordsweep.txt`](results/2026-11-25_m4_h90_ordsweep.txt)).
* **It changes sign again at 2 slots.** In the contended regime the
  store-release is faster with a 2-slot ring in 20 of 20 launches and slower at
  16 and 1024 slots in 20 of 20; at 4 and 8 neither arm is reliably faster
  ([`2026-11-22_m4_h84_capfine.txt`](results/2026-11-22_m4_h84_capfine.txt)).
* **The step between 8 and 16 slots tracks the bytes, not the slot count.**
  Padding each slot to 128 bytes keeps the slot count and how far the producer
  can run ahead, and the step nearly disappears: a factor of 1.0057, reaching
  the 2.0 fixed before the run in 0 of 20 launches. Unpadded it is 2.0902,
  slower in 18 of 20 (p = 4.0e-4). Padding also changes how many lines each
  message touches, so the footprint predicts the step without being shown to
  cause it. The registered prediction said the opposite and failed ([`2026-11-27_m4_h85_padsweep.txt`](results/2026-11-27_m4_h85_padsweep.txt)).
* **Run length can reverse the advice.** In a separate program on the same
  ring library, `titan-stream`, at 200,000 messages per epoch the contended
  store-release costs 21.930 cycles per message and is the cheapest
  of three orderings; at 10,000,000 it costs 221.990 and the arm with barriers
  on both sides, at 99.185, is the cheapest. The core ran at 1.085 GHz in the
  short run and 4.315 GHz in the long one
  ([`2026-11-16_m4_runlength.txt`](results/2026-11-16_m4_runlength.txt)).
* **Model-checked in both directions.** Under the Arm model in herd7 7.58 both
  arms forbid the consumer reading a stale message and forbid the producer
  overwriting a slot the consumer has not finished reading; a control without
  the producer's acquire, and without the branch that the ring's full check
  places before the slot write, allows the second ([`litmus/`](litmus)). That is the
  model, not a proof about the compiled code. The unordered reference arm never
  passes its checksum, 0 of 180 measured passes, so it is a reference and not
  a lower bound.
* **The cause is not identified.** Three explanations remain open, each with
  a separating experiment planned: the release store may hold back later work
  until the contended line is owned; the acquire load may pull the line from
  its writer earlier; or the arms may let the producer run ahead by different
  amounts.
* **One machine.** A MacBook Air M4, macOS 27.2 and 27.2.1, `rustc` 1.92.0. Fig.
  2 of the paper, the first shares and the run-length result come from 27.2;
  everything else ran on 27.2.1 except the ordering-strength sweep, which did
  not record its build.
  A study of one part can show that an effect exists there and bound its size;
  it cannot show how common it is. A run on a non-Apple ARMv8 core is planned
  and will be reported whatever its outcome.

## Reproduce it

An Apple silicon Mac with Rust 1.92 or later. The counters need root. Quit
`powermetrics`, Instruments and Docker first, and run on wall power;
[`scripts/preflight.sh`](scripts/preflight.sh) refuses to start unless all four
hold, and prints the toolchain, the load average and the Low Power Mode
setting to copy into the results header (D102 to D104).

```sh
git clone https://github.com/Nayan991111/titan-hft && cd titan-hft
cargo build --release
cargo test --release -- --test-threads=1      # 102 tests, including hostile input

# One launch of the headline: five rings, contended and resident,
# 3 epochs of 10,000,000 messages, cycles per message per arm.
sudo ./target/release/titan-barrier 10000000 3 pmu

# The protocol: 30 independent launches. Raw records go under artifacts/.
scripts/reproduce_paper_artifacts.sh --full --pmu

# Recompute both replications' verdicts from the committed records.
python3 -I scripts/h77_verdicts.py
python3 -I scripts/h92_verdicts.py

# One launch of the second replication: 200,000,000 messages per epoch,
# about 100 seconds; 30 launches took 52 minutes on wall power.
sudo ./target/release/titan-barrier 200000000 3 pmu
```

One launch is one comparison, not the result. The result is the count over
30 launches, and the launch, not the epoch, is the unit, because epochs inside
one process share a code layout and an allocator state.

## Check the paper against its data

```sh
for g in scripts/check_*.py; do python3 -I "$g" || break; done
```

Eleven checks refuse a manuscript that disagrees with its own files: a decimal
number that no results file contains and that is not declared as derived or
cited, a figure that a fresh regeneration from committed data would draw
differently, a count in the text that the register it counts contradicts, an
instruction named in the paper that the committed disassembly of the ring's
resident entry points does not contain. Each
was confirmed to fail on a deliberately broken input before it was trusted, and
each names the entry in the register of 105 defects that motivated it. They
are run by hand before each push; no hook or CI job enforces that. CI runs the
build, the tests, the benches and the audit.
[`docs/gates.md`](docs/gates.md) documents them for adoption without the rest
of this project.

## Papers

**Four-page paper.** *When a Barrier Is Cheaper Than a Release Store: Inter-Core Message Passing on an Apple M4.*
**[Read the PDF](docs/paper/short.pdf).** Source
[`docs/paper/short.tex`](docs/paper/short.tex), with its bibliography prebuilt
in `short.bbl`. The PDF is built on the measuring machine, and a check fails
when `short.tex`, `short.bbl` or its figure has changed since the PDF was
built. Its preprint DOI is added here once the deposit is
published.

**Sixteen-page manuscript.** *When a Full Barrier Beats a Store-Release, and When It Does Not: A Pre-Registered Measurement Study on a Fanless Apple M4, and Eight Pre-Registered Thresholds That Did Not Test Their Claims.*
Source [`docs/paper/main.tex`](docs/paper/main.tex), built by
`bash docs/paper/build.sh`. It reports the same measurements at length and
adds a second contribution about method. Eight of the thresholds
registered for this study were precise, checkable, honoured exactly as
written, and not tests of the claims they were written for. **Pre-registration
fixes a threshold; it does not aim one.** It was written before the four-page
paper and has not yet received that paper's text corrections (D93 to D103),
nor the second replication;
where the two differ, the four-page paper is current.

## Cite

```bibtex
@misc{pandit2026barrier,
  author       = {Pandit, Nayan},
  title        = {When a Barrier Is Cheaper Than a Release Store:
                  Inter-Core Message Passing on an Apple {M4}},
  year         = {2026},
  howpublished = {\url{https://github.com/Nayan991111/titan-hft/blob/main/docs/paper/short.pdf}},
  note         = {Preprint}
}

@software{pandit2026titan,
  author  = {Pandit, Nayan},
  title   = {Titan: cycle-level measurement of memory ordering and
             inter-core message passing on Apple {M4}},
  year    = {2026},
  doi     = {10.5281/zenodo.24490480},
  url     = {https://github.com/Nayan991111/titan-hft}
}
```

The software DOI resolves to the latest release; each release also has its
own. Release v1.2.1 is
[10.5281/zenodo.25472352](https://doi.org/10.5281/zenodo.25472352). [`CITATION.cff`](CITATION.cff) drives GitHub's *Cite this repository*
button.

## How the study was run

Each prediction is written as a row with its thresholds and its failure
branch in [`docs/experiments.md`](docs/experiments.md), and every verdict,
refutations included, is recorded against the row that made it. Of the 98 rows,
83 were committed while still unrun. The first 15 (H1 to H13, with H1b and H3b)
entered the register with their verdicts, so nothing shows that they came
first. H93 and H94 have not run yet; for 68 of the other 81, GitHub's push
record shows the row before its data file
([`docs/registration-times.tsv`](docs/registration-times.tsv)). For 13 (H71,
H72, H79 to H84, H86 to H90) row and data reached GitHub in one push, and for
H71, H79, H82, H88 and H89 that first copy already held the verdict; there the
order rests on commit dates, which the author's machine sets. The reversal
itself was found in an exploratory run. Its two replications, H77 and H92,
began at least 16 and 7 minutes after their rows had reached GitHub, by the
push record and the times their results files state.
Errors found in the work are kept in [`docs/defects.md`](docs/defects.md)
rather than silently corrected.

> **Two protocols live in this repository and the difference matters.** The
> headline result, and every hypothesis from H56 onward, use the final
> protocol: the independent process launch is the unit of observation, with a
> paired sign test across launches; 30 launches for the headline and 20 for the
> capacity, padding and run-length sweeps. Nineteen earlier rows in
> [`docs/experiments.md`](docs/experiments.md) are tagged `PRELIMINARY
> PROTOCOL:` because they predate that change and come from 3 to 10 epochs
> inside a single process, some of them on battery. Those rows are kept rather
> than deleted, are excluded from the manuscript, and should be read as
> estimates with understated uncertainty. Each results file states its own launch count and power state: from 17
> November the harness captures the power state at both ends of the run, and
> earlier files carry only the author's note of it in their headers, where one
> was made.

<p align="center">
  <img src="docs/figures/fig-method.svg" alt="Methodology flow. Register thresholds, arms and the failure branch; commit them before any data exists; measure capacity and read the rate off the envelope; run thirty independent launches of three epochs each taking the median within each launch; apply an exact two-sided paired sign test across launches. The verdict is supported, refuted, or untestable when the instrument excluded the run." width="100%">
</p>

| Concern | Approach |
|---|---|
| Timer resolution | `CNTFRQ_EL0` reports 1 GHz but the counter advances in 41 and 42 unit steps (24 MHz grain). It is used for spans only; costs come from PMU cycle counts over batches. |
| PMU access | Apple's private `kperf` and `kperfdata` frameworks, loaded at run time; events resolved by name from the machine's own event database; counter reads serialised with `dmb ish; isb` and bracketing batches, never single events. Validated against a known dependency chain (within 0.04 to 0.46%). |
| Thread placement | macOS has no hard affinity on Apple silicon (`THREAD_AFFINITY_POLICY` returns `KERN_NOT_SUPPORTED`). Threads are steered with QoS classes; involuntary context switches are counted per epoch. |
| Memory | Hot data sits in page-aligned, pre-faulted, `mlock`ed 16 KiB pages. A counting global allocator checks that measured regions allocate nothing. |
| Correctness of what is timed | Differential tests against a reference book after every message; mutation checks (removing backward-shift deletion, off-by-one in wrap-around or binary search, dropping empty levels) make the tests fail; the `full` and `direct` stages must emit identical orders or the run aborts. |
| Bias control | Stage order rotates between epochs; thresholds are written down before a run, and [How the study was run](#how-the-study-was-run) says for which rows an outside record shows it; failed predictions stay in the log with their verdicts. |
| Statistics | Every hypothesis from H56 onward is decided by an **exact two-sided sign test across independent launches**, which assumes only that launches are exchangeable and makes no distributional assumption about latency; the count of agreeing launches is reported with each result, so a reader can apply whatever correction they prefer. No family-wise correction is applied across the register, and a marginal row should be read as one test among many. The earlier `PRELIMINARY PROTOCOL:` rows, which compare epochs inside one process rather than launches, use per-epoch medians, bootstrap 95% CI, two-sided Mann-Whitney U (exact when there are no ties) and Cliff's delta ([`scripts/analyze.py`](scripts/analyze.py), standard library only). |

<p align="center">
  <img src="docs/figures/hypotheses.svg" alt="Grid of the registered hypotheses with their status: supported, refuted or not supported, inconclusive, pending." width="100%">
</p>

## Also measured in this repository

The ring was first built as the hand-off inside a market-data pipeline and
measured on a public NASDAQ BX trading day. Those measurements, and a study of
arrival schedules that grew out of them, are kept here with their own
registered predictions and results files.

<details>
<summary><b>Arrival schedules: when messages arrive matters more than how they bunch</b></summary>

<p align="center">
  <img src="docs/figures/fig-abstract.svg" alt="Graphical abstract. At one fixed mean rate, a random Poisson arrival schedule costs 3.44 times the per-message latency of a perfectly periodic one at the 98.12th percentile, with 30 of 30 independent launches agreeing. Clustering on top of that randomness costs 1.17 times at p99.9, with 26 of 30 agreeing. Capacity is measured first and the rate read off it. One Apple M4 performance core." width="100%">
</p>

At a fixed mean rate, a **random** arrival schedule costs up to **3.44 times**
the per-message latency of a perfectly **periodic** one, while **clustering**
on top of that randomness costs between nothing and 17 percent. The cost is
largest in the body of the distribution, not the tail, and both operating
points agree it has gone by p99.9.

<p align="center">
  <img src="docs/figures/fig-randomness.svg" alt="Latency ratio of a random Poisson arrival schedule over a perfectly periodic one at the same mean rate, plotted against percentile, for two mean rates and three wait strategies. At 7,000,000 messages per second the ratio peaks at 3.44 times at the 98.12th percentile with 30 of 30 launches agreeing; at 5,000,000 it peaks at 2.78 times at the 99.55th percentile. Both curves return to 1.0 by p99.9." width="100%">
</p>

This was **predicted before it was measured**. H70 found the effect after the
fact, which is the weakest standing a result can have. H72 stated it as a
number in advance, at a rate chosen by measurement rather than guesswork, and
its row was committed before its data; both reached GitHub in one push, so that
order rests on commit dates. All three parts of
the prediction held at all three wait strategies, and the effect came in larger
than predicted.

| | peak ratio | at percentile | launches agreeing | p |
|---|---|---|---|---|
| spin | **3.4436** | p98.12 | 30 of 30 | 1.86e-09 |
| isb | **3.1874** | p98.47 | 30 of 30 | 1.86e-09 |
| wfe | **3.2159** | p98.47 | 30 of 30 | 1.86e-09 |

The effect also **scales with utilisation**: raising the offered rate from
about half of capacity to all of it grows the peak from 2.54 to 2.78 up to 3.19
to 3.44, and moves it earlier, from about p99.55 to about p98.3. That is what a
coincidence-queue account predicts, and that account is **untested**: a
periodic schedule never presents two messages at once, a Poisson schedule does
so constantly, so a rising share of messages meets a queue as utilisation
rises. Saying more than that would be reading a mechanism into a correlation.

### The ceiling had to be measured before any of this could be asked

The first attempt to ask this question near capacity failed completely. It took
its rate from an earlier note that read the ceiling off shorter runs, ran 43
percent over capacity, and every one of its 1,080 cells saturated. So the
operating envelope was measured directly instead.

<p align="center">
  <img src="docs/figures/fig-envelope.svg" alt="Share of cells that saturated against offered rate, for two run lengths. At 2,000,000 messages per epoch nothing saturates up to 10 million messages per second. At 10,000,000 messages per epoch saturation begins at 8 million and is total at 10 million, so the highest clean rate is 7 million." width="100%">
</p>

**Sustainable throughput is not a property of the machine alone; it falls 30
percent when the run gets five times longer.** Ten million messages per second
at a 2,000,000-message epoch, seven million at a 10,000,000-message epoch. This
is the same lesson the clock already taught, arriving somewhere it was not
expected, and it is why no rate in this repository is chosen by hand any more.

</details>

<details>
<summary><b>Every earlier result: the ring inside a market-data pipeline on a real NASDAQ BX day, and the ring studies that led to the result above</b></summary>

**What does it cost, in CPU cycles, to receive a market-data message, update
a full order book and decide on an order, on one Apple M4 core? And what does
handing that message to another core add?**

Titan answers both questions with hardware performance counters (PMU)
rather than wall-clock timers. Every result is checked by construction: the
order book is verified against an independent reference book after every
message of a real NASDAQ trading day, hot paths are checked to allocate
nothing, and each hypothesis is a row in
[`docs/experiments.md`](docs/experiments.md) with its thresholds and its verdict.

<p align="center">
  <img src="docs/figures/t2t-path.svg" alt="The measured trading path: ITCH feed, ingress ring, decode, L3 order book, signal, egress ring, gateway. Full path 135 cycles per message on a real NASDAQ BX day." width="100%">
</p>

Apple M4 (MacBook Air, Mac16,13), Rust 1.92, performance cores unless a row
says otherwise. Cycles and nanoseconds are both reported, and neither is
sufficient alone, because the core clock is not a property of the machine:
**1.085 to 4.68 GHz has been measured on a performance core**, and which
figure applies depends on what the workload does and how long it runs. A
cross-core round trip holds 3.51 to 3.63 GHz, a compute-bound kernel 4.05 to
4.61, a long streaming run 4.27 to 4.40, and a 200,000-message streaming run
sits at 1.085 because it finishes before the frequency governor responds. So a
cycle count from a short run is not comparable with one from a long run, and
every row below carries the clock measured in its own arm.

| Finding | Value | Source |
|---|---|---|
| L3 book agrees with the reference book after every message of a real NASDAQ BX day | 28,734,686 messages, 0 mismatches, 0 unknown order references | [`results/2026-11-11_m4.txt`](results/2026-11-11_m4.txt) |
| Full single-core trading path (ring, decode, book, signal, ring), real BX data | **135 cycles, 32.3 ns per message**, 0 allocations | same |
| Same path, synthetic feed (deeper books, 982k live orders) | 189 cycles, 42.9 ns | same |
| Cost of the two ring operations (`full` vs `direct`, which reads and writes arrays instead) | +6.7% cycles (real), +7.8% (synthetic) over `direct` | same |
| Decode plus book update, real BX data: Titan L3 book vs a `BTreeMap` reference book | 98 vs 326 cycles; 5.98 vs 16.8 L1D load misses per message; 0 vs 301k allocations per pass | same |
| Fastest cross-core round trip (SPSC ring, `wfe` wait) | 81.1 ns; about 40.5 ns one way | [`results/2026-11-11_m4_spsc.txt`](results/2026-11-11_m4_spsc.txt) |
| Efficiency cores take **fewer cycles** than performance cores for the same round trip, and about 3x the wall time | 0.808 to 0.984 of the cycles, 3.057x the nanoseconds (median of 30 launches). The efficiency core is pinned at 1.080 GHz, interval [1.080, 1.080] over 30 launches, against 3.506 to 3.628 GHz | [`results/2026-11-16_m4_crosscore.txt`](results/2026-11-16_m4_crosscore.txt) |
| Involuntary context switches per 200,000 round trips: lock-free ring vs a `Mutex<VecDeque>` | median **0** for every lock-free variant on performance cores (max 89), against 36 for the mutex (max 603,073); on efficiency cores 1 to 3 against **53,658** (max 1,229,115) | same |
| Rust's default `spin_loop` (`isb`) vs a `wfe` wait, performance cores | slowest of four waits: 97.7 vs 82.6 ns round trip, 351.6 vs 271.2 cycles, `wfe` cheaper in 30 of 30 independent launches | [`results/2026-11-16_m4_crosscore.txt`](results/2026-11-16_m4_crosscore.txt) |
| The same comparison on efficiency cores | reverses completely: `wfe` is 1.06x **more** expensive, `isb` cheaper in 30 of 30 launches | same |
| `ldapr` (Acquire, RCpc) vs `ldar` (SeqCst, RCsc), streaming, consumer caching the producer's index | no measurable difference: 1.07x cycles per message over 30 independent launches (15.595 vs 14.580) | [`results/2026-11-15_m4_launch_protocol.txt`](results/2026-11-15_m4_launch_protocol.txt) |
| RQ1, the answer: `ldapr` (Acquire, RCpc) against `ldar` (SeqCst, RCsc) in an SPSC ring, at a run length the feed implies | **no difference worth measuring**, at either caching setting: 0.997x uncached (221.07 vs 220.45 cycles) and 0.979x cached, over 30 launches of 10,000,000 messages with 3 epochs. The instruction census proves the two forms are in the binary; the cost does not distinguish them. The **6.79x this project previously published was a 200,000-message artifact**, measured on a core at 1.085 GHz rather than 4.33 | [`results/2026-11-16_m4_rq1.txt`](results/2026-11-16_m4_rq1.txt) |
| Fenced (a plain load with `dmb ish` either side) against AcqRel | **flips sign with index caching; the paper's headline isolates which side of the pair carries it.** 2.45x more expensive cached (20.74 vs 8.47 cycles) and **0.45x, i.e. 2.23x cheaper, uncached** (98.9 vs 221.1). Two runs with different epoch counts agree to one part in a thousand. Adding two barriers per operation makes the uncached loop faster. The mechanism is **not established**, and the obvious explanation is ruled out: Fenced carries *more* L1D misses than AcqRel in every configuration and is faster anyway | same |
| The same two orderings, cross-core round trip instead of streaming | no difference either way: 0.955 to 1.041 across all eight configurations. The round trip costs 452 to 510 cycles of coherence transfer, which swamps the ordering instruction | [`results/2026-11-16_m4_crosscore.txt`](results/2026-11-16_m4_crosscore.txt) |
| Apparent `ldar` advantage when the consumer misses cache | depends on code layout, so not a fixed cost of the ordering instructions: absent in the default layout (+0.8%, p = 0.33), 12% and 20% fewer cycles with 64 and 128-byte alignment of the same code (10 epochs each); mechanism open | [`results/2026-11-12_m4_ac.txt`](results/2026-11-12_m4_ac.txt) |
| Padding also depends on run length, and two of three per-ordering answers reverse | sharing one 64-byte granule is cheaper uncached for **AcqRel** (26 of 30 launches, +36.9 cycles) and **SeqCst** (27 of 30, +35.8) and makes no difference for **Fenced** (14 of 30). At 200,000 messages the same comparison found the opposite for two of the three. With the index cached the separate granule wins instead, by 4 to 8 percent. `pad=64` carries *more* L1D misses than `pad=128` in every case and is faster uncached regardless | [`results/2026-11-16_m4_rq1.txt`](results/2026-11-16_m4_rq1.txt) |
| Index caching in the ring (each side keeps a private copy of the other's index) | **1.66x at 200,000 messages rising to 27.2x at 10,000,000**, swept over 20 launches at each of four counts and saturating between five and ten million. Both earlier figures were right: the 1.69x and the 26.2x reproduce to within 2 and 4 percent at their own run lengths. The caveat this row used to carry, that run length was uncontrolled, is now closed | [`results/2026-11-16_m4_runlength.txt`](results/2026-11-16_m4_runlength.txt) |
| Two-core pipeline, feed release to trading decision, constant 1M msg/s (synthetic), open loop | median 171 to 179 ns, p99 333 to 360 ns, p99.99 10.2 to 10.6 us | [`results/2026-11-12_m4.txt`](results/2026-11-12_m4.txt) |
| Same pipeline, offered load swept 1M to 25M msg/s | median flat up to 10M msg/s (144 to 179 ns from 1M to 10M; the p99 intervals at 10M are wide, upper bounds 0.9 to 6.0 us), saturated at 15M with capacity about 12.7M msg/s; loads between 10M and 15M not tested | same |
| `wfe` or `isb` wait vs a plain spin on the consumer | lower median and p99 at 1M and 5M msg/s (p about 0.01), except the `wfe` p99 at 5M (p = 0.15); no difference at 10M | same |
| Same pipeline paced by the real ITCH timestamps of the BX open (09:30:00 plus 30 s) | median 104 to 114 ns, but p99 2.4 to 2.7 us: about 7x the constant-rate p99 (exploratory, 3 epochs) | same |
| Eight pre-trade checks of the kind SEC Rule 15c3-5 requires (kill switch, size, collar, notional, position, credit, duplicate, rate), measured alone | **21 cycles, 5.2 ns per order** on 1.94 million real orders (17 cycles synthetic); 115 instructions at an IPC of 5.5 | [`results/2026-11-12_m4_ac.txt`](results/2026-11-12_m4_ac.txt) |
| Same checks inside the trading path, per feed message | +0.5% (real, wall power) to +3.3% (synthetic) cycles per message | same, and [`results/2026-11-12_m4.txt`](results/2026-11-12_m4.txt) |
| Where the real-pacing tail comes from (messages grouped by their gap to the previous one) | bursts under 100 ns are slower (median 165 vs 107 ns) but are only 0.1% of messages; the p99 is 1.9 to 3.6 us in every recorded gap class (the 10 to 100 us class was not recorded in that run); gaps over 100 us raise the p99 1.3x but not the median. Neither explains the tail | [`results/2026-11-12_m4_ac.txt`](results/2026-11-12_m4_ac.txt) |
| What does set it: the offered rate, not the data | the same 100,000 real messages: p99 183 to 258 ns at a constant 1M msg/s, 2.2 to 3.0 us at a constant 6,627 msg/s; synthetic data at 6,627 msg/s: 1.9 to 2.2 us. A two-core pipeline is 9 to 16x slower at the p99 when it is mostly idle. At the same mean rate (13,271 msg/s), the p99 under the real timestamps was 1.04 to 1.39x that of a constant schedule, within run-to-run noise (H30b, noisy run; quiet repeat H30c: 1.02x, 1.29x, 1.08x, direction mixed) | [`results/2026-11-12_m4_ac2.txt`](results/2026-11-12_m4_ac2.txt), [`results/2026-11-12_m4_ac5.txt`](results/2026-11-12_m4_ac5.txt), [`results/2026-11-13_m4.txt`](results/2026-11-13_m4.txt) |
| Why idle hurts: waiting alone is fast | with no trading work the p99 at 6,627 msg/s is 83 to 123 ns; with the trading path it is 18 to 26x that. Mean L1D misses per message rise by only 1 to 3 and branch mispredicts by under 0.1 at the low rate, so the extra time is not visible in mean L1D or branch counts | [`results/2026-11-12_m4_ac3.txt`](results/2026-11-12_m4_ac3.txt) |
| What removes most of it: loads to memory while idle, not re-reading the book | at 6,627 msg/s the tail is in the service time (p99 about 3 us vs 115 to 125 ns to pop). Strided loads over a 128 MiB scratch buffer while idle cut the end-to-end p99 4.9 to 5.0x (to about 620 ns) on both feeds; re-reading the book's hot data cut it 1.0 to 1.2x. Memory activity and core activity are not yet separated. Cost: one wait for a load (pop p99 about 285 ns) and, on real data, a higher median (289 vs 173 ns) | [`results/2026-11-12_m4_ac4.txt`](results/2026-11-12_m4_ac4.txt) |
| Network receive path: one MoldUDP64 datagram per message over UDP loopback | about 20 us median at 10k msg/s including the send call (polling 20.7, blocking 23.3) against 112 ns over shared memory; the path cannot sustain 100k msg/s (58k to 59k achieved, 5.5% to 7.0% of messages lost) | [`results/2026-11-13_m4.txt`](results/2026-11-13_m4.txt) |
| Inbound FIX parsing, per NewOrderSingle | full validated parse 465 cycles, selective 298 (1.56x); NEON delimiter search brings the validated parse to 301, within 1% of selective | same |
| Audit trail of every risk decision, per order | binary 32-byte record +5.2 cycles; formatted text line +303 cycles (58x the binary record, 15x the checks) | same |
| Order-flow toxicity: VPIN update per signed execution, exact signs from the L3 book | 22 cycles (real, whole day, 681,693 executions) | same |
| Trade classification against exact ITCH signs (replication) | bulk volume classification misclassifies 36.7% of volume per 1-minute bar, the tick rule 28.3%; BVC worse in 1,153 of 1,440 instruments | same |
| Does the preliminary protocol hold up on the trading path? | **Yes, within 0.6 percent.** Three figures that carried a PRELIMINARY PROTOCOL flag reproduce over 30 independent launches: the full path 134.178 cycles [134.045, 134.332] against 135, the ring-free path 126.143 against 126.97, and the book-only path 118.692 against 119.05. That harness was always run at 20,000,000 messages, which is why it reproduces where the 200,000-message streaming harness does not | [`results/2026-11-16_m4_runlength.txt`](results/2026-11-16_m4_runlength.txt) |
| The ring's share of the trading path | **1.063x** (+7.952 cycles [+7.572, +8.438]), 30 of 30 launches, sign p < 0.0001, reproducing the earlier 1.067 to within 0.4 percent | same |
| One `exp` on a performance core | **7.647 and 7.693 cycles**, measured from two independent pairs of arms and agreeing to 0.60 percent, each 30 of 30 launches. That decomposes the 15.87-cycle cumulative normal above into 7.67 for the exponential and 8.20 for its polynomial, density and sign branch. Two runs, three days apart, different harnesses | [`results/2026-11-16_m4_paths.txt`](results/2026-11-16_m4_paths.txt) |
| Tracking every statistic a path-dependent payoff needs, per observation | **1.54x** bare path generation (35.74 vs 23.14 cycles per step). The exponential for the arithmetic average is 60.7 percent of the addition; the log sum, running min, running max and barrier test are 1.24 cycles each | same |
| Storing a 250-step path and making a second pass, against fusing everything into one loop | the stored form is **7.7 percent cheaper** (32.98 vs 35.74 cycles per step), 30 of 30 launches, with **0.0000 L1D misses in both**. Instructions differ by 1.3 percent and IPC by 7.0 percent: in the fused loop the exponential sits on the path recurrence's dependency chain, and splitting it lets independent exponentials pipeline. 27.5 percent cheaper on efficiency cores | same |
| Branchless `fmax`/`fmin` against explicit comparisons for a running extreme | **no measurable difference** on performance cores: ratio 0.9980, 11 of 30 launches, sign p = 0.2005, interval containing zero. A random walk sets a new extreme with probability about 1/k on step k, so about 5.5 records in 250 steps, and a branch taken 2 percent of the time is well predicted | same |
| Abandoning a barrier path at the first touch | **0.666x** cycles per path, 30 of 30 launches. Observations fall 250 to 187.8, a 24.9 percent cut, for a 33.4 percent cycle saving | same |
| Does AC power against battery change a compute-bound measurement on this machine? | **No.** Two runs four hours apart agree to 0.16 percent on every absolute cycle count and 0.13 percent on every ratio, clock 4.045 to 4.062 GHz against 4.044 to 4.049. Milliseconds of load, so this says nothing about sustained-load throttling on a fanless chassis, and the protocol keeps its AC requirement | same |
| Black-Scholes price plus all five first-order sensitivities, one contract | **58.7 cycles, 13.9 ns** on a performance core, median of 30 independent launches, IPC 5.09, under 0.01 L1D misses. That is **43% of the 135 cycles** the whole feed-to-decision path takes, so repricing on every message is affordable on this machine | [`results/2026-11-16_m4_greeks.txt`](results/2026-11-16_m4_greeks.txt) |
| Computing the five sensitivities together against six independent functions | **2.28x** fewer cycles fused (58.73 vs 134.11), 748 instructions down to 299, 30 of 30 launches, and the two results agree to 2.2e-16, so the reuse costs no accuracy | same |
| Where the time goes: the cumulative normal | **27%** of the fused kernel, 15.87 cycles per evaluation, two evaluations plus one density per contract | same |
| Single precision against double, same closed forms | **0.750x** cycles (44.06 vs 58.73) for a worst relative error of 3.3e-7 on price and 2.5e-5 on gamma. The saving is in shorter library routines, not arithmetic width: 254 instructions against 299 | same |
| Hoisting the strike-independent terms of an option chain by hand | **0.976x**, a saving of 1.4 cycles in 59.5: certain (27 of 30 launches) and negligible, because LLVM already hoists them at `opt-level=3` with fat LTO. On efficiency cores it reverses and costs 2.1% | same |
| A strike ladder crossing the spot against one far out of the money (the cumulative normal branches on its argument's sign) | **64x** the branch mispredicts (0.0322 vs 0.0005 per contract) for **0.31 cycles** of 58.73. The ratio is dramatic, the cost is half of one percent | same |
| Performance-core clock is a property of the workload, not the machine | **4.05 to 4.61 GHz** on this compute-bound kernel against **3.51 to 3.63 GHz** on the cross-core round trip, so every cycles-to-nanoseconds conversion uses its own arm's measured clock | same, and [`results/2026-11-16_m4_crosscore.txt`](results/2026-11-16_m4_crosscore.txt) |
| Order encoding at the gateway, per order | OUCH 4.2 Enter Order 28.7 cycles (7.1 ns); FIX 4.2 NewOrderSingle 125 cycles (30.8 ns), 4.3x, on 1.94 million real orders | [`results/2026-11-12_m4_ac2.txt`](results/2026-11-12_m4_ac2.txt) |
| One book shared with 3 strategy threads, updates published back to back: writer cost per update above the floor | seqlock snapshot per instrument 101 cycles vs a ring copy per reader 251 (real), 85 vs 277 (synthetic); copies queue, so their p99 staleness reaches 64 to 135 us against 84 ns | [`results/2026-11-14_m4.txt`](results/2026-11-14_m4.txt) |
| Same, at the pace of the real feed (2.9% of messages change a subscribed top of book), 3 readers | snapshot 114.8 vs copies 116.0 cycles per feed message (p = 0.002); median staleness 42 vs 125 ns; snapshot readers miss 0.34% of versions (0.2% with one reader) | same |
| One exposure limit shared by 3 strategy threads, per order | one shared atomic total 218 cycles (15x the uncontended 14.3); exact compare-and-swap 221, no difference; a total per strategy 19.7 (11x cheaper) | same |
| Profile-guided optimisation of the trading path | no gain near the predicted 3%: the full path moved by at most 1.1%, significant in one of four build and feed pairs (0.7% lower); it moves cost between stages (decode 8 to 9% slower on synthetic, book about 2% faster on real) | same |
| Inbound wire format, per price-level update, above the floor of each format | binary 9.3 cycles; a JSON scanner specialised to the documented key order 156; validated FIX 4.4 373 with a NEON delimiter search and checksum, 40x the binary record (514, or 55x, when both are found one byte at a time); `serde_json` 714 (4.6x the specialised scanner, and one allocation per update) | [`results/2026-11-14_m4_wire_arb.txt`](results/2026-11-14_m4_wire_arb.txt) |
| A/B feed lines and gap recovery over MoldUDP64, per delivered message above the floor | one line 7.5 cycles; a second lossless line 10.7 (1.43x, 1.67x on the synthetic feed); with 3% loss on each line, recovery through the other line and the re-request server costs no more, since lost packets never arrive. Delivery stayed exact in every epoch (one checksum across all conditions), 47 requests and 2,351 resent messages on the real feed | same |
| One book consolidated across two exchanges (BX and PSX, 2019-07-30, 8,849 shared symbols, 59.2 million messages merged by timestamp) | keeping the consolidated top as messages arrive costs 23.5 cycles per message on top of the two venue books (15% of them); re-reading both venues for every instrument every 1,000 messages costs 110, a 4.7x difference that is 3.1x the instructions and 5.3x the L1D misses. Counting every displayed order the two venues locked 360 times and crossed 33 times inside continuous trading; counting only levels of at least 100 shares, 82 and 2, with the longest cross falling from 212.8 s to 0.110 ms. The apparent cross-venue arbitrage is almost entirely odd lots, which are not protected quotations. A view rebuilt every 1,000 messages missed both round-lot crossings; the incremental view, 5.3x cheaper per message, saw both | [`results/2026-11-14_m4_fix_cross.txt`](results/2026-11-14_m4_fix_cross.txt) |
| The order book as a heap of orders, per message above decoding alone (real BX feed, 10 million messages, every structure at its best) | sorted price levels 94.9 cycles for the best price and 94.9 for the best price with its depth, the same operation; a binary heap of orders with an index 161.1 and 218.3, so 1.70x and 2.30x. Which deletion policy wins reverses with the feed: lazy against indexed is 1.53 on the real feed and 0.79 on the synthetic one, because an index costs per sift step and lazy deletion costs per stale pop (4,200,776 against 50,547) | [`results/2026-11-14_m4_heap_pruned.txt`](results/2026-11-14_m4_heap_pruned.txt) |
| Which property of the ring the H84 sign change tracks: slot count, bytes occupied, or producer run-ahead | **The bytes**, which predict the step without being shown to cause it, since padding also changes how many lines each message touches. With a 128-byte padded slot the break is absent: 215.173 against 213.955 cycles, ratio **1.0057**, and 0 of 20 launches reach the registered bar of 2.0. With an 8-byte slot the same capacity step breaks: 82.764 to 172.992, ratio **2.0902**, 18 of 20 launches, p = 4.0e-04. Slot count and run-ahead double in both steps; only in the 8-byte case does the slot array go from half of one 128-byte line to all of it. L1D writebacks and refills saturate at 1.0 and 2.0 per message at that line and stay flat across a further factor of sixteen in footprint | [`results/2026-11-27_m4_h85_padsweep.txt`](results/2026-11-27_m4_h85_padsweep.txt) |
| How long a real order rests, from its own timestamps (NASDAQ BX 2019-07-30, 4.4 million orders that ended inside the window) | of those that arrived at the best price, 2.71% are gone within 100 us, 9.94% within 1 ms, 20.66% within 10 ms and 53.88% within 1 s, with a mean of 21.6 s. Posting quotes for milliseconds describes a minority of real orders, not the norm | same |

<p align="center">
  <img src="docs/figures/t2t-stages.svg" alt="Grouped bar chart of CPU cycles per message for the stages ring, decode, book, direct and full, on a synthetic feed and on real NASDAQ BX data." width="100%">
</p>

<p align="center">
  <img src="docs/figures/pingpong.svg" alt="Bar chart of cross-core round trip times by ordering, index caching and wait strategy; wfe is fastest at 81.1 ns." width="100%">
</p>

<p align="center">
  <img src="docs/figures/replay.svg" alt="Small multiples comparing Titan's L3 book with a BTreeMap reference book on real data: cycles, instructions and L1D load misses per message." width="100%">
</p>

<p align="center">
  <img src="docs/figures/pipeline.svg" alt="Percentile ladder of per-message pipeline latency on a log scale for three schedules: constant 1M and 10M messages per second on a synthetic feed, and the real NASDAQ BX open. At the real open the p99 is about 7 times the constant-rate p99 while the p99.99 is nearly the same." width="100%">
</p>

<p align="center">
  <img src="docs/figures/itch-mix.svg" alt="Bar chart of ITCH 5.0 message types on NASDAQ BX, 2019-07-30: add order 36.8%, order delete 35.4%, retail price improvement 16.1%, order replace 7.1%." width="100%">
</p>

The figures are drawn by [`scripts/figures.py`](scripts/figures.py) from the
committed result files; no number in them is typed by hand. They follow the
reader's light or dark theme.

#### What these numbers are not

* **Not wire-to-wire latency.** The trading path is timed on data already in
  memory. It excludes the network card, the network stack and the kernel,
  and is not comparable with published wire-to-wire or FPGA figures.
* **Single-core costs are batch means.** The arm64 generic counter advances
  in 41.67 ns steps and a pair of PMU reads costs about 2,670 cycles, so the
  single-core path is timed over batches of 4,096 messages. Per-message
  latency comes only from the two-core pipeline, quantised to the 41.67 ns
  counter step.
* **Not a sub-30 ns tick-to-trade claim.** One cross-core hand-off alone
  costs about 40.5 ns on this machine, and the single-core path itself is
  135 cycles.
* **PMU counts include kernel work.** kperf's counting-mode flag did not
  exclude kernel instructions in a `getppid` test (1,110 instructions per
  call in both modes).

</details>

## Components

| Crate or binary | Purpose |
|---|---|
| `titan-platform` | Pinned memory, counter timer and its measured resolution, QoS, kperf PMU sessions, allocation and `getrusage` accounting, a fixed-memory log-linear latency histogram. Self-test: `titan-probe`. |
| `titan-spsc` | SPSC ring with selectable ordering (`ldapr`, `ldar`, `dmb`), 64 or 128-byte index cells in one 128-byte-aligned block, optional index caching, and four waits (`spin`, `isb`, `yield`, `wfe` on the exclusive monitor). `titan-pingpong` (cross-core round trip), `titan-stream` (throughput) and `titan-barrier` (the ordering cross: which side of an acquire-release pair carries the cost, with `ordsweep`, `capfine`, `issueprobe`, `stallprobe`, `trafficprobe` and `padsweep` modes). **`titan-barrier` produced the headline result.** |
| `titan-itch` | NASDAQ TotalView-ITCH 5.0 decoder (in place, no copies); L3 order book (open-addressed order table with Fibonacci hashing and backward-shift deletion, sorted price levels, fixed-point prices); reference book; synthetic feed generator; the trading decision (signal plus eight pre-trade checks of the kind SEC Rule 15c3-5 requires). `titan-replay` (book replay with full verification), `titan-t2t` (single-core trading path with stage ablation), `titan-pipeline` (open-loop two-core pipeline with per-message latency taken from the schedule), `titan-fanout` (one book writer, several strategy readers: per-reader ring copies or seqlock snapshots), `titan-agg` (one exposure limit shared by several strategy threads: atomic add, compare-and-swap or per-strategy totals), `titan-wire` (the same price-level updates decoded from binary, FIX 4.4 and JSON) `titan-arb` (A/B line arbitration and MoldUDP64 gap recovery, exact delivery asserted under seeded loss) `titan-cross` (one book consolidated across two exchanges, and the locked and crossed markets it exposes) and `titan-heap` (the same feed through a heap of orders instead of sorted price levels). |
| `titan-core`, `titan-feed-sim` | The original prototype, kept as a baseline. `titan-greeks` (Black-Scholes price and all five first-order sensitivities, fused against independent functions, single against double precision) and `titan-paths` (path-dependent accumulation per step, stored against fused, branchless against branching extremes, barrier abandonment). |
| `titan-common` | Shared types and helpers used across the crates. |
| `titan-itch` binaries, continued | `titan-arrivals` (arrival-schedule generation and the interarrival statistics that predict tail cost), `titan-queue` (queue position and cancellation behaviour) and `titan-walk` (price-impact power law over a fixed population). |
| `scripts/` | Data download, instruction census, statistics, figures, and eleven checks that refuse a manuscript disagreeing with its own data. |

<details>
<summary><b>Roadmap</b></summary>

- [x] Platform layer: pinned memory, measured timer resolution, kperf PMU sessions, allocation accounting
- [x] SPSC ring with ordering, padding, caching and wait-strategy ablations; cross-core ping-pong and streaming
- [x] ITCH 5.0 decoder and L3 book, verified message by message on a real NASDAQ day
- [x] Single-core trading path with stage ablation; hostile-input tests; dependency audit in CI
- [x] Pre-trade risk checks (kill switch, size, collar, notional, position, credit, duplicate, rate) as a measured stage
- [x] Open-loop two-core pipeline driven by a constant rate or by the real ITCH timestamps; per-message latency taken from the schedule, so no coordinated omission
- [x] Pipeline and pre-trade check results on the M4 (preliminary)
- [x] Code-placement control (H17): the `ldar` versus `ldapr` gap depends on code alignment (absent by default, up to 20% when aligned); mechanism open
- [x] Isolated per-order cost of the checks (H21b); burst and idle-gap decomposition of the real-pacing tail (H26, H27)
- [x] Cause of the real-pacing tail (H28, H29, H30b): the offered rate; the arrival pattern stays within 1.5x at the same mean rate (H30b noisy; H30c quiet repeat: 1.02x, 1.29x, 1.08x, direction mixed)
- [x] Order encoding at the gateway: FIX 4.2 NewOrderSingle versus OUCH 4.2 Enter Order (H31)
- [x] Mechanism of the low-rate tail, first cut: not the hand-off or wake-up (H33); not visible in mean L1D or branch counts (H32)
- [x] Service time versus delay to pop, and keep-warm interventions on the book and on memory (H34 to H36): loads to memory while idle remove most of it; memory versus core activity not yet separated
- [x] Network receive path: MoldUDP64 over UDP loopback, blocking vs polling receive (H37); sequence-gap detection validated on the M4 (100 of 100 held-back datagrams found on each feed)
- [x] Inbound FIX parsing: full validation vs selective vs NEON delimiter scan (H38)
- [x] Audit trail cost per order: binary record vs formatted text (H39)
- [x] Order-flow toxicity: VPIN update cost per execution with exact ITCH trade signs (H40); trade classification accuracy, replication (H41)
- [x] One writer, several strategy readers of book state: seqlock vs per-reader copies (H42 to H47, `titan-fanout`)
- [x] Profile-guided optimisation of the trading path against a pure layout change (H48)
- [x] One exposure limit shared by several strategies: atomic add vs compare-and-swap vs per-strategy totals (H49)
- [x] Inbound wire format: binary vs FIX 4.4 vs JSON decode of the same updates (H50, measured on the M4)
- [x] A/B line arbitration and gap recovery over MoldUDP64 (H51, measured on the M4)
- [x] Best-effort FIX decode with a NEON delimiter search and checksum (H52, measured on the M4)
- [x] Consolidated book across NASDAQ BX and PSX, locked and crossed markets (H53, measured on the M4)
- [x] The same day over round-lot-sized levels, and the cost over a whole day (H54, measured on the M4)
- [x] A binary heap of orders against sorted price levels, best price and depth (H55, measured on the M4)
- [x] The heap's depth query pruned, and how long real orders rest at the best price (H56, measured on the M4)
- [x] Queue position, cancellation rate and the power law in price impact, with the three measurement defects in the first attempt corrected and the survivorship confound closed by conditioning on one fixed population (H57 to H60)
- [x] The padding question H3b and H14 left open, re-measured under the independent-launch protocol (H61)
- [x] H30b repeated under controlled conditions, since its own record said the run was noisy (H62)
- [x] Energy and thermal drift per wait strategy on a fanless machine: `powermetrics` owning the counters in separate un-instrumented runs, which is the half of the wait question no counter in this work can reach (H63)
- [x] The cross-core hand-off re-measured under the independent-launch protocol, closing the four research questions that rested on rows with no results file (H64)
- [x] Options pricing kernel and path-dependent accumulation, per step, as decision costs the pipeline has to carry (H65, H66)
- [x] Two published claims closed and one re-measured at the run length the real feed implies (H67, H68)
- [x] Which half of the acquire-release pair carries the inversion, by crossing the two sides (H69), replicated with raw records retained (H76) and again at cycle level (H77). The store-side substitution alone reproduces all of it
- [x] Bursty arrivals (Hawkes process) beyond the real day: what clustering alone costs the tail, at the edge of capacity, and at the measured ceiling, with the operating-system build replicated (H70 to H72, H75)
- [x] Which statistic predicts the tail cost of clustered arrivals: squared coefficient of variation of interarrival times against Fano factor of counts (H74)
- [x] Whether the release store serialises coherence transactions a plain store pipelines, on both threads, with memory-order violations and writebacks counted (H78 to H81)
- [x] Whether coherence traffic causes the inversion or follows from it, with duration controlled and the comparison swept over ring capacity (H82 to H84)
- [x] Whether the barrier wins by suppressing the issue rate, where the unaccounted cycles go, and whether the frontend stall belongs to the ordering construct or to the `isb` in the wait loop (H86 to H89). It belongs to the wait loop, and one earlier exclusion was withdrawn
- [x] Where the RCsc acquire sits between the RCpc acquire and the explicit barrier (H90). It sits with the weak end: strengthening the acquire does not raise the cost (the stronger arm's median is 1.3% lower, with no stable sign over 30 launches), while moving the ordering to the store side changes it by a factor of 2.29
- [x] Final protocol: independent launches on wall power, 30 per configuration for the headline and 20 for the sweeps, one reproduction script (`scripts/reproduce_paper_artifacts.sh`), archived results, eleven automated checks that refuse a manuscript disagreeing with its own data
- [x] Paper written: 16 pages, 33 references, archived under [10.5281/zenodo.24490480](https://doi.org/10.5281/zenodo.24490480)
- [x] Which property of the ring governs the sign change: the number of slots, the bytes they occupy, or how far the producer runs ahead (H85). **The bytes.** The registered discriminator was refuted, and the refutation is what settled it: the break is absent when the slot is padded so the footprint is large at both capacities, and present when the same capacity step crosses one 128-byte line. The footprint predicts H84's sign change without being shown to cause it, because padding also changes how many lines each message touches
- [x] Four-page paper, corrected through D105, its PDF in the repository
- [x] Second registered replication with every epoch at least 200 ms (H92)
- [x] Slot-reuse direction model-checked in herd7 7.58
- [ ] Four-page paper deposited as a preprint with its own DOI
- [ ] Time constant of the keep-warm effect, with the period swept and its energy cost measured (H34 established the effect, not its time constant)
- [ ] Scheduler study: core migrations and preemption tails without thread affinity, over long runs (H64 covers preemption under the protocol, not migration)
- [ ] arXiv announcement, a peer-reviewed venue, then the gate suite to JOSS as software

</details>

<details>
<summary><b>Every command</b></summary>

Requires an Apple silicon Mac and Rust 1.92 or later. PMU runs need root;
quit `powermetrics`, Instruments and Docker first. `scripts/preflight.sh`
checks this; run it before any new measurement.

```sh
cargo build --release
cargo test --release -- --test-threads=1      # 102 tests, including hostile input
./target/release/titan-probe                  # platform self-test, no root
sudo ./target/release/titan-probe pmu         # also programs and validates the PMU

./target/release/titan-pingpong 200000 3      # round trips per case, epochs
./target/release/titan-stream 10000000 3      # messages per case, epochs
./target/release/titan-t2t messages=5000000 epochs=5
sudo ./target/release/titan-t2t messages=5000000 epochs=5 pmu

scripts/fetch_itch_sample.sh 20190730         # public NASDAQ BX sample day into data/
./target/release/titan-replay file=data/20190730.BX_ITCH_50 epochs=3
./target/release/titan-t2t file=data/20190730.BX_ITCH_50 limit=20000000 epochs=5
sudo ./target/release/titan-t2t stages=full,risk limits=open epochs=5 pmu   # whole-path cost of the checks
sudo ./target/release/titan-t2t stages=checks,replay limits=open epochs=5 pmu   # the checks alone, per order
sudo ./target/release/titan-t2t stages=replay,ouch,fix epochs=5 pmu             # FIX vs OUCH encoding, per order
sudo ./target/release/titan-t2t stages=fixfull,fixsel,fixneon epochs=5 pmu        # inbound FIX parsing, per message
sudo ./target/release/titan-t2t stages=checks,auditbin,audittext limits=open epochs=5 pmu   # audit trail cost
sudo ./target/release/titan-t2t file=data/20190730.BX_ITCH_50 limit=100000000 stages=vpin,vpinfloor epochs=5 pmu   # VPIN; prints classification accuracy
./target/release/titan-pipeline limit=100000 rates=10000,100000,1000000 waits=udpblock,udppoll,isb epochs=5   # UDP receive path vs shared memory
sudo ./target/release/titan-fanout file=data/20190730.BX_ITCH_50 epochs=10 pmu               # one writer, 0 to 3 readers, at the feed's pace
sudo ./target/release/titan-fanout file=data/20190730.BX_ITCH_50 work=replay epochs=10 pmu   # the same updates back to back
sudo ./target/release/titan-agg epochs=10 pmu                                               # shared exposure limit, 1 to 3 strategies
scripts/fanout_census.sh                                                                   # barriers and atomics in the measured loops

./target/release/titan-pipeline rates=1000000,10000000 waits=spin,isb,wfe epochs=5
./target/release/titan-pipeline file=data/20190730.BX_ITCH_50 from=34200 span=30 speed=1 gaps   # latency by arrival gap
sudo ./target/release/titan-pipeline rates=1000000,6627 limit=100000 waits=wfe,spin path=none pmu   # waiting alone, with counters
./target/release/titan-pipeline rates=1000000,6627 limit=100000 waits=isb split warm=book          # keep the book warm while idle

sudo ./target/release/titan-barrier 2000000 3 pmu ordsweep    # where the RCsc acquire sits between the RCpc acquire and the explicit barrier (H90)
sudo ./target/release/titan-barrier 10000000 3 pmu           # THE HEADLINE RESULT: the ordering cross, which side of the pair carries the cost (H69, H76, H77)
sudo ./target/release/titan-barrier 10000000 3 pmu issueprobe   # whether the barrier wins by suppressing issue rate (H86 to H89)
sudo ./target/release/titan-barrier 10000000 3 pmu stallprobe   # where the unaccounted cycles go
sudo ./target/release/titan-barrier 2000000 3 pmu trafficprobe padsweep   # which ring property governs the sign change (H85)
./target/release/titan-greeks 3 bg pmu                       # Black-Scholes price and five sensitivities (H65)
./target/release/titan-paths 3 bg pmu                        # path-dependent accumulation per step (H66)

python3 scripts/analyze.py output.txt         # statistics over epochs
python3 scripts/figures.py                    # redraw docs/figures from results/
scripts/census.sh --list                      # instructions emitted for each ring variant
```

</details>

## Related work

**Memory ordering on Arm and Apple silicon**

* N. Liu, B. Zang, H. Chen. *No barrier in the road: a comprehensive study
  and optimization of ARM barriers.* PPoPP 2020. doi:10.1145/3332466.3374535
  (platforms where a store-release is not the cheaper construct)
* B. Arden, Z. Susskind, B. Sweeney. *Adding explicit load-acquire and
  store-release instructions to the RISC-V ISA.* arXiv:2302.03732 (bracketing
  every atomic access with full fences, in place of acquire and release,
  sometimes helped a lock-free queue benchmark with several producers or
  several consumers on a 2021 MacBook Pro with the M1 Pro chip, which the
  authors believed was due to the benchmark's heavy data sharing)
* Y. Khayet, A. Morrison. *Arm Weak Memory Consistency on Apple Silicon:
  What Is It Good For?* ASPLOS 2026. Compares the M1 and M4 in TSO mode against
  their native Arm mode and leaves barriers and atomics under TSO to future
  work; Titan measures the cost of barriers in Arm mode, inter-core, per message.
* L. Wrenger, D. Töllner, D. Lohmann. *Analyzing the memory ordering models
  of the Apple M1.* Journal of Systems Architecture, 2024.
  doi:10.1016/j.sysarc.2024.103102
* L. Wrenger, D. Töllner, D. Lohmann. *TOSTING: Investigating Total Store
  Ordering on ARM.* ARCS 2023. doi:10.1007/978-3-031-42785-5_10
* C. Pulte, S. Flur, W. Deacon, J. French, S. Sarkar, P. Sewell.
  *Simplifying ARM concurrency: multicopy-atomic axiomatic and operational
  models for ARMv8.* POPL 2018. doi:10.1145/3158107
* J. Alglave, L. Maranget, M. Tautschnig. *Herding cats: Modelling,
  simulation, testing, and data mining for weak memory.* ACM TOPLAS 36(2),
  2014. doi:10.1145/2627752

**Inter-core communication and SPSC queues**

* L. Lamport. *Specifying concurrent program modules.* ACM TOPLAS 5(2),
  1983. doi:10.1145/69624.357207 (origin of the classic single-producer,
  single-consumer ring)
* P. P. C. Lee, T. Bu, G. Chandranmenon. *A lock-free, cache-efficient
  shared ring buffer for multi-core architectures.* ANCS 2009.
  doi:10.1145/1882486.1882508 (MCRingBuffer; the resident regime keeps its
  local index copies without its batching)
* J. Giacomoni, T. Moseley, M. Vachharajani. *FastForward for efficient
  pipeline parallelism: a cache-optimized concurrent lock-free queue.*
  PPoPP 2008. doi:10.1145/1345206.1345215
* M. Torquati. *Single-Producer/Single-Consumer Queues on Shared Cache
  Multi-Core Systems.* arXiv:1012.1824
* T. David, R. Guerraoui, V. Trigonakis. *Everything you always wanted to
  know about synchronization but were afraid to ask.* SOSP 2013.
  doi:10.1145/2517349.2522714 (cache-coherence latency methodology; Titan
  applies the same questions to one Apple M4)
* H. Schweizer, M. Besta, T. Hoefler. *Evaluating the Cost of Atomic
  Operations on Modern Architectures.* PACT 2015. arXiv:2010.09852 (x86;
  Titan measures ordering costs on Arm)

**Measurement methodology**

* T. Mytkowicz, A. Diwan, M. Hauswirth, P. F. Sweeney. *Producing wrong data
  without doing anything obviously wrong!* ASPLOS 2009.
  doi:10.1145/1508244.1508275 (code and environment layout bias; the
  reason for H17)
* L. Emurian, A. Raghavan, L. Shao, J. M. Rosen, M. Papaefthymiou, K. Pipe,
  T. F. Wenisch, M. Martin. *Pitfalls of accurately benchmarking thermally
  adaptive chips.* WDDD 2014 (why run length is part of the result here)
* C. Curtsinger, E. D. Berger. *STABILIZER: statistically sound performance
  evaluation.* ASPLOS 2013. doi:10.1145/2451116.2451141
* T. Hoefler, R. Belli. *Scientific benchmarking of parallel computing
  systems: twelve ways to tell the masses when reporting performance
  results.* SC 2015. doi:10.1145/2807591.2807644 (reporting rules Titan
  follows: medians with confidence intervals, nonparametric tests)

**Order books**

* M. D. Gould, M. A. Porter, S. Williams, M. McDonald, D. J. Fenn,
  S. D. Howison. *Limit order books.* Quantitative Finance 13(11), 2013.
  doi:10.1080/14697688.2013.803148

## Data, trademarks and licence

Market data is not included in or redistributed by this repository.
`scripts/fetch_itch_sample.sh` downloads a public sample file from Nasdaq's
sample-data site into the git-ignored `data/` folder on the user's machine;
use of that file is subject to Nasdaq's terms. Result files contain only
statistics computed by Titan.

Nasdaq and TotalView-ITCH are trademarks of Nasdaq, Inc. Apple, Apple
silicon and macOS are trademarks of Apple Inc. This project is independent
and is not affiliated with or endorsed by either company.

Code: [MIT](LICENSE), copyright 2026 Nayan Pandit. To cite this work, use
[`CITATION.cff`](CITATION.cff). Security reports: see
[`SECURITY.md`](SECURITY.md).
