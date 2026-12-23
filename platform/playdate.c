// The Playdate side of Bloodstream: a thin adapter between the SDK's tables of function
// pointers and the C symbols that src/draw.blood imports. Game code belongs in src/.
#include <setjmp.h>
#include <stdint.h>
#include <string.h>
#include "pd_api.h"

// Exported by src/main.blood.
extern uint32_t bs_world_size(void);
extern void bs_start(void* worlds, size_t count, uint32_t seed, int32_t best);
extern void bs_frame(void* worlds, size_t count, float crank, int32_t docked, int32_t steer,
                     int32_t press, float dt);

static PlaydateAPI* pd;
static _Alignas(16) uint8_t world[2048];
static LCDPattern shades[17];
static LCDFont* fonts[2];
static PDSynth* voices[3][2];

// ---- Graphics ----------------------------------------------------------------

static void make_shades(void) {
	static const uint8_t bayer[4][4] = {{0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}};
	for (int s = 0; s <= 16; s++)
		for (int y = 0; y < 8; y++) {
			uint8_t row = 0;
			for (int x = 0; x < 8; x++) row = (uint8_t)(row << 1 | (bayer[y % 4][x % 4] < s));
			shades[s][y] = row;
			shades[s][y + 8] = 0xff;
		}
}

static LCDColor color(int32_t shade) {
	if (shade <= 0) return kColorBlack;
	if (shade >= 16) return kColorWhite;
	return (LCDColor)shades[shade];
}

void pd_clear(int32_t shade) { pd->graphics->clear(color(shade)); }

void pd_disc(int32_t x, int32_t y, int32_t r, int32_t shade) {
	if (r > 0) pd->graphics->fillEllipse(x - r, y - r, 2 * r, 2 * r, 0, 0, color(shade));
}

void pd_ring(int32_t x, int32_t y, int32_t r, int32_t width, int32_t shade) {
	if (r > 0) pd->graphics->drawEllipse(x - r, y - r, 2 * r, 2 * r, width, 0, 0, color(shade));
}

void pd_line(int32_t x1, int32_t y1, int32_t x2, int32_t y2, int32_t width, int32_t shade) {
	pd->graphics->drawLine(x1, y1, x2, y2, width, color(shade));
}

void pd_rect(int32_t x, int32_t y, int32_t w, int32_t h, int32_t shade) {
	pd->graphics->fillRect(x, y, w, h, color(shade));
}

void pd_polygon(const int32_t* points, size_t count, int32_t shade) {
	pd->graphics->fillPolygon((int)(count / 2), (int*)points, color(shade), kPolygonFillNonZero);
}

void pd_text(const uint8_t* s, size_t len, int32_t x, int32_t y, int32_t align, int32_t large) {
	LCDFont* font = fonts[large != 0];
	if (font == NULL) return;
	int width = pd->graphics->getTextWidth(font, s, len, kUTF8Encoding, 0);
	pd->graphics->setFont(font);
	pd->graphics->setDrawMode(kDrawModeFillWhite);
	pd->graphics->drawText(s, len, kUTF8Encoding, x - width * align / 2, y);
	pd->graphics->setDrawMode(kDrawModeCopy);
}

// ---- Sound -------------------------------------------------------------------

static void make_voices(void) {
	static const SoundWaveform waves[3] = {kWaveformSine, kWaveformTriangle, kWaveformNoise};
	for (int v = 0; v < 3; v++)
		for (int i = 0; i < 2; i++) {
			PDSynth* s = pd->sound->synth->newSynth();
			pd->sound->synth->setWaveform(s, waves[v]);
			pd->sound->synth->setAttackTime(s, 0.005f);
			pd->sound->synth->setDecayTime(s, 0.1f);
			pd->sound->synth->setSustainLevel(s, 0.6f);
			pd->sound->synth->setReleaseTime(s, v == 0 ? 0.12f : 0.08f);
			voices[v][i] = s;
		}
}

void pd_note(int32_t voice, float hz, float volume, float seconds, float delay) {
	static uint8_t turn[3];
	if (voice < 0 || voice > 2) return;
	PDSynth* s = voices[voice][turn[voice]++ % 2];
	uint32_t when = delay > 0 ? pd->sound->getCurrentTime() + (uint32_t)(delay * 44100.0f) : 0;
	pd->sound->synth->playNote(s, hz, volume, seconds, when);
}

// ---- Best score --------------------------------------------------------------

static int32_t saved_best;

static void load_best(void) {
	int32_t n = 0;
	SDFile* f = pd->file->open("best", kFileReadData);
	if (f == NULL) return;
	if (pd->file->read(f, &n, sizeof n) == (int)sizeof n && n > 0) saved_best = n;
	pd->file->close(f);
}

void pd_save_best(int32_t score) {
	if (score <= saved_best) return;
	SDFile* f = pd->file->open("best", kFileWrite);
	if (f == NULL) return;
	if (pd->file->write(f, &score, sizeof score) == (int)sizeof score) saved_best = score;
	pd->file->close(f);
}

// ---- Blood's runtime on the device -------------------------------------------

#if TARGET_PLAYDATE
// tools/device.sh removes the WebAssembly allocator from Blood's runtime and points its trap
// here. A trap must not return, so it jumps back out to `update`.
extern struct { int32_t kind, expr; const void* where; int32_t fn; } __blood_last_trap;
static jmp_buf recover;
static int dead;

__attribute__((noreturn)) void pd_blood_trap(void) { longjmp(recover, 1); }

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

// libgcc's 64-bit division names these, which would link in the whole C++ unwinder.
void __aeabi_unwind_cpp_pr0(void) {}
void __aeabi_unwind_cpp_pr1(void) {}

static const char* trap_name(int kind) {
	static const char* const names[] = {
		"unknown", "integer overflow", "division by zero", "shift out of bounds", "bounds check",
		"requires violation", "ensures violation", "arena out of memory", "step budget exceeded",
		"assertion failed", "utf8 boundary", "heap budget exceeded",
	};
	return kind > 0 && kind < (int)(sizeof names / sizeof *names) ? names[kind] : names[0];
}
#endif

// ---- Main loop ---------------------------------------------------------------

#ifdef BS_CAPTURE
// Development aid, used by tools/gif.sh: the autopilot plays while every other frame is
// saved, raw and 1-bit, to one file in the data folder.
#define CAPTURE_FRAMES 720
extern float bs_pilot(const void* worlds, size_t count);

static void capture(int n) {
	static SDFile* f;
	if (n == 1) f = pd->file->open("frames", kFileWrite);
	if (f == NULL || n > CAPTURE_FRAMES) return;
	if (n % 2 == 0) pd->file->write(f, pd->graphics->getFrame(), LCD_ROWSIZE * LCD_ROWS);
	if (n == CAPTURE_FRAMES) {
		pd->file->close(f);
		pd->file->mkdir("done");
	}
}
#endif

static int update(void* unused) {
	(void)unused;
	PDButtons held, pushed;
	pd->system->getButtonState(&held, &pushed, NULL);
	float dt = pd->system->getElapsedTime();
	pd->system->resetElapsedTime();
	if (dt < 0.01f) dt = 0.01f;
	if (dt > 0.05f) dt = 0.05f;
	float crank = pd->system->getCrankAngle();
	int docked = pd->system->isCrankDocked();
	int press = (pushed & (kButtonA | kButtonB)) != 0;
	int steer = ((held & kButtonRight) != 0) - ((held & kButtonLeft) != 0);
#ifdef BS_CAPTURE
	static int n;
	n++;
	dt = 1.0f / 30.0f;
	docked = 0;
	press = n % 75 == 0;
	steer = 0;
	crank = bs_pilot(world, 1);
#endif
#if TARGET_PLAYDATE
	if (dead) return 0;
	if (setjmp(recover) != 0) {
		dead = 1;
		pd->system->error("Blood trap: %s (fn %x, expr %d)", trap_name((int)__blood_last_trap.kind),
			(unsigned)__blood_last_trap.fn, (int)__blood_last_trap.expr);
		return 0;
	}
#endif
	bs_frame(world, 1, crank, docked, steer, press, dt);
#ifdef BS_CAPTURE
	capture(n);
#endif
	return 1;
}

int eventHandler(PlaydateAPI* playdate, PDSystemEvent event, uint32_t arg) {
	(void)arg;
	if (event != kEventInit) return 0;
	pd = playdate;
	if (bs_world_size() > sizeof world) {
		pd->system->error("World needs %d bytes", (int)bs_world_size());
		return 0;
	}
	const char* err = NULL;
	fonts[0] = pd->graphics->loadFont("/System/Fonts/Asheville-Sans-14-Bold.pft", &err);
	fonts[1] = pd->graphics->loadFont("/System/Fonts/Roobert-24-Medium.pft", &err);
	if (fonts[0] == NULL || fonts[1] == NULL) pd->system->logToConsole("font: %s", err);
	make_shades();
	make_voices();
	load_best();
#ifdef BS_CAPTURE
	bs_start(world, 1, BS_CAPTURE, 0);
#else
	bs_start(world, 1, pd->system->getSecondsSinceEpoch(NULL), saved_best);
#endif
#ifdef BS_CAPTURE
	pd->display->setRefreshRate(0); // As fast as it goes: time is simulated.
#else
	pd->display->setRefreshRate(50);
#endif
	pd->system->resetElapsedTime();
	pd->system->setUpdateCallback(update, NULL);
	return 0;
}

// The loader's entry point. The SDK's setup.c defines it too, along with a malloc that
// Blood's runtime on the Mac must not use.
int eventHandlerShim(PlaydateAPI* playdate, PDSystemEvent event, uint32_t arg) {
	return eventHandler(playdate, event, arg);
}
