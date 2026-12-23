#!/bin/sh
# Tests the library:
#
#   ./test.sh                  the bindings are current, the Blood tests, the self test in the Simulator
#   ./test.sh device           the self test on a Playdate connected over USB and unlocked
#   ./test.sh network          HTTP and TCP in the Simulator; you have to click Allow
#   ./test.sh device network   HTTP and TCP on a Playdate; you have to press Allow
#
# On a Playdate this installs a test game, runs it, and removes it and its data again.
set -eu
cd "$(dirname "$0")"
PATH="$HOME/.blood/bin:$PATH"
SDK=${PLAYDATE_SDK_PATH:-$(sed -n 's/^SDKRoot[[:space:]]*//p' "$HOME/.Playdate/config" 2>/dev/null || true)}
[ -x "$SDK/bin/pdutil" ] || { echo "Playdate SDK not found; set PLAYDATE_SDK_PATH" >&2; exit 1; }
where=sim test=selftest
for arg; do
	case "$arg" in
	device) where=device ;;
	network) test=network ;;
	*) sed -n '2,9s/^# \{0,1\}//p' "$0" >&2; exit 2 ;;
	esac
done
root=$PWD
app=$(sed -n 's/^name=//p' "examples/$test/Source/pdxinfo" | tr -d ' ').pdx
id=$(sed -n 's/^bundleID=//p' "examples/$test/Source/pdxinfo")
results=$root/examples/$test/build/results-$where.txt
patience=20
[ $test = selftest ] || patience=90

# until_true <seconds> <command...>
until_true() {
	left=$1; shift
	until "$@"; do
		left=$((left - 1))
		[ $left -gt 0 ] || return 1
		sleep 1
	done
}

if [ $where$test = simselftest ]; then
	python3 playdate/tools/gen_bindings.py --check "$SDK" | head -1
	blood check
	blood test bloodstream
fi
(cd "examples/$test" && ../../playdate/build.sh $where 2>&1) >"$root/build.log" || { cat "$root/build.log"; rm "$root/build.log"; exit 1; }
rm -f "$root/build.log" "$results"
[ $test = selftest ] || echo "allow the connections when asked"

if [ $where = sim ]; then
	data=$SDK/Disk/Data/$id
	rm -rf "$data"
	"$SDK/bin/Playdate Simulator.app/Contents/MacOS/Playdate Simulator" "$root/examples/$test/$app" \
		>"examples/$test/build/simulator.log" 2>&1 &
	pid=$!
	trap 'kill -9 $pid 2>/dev/null || true' EXIT # It ignores a plain kill.
	finished() { [ -d "$data/done" ] || ! kill -0 $pid 2>/dev/null; }
	until_true $patience finished || true
	[ ! -f "$data/results.txt" ] || cp "$data/results.txt" "$results"
else
	disk=/Volumes/PLAYDATE
	port=$(ls /dev/cu.usbmodemPD* 2>/dev/null | head -1 || true)
	mount_disk() {
		[ -d $disk/Games ] || "$SDK/bin/pdutil" "$port" datadisk
		until_true 30 test -d $disk/Games || { echo "the Playdate's disk didn't appear" >&2; exit 1; }
	}
	unmount_disk() {
		sync
		diskutil eject $disk >/dev/null
		until_true 30 test -e "$port" || { echo "the Playdate didn't come back" >&2; exit 1; }
		sleep 2
	}
	[ -n "$port" ] || { echo "no Playdate found; connect one over USB and unlock it" >&2; exit 1; }
	mount_disk
	rm -rf "$disk/Games/$app" "${disk:?}/Data/${id:?}"
	cp -R "examples/$test/$app" $disk/Games/
	errors=$(wc -c <$disk/errorlog.txt 2>/dev/null || echo 0)
	crashes=$(wc -c <$disk/crashlog.txt 2>/dev/null || echo 0)
	unmount_disk
	"$SDK/bin/pdutil" "$port" run "/Games/$app"
	# Nothing says when it's done, and mounting the disk stops it.
	if [ $test = selftest ]; then sleep 8; else printf 'press Return here once the Playdate says "done": '; read -r _; fi
	mount_disk
	[ ! -f "$disk/Data/$id/results.txt" ] || cp "$disk/Data/$id/results.txt" "$results"
	tail -c +$((errors + 1)) $disk/errorlog.txt 2>/dev/null || true
	tail -c +$((crashes + 1)) $disk/crashlog.txt 2>/dev/null || true
	rm -rf "$disk/Games/$app" "${disk:?}/Data/${id:?}"
	unmount_disk
fi

[ -f "$results" ] || { echo "the test left no results" >&2; exit 1; }
if [ $test = selftest ]; then
	grep '^FAIL' "$results" || true
	tail -1 "$results"
	python3 examples/selftest/coverage.py
	grep -q '^[0-9]* passed, 0 failed$' "$results" || { echo "failed; everything is in $results" >&2; exit 1; }
else
	cat "$results"
	grep -q '^http ok$' "$results" && grep -q '^tcp ok$' "$results" || { echo "failed" >&2; exit 1; }
fi
