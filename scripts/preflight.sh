#!/bin/bash
# preflight: run before any new measurement. It refuses to start while something the
# README says must be quit is still running, or while the Mac is on battery, and it prints
# the toolchain and machine state for the results header. It changes nothing. See D102.
# A process is named by its PID and program name only, never by its argument list, which
# can carry an installation identifier and the home folder's path. See D104.
# Usage: scripts/preflight.sh && <the measurement command>
set -u
fail=0
refuse() { echo "PREFLIGHT REFUSED: $1"; fail=1; }

docker=""
for pid in $(pgrep -f 'com\.docker|/Docker\.app/' 2>/dev/null); do
  prog=$(ps -p "$pid" -o comm= 2>/dev/null) || continue
  [ -n "$prog" ] && docker="$docker${docker:+, }$pid $(basename "$prog")"
done
[ -n "$docker" ] && refuse "Docker is running ($docker); quit Docker Desktop (whale menu, Quit Docker Desktop), then stop any process listed"
pgrep -x powermetrics >/dev/null 2>&1 && refuse "powermetrics is running"
pgrep -x Instruments >/dev/null 2>&1 && refuse "Instruments is running"
pmset -g batt 2>/dev/null | head -1 | grep -q "AC Power" || refuse "not on wall power"
[ "$fail" = 0 ] || exit 1

echo "PREFLIGHT OS      : ProductVersion $(sw_vers -productVersion), BuildVersion $(sw_vers -buildVersion)"
echo "PREFLIGHT CLT     : $(pkgutil --pkg-info=com.apple.pkg.CLTools_Executables 2>/dev/null | awk '/^version:/{print $2}')"
echo "PREFLIGHT CLANG   : $(clang --version 2>/dev/null | head -1)"
echo "PREFLIGHT LD      : $(ld -v 2>&1 | head -1)"
echo "PREFLIGHT RUSTC   : $(rustc --version 2>/dev/null)"
echo "PREFLIGHT POWER   : $(pmset -g batt | head -1)"
echo "PREFLIGHT LOADAVG : $(sysctl -n vm.loadavg 2>/dev/null)"
lowpower=$(pmset -g 2>/dev/null | awk '$1 == "lowpowermode" {print $2; exit}')
echo "PREFLIGHT LOWPOWER: ${lowpower:-not reported by pmset} (recorded, not checked)"
echo "PREFLIGHT CLEAR   : no Docker, powermetrics or Instruments process; on wall power"
