#!/usr/bin/env bash
# H94 and H93 in one sitting. H94: the run-length sweep with its records kept,
# about 8 minutes. H93: the capacity, padding, ordering and waiting sweeps with
# every contended epoch above 200 ms and the arms in both orders, about 46.
# Both are registered in docs/experiments.md before any of their data existed.
# Run from the repository root on the M4, on wall power, lid open, browsers and
# Docker quit:
#     bash scripts/run_h93_h94.sh
# It asks for the password once, for the counters. Before the first launch of a
# part it pushes an empty commit that announces the attempt, so GitHub's own
# record dates every start. The part then writes one results file with the raw
# records and its verdict script's output appended unedited, commits that one
# file and pushes it. An attempt that ends early leaves everything it had, also
# unedited, in a file named after its start, so that a later attempt cannot
# replace it without a trace. Whatever interrupts this script (the keyboard, a
# closed window, a power cut, a lost network), the same command goes on from
# where it was: it first finishes saving what an earlier attempt left, skips a
# part that is done, and starts what is missing. When both parts are done it
# only prints their verdicts. The counts in the manuscripts that these files
# change go in the next commit.
set -uo pipefail
export LC_ALL=C
LAUNCHES=20
COUNTS="200000 1000000 5000000 10000000"
N=30000000
EPOCHS=4
SWEEPS="capfine padsweep ordsweep waitsweep"
WORK=target                 # not tracked; holds an attempt until GitHub has it
PART=""
stop() { echo; echo "STOP: $*"; exit 1; }
power() { pmset -g batt | head -1; }
now() { date '+%Y-%m-%d %H:%M:%S %Z'; }

# turn LAUNCH A B C D: the order of the four programs in this launch. Four orders
# take turns, and within them every program follows each of the other three.
turn() {
  case $(( $1 % 4 )) in
    1) echo "$2 $3 $5 $4" ;;
    2) echo "$3 $4 $2 $5" ;;
    3) echo "$4 $5 $3 $2" ;;
    0) echo "$5 $2 $4 $3" ;;
  esac
}

# send: this Mac's commit is on GitHub. Tries for five minutes.
send() {
  for t in 1 2 3 4 5 6 7 8 9 10; do
    git push -q origin HEAD:main \
      && [ "$(git rev-parse HEAD)" = "$(git ls-remote origin refs/heads/main | cut -f1)" ] && return 0
    [ "$t" = 10 ] || sleep 30
  done
  return 1
}

# An attempt lives in target/ under these names until GitHub has what it leaves:
#   attempt-hNN.info   how it started; while it exists the attempt is unfinished
#   attempt-hNN.raw    the records of its launches, each launch closed by a line of its own
#   attempt-hNN.last   what the launch under way has printed
#   attempt-hNN.why    why it ended early
#   attempt-hNN.file   the file it leaves, made anew from .info and .raw by every settle
#   attempt-hNN.out    three lines: the file's place, the commit's title and text
# A next start trusts .info and .raw alone, and of .raw only launches that are closed.
use() {
  PART="$1"; A="$WORK/attempt-$1"
  case "$1" in
    h94) NAME=H94; REC=st; ALL=$(( LAUNCHES * 4 * 39 )); KIND=runlength ;;
    h93) NAME=H93; REC=bd; ALL=$(( LAUNCHES * EPOCHS * 32 )); KIND=longsweeps ;;
  esac
  RUNS=$(( LAUNCHES * 4 ))
}

# put FILE COMMAND...: FILE holds exactly what COMMAND prints, or this fails. COMMAND runs
# twice, and the second time it is compared with the file: a full disk can swallow one
# line in the middle of many, and the commands after it would hide that.
put() {
  f="$1"; shift
  "$@" > "$f"; "$@" | cmp -s - "$f"
}
ended() { [ "$(tail -c 1 "$1" | wc -l)" -eq 1 ]; }      # its last byte is a line's end
# records FILE: how many whole records it holds. Every record of a run has the same fields,
# each of them name=value; a line without its end is none.
records() {
  { if ended "$1"; then cat "$1"; else sed '$d' "$1"; fi; } | awk -v r="$REC" '
    $1 == r { ok = /msg_cycles=/; for (i = 2; i <= NF; i++) if ($i !~ /^[a-z0-9_]+=[^=]+$/) ok = 0
              if (ok && !w) w = NF
              n += ok && NF == w }
    END { print n + 0 }'
}
# sound FILE: the program's first line and its order lines are whole as well.
sound() {
  awk -v r="$REC" '$1 == (r "_config") || $1 == (r "_dir") { for (i = 2; i <= NF; i++) if ($i !~ /^[a-z0-9_]+=[^=]+$/) bad = 1 }
    END { exit bad + 0 }' "$1"
}
# A launch writes its closing line last, after everything else it left has been read back,
# so nothing that a full disk, a crash or a power cut left unfinished is closed.
closed() { grep -c "^${REC}_done .* power=\[.*\]\$" "$A.raw"; return 0; }
whole() {
  ended "$A.raw" && [ "$(closed)" -eq "$RUNS" ] && [ "$(records "$A.raw")" -eq "$ALL" ] \
    && ended "$A.info" && [ "$(grep -cE '^(STARTED |SECONDS |ON GITHUB |PREFLIGHT LOWPOWER:)' "$A.info")" -eq 4 ]
}

# start_lines PART: what is known when an attempt starts.
start_lines() {
  echo "STARTED : $BEGAN"
  echo "SECONDS : $T0"
  echo "ATTEMPT : $K, announced on GitHub before its first launch by the empty commit $(git rev-parse HEAD)"
  echo "EARLIER ATTEMPTS: $(( K - 1 )) announced, $(ls results/*_m4_stopped_"$1"-*.txt 2>/dev/null | wc -l | tr -d ' ') ended early and are kept in results/; an announced attempt without a kept file left nothing to keep"
  echo "COMMIT  : $START"
  echo "TREE    : $(git rev-parse "$START^{tree}")"
  echo "POWER   : start [$POW]"
  echo "MACHINE : $(sysctl -n hw.model) , $(sysctl -n hw.ncpu) cpus, $(sysctl -n hw.perflevel0.physicalcpu) performance"
  echo "OS      : ProductVersion $(sw_vers -productVersion), BuildVersion $(sw_vers -buildVersion)"
  echo "RUSTC   : $(rustc --version)"
  echo "REGISTERED: thresholds and analysis fixed in $REG"
  echo "ON GITHUB : ${SEEN:-not read} , GitHub's own time for the first push that carried that commit"
  echo "$PRE" | grep -E 'LOADAVG|LOWPOWER'
}

# begin PART: announce the attempt on GitHub, then start it. An announcement that
# cannot be pushed is taken back, and nothing is measured.
begin() {
  use "$1"; PART=""
  K=$(( $(git log --format=%s | grep -c "^$NAME: attempt [0-9]* starts") + 1 ))
  rm -f "$A".*
  git commit -q --allow-empty -m "$NAME: attempt $K starts" \
    -m "An empty commit, pushed before the first launch, so that GitHub dates the start of every attempt. The data follows, or a file that says the attempt ended early." \
    || stop "cannot commit the announcement of the attempt; nothing was measured"
  if ! send; then
    git reset -q --soft HEAD~1
    stop "cannot announce the attempt on GitHub; nothing was measured. Check the network, then run the same command again"
  fi
  echo "== $NAME: attempt $K, announced on GitHub as $(git rev-parse --short HEAD) =="
  sleep 1                   # no two attempts start in the same second: what they leave is named after it
  T0=$(date +%s); BEGAN="$(now)"; POW="$(power)"
  : > "$A.raw" && : > "$A.last" && put "$A.new" start_lines "$1" && mv "$A.new" "$A.info" \
    || stop "attempt $K of $NAME could not be written down in $WORK; nothing was measured"
  PART="$1"
}

# tagged TAGS: what the launch printed, each line with the launch it belongs to.
tagged() {
  sed -e "s/^${REC}_config /${REC}_config $1 /" -e "s/^${REC}_dir /${REC}_dir ${1% at=*} /" \
      -e "s/^$REC /$REC ${1% at=*} /" "$A.last" | grep -E "^$REC(_config|_dir)? "
}
# one RECORDS WHAT TAGS COMMAND...: one launch. Its records count only when it
# ended well and printed them all; otherwise the attempt ends here.
one() {
  want="$1"; what="$2"; tags="$3"; shift 3
  case "$(power)" in *"AC Power"*) ;; *) early "the charger was not connected before $NAME, $what" ;; esac
  tags="$tags at=$(date +%H:%M:%S)"
  sudo -n "$@" > "$A.last" 2>&1
  rc=$?
  n=$(records "$A.last"); d=$(grep -c '^bd_dir ' "$A.last"); c=$(grep -c "^${REC}_config " "$A.last")
  [ "$REC" = bd ] && dirs=$EPOCHS || dirs=0
  if [ "$rc" -ne 0 ] || [ "$n" -ne "$want" ] || [ "$d" -ne "$dirs" ] || [ "$c" -ne 1 ] \
     || ! sound "$A.last" || ! ended "$A.last"; then
    early "$NAME, $what: exit $rc with $n records and $d order lines"
  fi
  size=$(wc -c < "$A.raw"); shut=$(closed)
  tagged "$tags" >> "$A.raw"
  tail -c +$(( size + 1 )) "$A.raw" > "$A.new"
  # all of it is there; only then is the launch closed
  tagged "$tags" | cmp -s - "$A.new" \
    && echo "${REC}_done ${tags% at=*} ended=$(now) seconds=$(date +%s) power=[$(power)]" >> "$A.raw" \
    && ended "$A.raw" && [ "$(closed)" -eq $(( shut + 1 )) ] \
    || early "$NAME, $what: its records could not be written in full; is the disk full?"
  : > "$A.last"
}

# The three files an attempt can leave behind, and what becomes of them.
results_page() {
  if [ "$PART" = h94 ]; then
    echo "H94: THE RUN-LENGTH SWEEP WITH ITS RECORDS KEPT. Apple M4."
  else
    echo "H93: THE FOUR SHORT SWEEPS WITH EVERY CONTENDED EPOCH ABOVE 200 MS. Apple M4."
  fi
  echo "Thresholds and analysis fixed before the run, in the commit named under REGISTERED."
  echo
  sed -e '/^SECONDS /d' -e "s/^\(POWER .*\)$/\1 end [$off]/" "$A.info"
  echo "ENDED   : $over , the last launch"
  echo "ELAPSED : $(( s / 60 ))m $(( s % 60 ))s"
  [ -z "$1" ] || echo "SAVED   : after an interruption that came when all records were in: $1"
  echo
  if [ "$PART" = h94 ]; then
    echo "COMMAND : sudo titan-stream N 3 pmu , N = $COUNTS"
    echo "LAUNCHES: $LAUNCHES at each of 4 message counts, taking turns in four orders, 3 epochs, 13 cells"
    echo "RECORDS : $nrec, each with msg_cycles, msg_instructions, msg_l1d_miss, msg_br_mispred and core_ghz"
  else
    echo "COMMAND : sudo titan-barrier $N $EPOCHS pmu trafficprobe SWEEP orderprobe , plus revfirst on half of the launches; SWEEP = $SWEEPS"
    echo "LAUNCHES: $LAUNCHES of each sweep, taking turns in four orders, $EPOCHS epochs, two in each arm order, 32 cells"
    echo "RECORDS : $nrec, each with msg_cycles, msg_l1d_writeback, msg_l1d_refill, msg_ldst_wait_cycles and core_ghz"
  fi
  echo "PRIVILEGE: run under sudo, which the kperf counters require"
  echo
  cat "$A.raw"
}
stopped_page() {
  echo "AN ATTEMPT AT $NAME THAT ENDED EARLY, kept unedited. No verdict uses it."
  echo "REASON  : $1"
  [ -z "$whence" ] || echo "STARTED : not kept, its header was lost; the time in the name of this file is the time $whence"
  sed '/^SECONDS /d' "$A.info"
  echo "KEPT    : $at , $nrec records of $ALL, $(closed) finished launches of $RUNS, power then [$pow]"
  echo
  cat "$A.raw"
  if [ -s "$A.last" ]; then echo; echo "THE LAUNCH THAT WAS RUNNING, all it printed:"; cat "$A.last"; fi
}
place() {          # the file's place, the commit's title and its text
  if [ "$2" = results ]; then
    echo "results/${day}_m4_${PART}_$KIND.txt"
    if [ "$PART" = h94 ]; then
      echo "H94 data: the run-length sweep with its records kept, $LAUNCHES launches at each of four counts"
    else
      echo "H93 data: the four short sweeps with every contended epoch above 200 ms, $LAUNCHES launches of each"
    fi
    echo "Raw records and the derived statistics from scripts/${PART}_verdicts.py, unedited. The verdict, and the manuscript counts this file changes, go in the next commit."
  else
    echo "results/${day}_m4_stopped_$PART-$clock.txt"
    echo "$NAME: the attempt of $day ${began#* } ended early, kept unedited"
    echo "$1"
  fi
}

# settle WHY: the measuring is over. With all its launches closed the attempt leaves
# its results file; otherwise everything it has, under a name of its own. A file that
# is not exactly what it should be is not used: deliver then finds no place for it.
settle() {
  rm -f "$A.file" "$A.out"
  began="$(sed -n 's/^STARTED : \([-0-9]*\) \([:0-9]*\) .*/\1 \2/p' "$A.info")"; whence=""
  # Its start was lost with its header: the time of its own announcement, the last one of this
  # part, which was pushed just before the attempt began; failing that, the time of saving.
  if [ -z "$began" ]; then
    began="$(git log --format='%cd %s' --date=format:'%Y-%m-%d %H:%M:%S' \
      | sed -n "/^[-0-9]* [:0-9]* $NAME: attempt [0-9]* starts\$/{s/^\([-0-9]* [:0-9]*\) .*/\1/;p;q;}")"
    whence="of the commit that announced it"
    [ -n "$began" ] || { began="$(date '+%Y-%m-%d %H:%M:%S')"; whence="at which it was saved"; }
  fi
  day="${began% *}"; clock="$(echo "${began#* }" | tr -d :)"
  nrec=$(records "$A.raw"); at="$(now)"; pow="$(power)"
  if whole; then
    final="$(grep "^${REC}_done " "$A.raw" | tail -n 1)"
    off="$(echo "$final" | sed 's/.* power=\[\(.*\)\]$/\1/')"
    over="$(echo "$final" | sed 's/.* ended=\(.*\) seconds=.*/\1/')"
    s=$(( $(echo "$final" | sed 's/.* seconds=\([0-9]*\) power=.*/\1/') - $(sed -n 's/^SECONDS : //p' "$A.info") ))
    left=results; put "$A.new" results_page "$1"
  else
    left=stopped; put "$A.new" stopped_page "$1"
  fi && mv "$A.new" "$A.file" && put "$A.new" place "$1" "$left" && mv "$A.new" "$A.out"
}

judged_page() {
  cat "$A.file"
  echo
  echo "DERIVED STATISTICS, appended unedited by scripts/${PART}_verdicts.py from the"
  echo "records above, with its own parsing, its own median and its own exact"
  echo "two-sided sign test."
  echo
  printf '%s' "$SAID"
  [ "$ANALYSIS" -eq 0 ] || echo "THE ANALYSIS ENDED WITH CODE $ANALYSIS; the records above are complete."
}

# saved: the last commit about this part is a file and not the start of an attempt.
# Git alone is asked: a power cut can damage what an attempt left here after its file
# was committed, and the same records must not go out a second time under another name.
saved() {
  case "$(git log --format=%s | sed -n "/^$NAME[: ]/{p;q;}")" in ""|*" starts") return 1 ;; esac
}
# arrive: push what is committed, and only then forget the attempt.
arrive() {
  send || { echo "COMMITTED, NOT YET ON GITHUB: the file of $NAME"; return 1; }
  PART=""                   # first, so that a Ctrl-C from here on has nothing to settle
  rm -f "$A.info"; rm -f "$A".*
  echo "== on GitHub as $(git rev-parse --short HEAD): $NAME =="
}

# deliver: put the file in results/, commit it alone, push it.
deliver() {
  ANALYSIS=0
  [ -s "$A.file" ] && [ -s "$A.out" ] || { echo "NOT WRITTEN: the file of $NAME; is the disk full?"; return 1; }
  { IFS= read -r OUT; IFS= read -r TITLE; IFS= read -r TEXT; } < "$A.out"
  case "$OUT" in
    results/*_m4_stopped_*) put "$A.new" cat "$A.file" || { echo "NOT COPIED: $OUT; is the disk full?"; return 1; } ;;
    *) # The analysis reads the file under its final name, which it prints. What it prints
       # is held in memory until it has ended, so a full disk cannot cut it short.
       NAMED="$WORK/$(basename "$OUT")"
       put "$NAMED" cat "$A.file" || { rm -f "$NAMED"; echo "NOT COPIED: $OUT; is the disk full?"; return 1; }
       SAID="$(python3 -I "scripts/${PART}_verdicts.py" "$NAMED" 2>&1; echo "CODE $?")"
       rm -f "$NAMED"
       ANALYSIS="${SAID##*CODE }"; SAID="${SAID%CODE *}"
       # killed, not ended: nothing is published, and the next start runs it again
       [ "$ANALYSIS" -lt 126 ] 2>/dev/null || { ANALYSIS=0; echo "NOT ANALYSED: $OUT"; return 1; }
       put "$A.new" judged_page || { echo "NOT WRITTEN: $OUT; is the disk full?"; return 1; } ;;
  esac
  mv "$A.new" "$OUT"
  git add -- "$OUT" && git commit -q -m "$TITLE" -m "$TEXT" -- "$OUT" \
    || { echo "NOT COMMITTED: $OUT"; return 1; }
  arrive
}
# finish: every launch of this part ended well.
finish() {
  whole || early "$NAME has $(records "$A.raw") records of $ALL and $(closed) finished launches of $RUNS"
  settle ""
  deliver || stop "$NAME is measured and not saved yet. $AGAIN"
  [ "$ANALYSIS" -eq 0 ] || stop "the analysis of $OUT ended with code $ANALYSIS; its data is on GitHub"
}
# there FILES NAME: the part really left its results file. A bash newer than the
# Mac's own can drop out of a whole block when a signal meets it inside a command
# substitution, and must not walk on to the next part then.
there() {
  for f in $1; do [ -f "$f" ] && return 0; done
  stop "$2 has no results file. $AGAIN"
}
AGAIN="Nothing is lost: run the same command again and it goes on from there"

# early WHY: the attempt under way ends here.
early() {
  trap '' INT TERM HUP
  echo "$1" > "$A.why"
  settle "$1"
  deliver || stop "$1; and what it left is not saved yet. $AGAIN"
  stop "$1. What it had measured is in $OUT"
}
quit() {
  trap '' INT TERM HUP
  [ -n "$PART" ] && [ -f "$A.info" ] || stop "$1"
  [ -s "$A.out" ] && { echo "$1 while it was being saved" > "$A.why"; stop "$1 while saving $NAME. $AGAIN"; }
  early "$1"
}
listen() {
  trap 'quit "stopped by the keyboard"' INT
  trap 'quit "stopped by a signal, for instance a closed window"' TERM HUP
}
verdicts() {
  echo
  echo "================ COPY FROM HERE ================"
  for f in results/*_m4_h94_runlength.txt results/*_m4_h93_longsweeps.txt; do
    [ -f "$f" ] || continue
    echo "$f"
    sed -n '/^STARTED/,/^ELAPSED/p' "$f"
    sed -n '/^REGISTERED VERDICTS/,/^DERIVED KEYS/p' "$f" | grep -v '^DERIVED KEYS'
  done
  echo "================= TO HERE ====================="
}

[ "$(uname)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] || stop "run this on the M4"
for h in 93 94; do
  [ -f "scripts/h${h}_verdicts.py" ] && grep -q "^| H$h |" docs/experiments.md \
    || stop "run from the titan-hft root, after the H93 and H94 registration commit"
done
mkdir -p "$WORK"
# One run on this Mac at a time, also from a second clone: the second mark lives in
# the user's own temporary folder, which macOS names whatever TMPDIR says.
RUNPID="$(getconf DARWIN_USER_TEMP_DIR 2>/dev/null || echo /tmp/)titan-hft-run_h93_h94.pid"
for P in "$(cat "$WORK/run.pid" 2>/dev/null)" "$(cat "$RUNPID" 2>/dev/null)"; do
  if [ -n "$P" ] && [ "$P" != "$$" ]; then
    case "$(ps -p "$P" -o command= 2>/dev/null)" in
      *run_h93_h94*) stop "this script is already running in another window; leave it alone" ;;
    esac
  fi
done
echo $$ > "$WORK/run.pid" && echo $$ > "$RUNPID" || stop "cannot write in $WORK or in $(dirname "$RUNPID")"
# A git that was killed leaves its lock behind. A lock is moved away only if it was
# there two seconds ago and no git is running now, so never one that a live git holds.
if [ -n "$(find .git -name '*.lock' -type f)" ]; then
  : > "$WORK/look"; sleep 2
  if ! pgrep -x git >/dev/null 2>&1; then
    find .git -name '*.lock' -type f ! -newer "$WORK/look" | while IFS= read -r l; do
      echo "moved a leftover git lock away: $l"; mv "$l" "$WORK/$(basename "$l").$(date +%s)"
    done
  fi
  rm -f "$WORK/look"
fi
[ "$(git config user.name)" = "$(git log -1 --format=%an)" ] || stop "git on this Mac would sign with another name than the last commit's"
git fetch -q origin || stop "cannot reach GitHub"
# An announcement that never arrived, or one that arrived without word: the
# files are the same and only empty commits differ. GitHub's side is the true one.
if [ "$(git rev-parse HEAD)" != "$(git rev-parse origin/main)" ] \
   && [ "$(git rev-parse 'HEAD^{tree}')" = "$(git rev-parse 'origin/main^{tree}')" ] \
   && [ "$(git log --format=%s HEAD...origin/main | grep -vc '^H9[34]: attempt [0-9]* starts$')" = 0 ]; then
  git reset -q --soft origin/main
fi
for h in h94 h93; do
  [ -f "$WORK/attempt-$h.info" ] || [ -s "$WORK/attempt-$h.raw" ] || { rm -f "$WORK/attempt-$h".*; continue; }
  use "$h"
  echo "== $NAME: an earlier attempt was interrupted; saving what it left =="
  if saved; then arrive || stop "$NAME is not saved yet. $AGAIN"; continue; fi
  # a file that reached results/ and no commit is set aside; it is made anew
  for f in results/*_m4_"${PART}_$KIND".txt results/*_m4_stopped_"$PART"-*.txt; do
    if [ -f "$f" ] && ! git cat-file -e "HEAD:$f" 2>/dev/null; then
      git rm -q --cached -- "$f" 2>/dev/null; mv "$f" "$WORK/"
    fi
  done
  why="$(cat "$A.why" 2>/dev/null)"
  settle "${why:-it ended without giving its reason (a power cut, a crash, a closed window or a full disk)}"
  deliver || stop "$NAME is not saved yet. $AGAIN"
done
START="$(git rev-parse HEAD)"
[ "$START" = "$(git rev-parse origin/main)" ] || stop "this Mac and GitHub's main differ; run: git push origin main"
[ -z "$(git status --porcelain)" ] || stop "working tree is not clean"
HAVE94=0; ls results/*_m4_h94_runlength.txt >/dev/null 2>&1 && HAVE94=1
HAVE93=0; ls results/*_m4_h93_longsweeps.txt >/dev/null 2>&1 && HAVE93=1
[ "$HAVE94$HAVE93" = 11 ] && { echo "== both parts are done =="; verdicts; exit 0; }
REG="$(git log -1 --format=%H -- scripts/h93_verdicts.py scripts/h94_verdicts.py docs/experiments.md)"
for app in "Google Chrome" Safari firefox "Microsoft Edge" "Brave Browser" Arc Opera; do
  pgrep -x "$app" >/dev/null 2>&1 && stop "$app is running; quit it (Command and Q), then run the same command again"
done
[ "$(df -Pk . | awk 'NR == 2 { print $4 }')" -gt 1048576 ] \
  || stop "less than 1 GB of this disk is free; make room, then run the same command again"
PRE="$(bash scripts/preflight.sh)" || { echo "$PRE"; stop "the preflight refused; fix what it names, then run the same command again"; }
case "$PRE" in *"LOWPOWER: 1"*) stop "Low Power Mode is on; turn it off (System Settings, Battery, Low Power Mode: Never), then run the same command again" ;; esac

# GitHub's own time for the first push that carried the registration, for the header.
SEEN="$(curl -fsS -m 20 'https://api.github.com/repos/Nayan991111/titan-hft/activity?per_page=100' 2>/dev/null \
  | python3 -I -c 'import json, subprocess, sys
try:
    rows = json.load(sys.stdin)
except ValueError:
    rows = []
for r in sorted(rows, key=lambda r: r["timestamp"]):
    if r["ref"] == "refs/heads/main" and subprocess.run(
            ["git", "merge-base", "--is-ancestor", sys.argv[1], r["after"]], capture_output=True).returncode == 0:
        print(r["timestamp"])
        break' "$REG" 2>/dev/null)" || SEEN=""

echo "== build =="
cargo build --release -q || stop "build failed"
BARRIER=./target/release/titan-barrier
STREAM=./target/release/titan-stream
[ -x "$BARRIER" ] && [ -x "$STREAM" ] || stop "the two programs were not built"

echo "== the counters need root: password once =="
sudo -v || stop "sudo refused"
( while kill -0 $$ 2>/dev/null; do sudo -n true 2>/dev/null; sleep 50; done ) &
KEEP=$!
caffeinate -i -w $$ &
trap 'kill $KEEP 2>/dev/null' EXIT
listen

if [ "$HAVE94" = 1 ]; then
  echo "== H94 already has its results file; skipped =="
else
  echo "== H94: the run-length sweep, $(( LAUNCHES * 4 )) launches, about 8 minutes =="
  begin h94
  for i in $(seq 1 $LAUNCHES); do
    for C in $(turn "$i" $COUNTS); do
      one 39 "$C messages, launch $i" "launch=$i" "$STREAM" "$C" 3 pmu
    done
    echo "  round $i of $LAUNCHES done, all four counts, $(( ($(date +%s) - T0) / 60 )) min elapsed"
  done
  finish
fi
there "results/*_m4_h94_runlength.txt" H94

if [ "$HAVE93" = 0 ]; then
  echo "== H93: four sweeps of $LAUNCHES launches, $N messages, about 46 minutes. Leave the Mac alone =="
  begin h93
  for i in $(seq 1 $LAUNCHES); do
    # reversed half first in 10 of 20 launches, two or three times in each of the four orders
    FLIP=""; [ $(( (i + (i - 1) / 4) % 2 )) -eq 0 ] && FLIP="revfirst"
    for S in $(turn "$i" $SWEEPS); do
      case "$S" in capfine) want=40 ;; ordsweep) want=24 ;; *) want=32 ;; esac
      # shellcheck disable=SC2086
      one "$want" "$S, launch $i" "sweep=$S launch=$i" \
        "$BARRIER" "$N" "$EPOCHS" pmu trafficprobe "$S" orderprobe $FLIP
    done
    E=$(( $(date +%s) - T0 ))
    printf '  round %2d of %d done, %d min elapsed, about %d min left\n' "$i" "$LAUNCHES" $(( E / 60 )) $(( E * (LAUNCHES - i) / i / 60 ))
  done
  finish
fi
there "results/*_m4_h93_longsweeps.txt" H93
verdicts
