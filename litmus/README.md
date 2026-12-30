# Litmus tests for the cursor orderings

Fifteen AArch64 litmus tests for herdtools7 (`herd7` and `litmus7`, version 7.58).
Ten of them use the ordering instructions of the ring's five correct arms, one
test per arm in each direction. The producer to consumer hand-off: the
producer writes a slot and publishes its cursor, and the consumer reads the
cursor and then the slot. Slot reuse: the consumer reads a slot and publishes
its cursor, and the producer reads that cursor and then overwrites the slot.
One more drops the producer's acquire as a control; it also lacks the branch
that the ring's full check places between the cursor load and the slot write,
which the Arm model would order on its own. The other four are the classic
shapes, kept as controls.

The instruction census in the paper records `stlr` and `ldapr` on the
hand-off for the acqrel arm. The slot-reuse direction uses the unscaled forms
`stlur` and `ldapur`, which order memory in the same way, so its tests use
`STLR` and `LDAPR`.

| Ring arm | Cursor store | Cursor load | Hand-off | Slot reuse |
|---|---|---|---|---|
| acqrel | `stlr` | `ldapr` | `MP+rel+acqpc` | `LB+rel+acqpc` |
| fencedstore | `dmb ish`, `str` | `ldapr` | `MP+dmb.ish+acqpc` | `LB+dmb.ish+acqpc` |
| fencedload | `stlr` | `ldr`, `dmb ish` | `MP+rel+dmb.ish` | `LB+rel+dmb.ish` |
| fenced | `dmb ish`, `str` | `ldr`, `dmb ish` | `MP+dmb.ish+dmb.ish` | `LB+dmb.ish+dmb.ish` |
| seqcst | `stlr` | `ldar` | `MP+rel+acq` | `LB+rel+acq` |
| control: no acquire | `stlr` | `ldr` | | `LB+rel+po` |

In the slot-reuse tests P0 is the consumer and P1 the producer. The condition
is the consumer reading the producer's new message in a slot it had already
released while the producer saw that slot freed.

What the Arm model (`herd7` 7.58) says about each final condition:

| Test | Condition under the Arm model |
|---|---|
| `MP` | allowed |
| `MP+dmb.ish+dmb.ish` | forbidden |
| `MP+rel+acq` | forbidden |
| `MP+rel+acqpc` | forbidden |
| `MP+dmb.ish+acqpc` | forbidden |
| `MP+rel+dmb.ish` | forbidden |
| `SB` | allowed |
| `SB+dmb.ish+dmb.ish` | forbidden |
| `LB` | allowed |
| `LB+rel+acqpc` | forbidden |
| `LB+dmb.ish+acqpc` | forbidden |
| `LB+rel+dmb.ish` | forbidden |
| `LB+dmb.ish+dmb.ish` | forbidden |
| `LB+rel+acq` | forbidden |
| `LB+rel+po` | allowed |

Every verdict above was produced by `herd7` 7.58 on the M4: `Never` for each
forbidden test and `Sometimes` for each allowed one. Eleven of the tests date
from 2026-12-15; the four-page paper cites the acqrel and fencedstore pairs and
the control. The other four, `MP+rel+dmb.ish`, `LB+rel+dmb.ish`,
`LB+dmb.ish+dmb.ish` and `LB+rel+acq`, were added on 2026-12-30 and complete the
arms. The raw output of all fifteen, from a run on 2026-12-30, is in
[`herd7-7.58-output.txt`](herd7-7.58-output.txt). It was produced on the M4 by
`herd7 -version` followed by `herd7 <file>` for each `*.litmus` file here in
name order, with no options, so with the Arm model herd7 7.58 selects by
default for AArch64 tests; the file is unedited.

## Running them on macOS

```
opam install herdtools7
for t in *.litmus; do herd7 "$t" | grep Observation; done
bash run_m4.sh
```

[`run_m4.sh`](run_m4.sh) runs every test on the machine itself with `litmus7`,
a billion outcomes with four threads and a billion with ten, and writes its raw
output beside this file. What the table above says decides how to read it: a
forbidden outcome that appears refutes the arm that uses it, and one that does
not appear is only not seen in that many outcomes. `MP` and `SB` have to show
their allowed outcome in the same run, or the run is too weak to count. When
one of them does, it shows that this one program could catch a reordering, and
says nothing about the sensitivity of the others. So a `Never` on the hand-off
tests supports the `MP` shape weakly and the slot-reuse shape not at all. The
load-buffering outcome is allowed for `LB` and `LB+rel+po`, and if these two do
not show it either, the slot-reuse tests rest on the model alone.

`litmus7` runs the instructions of a test and not the ring. What ties the two
together is the instruction census, `results/census-aarch64.txt`, which records
the ordering instructions in each arm's compiled push and pop. None of
this shows that the ring as compiled is correct: a test has one pattern, without
the ring's addresses, its wrap-around, or its full and empty checks.

macOS offers no thread affinity, so the two test threads may run on
performance or efficiency cores. Read the `Generated assembler` block of each
test in the output to confirm the machine code before trusting a count.
