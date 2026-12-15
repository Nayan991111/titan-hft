#!/usr/bin/env bash
# H92: the barrier cross with every epoch lasting at least 200 ms.
# Registered in docs/experiments.md before any of its data existed. Run from
# the repository root on the M4, on wall power, lid open, other apps closed:
#     bash scripts/run_h92.sh
# It asks for the password once, for the counters. About 45 minutes. It writes
# results/<date>_m4_h92_longepoch.txt with the raw records and the output of
# scripts/h92_verdicts.py appended unedited, commits that one file and pushes.
# The manuscript counts the file changes go in the next commit, as for H91.
set -uo pipefail
export LC_ALL=C
N=200000000
EPOCHS=3
LAUNCHES=30
PER_LAUNCH=30   # 5 orders x 2 caching states x 3 epochs
stop() { echo "STOP: $*"; exit 1; }

[ "$(uname)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] || stop "run this on the M4"
[ -f scripts/h92_verdicts.py ] && grep -q '^| H92 |' docs/experiments.md || stop "run from the titan-hft root, after the H92 registration commit"
git fetch -q origin || stop "cannot reach GitHub"
[ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] || stop "local HEAD is not GitHub's main; the registration must be on GitHub before the run"
[ -z "$(git status --porcelain)" ] || stop "working tree is not clean"
REG="$(git log -1 --format=%H -- scripts/h92_verdicts.py)"
ls results/*_m4_h92_longepoch.txt >/dev/null 2>&1 && stop "an H92 results file already exists"
P0="$(pmset -g batt | head -1)"
echo "$P0" | grep -q "AC Power" || stop "plug in the charger"

echo "== build =="
cargo build --release -q || stop "build failed"
B=./target/release/titan-barrier
[ -x "$B" ] || stop "titan-barrier not built"

echo "== counters need root: password once =="
sudo -v || stop "sudo refused"
( while true; do sudo -n true 2>/dev/null; sleep 50; done ) &
KEEP=$!
caffeinate -i -w $$ &
trap 'kill $KEEP 2>/dev/null' EXIT

STAMP="$(date +%Y-%m-%d)"
OUT="results/${STAMP}_m4_h92_longepoch.txt"
RAW="$(mktemp)"
T0=$(date +%s)
echo "== $LAUNCHES launches of titan-barrier $N $EPOCHS pmu =="
for i in $(seq 1 $LAUNCHES); do
  L="$(mktemp)"
  sudo -n "$B" "$N" "$EPOCHS" pmu > "$L" 2>&1
  rc=$?
  n=$(grep -c '^bd ' "$L")
  if [ "$rc" -ne 0 ] || [ "$n" -ne "$PER_LAUNCH" ]; then
    echo "STOP: launch $i exit $rc with $n records; nothing committed. Output kept at $L"; exit 1
  fi
  sed -e "s/^bd_config /bd_config launch=$i /" -e "s/^bd /bd launch=$i /" "$L" | grep -E '^bd(_config)? ' >> "$RAW"
  rm -f "$L"
  E=$(( $(date +%s)-T0 ))
  printf '  launch %2d of %d done, %d min elapsed, about %d min left\n' "$i" "$LAUNCHES" $((E/60)) $(( E*(LAUNCHES-i)/i/60 ))
done
ELAPSED=$(( $(date +%s)-T0 ))
P1="$(pmset -g batt | head -1)"
NREC=$(grep -c '^bd ' "$RAW")
[ "$NREC" -eq $((LAUNCHES*PER_LAUNCH)) ] || stop "$NREC records, expected $((LAUNCHES*PER_LAUNCH)); raw kept at $RAW"

{
echo "H92: THE BARRIER CROSS WITH EVERY EPOCH AT LEAST 200 MS. Apple M4."
echo "Run $(date '+%Y-%m-%d %H:%M %Z'). Thresholds and analysis fixed before the run in"
echo "$REG, which GitHub's main held when the run started."
echo
echo "MACHINE : $(sysctl -n hw.model) , $(sysctl -n hw.ncpu) cpus, $(sysctl -n hw.perflevel0.physicalcpu) performance"
echo "OS      : ProductVersion $(sw_vers -productVersion), BuildVersion $(sw_vers -buildVersion)"
echo "RUSTC   : $(rustc --version)"
echo "COMMIT  : $(git rev-parse HEAD)"
echo "TREE    : $(git rev-parse 'HEAD^{tree}')"
echo "POWER   : start [$P0] end [$P1]"
echo
echo "LAUNCHES: $LAUNCHES of $LAUNCHES, $N messages, $EPOCHS epochs, 10 arms"
echo "RECORDS : $NREC, each with msg_cycles, msg_instructions, msg_l1d_miss, msg_br_mispred"
echo "          and core_ghz"
echo "ELAPSED : $((ELAPSED/60))m $((ELAPSED%60))s"
echo "PRIVILEGE: run under sudo, which the kperf counters require"
echo
cat "$RAW"
} > "$OUT"
rm -f "$RAW"

{
echo
echo "DERIVED STATISTICS, appended unedited by scripts/h92_verdicts.py from the"
echo "records above, with its own parsing, its own median and its own exact"
echo "two-sided sign test."
echo
python3 -I scripts/h92_verdicts.py "$OUT"
} > "$OUT.v" || stop "analysis failed; data kept at $OUT"
cat "$OUT.v" >> "$OUT"; rm -f "$OUT.v"

echo "$P1" | grep -q "AC Power" || echo "NOTE: the charger was not connected at the end; the file records it."
git add "$OUT"
git -c user.name="Nayan Pandit" -c user.email="nayanpandit993281@gmail.com" commit -q \
  -m "H92 data: the barrier cross with every epoch at least 200 ms, 30 launches" \
  -m "Raw records and the derived statistics from scripts/h92_verdicts.py, unedited. The verdict, and the manuscript counts this file changes, go in the next commit." \
  || stop "commit failed; data kept at $OUT"
git push -q origin main || stop "push failed; commit kept locally"
[ "$(git rev-parse HEAD)" = "$(git ls-remote origin refs/heads/main | cut -f1)" ] || stop "GitHub does not show the data commit"
echo
echo "== pushed $(git rev-parse --short HEAD): $OUT =="
sed -n '/^REGISTERED VERDICTS/,$p' "$OUT"
