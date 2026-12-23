#!/bin/sh
# Tests the library:
#
#   ./test.sh                  the bindings are current, the Blood tests, the self test in the Simulator
#   ./test.sh device           the self test on a Playdate connected over USB and unlocked
#   ./test.sh network          HTTP and TCP in the Simulator; press A when it asks for access
#   ./test.sh device network   HTTP and TCP on a Playdate; press A when it asks for access
#
# The network test talks to a small server on this computer, so a Playdate has to be on the same
# network, and to example.com.
#
# On a Playdate this installs a test game, runs it, and removes it and its data
# again, apart from your answer about internet access.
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
	*) sed -n '2,13s/^# \{0,1\}//p' "$0" >&2; exit 2 ;;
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
pid= server=
trap 'kill -9 $pid $server 2>/dev/null || true' EXIT # The Simulator ignores a plain kill.
assets=
if [ $test = network ]; then
	assets=$root/examples/network/build/assets
	told=$root/examples/network/build/told
	rm -rf "$assets" "$told"
	mkdir -p "$assets"
	address=127.0.0.1
	[ $where = sim ] || address=$(ipconfig getifaddr en0 || ipconfig getifaddr en1) || { echo "this computer has no network address" >&2; exit 1; }
	# macOS's own Python, which its firewall lets through.
	/usr/bin/python3 examples/network/server.py "$address" "$assets/server" "$told" >examples/network/build/server.log 2>&1 &
	server=$!
	until_true 10 test -s "$assets/server" || { cat examples/network/build/server.log >&2; exit 1; }
fi
(cd "examples/$test" && PD_ASSETS=$assets ../../playdate/build.sh $where 2>&1) >"$root/build.log" || { cat "$root/build.log"; rm "$root/build.log"; exit 1; }
rm -f "$root/build.log" "$results"
[ $test = selftest ] || echo "press A when it asks for internet access"

if [ $where = sim ]; then
	data=$SDK/Disk/Data/$id
	rm -rf "$data/done" "$data/results.txt" # Not all of it: the answer about internet access is there too.
	"$SDK/bin/Playdate Simulator.app/Contents/MacOS/Playdate Simulator" "$root/examples/$test/$app" \
		>"examples/$test/build/simulator.log" 2>&1 &
	pid=$!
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
	clear_test() {
		rm -rf "$disk/Games/$app"
		if [ $test = selftest ]; then rm -rf "${disk:?}/Data/${id:?}"
		else rm -rf "$disk/Data/$id/done" "$disk/Data/$id/results.txt" # Leaves the answer about internet access.
		fi
	}
	unmount_disk() {
		sync
		diskutil eject $disk >/dev/null
		until_true 30 test -e "$port" || { echo "the Playdate didn't come back" >&2; exit 1; }
		sleep 2
	}
	[ -n "$port" ] || { echo "no Playdate found; connect one over USB and unlock it" >&2; exit 1; }
	mount_disk
	clear_test
	cp -R "examples/$test/$app" $disk/Games/
	errors=$(wc -c <$disk/errorlog.txt 2>/dev/null || echo 0)
	crashes=$(wc -c <$disk/crashlog.txt 2>/dev/null || echo 0)
	unmount_disk
	"$SDK/bin/pdutil" "$port" run "/Games/$app"
	# Mounting the disk stops the game. The self test has no way to say that it's done.
	if [ $test = selftest ]; then sleep 8; else until_true $patience test -e "$told" || true; sleep 1; fi
	mount_disk
	[ ! -f "$disk/Data/$id/results.txt" ] || cp "$disk/Data/$id/results.txt" "$results"
	tail -c +$((errors + 1)) $disk/errorlog.txt 2>/dev/null || true
	tail -c +$((crashes + 1)) $disk/crashlog.txt 2>/dev/null || true
	clear_test
	unmount_disk
fi

[ -f "$results" ] || { echo "the test left no results" >&2; exit 1; }
if [ $test = network ]; then
	cat "$results"
else
	grep '^FAIL' "$results" || true
	tail -1 "$results"
	python3 examples/selftest/coverage.py
fi
grep -q '^[0-9]* passed, 0 failed$' "$results" || { echo "failed; everything is in $results" >&2; exit 1; }
