#!/bin/sh
# Builds the game in the current directory and puts it on a Playdate that's connected over USB
# and unlocked: path/to/playdate/install.sh [run]
#
# With `run`, it starts the game too. A saved game on the Playdate stays as it is.
set -eu
lib=$(cd "$(dirname "$0")" && pwd)
case "${1:-}" in ''|run) ;; *) echo "usage: install.sh [run]" >&2; exit 2 ;; esac
[ -f Source/pdxinfo ] || { echo "run this in a game's folder, with Source/pdxinfo" >&2; exit 1; }
[ "$(uname)" = Darwin ] || { echo "this needs macOS" >&2; exit 1; }
SDK=${PLAYDATE_SDK_PATH:-$(sed -n 's/^SDKRoot[[:space:]]*//p' "$HOME/.Playdate/config" 2>/dev/null || true)}
[ -x "$SDK/bin/pdutil" ] || { echo "Playdate SDK not found; set PLAYDATE_SDK_PATH" >&2; exit 1; }
disk=/Volumes/PLAYDATE
app=$(sed -n 's/^name=//p' Source/pdxinfo | tr -d ' ').pdx
[ "$app" != .pdx ] || { echo "Source/pdxinfo needs a name" >&2; exit 1; }

port() { ls /dev/cu.usbmodemPD* 2>/dev/null | head -1; }
connected() { [ -n "$(port)" ]; }
mounted() { [ -d $disk/Games ]; }
id() { sed -n 's/^bundleID=//p' "$1/pdxinfo" 2>/dev/null || true; }
# until_true <seconds> <command...>
until_true() {
	left=$1; shift
	until "$@"; do
		left=$((left - 1))
		[ $left -gt 0 ] || return 1
		sleep 1
	done
}

# Before the build, which takes longer.
mounted || connected || { echo "no Playdate found; connect one over USB and unlock it" >&2; exit 1; }
PD_OUT=build/Install.pdx "$lib/build.sh" device

if ! mounted; then
	"$SDK/bin/pdutil" "$(port)" datadisk
	until_true 30 mounted || { echo "the Playdate's disk didn't appear; is it unlocked?" >&2; exit 1; }
fi
old=$disk/Games/$app
if [ -e "$old" ] && [ "$(id "$old")" != "$(id build/Install.pdx)" ]; then
	echo "$old is a different game, so it was left alone; the disk is still mounted" >&2
	exit 1
fi
rm -rf "$old"
cp -R build/Install.pdx "$old"
diff -r build/Install.pdx "$old" >&2 || { echo "the copy on the Playdate is not the same" >&2; exit 1; }
sync
diskutil eject $disk >/dev/null
echo "installed $app"
until_true 30 connected || { echo "the Playdate didn't come back after ejecting its disk" >&2; exit 1; }
if [ "${1:-}" = run ]; then
	sleep 2
	"$SDK/bin/pdutil" "$(port)" run "/Games/$app"
fi
