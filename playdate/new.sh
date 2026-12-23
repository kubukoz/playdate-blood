#!/bin/sh
# Starts a game: path/to/playdate/new.sh <folder> [title]
#
# The folder becomes a Blood workspace with its own copy of this library in it.
set -eu
lib=$(cd "$(dirname "$0")" && pwd)
[ $# -ge 1 ] || { echo "usage: new.sh <folder> [title]" >&2; exit 2; }
[ ! -e "$1" ] || { echo "$1 already exists" >&2; exit 1; }
name=$(basename "$1" | tr 'A-Z-' 'a-z_' | tr -cd 'a-z0-9_')
case "$name" in [a-z]*) ;; *) echo "the folder's name has to start with a letter" >&2; exit 1 ;; esac
[ "$name" != playdate ] || { echo "the library is already called playdate" >&2; exit 1; }
title=$(printf '%s' "${2:-$(basename "$1")}" | sed 's/[&/\\]/\\&/g')
mkdir -p "$1"
root=$(cd "$1" && pwd)
mkdir "$root/playdate"
for f in package.blood build.sh new.sh src c tools template; do cp -R "$lib/$f" "$root/playdate/"; done
cp -R "$lib/template" "$root/$name"
for f in package.blood Source/pdxinfo src/main.blood; do
	sed "s/@name@/$name/g; s/@title@/$title/g" "$lib/template/$f" >"$root/$name/$f"
done
printf 'Workspace { members: ["%s", "playdate"] }\n' "$name" >"$root/workspace.blood"
printf '.blood/\nbuild/\n*.pdx/\n' >"$root/.gitignore"
echo "made $1; to build it: cd $1/$name && ../playdate/build.sh"
