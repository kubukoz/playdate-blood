#!/bin/sh
# Installs Blood, the Playdate SDK and, on Linux, ARM's GCC on a GitHub runner. The workflow caches ~/downloads.
set -eu
mkdir -p ~/downloads ~/.blood/bin ~/sdk
cd ~/downloads

# get <file> <sha256> <url>
get() {
	[ -f "$1" ] || curl -fsSL --retry 3 -o "$1" "$3"
	echo "$2  $1" | shasum -a 256 -c -
}

blood=https://github.com/anomalyco/blood/releases/download/v0.0.19/blood-0.0.19
sdk=https://download.panic.com/playdate_sdk
if [ "$(uname)" = Darwin ]; then
	get blood.tar.gz 7cbb55dae59d7224e2d1fb1c6a204a4d360105c258f7a8a0e463637ced922128 $blood-macos-arm64.tar.gz
	get sdk.zip 7828f84b6c5e258f8b6c78648a70052bebffb4d23631a9828601ecdd764f1357 $sdk/PlaydateSDK-3.1.2.zip
	unzip -qo sdk.zip PlaydateSDK.pkg -d ~/sdk
	pkgutil --expand-full ~/sdk/PlaydateSDK.pkg ~/sdk/pkg # The installer itself fails on a runner.
	path=~/sdk/pkg/PlaydateSDK.pkg/Payload/PlaydateSDK
	# Or a message about performance waits for a click.
	echo ShowPerfWarning=0 >"$HOME/Library/Preferences/com.panic.Playdate Simulator.ini"
else
	get blood.tar.gz 1ed9c1a22f26a5de04901a0cd2ac4e5dc86fc74dc1151231d30cc01f88a1b9c8 $blood-linux-x86_64.tar.gz
	get sdk.tar.gz 7e3d912611e82f79007afd2a3a9e68a19c8bfc7025b5f761805f21368470d793 $sdk/Linux/PlaydateSDK-3.1.2.tar.gz
	tar -xzf sdk.tar.gz -C ~/sdk
	path=~/sdk/PlaydateSDK-3.1.2
	get arm.tar.xz 6cd1bbc1d9ae57312bcd169ae283153a9572bd6a8e4eeae2fedfbc33b115fdbb \
		https://developer.arm.com/-/media/Files/downloads/gnu/13.2.rel1/binrel/arm-gnu-toolchain-13.2.rel1-x86_64-arm-none-eabi.tar.xz
	mkdir -p ~/arm
	tar -xJf arm.tar.xz -C ~/arm --strip-components 1
	echo "$HOME/arm/bin" >>"$GITHUB_PATH"
fi
tar -xzf blood.tar.gz -C ~/.blood/bin # `blood` and its std-store have to stay together.
echo "$HOME/.blood/bin" >>"$GITHUB_PATH"
echo "PLAYDATE_SDK_PATH=$path" >>"$GITHUB_ENV"
