#!/usr/bin/env bash
# Every test in this folder on the M4 itself, with litmus7 7.58. It counts
# outcomes and no time, so battery power and an open browser do not matter, but
# do not start it while a measurement is running. About 10 minutes.
#     bash litmus/run_m4.sh
# Each test runs for a billion outcomes with four threads and for a billion with
# ten. The programs are built in a temporary folder, and the raw output of both
# runs goes to litmus7-7.58-m4-output.txt beside this file. Nothing is committed.
set -uo pipefail
export LC_ALL=C
cd "$(dirname "$0")" || exit 1
HERE="$(pwd)"
OUT="$HERE/litmus7-7.58-m4-output.txt"
stop() { echo; echo "STOP: $*"; exit 1; }

[ "$(uname)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] || stop "run this on the M4"
command -v litmus7 >/dev/null 2>&1 || eval "$(opam env 2>/dev/null)"
command -v litmus7 >/dev/null 2>&1 || stop "litmus7 is not on the PATH of this terminal"
litmus7 -version 2>&1 | grep -q '^7\.58' || stop "litmus7 is $(litmus7 -version 2>&1 | head -1), 7.58 expected"
[ -e "$OUT" ] && stop "$OUT exists already; move it away first"
W="$(mktemp -d)" || stop "no temporary folder"
cp ./*.litmus "$W/" || stop "the tests were not copied"
cd "$W" || stop "cannot enter $W"
N=$(ls ./*.litmus | wc -l | tr -d ' ')

{
  echo "The $N tests of this folder on the machine itself, by run_m4.sh. Raw output of"
  echo "litmus7 7.58, unedited, once with 4 threads and once with 10; two threads per test."
  echo "MACHINE : $(sysctl -n hw.model) , $(sysctl -n hw.ncpu) cpus, $(sysctl -n hw.perflevel0.physicalcpu) performance"
  echo "OS      : ProductVersion $(sw_vers -productVersion), BuildVersion $(sw_vers -buildVersion)"
  echo "CLANG   : $(cc --version 2>/dev/null | head -1)"
  echo "STARTED : $(date '+%Y-%m-%d %H:%M:%S %Z')"
} > all.txt
for A in 4 10; do
  R=$(( 20000 / A ))      # 100000 x R x A/2 is a billion outcomes per test
  mkdir "a$A" || stop "cannot make a$A"
  litmus7 -os mac -a "$A" -barrier userfence -launch changing -s 100000 -r "$R" -o "a$A" ./*.litmus \
    || stop "litmus7 did not generate the programs"
  echo "== $A threads: building =="
  ( cd "a$A" && make > ../make$A.txt 2>&1 ) || { tail -5 "make$A.txt"; stop "the build failed; see $W/make$A.txt"; }
  echo "== $A threads: running $N tests, about 5 minutes =="
  ( cd "a$A" && sh run.sh ) > "raw$A.txt" 2>&1 || stop "a test stopped; see $W/raw$A.txt"
  [ "$(grep -c '^Observation ' "raw$A.txt")" -eq "$N" ] || stop "not every test reported; see $W/raw$A.txt"
  { echo; echo "======== $A THREADS ========"; cat "raw$A.txt"; } >> all.txt
done
{ echo; echo "ENDED   : $(date '+%Y-%m-%d %H:%M:%S %Z')"; } >> all.txt
cp all.txt "$OUT" || stop "the output was not copied; it is at $W/all.txt"

echo
echo "================ COPY FROM HERE ================"
grep -E '^(MACHINE|OS |CLANG|STARTED|ENDED)' "$OUT"
for A in 4 10; do
  echo "-- $A threads: test, seen or not, times the condition held, times it did not"
  awk -v a="$A" '/^======== /{on = ($2 == a)} on && /^Observation /{printf "  %-22s %-10s %12s %12s\n", $2, $3, $4, $5}' "$OUT"
done
echo "================= TO HERE ====================="
rm -rf "$W"
