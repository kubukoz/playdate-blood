// The shims tools/gen_bindings.py can't derive from the SDK's headers. api.h, generated from
// the Blood signatures, has their prototypes.
#include <string.h>
#include "pdb.h"

#define PTR(type, handle) ((type*)(uintptr_t)(handle))
#define HANDLE(pointer) ((uint64_t)(uintptr_t)(pointer))

const char* pdb_load_error;

static void* allocate(size_t n) {
	void* p = pd->system->realloc(NULL, n);
	if (p == NULL) pd->system->error("Out of memory");
	else memset(p, 0, n);
	return p;
}

static void release(void* p) { if (p != NULL) pd->system->realloc(p, 0); }

// For strings and buffers the SDK may hold on to.
static void* keep(const void* data, size_t len) {
	char* p = allocate(len + 1);
	if (p != NULL && len > 0) memcpy(p, data, len);
	return p;
}

void pdb_cstr_init(pdb_cstr* z, const uint8_t* data, size_t len) {
	z->s = z->small;
	z->small[0] = 0;
	if (len >= sizeof z->small) {
		char* p = allocate(len + 1);
		if (p == NULL) return;
		z->s = p;
	}
	if (len > 0) memcpy(z->s, data, len);
	z->s[len] = 0;
}

void pdb_cstr_free(pdb_cstr* z) { if (z->s != z->small) release(z->s); }

// ---- System --------------------------------------------------------------------

uint64_t pdb_system_realloc(uint64_t ptr, uint32_t size) {
	return HANDLE(pd->system->realloc(PTR(void, ptr), size));
}

void pdb_system_log(const uint8_t* message, size_t message_len) {
	PDB_CSTR(message);
	pd->system->logToConsole("%s", message_z.s);
}

void pdb_system_error(const uint8_t* message, size_t message_len) {
	PDB_CSTR(message);
	pd->system->error("%s", message_z.s);
}

uint32_t pdb_system_seconds_since_epoch(uint32_t* milliseconds) {
	unsigned int ms = 0;
	uint32_t s = pd->system->getSecondsSinceEpoch(&ms);
	*milliseconds = ms;
	return s;
}

uint64_t pdb_system_add_options_menu_item(const uint8_t* title, size_t title_len, const uint8_t* options,
                                          size_t options_len, pdb_fn callback, uint32_t context) {
	PDB_CSTR(title);
	char* text = keep(options, options_len);
	if (text == NULL) return 0;
	int count = 1;
	for (char* c = text; *c != 0; c++) count += *c == '\n';
	const char** titles = allocate((size_t)count * sizeof *titles);
	if (titles == NULL) { release(text); return 0; }
	char* next = text;
	for (int i = 0; i < count; i++) {
		titles[i] = next;
		next += strcspn(next, "\n");
		if (*next != 0) *next++ = 0;
	}
	// The SDK doesn't say whether it copies the options, so these stay.
	return HANDLE(pd->system->addOptionsMenuItem(title_z.s, titles, count, (PDMenuItemCallbackFunction*)callback,
		(void*)(uintptr_t)context));
}

const char* pdb_system_launch_args(void) {
	const char* path = NULL;
	return pd->system->getLaunchArgs(&path);
}

const char* pdb_system_launch_path(void) {
	const char* path = NULL;
	pd->system->getLaunchArgs(&path);
	return path;
}

bool pdb_system_send_mirror_data(uint8_t command, const uint8_t* data, size_t data_len) {
	return pd->system->sendMirrorData(command, (void*)data, (int)data_len);
}

void pdb_system_system_info(pdb_SystemInfo* out) {
	const struct PDInfo* info = pd->system->getSystemInfo();
	out->os_version = info->osversion;
	out->language = (uint32_t)info->language;
	out->pdx_version = info->pdxversion;
}

const char* pdb_system_localized_text(const uint8_t* key, size_t key_len, uint32_t language) {
	PDB_CSTR(key);
	// Blood copies the text, and the SDK leaves freeing it to us, which the next call does.
	static char* text;
	release(text);
	text = pd->system->getLocalizedText(key_z.s, (PDLanguage)language);
	return text;
}

const char* pdb_system_load_error(void) { return pdb_load_error; }

// ---- Memory --------------------------------------------------------------------

#define ACCESS(name, type) \
	void pdb_memory_write_##name(type* to, uint32_t at, const type* data, size_t data_len) { \
		if (data_len > 0) memcpy(to + at, data, data_len * sizeof *data); \
	} \
	void pdb_memory_read_##name(type* from, uint32_t at, type* out, size_t out_len) { \
		if (out_len > 0) memcpy(out, from + at, out_len * sizeof *out); \
	}
ACCESS(u8, uint8_t)
ACCESS(i16, int16_t)
ACCESS(i32, int32_t)
ACCESS(f32, float)

static uint64_t globals[64];

uint64_t pdb_memory_global(uint32_t slot) { return slot < 64 ? globals[slot] : 0; }

void pdb_memory_set_global(uint32_t slot, uint64_t value) {
	if (slot < 64) globals[slot] = value;
	else pd->system->error("There are 64 globals; %d is not one", (int)slot);
}

static uint32_t copy_out(const uint8_t* from, size_t size, uint32_t at, uint8_t* out, size_t len) {
	if (from == NULL || at >= size) return 0;
	if (len > size - at) len = size - at;
	if (len > 0) memcpy(out, from + at, len);
	return (uint32_t)len;
}

static uint32_t copy_in(uint8_t* to, size_t size, uint32_t at, const uint8_t* data, size_t len) {
	if (to == NULL || at >= size) return 0;
	if (len > size - at) len = size - at;
	if (len > 0) memcpy(to + at, data, len);
	return (uint32_t)len;
}

// ---- Graphics ------------------------------------------------------------------

#define SLOTS 32
static LCDPattern shades[17], patterns[SLOTS];

// 0 to 3 are solid colors, 0x100 to 0x110 shades from black to white, 0x200 on pattern slots.
LCDColor pdb_color(uint32_t color) {
	if (color < 0x100) return (LCDColor)color;
	if (color >= 0x200) return (LCDColor)patterns[(color - 0x200) % SLOTS];
	uint32_t shade = color - 0x100;
	if (shade == 0) return kColorBlack;
	if (shade >= 16) return kColorWhite;
	uint8_t* pattern = shades[shade];
	if (pattern[8] == 0) {
		static const uint8_t bayer[4][4] = {{0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}};
		for (int y = 0; y < 8; y++) {
			uint8_t row = 0;
			for (int x = 0; x < 8; x++) row = (uint8_t)(row << 1 | (bayer[y % 4][x % 4] < shade));
			pattern[y] = row;
			pattern[y + 8] = 0xff;
		}
	}
	return (LCDColor)pattern;
}

void pdb_graphics_set_pattern(uint32_t slot, const uint8_t* rows, size_t rows_len) {
	if (slot >= SLOTS || rows_len < 8) {
		pd->system->error("set_pattern needs a slot below %d and 8 or 16 bytes", SLOTS);
		return;
	}
	memset(patterns[slot], 0xff, 16);
	memcpy(patterns[slot], rows, rows_len < 16 ? 8 : 16);
}

void pdb_graphics_set_pattern_from_bitmap(uint32_t slot, uint64_t bitmap, int32_t x, int32_t y) {
	if (slot >= SLOTS) {
		pd->system->error("set_pattern_from_bitmap needs a slot below %d", SLOTS);
		return;
	}
	LCDColor color = (LCDColor)patterns[slot];
	pd->graphics->setColorToPattern(&color, PTR(LCDBitmap, bitmap), x, y);
	if (color > kColorXOR && color != (LCDColor)patterns[slot]) memcpy(patterns[slot], (const void*)color, 16);
}

// The SDK counts characters, and would read past the end if given a count of bytes.
static size_t characters(const uint8_t* text, size_t len, uint32_t encoding) {
	if (encoding == k16BitLEEncoding) return len / 2;
	if (encoding != kUTF8Encoding) return len;
	size_t n = 0;
	for (size_t i = 0; i < len; i++) n += (text[i] & 0xc0) != 0x80;
	return n;
}

int32_t pdb_graphics_draw_text(const uint8_t* text, size_t text_len, uint32_t encoding, int32_t x, int32_t y) {
	return pd->graphics->drawText(text, characters(text, text_len, encoding), (PDStringEncoding)encoding, x, y);
}

void pdb_graphics_draw_text_in_rect(const uint8_t* text, size_t text_len, uint32_t encoding, int32_t x, int32_t y,
                                    int32_t width, int32_t height, uint32_t wrap, uint32_t align) {
	pd->graphics->drawTextInRect(text, characters(text, text_len, encoding), (PDStringEncoding)encoding, x, y,
		width, height, (PDTextWrappingMode)wrap, (PDTextAlignment)align);
}

int32_t pdb_graphics_text_width(uint64_t font, const uint8_t* text, size_t text_len, uint32_t encoding,
                                int32_t tracking) {
	return pd->graphics->getTextWidth(PTR(LCDFont, font), text, characters(text, text_len, encoding),
		(PDStringEncoding)encoding, tracking);
}

int32_t pdb_graphics_text_height_for_max_width(uint64_t font, const uint8_t* text, size_t text_len,
                                               int32_t max_width, uint32_t encoding, uint32_t wrap,
                                               int32_t tracking, int32_t extra_leading) {
	return pd->graphics->getTextHeightForMaxWidth(PTR(LCDFont, font), text, characters(text, text_len, encoding),
		max_width, (PDStringEncoding)encoding, (PDTextWrappingMode)wrap, tracking, extra_leading);
}

void pdb_graphics_fill_polygon(const int32_t* points, size_t points_len, uint32_t color, uint32_t rule) {
	// The SDK takes points on a straight line out of the array it's given, so it gets a copy.
	int small[64];
	int* copy = small;
	if (points_len > sizeof small / sizeof *small && (copy = allocate(points_len * sizeof *copy)) == NULL) return;
	if (points_len > 0) memcpy(copy, points, points_len * sizeof *copy);
	pd->graphics->fillPolygon((int)(points_len / 2), copy, pdb_color(color), (LCDPolygonFillRule)rule);
	if (copy != small) release(copy);
}

typedef struct { int width, height, row_bytes; uint8_t *mask, *data; } pixels;

static pixels bitmap_pixels(uint64_t bitmap) {
	pixels p = {0};
	if (bitmap != 0)
		pd->graphics->getBitmapData(PTR(LCDBitmap, bitmap), &p.width, &p.height, &p.row_bytes, &p.mask, &p.data);
	return p;
}

void pdb_graphics_bitmap_info(uint64_t bitmap, pdb_BitmapInfo* out) {
	pixels p = bitmap_pixels(bitmap);
	*out = (pdb_BitmapInfo){p.width, p.height, p.row_bytes, p.mask != NULL};
}

uint32_t pdb_graphics_read_bitmap(uint64_t bitmap, uint32_t at, uint8_t* out, size_t out_len) {
	pixels p = bitmap_pixels(bitmap);
	return copy_out(p.data, (size_t)(p.row_bytes * p.height), at, out, out_len);
}

uint32_t pdb_graphics_write_bitmap(uint64_t bitmap, uint32_t at, const uint8_t* data, size_t data_len) {
	pixels p = bitmap_pixels(bitmap);
	return copy_in(p.data, (size_t)(p.row_bytes * p.height), at, data, data_len);
}

uint32_t pdb_graphics_read_bitmap_mask(uint64_t bitmap, uint32_t at, uint8_t* out, size_t out_len) {
	pixels p = bitmap_pixels(bitmap);
	return copy_out(p.mask, (size_t)(p.row_bytes * p.height), at, out, out_len);
}

uint32_t pdb_graphics_write_bitmap_mask(uint64_t bitmap, uint32_t at, const uint8_t* data, size_t data_len) {
	pixels p = bitmap_pixels(bitmap);
	return copy_in(p.mask, (size_t)(p.row_bytes * p.height), at, data, data_len);
}

uint32_t pdb_graphics_read_frame(uint32_t at, uint8_t* out, size_t out_len) {
	return copy_out(pd->graphics->getFrame(), LCD_ROWSIZE * LCD_ROWS, at, out, out_len);
}

uint32_t pdb_graphics_write_frame(uint32_t at, const uint8_t* data, size_t data_len) {
	return copy_in(pd->graphics->getFrame(), LCD_ROWSIZE * LCD_ROWS, at, data, data_len);
}

uint64_t pdb_graphics_page_glyph(uint64_t page, uint32_t character, uint64_t* bitmap, int32_t* advance) {
	LCDBitmap* b = NULL;
	int a = 0;
	LCDFontGlyph* glyph = pd->graphics->getPageGlyph(PTR(LCDFontPage, page), character, &b, &a);
	*bitmap = HANDLE(b);
	*advance = a;
	return HANDLE(glyph);
}

uint64_t pdb_graphics_font_glyph(uint64_t font, uint32_t character, uint64_t* bitmap, int32_t* advance) {
	LCDBitmap* b = NULL;
	int a = 0;
	LCDFontGlyph* glyph = pd->graphics->getFontGlyph(PTR(LCDFont, font), character, &b, &a);
	*bitmap = HANDLE(b);
	*advance = a;
	return HANDLE(glyph);
}

uint64_t pdb_graphics_make_font_from_data(const uint8_t* data, size_t data_len, bool wide) {
	LCDFontData* copy = keep(data, data_len);
	return copy == NULL ? 0 : HANDLE(pd->graphics->makeFontFromData(copy, wide, (int)data_len));
}

uint64_t pdb_graphics_debug_bitmap(void) {
	return pd->graphics->getDebugBitmap == NULL ? 0 : HANDLE(pd->graphics->getDebugBitmap());
}

void pdb_tile_maps_set_tiles(uint64_t map, const uint16_t* tiles, size_t tiles_len, int32_t row_width) {
	pd->graphics->tilemap->setTiles(PTR(LCDTileMap, map), (uint16_t*)tiles, (int)tiles_len, row_width);
}

// ---- Sprites -------------------------------------------------------------------

void pdb_sprites_remove_many(const uint64_t* sprites, size_t sprites_len) {
	for (size_t i = 0; i < sprites_len; i++) pd->sprite->removeSprite(PTR(LCDSprite, sprites[i]));
}

void pdb_sprites_set_stencil_pattern(uint64_t sprite, const uint8_t* rows, size_t rows_len) {
	uint8_t pattern[8] = {0};
	memcpy(pattern, rows, rows_len < 8 ? rows_len : 8);
	pd->sprite->setStencilPattern(PTR(LCDSprite, sprite), pattern);
}

static pdb_Rect rect(PDRect r) { return (pdb_Rect){r.x, r.y, r.width, r.height}; }

static uint32_t collisions(SpriteCollisionInfo* found, int count, pdb_Collision* out, size_t out_len) {
	for (int i = 0; i < count && (size_t)i < out_len; i++) {
		SpriteCollisionInfo c = found[i];
		out[i] = (pdb_Collision){
			.sprite = HANDLE(c.sprite), .other = HANDLE(c.other), .response = (uint32_t)c.responseType,
			.overlaps = c.overlaps != 0, .time = c.ti, .move_x = c.move.x, .move_y = c.move.y,
			.normal_x = c.normal.x, .normal_y = c.normal.y, .touch_x = c.touch.x, .touch_y = c.touch.y,
			.sprite_rect = rect(c.spriteRect), .other_rect = rect(c.otherRect),
		};
	}
	release(found);
	return (uint32_t)count;
}

uint32_t pdb_sprites_check_collisions(uint64_t sprite, float goal_x, float goal_y, float* actual_x,
                                      float* actual_y, pdb_Collision* out, size_t out_len) {
	int n = 0;
	SpriteCollisionInfo* found =
		pd->sprite->checkCollisions(PTR(LCDSprite, sprite), goal_x, goal_y, actual_x, actual_y, &n);
	return collisions(found, n, out, out_len);
}

uint32_t pdb_sprites_move_with_collisions(uint64_t sprite, float goal_x, float goal_y, float* actual_x,
                                          float* actual_y, pdb_Collision* out, size_t out_len) {
	int n = 0;
	SpriteCollisionInfo* found =
		pd->sprite->moveWithCollisions(PTR(LCDSprite, sprite), goal_x, goal_y, actual_x, actual_y, &n);
	return collisions(found, n, out, out_len);
}

static uint32_t sprites(LCDSprite** found, int count, uint64_t* out, size_t out_len) {
	for (int i = 0; i < count && (size_t)i < out_len; i++) out[i] = HANDLE(found[i]);
	release(found);
	return (uint32_t)count;
}

uint32_t pdb_sprites_at_point(float x, float y, uint64_t* out, size_t out_len) {
	int n = 0;
	LCDSprite** found = pd->sprite->querySpritesAtPoint(x, y, &n);
	return sprites(found, n, out, out_len);
}

uint32_t pdb_sprites_in_rect(float x, float y, float width, float height, uint64_t* out, size_t out_len) {
	int n = 0;
	LCDSprite** found = pd->sprite->querySpritesInRect(x, y, width, height, &n);
	return sprites(found, n, out, out_len);
}

uint32_t pdb_sprites_along_line(float x1, float y1, float x2, float y2, uint64_t* out, size_t out_len) {
	int n = 0;
	LCDSprite** found = pd->sprite->querySpritesAlongLine(x1, y1, x2, y2, &n);
	return sprites(found, n, out, out_len);
}

uint32_t pdb_sprites_hits_along_line(float x1, float y1, float x2, float y2, pdb_LineHit* out, size_t out_len) {
	int n = 0;
	SpriteQueryInfo* found = pd->sprite->querySpriteInfoAlongLine(x1, y1, x2, y2, &n);
	for (int i = 0; i < n && (size_t)i < out_len; i++) {
		SpriteQueryInfo q = found[i];
		out[i] = (pdb_LineHit){HANDLE(q.sprite), q.ti1, q.ti2, q.entryPoint.x, q.entryPoint.y, q.exitPoint.x, q.exitPoint.y};
	}
	release(found);
	return (uint32_t)n;
}

uint32_t pdb_sprites_overlapping(uint64_t sprite, uint64_t* out, size_t out_len) {
	int n = 0;
	LCDSprite** found = pd->sprite->overlappingSprites(PTR(LCDSprite, sprite), &n);
	return sprites(found, n, out, out_len);
}

uint32_t pdb_sprites_all_overlapping(uint64_t* out, size_t out_len) {
	int n = 0;
	LCDSprite** found = pd->sprite->allOverlappingSprites(&n);
	return sprites(found, n, out, out_len);
}

// ---- Sound ---------------------------------------------------------------------

uint64_t pdb_samples_from_data(const uint8_t* data, size_t data_len, uint32_t format, uint32_t sample_rate) {
	uint8_t* copy = keep(data, data_len);
	if (copy == NULL) return 0;
	return HANDLE(pd->sound->sample->newSampleFromData(copy, (SoundFormat)format, sample_rate, (int)data_len, 1));
}

static uint8_t* sample_data(uint64_t sample, pdb_SampleInfo* info) {
	uint8_t* data = NULL;
	SoundFormat format = kSound8bitMono;
	uint32_t rate = 0, bytes = 0;
	pd->sound->sample->getData(PTR(AudioSample, sample), &data, &format, &rate, &bytes);
	*info = (pdb_SampleInfo){(uint32_t)format, rate, bytes};
	return data;
}

void pdb_samples_info(uint64_t sample, pdb_SampleInfo* out) { sample_data(sample, out); }

uint32_t pdb_samples_read(uint64_t sample, uint32_t at, uint8_t* out, size_t out_len) {
	pdb_SampleInfo info;
	uint8_t* data = sample_data(sample, &info);
	return copy_out(data, info.bytes, at, out, out_len);
}

uint32_t pdb_samples_write(uint64_t sample, uint32_t at, const uint8_t* data, size_t data_len) {
	pdb_SampleInfo info;
	uint8_t* to = sample_data(sample, &info);
	return copy_in(to, info.bytes, at, data, data_len);
}

void pdb_lfos_set_arpeggiation(uint64_t lfo, const float* steps, size_t steps_len) {
	float* copy = keep(steps, steps_len * sizeof *steps);
	if (copy != NULL) pd->sound->lfo->setArpeggiation(PTR(PDSynthLFO, lfo), (int)steps_len, copy);
}

// ---- JSON ----------------------------------------------------------------------

typedef struct {
	void (*error)(void*, const char*, int32_t);
	void (*will_decode_sublist)(void*, const char*, uint32_t);
	int32_t (*should_decode_key)(void*, const char*);
	void (*did_decode_key)(void*, const char*, uint32_t, int32_t, float, const char*);
	int32_t (*should_decode_index)(void*, int32_t);
	void (*did_decode_index)(void*, int32_t, uint32_t, int32_t, float, const char*);
	uint32_t (*did_decode_sublist)(void*, const char*, uint32_t);
} handler_set;

typedef struct {
	const handler_set* handlers;
	uint32_t context;
} decoding;

static handler_set handler_sets[4];

static uint32_t json_kind(json_value v) { return (uint32_t)(uint8_t)v.type; }
static float json_number(json_value v) {
	return v.type == kJSONFloat ? v.data.floatval : v.type == kJSONInteger ? (float)v.data.intval : 0;
}
static int32_t json_integer(json_value v) {
	switch (v.type) {
	case kJSONTrue: return 1;
	case kJSONInteger: return v.data.intval;
	case kJSONFloat: return (int32_t)v.data.floatval;
	case kJSONArray: return (int32_t)(uintptr_t)v.data.arrayval; // What did_decode_sublist returned.
	case kJSONTable: return (int32_t)(uintptr_t)v.data.tableval;
	default: return 0;
	}
}
static const char* json_text(json_value v) { return v.type == kJSONString ? v.data.stringval : NULL; }

// The SDK gives callbacks a copy of the decoder inside a list or table, but keeps its userdata.
static const handler_set* of(json_decoder* d) { return ((decoding*)d->userdata)->handlers; }
static void on_error(json_decoder* d, const char* error, int line) {
	if (of(d)->error != NULL) of(d)->error(d, error, line);
}
static void on_will_sublist(json_decoder* d, const char* name, json_value_type type) {
	of(d)->will_decode_sublist(d, name, (uint32_t)type);
}
static int on_should_key(json_decoder* d, const char* key) { return of(d)->should_decode_key(d, key); }
static void on_key(json_decoder* d, const char* key, json_value v) {
	of(d)->did_decode_key(d, key, json_kind(v), json_integer(v), json_number(v), json_text(v));
}
static int on_should_index(json_decoder* d, int pos) { return of(d)->should_decode_index(d, pos); }
static void on_index(json_decoder* d, int pos, json_value v) {
	of(d)->did_decode_index(d, pos, json_kind(v), json_integer(v), json_number(v), json_text(v));
}
static void* on_did_sublist(json_decoder* d, const char* name, json_value_type type) {
	return (void*)(uintptr_t)of(d)->did_decode_sublist(d, name, (uint32_t)type);
}

uint32_t pdb_json_handlers(uint32_t slot) {
	if (slot >= 4) {
		pd->system->error("There are 4 sets of JSON handlers; %d is not one", (int)slot);
		return 0;
	}
	memset(&handler_sets[slot], 0, sizeof handler_sets[slot]);
	return slot;
}

void pdb_json_set_handlers(uint32_t handlers, pdb_fn decode_error, pdb_fn will_decode_sublist,
                           pdb_fn should_decode_key, pdb_fn did_decode_key, pdb_fn should_decode_index,
                           pdb_fn did_decode_index, pdb_fn did_decode_sublist) {
	handler_set* h = &handler_sets[handlers % 4];
	h->error = (void (*)(void*, const char*, int32_t))decode_error;
	h->will_decode_sublist = (void (*)(void*, const char*, uint32_t))will_decode_sublist;
	h->should_decode_key = (int32_t (*)(void*, const char*))should_decode_key;
	h->did_decode_key = (void (*)(void*, const char*, uint32_t, int32_t, float, const char*))did_decode_key;
	h->should_decode_index = (int32_t (*)(void*, int32_t))should_decode_index;
	h->did_decode_index = (void (*)(void*, int32_t, uint32_t, int32_t, float, const char*))did_decode_index;
	h->did_decode_sublist = (uint32_t (*)(void*, const char*, uint32_t))did_decode_sublist;
}

static json_decoder make_decoder(decoding* state) {
	const handler_set* h = state->handlers;
	return (json_decoder){
		.decodeError = on_error,
		.willDecodeSublist = h->will_decode_sublist ? on_will_sublist : NULL,
		.shouldDecodeTableValueForKey = h->should_decode_key ? on_should_key : NULL,
		.didDecodeTableValue = h->did_decode_key ? on_key : NULL,
		.shouldDecodeArrayValueAtIndex = h->should_decode_index ? on_should_index : NULL,
		.didDecodeArrayValue = h->did_decode_index ? on_index : NULL,
		.didDecodeSublist = h->did_decode_sublist ? on_did_sublist : NULL,
		.userdata = state,
	};
}

bool pdb_json_decode_string(const uint8_t* text, size_t text_len, uint32_t handlers, uint32_t context,
                            pdb_JsonResult* out) {
	PDB_CSTR(text);
	decoding state = {&handler_sets[handlers % 4], context};
	json_decoder d = make_decoder(&state);
	json_value v = {0};
	int ok = pd->json->decodeString(&d, text_z.s, &v);
	*out = (pdb_JsonResult){json_kind(v), json_integer(v), json_number(v)};
	return ok != 0;
}

bool pdb_json_decode(pdb_fn read, uint32_t handlers, uint32_t context, pdb_JsonResult* out) {
	decoding state = {&handler_sets[handlers % 4], context};
	json_decoder d = make_decoder(&state);
	json_reader reader = {(json_readFunc*)read, (void*)(uintptr_t)context};
	json_value v = {0};
	int ok = pd->json->decode(&d, reader, &v);
	*out = (pdb_JsonResult){json_kind(v), json_integer(v), json_number(v)};
	return ok != 0;
}

uint32_t pdb_json_context(void* d) { return ((decoding*)((json_decoder*)d)->userdata)->context; }
const char* pdb_json_path(void* d) { return ((json_decoder*)d)->path; }
void pdb_json_set_return_string(void* d, bool flag) { ((json_decoder*)d)->returnString = flag; }

uint64_t pdb_json_new_encoder(pdb_fn write, uint32_t context, bool pretty) {
	json_encoder* e = allocate(sizeof *e);
	if (e != NULL) pd->json->initEncoder(e, (json_writeFunc*)write, (void*)(uintptr_t)context, pretty);
	return HANDLE(e);
}

#define ENCODER json_encoder* e = PTR(json_encoder, encoder)
void pdb_json_free_encoder(uint64_t encoder) { release(PTR(json_encoder, encoder)); }
void pdb_json_start_array(uint64_t encoder) { ENCODER; e->startArray(e); }
void pdb_json_add_array_member(uint64_t encoder) { ENCODER; e->addArrayMember(e); }
void pdb_json_end_array(uint64_t encoder) { ENCODER; e->endArray(e); }
void pdb_json_start_table(uint64_t encoder) { ENCODER; e->startTable(e); }
void pdb_json_add_table_member(uint64_t encoder, const uint8_t* name, size_t name_len) {
	ENCODER;
	e->addTableMember(e, (const char*)name, (int)name_len);
}
void pdb_json_end_table(uint64_t encoder) { ENCODER; e->endTable(e); }
void pdb_json_write_null(uint64_t encoder) { ENCODER; e->writeNull(e); }
void pdb_json_write_bool(uint64_t encoder, bool value) { ENCODER; if (value) e->writeTrue(e); else e->writeFalse(e); }
void pdb_json_write_int(uint64_t encoder, int32_t value) { ENCODER; e->writeInt(e, value); }
void pdb_json_write_double(uint64_t encoder, double value) { ENCODER; e->writeDouble(e, value); }
void pdb_json_write_string(uint64_t encoder, const uint8_t* value, size_t value_len) {
	ENCODER;
	e->writeString(e, (const char*)value, (int)value_len);
}

// ---- Lua -----------------------------------------------------------------------

static struct {
	const char* name;
	int is_static;
	lua_reg* functions;
	lua_val* values;
	size_t function_count, value_count;
} class;

void pdb_lua_class_begin(const uint8_t* name, size_t name_len, bool is_static) {
	memset(&class, 0, sizeof class);
	class.name = keep(name, name_len);
	class.is_static = is_static;
	class.functions = allocate(sizeof *class.functions); // Both lists end with an empty entry.
	class.values = allocate(sizeof *class.values);
}

void pdb_lua_class_function(const uint8_t* name, size_t name_len, pdb_fn function) {
	size_t n = class.function_count;
	lua_reg* grown = pd->system->realloc(class.functions, (n + 2) * sizeof *grown);
	if (grown == NULL) { pd->system->error("Out of memory"); return; }
	grown[n] = (lua_reg){keep(name, name_len), (lua_CFunction)function};
	grown[n + 1] = (lua_reg){0};
	class.functions = grown;
	class.function_count = n + 1;
}

static void class_value(const uint8_t* name, size_t name_len, lua_val value) {
	size_t n = class.value_count;
	lua_val* grown = pd->system->realloc(class.values, (n + 2) * sizeof *grown);
	if (grown == NULL) { pd->system->error("Out of memory"); return; }
	value.name = keep(name, name_len);
	grown[n] = value;
	memset(&grown[n + 1], 0, sizeof *grown);
	class.values = grown;
	class.value_count = n + 1;
}

void pdb_lua_class_int(const uint8_t* name, size_t name_len, uint32_t value) {
	class_value(name, name_len, (lua_val){.type = kInt, .v.intval = value});
}

void pdb_lua_class_float(const uint8_t* name, size_t name_len, float value) {
	class_value(name, name_len, (lua_val){.type = kFloat, .v.floatval = value});
}

void pdb_lua_class_string(const uint8_t* name, size_t name_len, const uint8_t* value, size_t value_len) {
	class_value(name, name_len, (lua_val){.type = kStr, .v.strval = keep(value, value_len)});
}

bool pdb_lua_class_end(void) {
	pdb_load_error = NULL;
	return pd->lua->registerClass(class.name, class.functions, class.values, class.is_static, &pdb_load_error) != 0;
}

uint32_t pdb_lua_arg_kind(int32_t pos) { return (uint32_t)pd->lua->getArgType(pos, NULL); }

const char* pdb_lua_arg_class(int32_t pos) {
	const char* name = NULL;
	pd->lua->getArgType(pos, &name);
	return name;
}

uint32_t pdb_lua_arg_bytes(int32_t pos, uint8_t* out, size_t out_len) {
	size_t n = 0;
	const char* bytes = pd->lua->getArgBytes(pos, &n);
	copy_out((const uint8_t*)bytes, n, 0, out, out_len);
	return bytes == NULL ? 0 : (uint32_t)n;
}

uint64_t pdb_lua_arg_object(int32_t pos, const uint8_t* kind, size_t kind_len, uint64_t* object) {
	PDB_CSTR(kind);
	LuaUDObject* ud = NULL;
	void* value = pd->lua->getArgObject(pos, kind_z.s, &ud);
	*object = HANDLE(ud);
	return HANDLE(value);
}

uint64_t pdb_lua_push_object(uint64_t value, const uint8_t* kind, size_t kind_len, int32_t values) {
	return HANDLE(pd->lua->pushObject(PTR(void, value), keep(kind, kind_len), values));
}

void pdb_lua_push_bytes(const uint8_t* data, size_t data_len) { pd->lua->pushBytes((const char*)data, data_len); }

// ---- Scoreboards ---------------------------------------------------------------

int32_t pdb_scoreboards_scoreboards(pdb_fn callback) {
	return pd->scoreboards->getScoreboards((BoardsListCallback)callback);
}
int32_t pdb_scoreboards_add_score(const uint8_t* board, size_t board_len, uint32_t value, pdb_fn callback) {
	PDB_CSTR(board);
	return pd->scoreboards->addScore(board_z.s, value, (AddScoreCallback)callback);
}
int32_t pdb_scoreboards_personal_best(const uint8_t* board, size_t board_len, pdb_fn callback) {
	PDB_CSTR(board);
	return pd->scoreboards->getPersonalBest(board_z.s, (PersonalBestCallback)callback);
}
int32_t pdb_scoreboards_scores(const uint8_t* board, size_t board_len, pdb_fn callback) {
	PDB_CSTR(board);
	return pd->scoreboards->getScores(board_z.s, (ScoresCallback)callback);
}
void pdb_scoreboards_free_score(void* score) { pd->scoreboards->freeScore(score); }
void pdb_scoreboards_free_boards(void* boards) { pd->scoreboards->freeBoardsList(boards); }
void pdb_scoreboards_free_scores(void* scores) { pd->scoreboards->freeScoresList(scores); }

void pdb_scoreboards_read_score(void* score, pdb_Score* out) {
	PDScore* s = score;
	*out = (pdb_Score){s->rank, s->value};
}
const char* pdb_scoreboards_score_player(void* score) { return ((PDScore*)score)->player; }
const char* pdb_scoreboards_score_board(void* score) { return ((PDScore*)score)->boardID; }

void pdb_scoreboards_scores_info(void* scores, pdb_ScoresInfo* out) {
	PDScoresList* s = scores;
	*out = (pdb_ScoresInfo){s->count, s->lastUpdated, s->playerIncluded != 0, s->limit};
}
const char* pdb_scoreboards_scores_board(void* scores) { return ((PDScoresList*)scores)->boardID; }
void pdb_scoreboards_scores_at(void* scores, uint32_t index, pdb_Score* out) {
	PDScoresList* s = scores;
	if (index < s->count) *out = (pdb_Score){s->scores[index].rank, s->scores[index].value};
}
const char* pdb_scoreboards_scores_player_at(void* scores, uint32_t index) {
	PDScoresList* s = scores;
	return index < s->count ? s->scores[index].player : NULL;
}

uint32_t pdb_scoreboards_board_count(void* boards) { return ((PDBoardsList*)boards)->count; }
uint32_t pdb_scoreboards_boards_last_updated(void* boards) { return ((PDBoardsList*)boards)->lastUpdated; }
const char* pdb_scoreboards_board_id(void* boards, uint32_t index) {
	PDBoardsList* b = boards;
	return index < b->count ? b->boards[index].boardID : NULL;
}
const char* pdb_scoreboards_board_name(void* boards, uint32_t index) {
	PDBoardsList* b = boards;
	return index < b->count ? b->boards[index].name : NULL;
}
