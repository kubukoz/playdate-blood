// Connects a game to the Playdate: the entry point, the update loop and, on the device, the
// parts of Blood's runtime that WebAssembly would have provided.
#include <setjmp.h>
#include <string.h>
#include "pdb.h"

// Exported by the game. `start` and `update` get the same block of zeroed memory.
extern uint32_t pd_game_size(void);
extern void pd_game_start(void* game);
extern bool pd_game_update(void* game);
#ifdef PDB_HAS_EVENT // The build script looks for it.
extern void pd_game_event(void* game, uint32_t event, uint32_t arg);
#endif

PlaydateAPI* pd;
static void* game;

typedef enum { START, UPDATE, EVENT } entry;

static int run(entry what, uint32_t event, uint32_t arg) {
	switch (what) {
	case START: pd_game_start(game); return 0;
	case UPDATE: return pd_game_update(game);
	case EVENT: break;
	}
#ifdef PDB_HAS_EVENT
	pd_game_event(game, event, arg);
#endif
	return 0;
}

#if TARGET_PLAYDATE
// tools/retarget.awk removes the WebAssembly allocator from Blood's runtime and points its trap
// here. The error screen only appears once control returns to the system, so a trap jumps back
// out to `enter` when it can.
extern struct { int32_t kind, expr; const void* fn; int32_t name_len; } __blood_last_trap;
static jmp_buf recover;
static uintptr_t recover_frame;
static bool dead;

static void report(void) {
	static const char* const names[] = {
		"unknown", "integer overflow", "division by zero", "shift out of bounds", "bounds check",
		"requires violation", "ensures violation", "arena out of memory", "step budget exceeded",
		"assertion failed, or C passed NULL", "utf8 boundary", "heap budget exceeded",
		"callback off thread", "host memory limit", "host depth limit", "buffer copy budget exceeded",
		"host step limit", "empty read", "use after free", "double free", "change under view", "deadlock",
	};
	int kind = (int)__blood_last_trap.kind;
	dead = true;
	const char* name = names[kind > 0 && kind < (int)(sizeof names / sizeof *names) ? kind : 0];
	// With a length, `fn` is the function's name. Without, it's the number that Blood's IR, in
	// build/wasm-ir, passes to `__blood_trap_..._id` there.
	if (__blood_last_trap.name_len > 0)
		pd->system->error("Blood trap: %s (in %s, expr %d)", name, (const char*)__blood_last_trap.fn, (int)__blood_last_trap.expr);
	else
		pd->system->error("Blood trap: %s (fn %u, expr %d)", name, (unsigned)(uintptr_t)__blood_last_trap.fn, (int)__blood_last_trap.expr);
}

__attribute__((noreturn)) void pdb_trap(void) {
	// A callback can run outside `enter`, or on another stack than the game's, as audio ones do.
	uintptr_t here = (uintptr_t)__builtin_frame_address(0);
	if (recover_frame != 0 && here < recover_frame && recover_frame - here < 61800) longjmp(recover, 1);
	report();
	for (;;) {}
}

static int enter(entry what, uint32_t event, uint32_t arg) {
	if (dead) return 0;
	if (recover_frame != 0) return run(what, event, arg);
	recover_frame = (uintptr_t)__builtin_frame_address(0);
	int result = 0;
	if (setjmp(recover) == 0) result = run(what, event, arg);
	else report();
	recover_frame = 0;
	return result;
}

void* malloc(size_t n) { return pd->system->realloc(NULL, n); }
void free(void* p) { if (p != NULL) pd->system->realloc(p, 0); }
void* realloc(void* p, size_t n) { return pd->system->realloc(p, n); }
void* calloc(size_t count, size_t size) {
	void* p = size != 0 && count > SIZE_MAX / size ? NULL : malloc(count * size);
	if (p != NULL) memset(p, 0, count * size);
	return p;
}
int posix_memalign(void** out, size_t align, size_t n) {
	if (align > 8) return 22; // EINVAL: Playdate's heap promises no more than this.
	*out = malloc(n);
	return *out == NULL ? 12 : 0;
}

// The Cortex-M7 has no 64-bit atomics, and Blood's runtime uses them for bookkeeping. One thread
// runs the game, so plain accesses do; audio callbacks shouldn't allocate or touch text.
uint64_t __atomic_load_8(const volatile void* p, int order) { (void)order; return *(const volatile uint64_t*)p; }
void __atomic_store_8(volatile void* p, uint64_t v, int order) { (void)order; *(volatile uint64_t*)p = v; }
uint64_t __atomic_exchange_8(volatile void* p, uint64_t v, int order) {
	uint64_t old = __atomic_load_8(p, order);
	__atomic_store_8(p, v, order);
	return old;
}
uint64_t __atomic_fetch_add_8(volatile void* p, uint64_t v, int order) {
	return __atomic_exchange_8(p, __atomic_load_8(p, order) + v, order);
}
uint64_t __atomic_fetch_sub_8(volatile void* p, uint64_t v, int order) { return __atomic_fetch_add_8(p, -v, order); }
bool __atomic_compare_exchange_8(volatile void* p, void* expected, uint64_t v, bool weak, int success, int failure) {
	(void)weak; (void)failure;
	uint64_t now = __atomic_load_8(p, success);
	if (now == *(uint64_t*)expected) { __atomic_store_8(p, v, success); return true; }
	*(uint64_t*)expected = now;
	return false;
}

// libgcc's 64-bit division names these, which would link in the whole C++ unwinder.
void __aeabi_unwind_cpp_pr0(void) {}
void __aeabi_unwind_cpp_pr1(void) {}
#else
static int enter(entry what, uint32_t event, uint32_t arg) { return run(what, event, arg); }
#endif

#ifdef PDB_CAPTURE
// Development aid: saves every other frame, raw and 1-bit, to `frames` in the data folder until
// there have been PDB_CAPTURE, then makes a folder named `done`.
static void capture(void) {
	static SDFile* f;
	static int n;
	if (++n == 1) f = pd->file->open("frames", kFileWrite);
	if (f == NULL || n > PDB_CAPTURE) return;
	if (n % 2 == 0) pd->file->write(f, pd->graphics->getFrame(), LCD_ROWSIZE * LCD_ROWS);
	if (n == PDB_CAPTURE) {
		pd->file->close(f);
		pd->file->mkdir("done");
	}
}
#endif

__attribute__((unused)) static int update(void* unused) { // Lua games have their own.
	(void)unused;
	int drew = enter(UPDATE, 0, 0);
#ifdef PDB_CAPTURE
	capture();
#endif
	return drew;
}

static void start(void) {
	size_t size = pd_game_size();
	game = pd->system->realloc(NULL, size > 0 ? size : 1);
	if (game == NULL) {
		pd->system->error("No room for the game's %d bytes", (int)size);
		return;
	}
	memset(game, 0, size);
	enter(START, 0, 0);
}

int eventHandler(PlaydateAPI* playdate, PDSystemEvent event, uint32_t arg) {
	if (event == kEventInit) {
		pd = playdate;
#ifndef PDB_LUA
		pd->system->setUpdateCallback(update, NULL);
		start();
	}
#else
	} else if (event == kEventInitLua) start(); // main.lua has the update loop.
#endif
	else if (game != NULL) enter(EVENT, (uint32_t)event, arg);
	return 0;
}

// The loader's entry point. The SDK's setup.c defines it too, along with a malloc that
// Blood's runtime on the Mac must not use.
int eventHandlerShim(PlaydateAPI* playdate, PDSystemEvent event, uint32_t arg) {
	return eventHandler(playdate, event, arg);
}
