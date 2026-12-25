#!/bin/sh
# Records docs/updog.gif: the autopilot plays in Playdate Simulator.
# Usage: tools/gif.sh [seed, 1 to 9]. Needs macOS and Python 3.
set -eu
cd "$(dirname "$0")/.."
SDK=${PLAYDATE_SDK_PATH:-$(sed -n 's/^SDKRoot[[:space:]]*//p' "$HOME/.Playdate/config")}
id=com.kubukoz.updog.capture
data="$SDK/Disk/Data/$id"
# `autoplay` puts the autopilot in charge, and its one character is the seed.
mkdir -p build/autoplay docs
printf '%s' "${1:-7}" >build/autoplay/autoplay
sed "s/^bundleID=.*/bundleID=$id/" Source/pdxinfo >build/autoplay/pdxinfo
PD_CFLAGS="-DPDB_CAPTURE=600" PD_ASSETS=build/autoplay PD_OUT=build/Capture.pdx ../../playdate/build.sh sim
# `done` is an empty folder that says the recording is over.
[ ! -d "$data/done" ] || rmdir "$data/done"
"$SDK/bin/Playdate Simulator.app/Contents/MacOS/Playdate Simulator" "$PWD/build/Capture.pdx" >build/capture.log 2>&1 &
pid=$!
trap 'kill -9 $pid 2>/dev/null || true' EXIT # It ignores a plain kill.
i=0
until [ -d "$data/done" ]; do
	i=$((i + 1))
	[ $i -le 50 ] && kill -0 $pid 2>/dev/null || { echo "the Simulator did not finish recording" >&2; exit 1; }
	sleep 1
done
mv "$data/frames" build/frames
python3 ../bloodstream/tools/gif.py build/frames docs/updog.gif
