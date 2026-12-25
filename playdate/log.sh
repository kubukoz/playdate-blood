#!/bin/sh
# Shows what a game logs with `System.log`, live, from a Playdate that's connected over USB and
# unlocked: path/to/playdate/log.sh [errors]
#
# With `errors`, it shows the last errors and the last crash that the Playdate noted instead. That
# mounts its disk, which stops the game. In a game's folder it also says which function a crash was
# in, going by the last build there for the device.
set -eu
case "${1:-}" in ''|errors) ;; *) echo "usage: log.sh [errors]" >&2; exit 2 ;; esac
[ "$(uname)" = Darwin ] || { echo "this needs macOS" >&2; exit 1; }
disk=/Volumes/PLAYDATE

port() { ls /dev/cu.usbmodemPD* 2>/dev/null | head -1; }
connected() { [ -n "$(port)" ]; }
mounted() { [ -d $disk/Games ]; }
# until_true <seconds> <command...>
until_true() {
	left=$1; shift
	until "$@"; do
		left=$((left - 1))
		[ $left -gt 0 ] || return 1
		sleep 1
	done
}

if [ "${1:-}" = errors ]; then
	SDK=${PLAYDATE_SDK_PATH:-$(sed -n 's/^SDKRoot[[:space:]]*//p' "$HOME/.Playdate/config" 2>/dev/null || true)}
	[ -x "$SDK/bin/pdutil" ] || { echo "Playdate SDK not found; set PLAYDATE_SDK_PATH" >&2; exit 1; }
	if ! mounted; then
		connected || { echo "no Playdate found; connect one over USB and unlock it" >&2; exit 1; }
		"$SDK/bin/pdutil" "$(port)" datadisk
		until_true 30 mounted || {
			echo "the Playdate's disk didn't appear; is it unlocked, or still showing a crash?" >&2; exit 1; }
	fi
	echo "== errors"
	tail -n 20 $disk/errorlog.txt 2>/dev/null || echo "none"
	echo "== the last crash"
	crash=$(awk '/^--- /{ text = "" } { text = text $0 "\n" } END { printf "%s", text }' $disk/crashlog.txt 2>/dev/null || true)
	echo "${crash:-none}"
	sync
	diskutil eject $disk >/dev/null
	# Games are loaded at 0x90000000.
	at=$(printf '%s\n' "$crash" | sed -n 's/.*pc:9\([0-9a-f]\{7\}\).*/\1/p')
	if [ -n "$at" ] && [ -f build/stage/pdex.elf ]; then
		where=$(arm-none-eabi-addr2line -f -e build/stage/pdex.elf "0x$at" | head -1 | sed 's/[$][0-9a-f]*\(\.[a-z0-9.]*\)\{0,1\}$//; s/^blood[$][^.]*_//')
		echo "If that was this game, as it was last built here, it was in $where."
	fi
	exit 0
fi

mounted && { echo "the Playdate's disk is mounted; eject it first" >&2; exit 1; }
connected || echo "waiting for a Playdate; connect one over USB and unlock it" >&2
while :; do
	until connected; do sleep 0.2; done
	# The settings last for as long as the port is open.
	if { exec 3<>"$(port)"; } 2>/dev/null && stty raw -echo <&3 2>/dev/null; then
		echo "listening; press Ctrl-C to stop" >&2
		perl -MPOSIX=strftime -ne 'BEGIN { $| = 1 } s/\r//g; print strftime("%H:%M:%S ", localtime), $_ if /\S/' <&3 || true
		echo "the Playdate went away; waiting for it to come back" >&2
	fi
	exec 3>&- || true
	sleep 1
done
