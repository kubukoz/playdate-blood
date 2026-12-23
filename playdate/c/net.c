// Connections that a game polls, for src/net.blood. This owns them and gets their callbacks, so
// that the game needs neither callbacks nor cleanup.
#include <string.h>
#include "pdb.h"

#define SLOTS 4 // As many as a Playdate can have open.
#define CONNECT_MS 15000 // Joining the Wi-Fi alone can take 10 seconds.
#define QUIET_MS 2000
#define RELEASE_MS 1000

// src/net.blood has these too.
enum { DENIED = -100, TOO_MANY = -101, SILENT = -103, NOT_OPEN = -104 };
typedef enum { IDLE, WAITING, OPENED, DATA, DONE, QUIET, FAILED } event;

typedef struct {
	uint32_t id; // 0 if free. Its last two bits are the slot, and no two connections share one.
	HTTPConnection* http; // One of these is NULL.
	TCPConnection* tcp;
	uint32_t patience; // How long nothing may arrive, or 0 for ever.
	uint32_t since; // When something last did.
	int error;
	int size, got; // How long the answer is, or -1 if the server hasn't said, and what we've read.
	bool bodiless, headed; // HTTP: there's no body to wait for, and the headers are here.
	bool opened, told, ended;
} connection;

static connection slots[SLOTS];

// Closed ones, to release later. The SDK may have a callback queued for them, which it would make
// with freed memory: that crashes the Simulator of SDK 3.0.3.
static struct { HTTPConnection* http; TCPConnection* tcp; uint32_t since; } closed[4 * SLOTS];
static uint32_t made;

static uint32_t now(void) { return pd->system->getCurrentTimeMilliseconds(); }

static connection* find(uint32_t id) {
	connection* c = &slots[id % SLOTS];
	return id != 0 && c->id == id ? c : NULL;
}

static void release(size_t i) {
	if (closed[i].http != NULL) pd->network->http->release(closed[i].http);
	if (closed[i].tcp != NULL) pd->network->tcp->release(closed[i].tcp);
	closed[i].http = NULL;
	closed[i].tcp = NULL;
}

// The update loop calls this too.
void pdb_net_sweep(void) {
	for (size_t i = 0; i < sizeof closed / sizeof *closed; i++)
		if ((closed[i].http != NULL || closed[i].tcp != NULL) && now() - closed[i].since > RELEASE_MS) release(i);
}

static connection* reserve(void) {
	pdb_net_sweep(); // Lua games have their own update loop.
	for (uint32_t i = 0; i < SLOTS; i++) {
		if (slots[i].id != 0) continue;
		made = made % 0x3fffffff + 1;
		slots[i] = (connection){ .id = made * SLOTS + i, .since = now(), .patience = CONNECT_MS, .size = -1 };
		return &slots[i];
	}
	return NULL;
}

static void drop(connection* c) {
	size_t at = 0;
	for (size_t i = 0; i < sizeof closed / sizeof *closed; i++) {
		if (closed[i].http == NULL && closed[i].tcp == NULL) { at = i; break; }
		if (closed[at].since - closed[i].since < 0x80000000) at = i; // The oldest, if all are taken.
	}
	release(at);
	closed[at].http = c->http;
	closed[at].tcp = c->tcp;
	closed[at].since = now();
	c->id = 0; // Before closing, in case that calls back.
	if (c->http != NULL) pd->network->http->close(c->http);
	if (c->tcp != NULL) pd->network->tcp->close(c->tcp);
}

// ---- Callbacks. They only take notes, since the SDK may still be using the connection.

static void* tag(const connection* c) { return (void*)(uintptr_t)c->id; }

static void on_complete(HTTPConnection* http) {
	connection* c = find((uint32_t)(uintptr_t)pd->network->http->getUserdata(http));
	if (c != NULL) c->ended = true;
}

// The number in a Content-Length header, or -1. Newlib's atoi and strcasecmp clash with Blood's runtime.
static int content_length(const char* key, const char* value) {
	const char* want = "content-length";
	while (*want != 0 && (*key | 32) == *want) { key++; want++; }
	if (*want != 0 || *key != 0) return -1;
	while (*value == ' ') value++;
	int n = -1;
	for (; *value >= '0' && *value <= '9' && n < 200000000; value++) n = (n < 0 ? 0 : n) * 10 + (*value - '0');
	return n;
}

static void on_header(HTTPConnection* http, const char* key, const char* value) {
	connection* c = find((uint32_t)(uintptr_t)pd->network->http->getUserdata(http));
	if (c == NULL) return;
	c->since = now();
	int size = key != NULL && value != NULL ? content_length(key, value) : -1;
	if (size >= 0) c->size = size;
}

static void on_headers_read(HTTPConnection* http) {
	connection* c = find((uint32_t)(uintptr_t)pd->network->http->getUserdata(http));
	if (c == NULL) return;
	int status = pd->network->http->getResponseStatus(http);
	c->headed = true;
	if (status == 204 || status == 304) c->bodiless = true;
}

static void on_open(TCPConnection* tcp, PDNetErr error, void* id) {
	(void)tcp;
	connection* c = find((uint32_t)(uintptr_t)id);
	if (c == NULL) return;
	c->opened = error == NET_OK;
	c->error = error;
	c->since = now();
}

static void on_closed(TCPConnection* tcp, PDNetErr error) {
	(void)error; // The SDK's idea of an error includes the other side hanging up.
	connection* c = find((uint32_t)(uintptr_t)pd->network->tcp->getUserdata(tcp));
	if (c != NULL) c->ended = true;
}

static enum { UNASKED, ASKING, ALLOWED, REFUSED } answer;
static void on_access(bool allowed, void* unused) { (void)unused; answer = allowed ? ALLOWED : REFUSED; }

// ---- What src/net.blood calls

uint32_t pdb_net_access(const uint8_t* purpose, size_t purpose_len) {
	if (answer == UNASKED) {
		PDB_CSTR(purpose);
		answer = ASKING;
		// No server means all of them, and the answer counts for TCP as well.
		enum accessReply reply = pd->network->http->requestAccess(NULL, 0, false, purpose_z.s, on_access, NULL);
		if (reply == kAccessAllow) answer = ALLOWED;
		if (reply == kAccessDeny) answer = REFUSED;
	}
	return (uint32_t)answer - ASKING;
}

uint32_t pdb_net_request(const uint8_t* host, size_t host_len, int32_t port, bool ssl,
	const uint8_t* method, size_t method_len, const uint8_t* path, size_t path_len,
	const uint8_t* headers, size_t headers_len, const uint8_t* body, size_t body_len, int32_t* error) {
	const struct playdate_http* http = pd->network->http;
	PDB_CSTR(host); PDB_CSTR(method); PDB_CSTR(path); PDB_CSTR(headers);
	connection* c = reserve();
	if (c == NULL) { *error = TOO_MANY; return 0; }
	uint32_t id = c->id;
	// Always a new one: a second request on the same connection crashes Playdate OS 3.1.2.
	c->http = http->newConnection(host_z.s, port, ssl);
	if (c->http == NULL) { *error = DENIED; drop(c); return 0; }
	http->setUserdata(c->http, tag(c));
	http->setConnectTimeout(c->http, CONNECT_MS);
	http->setKeepAlive(c->http, false);
	http->setHeaderReceivedCallback(c->http, on_header);
	http->setHeadersReadCallback(c->http, on_headers_read);
	http->setRequestCompleteCallback(c->http, on_complete);
	c->bodiless = strcmp(method_z.s, "HEAD") == 0;
	*error = http->query(c->http, method_z.s, path_z.s, headers_len > 0 ? headers_z.s : NULL, headers_len,
		body_len > 0 ? (const char*)body : NULL, body_len);
	if (*error == NET_OK) return id;
	drop(c);
	return 0;
}

uint32_t pdb_net_connect(const uint8_t* host, size_t host_len, int32_t port, bool ssl, int32_t* error) {
	const struct playdate_tcp* tcp = pd->network->tcp;
	PDB_CSTR(host);
	connection* c = reserve();
	if (c == NULL) { *error = TOO_MANY; return 0; }
	uint32_t id = c->id;
	c->tcp = tcp->newConnection(host_z.s, port, ssl);
	if (c->tcp == NULL) { *error = DENIED; drop(c); return 0; }
	c->patience = 0;
	tcp->setUserdata(c->tcp, tag(c));
	tcp->setConnectTimeout(c->tcp, CONNECT_MS);
	tcp->setConnectionClosedCallback(c->tcp, on_closed);
	*error = tcp->open(c->tcp, on_open, tag(c));
	if (*error == NET_OK) return id;
	drop(c);
	return 0;
}

static event finish(connection* c, event e, int with, int32_t* value) {
	*value = with;
	drop(c);
	return e;
}

static event poll_http(connection* c, uint8_t* out, size_t out_len, int32_t* value) {
	const struct playdate_http* http = pd->network->http;
	size_t ready = http->getBytesAvailable(c->http);
	if (ready > 0) {
		c->since = now();
		// Never more than there is, or `read` would wait for it.
		int n = out_len == 0 ? 0 : http->read(c->http, out, (unsigned)(ready < out_len ? ready : out_len));
		if (n < 0) return finish(c, FAILED, n, value);
		c->got += n;
		*value = n;
		return n == 0 ? WAITING : DATA;
	}
	int status = http->getResponseStatus(c->http), error = http->getError(c->http);
	bool sized = c->size >= 0;
	if (c->headed && (c->bodiless || (sized && c->got >= c->size))) return finish(c, DONE, status, value);
	// Without a length, the end is when the server hangs up.
	if (c->headed && !sized && (error == NET_CONNECTION_CLOSED || (c->ended && error == NET_OK))) return finish(c, DONE, status, value);
	if (error != NET_OK) return finish(c, FAILED, error, value);
	if (c->ended) return finish(c, FAILED, NET_CONNECTION_CLOSED, value);
	uint32_t waited = now() - c->since;
	// The SDK needn't notice the end of an answer without a length.
	if (c->headed && !sized && waited > QUIET_MS) return finish(c, QUIET, status, value);
	if (c->patience > 0 && waited > c->patience) return finish(c, FAILED, SILENT, value);
	return WAITING;
}

static event poll_tcp(connection* c, uint8_t* out, size_t out_len, int32_t* value) {
	const struct playdate_tcp* tcp = pd->network->tcp;
	if (!c->opened) {
		if (c->error != NET_OK) return finish(c, FAILED, c->error, value);
		if (c->ended) return finish(c, FAILED, NET_CONNECTION_CLOSED, value);
		return now() - c->since > 2 * CONNECT_MS ? finish(c, FAILED, SILENT, value) : WAITING;
	}
	if (!c->told) { c->told = true; return OPENED; }
	size_t ready = tcp->getBytesAvailable(c->tcp);
	if (ready > 0) {
		c->since = now();
		int n = out_len == 0 ? 0 : tcp->read(c->tcp, out, ready < out_len ? ready : out_len);
		if (n < 0) return finish(c, FAILED, n, value);
		*value = n;
		return n == 0 ? WAITING : DATA;
	}
	if (c->ended) return finish(c, DONE, 0, value);
	int error = tcp->getError(c->tcp);
	if (error != NET_OK) return error == NET_CONNECTION_CLOSED ? finish(c, DONE, 0, value) : finish(c, FAILED, error, value);
	// On Playdate OS 3.1.2, data can stop arriving with the connection still open and no error.
	if (c->patience > 0 && now() - c->since > c->patience) return finish(c, FAILED, SILENT, value);
	return WAITING;
}

uint32_t pdb_net_poll(uint32_t id, uint8_t* out, size_t out_len, int32_t* value) {
	connection* c = find(id);
	*value = 0;
	if (c == NULL) return IDLE;
	return c->http != NULL ? poll_http(c, out, out_len, value) : poll_tcp(c, out, out_len, value);
}

int32_t pdb_net_send(uint32_t id, const uint8_t* data, size_t data_len) {
	connection* c = find(id);
	if (c == NULL || c->tcp == NULL || !c->opened || c->ended) return NOT_OPEN;
	if (data_len == 0) return NET_OK;
	int n = pd->network->tcp->write(c->tcp, data, data_len);
	if (n < 0) return n;
#if !TARGET_SIMULATOR // The Simulator's says 0 whatever happens.
	if (n == 0) return NET_WRITE_BUSY;
	if ((size_t)n < data_len) { // The rest can't be sent later without mixing messages up.
		drop(c);
		return NET_WRITE_ERROR;
	}
#endif
	return NET_OK;
}

void pdb_net_set_patience(uint32_t id, uint32_t ms) {
	connection* c = find(id);
	if (c != NULL) c->patience = ms;
}

void pdb_net_close(uint32_t id) {
	connection* c = find(id);
	if (c != NULL) drop(c);
}
