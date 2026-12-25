#!/bin/sh
# Builds the game in the current directory: path/to/playdate/build.sh [all|sim|device]
#
# The game's folder has package.blood and Source/pdxinfo; the result is <name>.pdx beside them.
# PD_CFLAGS adds flags for the C files here, PD_ASSETS a folder to lay over Source, and PD_OUT
# names another output.
set -eu
lib=$(cd "$(dirname "$0")" && pwd)
PATH="$HOME/.blood/bin:$PATH"
what=${1:-all}
case "$what" in all|sim|device) ;; *) echo "usage: build.sh [all|sim|device]" >&2; exit 2 ;; esac
[ -f package.blood ] && [ -f Source/pdxinfo ] || {
	echo "run this in a game's folder, with package.blood and Source/pdxinfo" >&2; exit 1; }
SDK=${PLAYDATE_SDK_PATH:-$(sed -n 's/^SDKRoot[[:space:]]*//p' "$HOME/.Playdate/config" 2>/dev/null || true)}
[ -d "$SDK/C_API" ] || { echo "Playdate SDK not found; set PLAYDATE_SDK_PATH" >&2; exit 1; }
CLANG=${CLANG:-clang}
GCC=${ARM_GCC:-arm-none-eabi-gcc}
CFLAGS="-O2 -Wall -Wextra -Wno-unused-parameter -DTARGET_EXTENSION=1 -I$SDK/C_API ${PD_CFLAGS:-}"
field() { sed -n "s/^[[:space:]]*$1: *\"\\([^\"]*\\)\".*/\\1/p" package.blood | head -1; }
package=$(field name)
entry=$(field entry)
[ -n "$package" ] && [ -n "$entry" ] || { echo "package.blood needs a name and an entry" >&2; exit 1; }
out=${PD_OUT:-$(sed -n 's/^name=//p' Source/pdxinfo | tr -d ' ').pdx}

rm -rf build/stage
mkdir -p build
cp -R Source build/stage
[ -z "${PD_ASSETS:-}" ] || cp -R "$PD_ASSETS/." build/stage/

# Compiles the C files here side by side: compile <folder> <compiler and flags>
compile() {
	dir=$1; shift; pids=
	for f in api extra net runtime; do
		"$@" -c "$lib/c/$f.c" -o "$dir/$f.o" & pids="$pids $!"
	done
	for p in $pids; do wait "$p"; done
}

if [ "$what" != device ]; then
	mkdir -p build/sim
	blood build "$package" --emit staticlib -o build/sim/libgame.a
	event=
	if nm build/sim/libgame.a 2>/dev/null | grep -q ' T _pd_game_event$'; then event=-DPDB_HAS_EVENT; fi
	# shellcheck disable=SC2086
	compile build/sim "$CLANG" $CFLAGS $event -DTARGET_SIMULATOR=1
	"$CLANG" -dynamiclib -Wl,-dead_strip -Wl,-exported_symbol,_eventHandler \
		-Wl,-exported_symbol,_eventHandlerShim -o build/stage/pdex.dylib \
		build/sim/api.o build/sim/extra.o build/sim/net.o build/sim/runtime.o build/sim/libgame.a
fi

if [ "$what" != sim ]; then
	# Blood has no Cortex-M target, so borrow its 32-bit one and let clang retarget the IR.
	rm -rf build/wasm-ir build/arm && mkdir -p build/arm
	BLOOD_CPU=-mno-simd128 blood build "$entry" --target wasm32-unknown-unknown \
		--emit ir -o build/wasm-ir
	for f in build/wasm-ir/*.ll; do
		awk -f "$lib/tools/retarget.awk" "$f" > "build/arm/$(basename "$f")"
	done
	for f in size start update; do
		grep -q "^define .*@pd_game_$f(" build/arm/*.ll || {
			echo "$entry has to call the pd_game_$f export, or the device build leaves it out" >&2; exit 1; }
	done
	event=
	if grep -q '^define .*@pd_game_event(' build/arm/*.ll; then event=-DPDB_HAS_EVENT; fi
	M7="-mthumb -mcpu=cortex-m7 -mfloat-abi=hard -mfpu=fpv5-sp-d16"
	# shellcheck disable=SC2086
	printf '%s\n' build/arm/*.ll | xargs -P 8 -I {} "$CLANG" --target=thumbv7em-none-eabihf $M7 -O2 \
		-mno-movt -ffp-contract=off -fno-builtin -ffunction-sections -fdata-sections \
		-Wno-override-module -fstack-usage -c {} -o {}.o
	# The console hangs without a word when the stack runs out. `main` never runs.
	cat build/arm/*.su | awk -F '\t' -v package="$package" -v entry="$entry" '
		$2 > 2000 {
			name = $1
			sub(/^.*:/, "", name); sub(/[$][0-9a-f]*$/, "", name)
			own = "blood$" package "_"
			if (index(name, own) == 1) name = substr(name, length(own) + 1)
			if (name != entry) print "warning: " name " takes " $2 " bytes of stack, and a Playdate has about 10,000 for everything"
		}' >&2
	# shellcheck disable=SC2086
	compile build/arm "$GCC" $M7 $CFLAGS $event -DTARGET_PLAYDATE=1 -mword-relocations -fno-common \
		-ffunction-sections -fdata-sections
	# shellcheck disable=SC2086
	"$GCC" $M7 -nostartfiles -T"$SDK/C_API/buildsupport/link_map.ld" \
		-Wl,-Map=build/pdex.map,--cref,--gc-sections,--no-warn-mismatch,--emit-relocs \
		build/arm/*.o -o build/stage/pdex.elf
	arm-none-eabi-size build/stage/pdex.elf
fi

rm -rf "$out"
"$SDK/bin/pdc" -sdkpath "$SDK" build/stage "$out"
echo "built $out ($what)"
