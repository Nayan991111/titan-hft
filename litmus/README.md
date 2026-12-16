# Litmus tests for the cursor orderings

Eleven AArch64 litmus tests for herdtools7 (`herd7` and `litmus7`, version 7.58).
Four of them use the ordering instructions of the two arms the barrier study
compares, one test per arm in each direction. The producer to consumer
hand-off: the producer writes a slot and publishes its cursor, and the
consumer reads the cursor and then the slot. Slot reuse: the consumer reads a
slot and publishes its cursor, and the producer reads that cursor and then
overwrites the slot. A fifth drops the producer's acquire as a control; it
also lacks the branch that the ring's full check places between the cursor
load and the slot write, which the Arm model would order on its own. The
other six are the classic shapes, kept as controls.

The instruction census in the paper records `stlr` and `ldapr` on the
hand-off for the acqrel arm. The slot-reuse direction uses the unscaled forms
`stlur` and `ldapur`, which order memory in the same way, so its tests use
`STLR` and `LDAPR`.

| Test | Writer | Reader | Ring arm |
|---|---|---|---|
| `MP+rel+acqpc` | `str`, `stlr` | `ldapr`, `ldr` | acqrel |
| `MP+dmb.ish+acqpc` | `str`, `dmb ish`, `str` | `ldapr`, `ldr` | fencedstore |
| `LB+rel+acqpc` | consumer `ldr`, `stlr` | producer `ldapr`, `str` | acqrel, slot reuse |
| `LB+dmb.ish+acqpc` | consumer `ldr`, `dmb ish`, `str` | producer `ldapr`, `str` | fencedstore, slot reuse |
| `LB+rel+po` | consumer `ldr`, `stlr` | producer `ldr`, `str` | control: no acquire |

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
| `SB` | allowed |
| `SB+dmb.ish+dmb.ish` | forbidden |
| `LB` | allowed |
| `LB+rel+acqpc` | forbidden |
| `LB+dmb.ish+acqpc` | forbidden |
| `LB+rel+po` | allowed |

Every verdict above was produced by `herd7` 7.58 on 2026-12-15 on the M4:
`Never` for each forbidden test and `Sometimes` for each allowed one. The
four-page paper cites the four ring tests and the control. A rerun on 2026-12-16 gave the same verdicts; its raw output is in
[`herd7-7.58-output.txt`](herd7-7.58-output.txt). It was produced on the M4 by
`herd7 -version` followed by `herd7 <file>` for each `*.litmus` file here in
name order, with no options, so with the Arm model herd7 7.58 selects by
default for AArch64 tests; the file is unedited.

## Running them on macOS

```
opam install herdtools7
for t in *.litmus; do herd7 "$t" | grep Observation; done
mkdir -p out
litmus7 -os mac -a "$(sysctl -n hw.ncpu)" -barrier userfence -launch changing -s 100000 -r 1000 -o out *.litmus
cd out && make && sh run.sh
```

macOS offers no thread affinity, so the two test threads may run on
performance or efficiency cores. Read the `Generated assembler` block of each
test in the output to confirm the machine code before trusting a count.
