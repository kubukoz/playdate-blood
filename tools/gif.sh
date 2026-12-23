#!/bin/sh
# Records docs/bloodstream.gif: the autopilot plays a capture build in Playdate Simulator.
# Usage: tools/gif.sh [seed]. Needs macOS and Python 3.
set -eu
cd "$(dirname "$0")/.."
SDK=${PLAYDATE_SDK_PATH:-$(sed -n 's/^SDKRoot[[:space:]]*//p' "$HOME/.Playdate/config")}
id=com.kubukoz.bloodstream.capture
data="$SDK/Disk/Data/$id"
BS_CFLAGS="-DBS_CAPTURE=${1:-7}" BS_OUT=build/Capture.pdx ./build.sh sim
sed -i '' "s/^bundleID=.*/bundleID=$id/" build/Capture.pdx/pdxinfo
rm -rf "$data"
"$SDK/bin/Playdate Simulator.app/Contents/MacOS/Playdate Simulator" "$PWD/build/Capture.pdx" >build/capture.log 2>&1 &
pid=$!
trap 'kill -9 $pid 2>/dev/null || true' EXIT # It ignores a plain kill.
i=0
until [ -d "$data/done" ]; do
	i=$((i + 1))
	[ $i -le 50 ] || { echo "the Simulator did not finish recording" >&2; exit 1; }
	sleep 1
done
mkdir -p docs
python3 tools/gif.py "$data/frames" docs/bloodstream.gif
rm -rf "$data"
