// What the C files here share. "pdb" is the prefix of every C symbol the bindings import.
#pragma once
#include "pd_api.h"
#include "api.h"

#if !defined(__arm__) && !defined(__aarch64__)
// Callbacks take a PDRect as four floats, which only ARM's calling conventions allow.
#error "These bindings support the Playdate and Apple silicon Macs"
#endif

extern PlaydateAPI* pd;
extern const char* pdb_load_error;

// A NUL-terminated copy of a Blood slice, freed at the end of its scope.
typedef struct { char* s; char small[96]; } pdb_cstr;
void pdb_cstr_init(pdb_cstr* z, const uint8_t* data, size_t len);
void pdb_cstr_free(pdb_cstr* z);
#define PDB_CSTR(name) \
	__attribute__((cleanup(pdb_cstr_free))) pdb_cstr name##_z; pdb_cstr_init(&name##_z, name, name##_len)

LCDColor pdb_color(uint32_t color);

void pdb_net_sweep(void);
