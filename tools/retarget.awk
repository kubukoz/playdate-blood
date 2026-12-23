# Turns one shard of Blood's wasm32 LLVM IR into IR for the Playdate's Cortex-M7.
# Both are 32-bit and little-endian and agree on struct layout, so what changes is the
# target header, thread-locals (the game has one thread) and the parts of the runtime
# that drive a WebAssembly memory.
BEGIN {
	n = split("malloc free calloc realloc posix_memalign blood_alloc blood_free " \
		"memcpy memmove memset memcmp memchr strlen strcmp", names, " ")
	for (i = 1; i <= n; i++) host[names[i]] = 1
}
skipping { if ($0 == "}") skipping = 0; next }
/^target datalayout/ { print "target datalayout = \"e-m:e-p:32:32-Fi8-i64:64-v128:64:128-a:0:32-n32-S64\""; next }
/^target triple/ { print "target triple = \"thumbv7em-none-unknown-eabihf\""; next }
/^define / {
	name = $0; sub(/^[^@]*@/, "", name); sub(/\(.*/, "", name)
	if (name in host) {
		line = $0; sub(/^define /, "declare ", line); sub(/ *\{$/, "", line); sub(/ hidden /, " ", line)
		print line; skipping = 1; next
	}
}
/^declare void @llvm\.trap\(\)/ { print; print "declare void @pd_blood_trap() cold noreturn nounwind"; next }
{
	gsub(/call void @llvm\.trap\(\)/, "call void @pd_blood_trap()")
	$0 = gensub_tls($0)
	gsub(/ thread_local /, " ")
	# These would override the compiler flags, and with them the hard-float calling convention.
	gsub(/"target-cpu"="[^"]*"/, ""); gsub(/"target-features"="[^"]*"/, "")
	print
}
function gensub_tls(s) {
	if (s ~ /call ptr @llvm\.threadlocal\.address\.p0\(ptr @[^)]*\)/) {
		sub(/call ptr @llvm\.threadlocal\.address\.p0\(ptr /, "getelementptr i8, ptr ", s)
		sub(/\)/, ", i32 0", s)
	}
	return s
}
