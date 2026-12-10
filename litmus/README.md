# Litmus tests for the cursor orderings

Eight AArch64 litmus tests for herdtools7 (`herd7` and `litmus7`, version 7.58).
Two of them use the ordering instructions of the producer to consumer hand-off
in the two arms the barrier study compares: the producer publishes its cursor
and the consumer reads it. The other six are the classic shapes, kept as
controls.

The instruction census in the paper records `stlr` and `ldapr` on this hand-off
for the acqrel arm. The consumer to producer direction uses the unscaled forms
`stlur` and `ldapur`, which order memory in the same way; they are not tested
separately here.

| Test | Writer | Reader | Ring arm |
|---|---|---|---|
| `MP+rel+acqpc` | `str`, `stlr` | `ldapr`, `ldr` | acqrel |
| `MP+dmb.ish+acqpc` | `str`, `dmb ish`, `str` | `ldapr`, `ldr` | fencedstore |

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

No result from these tests is cited in the paper.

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
