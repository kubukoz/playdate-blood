#!/bin/sh
# Builds Bloodstream.pdx: ./build.sh [all|sim|device]
# BS_CFLAGS adds flags for platform/playdate.c; BS_OUT names another output.
set -eu
cd "$(dirname "$0")"
PATH="$HOME/.blood/bin:$PATH"
what=${1:-all}
SDK=${PLAYDATE_SDK_PATH:-$(sed -n 's/^SDKRoot[[:space:]]*//p' "$HOME/.Playdate/config" 2>/dev/null || true)}
[ -d "$SDK/C_API" ] || { echo "Playdate SDK not found; set PLAYDATE_SDK_PATH" >&2; exit 1; }
CLANG=${CLANG:-clang}
GCC=${ARM_GCC:-arm-none-eabi-gcc}
CFLAGS="-O2 -Wall -Wextra -Wno-unused-parameter -DTARGET_EXTENSION=1 -I$SDK/C_API ${BS_CFLAGS:-}"
case "$what" in all|sim|device) ;; *) echo "usage: ./build.sh [all|sim|device]" >&2; exit 2 ;; esac
mkdir -p build
rm -f Source/pdex.*

if [ "$what" != device ]; then
	blood build bloodstream --emit staticlib -o build/libbloodstream.a
	# shellcheck disable=SC2086
	$CLANG $CFLAGS -DTARGET_SIMULATOR=1 -dynamiclib -o Source/pdex.dylib \
		platform/playdate.c build/libbloodstream.a
fi

if [ "$what" != sim ]; then
	# Blood has no Cortex-M target, so borrow its 32-bit one and let clang retarget the IR.
	rm -rf build/wasm-ir build/arm && mkdir -p build/arm
	BLOOD_CPU=-mno-simd128 blood build bloodstream.main --target wasm32-unknown-unknown \
		--emit ir -o build/wasm-ir
	for f in build/wasm-ir/*.ll; do
		awk -f tools/retarget.awk "$f" > "build/arm/$(basename "$f")"
	done
	M7="-mthumb -mcpu=cortex-m7 -mfloat-abi=hard -mfpu=fpv5-sp-d16"
	ls build/arm/*.ll | xargs -P 8 -I {} $CLANG --target=thumbv7em-none-eabihf $M7 -O2 \
		-mno-movt -ffp-contract=off -fno-builtin -ffunction-sections -fdata-sections \
		-Wno-override-module -c {} -o {}.o
	# shellcheck disable=SC2086
	$GCC $M7 $CFLAGS -DTARGET_PLAYDATE=1 -mword-relocations -fno-common \
		-ffunction-sections -fdata-sections -c platform/playdate.c -o build/arm/playdate.o
	$GCC $M7 -nostartfiles -T"$SDK/C_API/buildsupport/link_map.ld" \
		-Wl,-Map=build/pdex.map,--cref,--gc-sections,--no-warn-mismatch,--emit-relocs \
		build/arm/*.o -o Source/pdex.elf
	arm-none-eabi-size Source/pdex.elf
fi

OUT=${BS_OUT:-Bloodstream.pdx}
rm -rf "$OUT"
"$SDK/bin/pdc" -sdkpath "$SDK" Source "$OUT"
echo "built $OUT ($what)"
