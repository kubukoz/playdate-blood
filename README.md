# Blood for Playdate

Write [Playdate](https://play.date) games in [Blood](https://github.com/anomalyco/blood). This is a library with the whole Playdate C API, a build script for the Simulator and the console, and an example game.

[![The autopilot playing Bloodstream](examples/bloodstream/docs/bloodstream.gif)](examples/bloodstream)

That's **[Bloodstream](examples/bloodstream)**, which runs on a real Playdate and fits in 14 KB.

## Start a game

You need:

- Blood 0.0.19
- the [Playdate SDK](https://play.date/dev/) 3.0.3
- Clang with the ARM backend; Apple's works
- for the device, `arm-none-eabi-gcc`
- an Apple silicon Mac

```sh
git clone https://github.com/kubukoz/playdate-blood
playdate-blood/playdate/new.sh my-game "My Game"
cd my-game/my_game
../playdate/build.sh          # or `build.sh sim`, or `build.sh device`
open MyGame.pdx               # in Playdate Simulator
```

`new.sh` makes a workspace holding your game and its own copy of the library, so nothing changes under you. To install a game on the console, choose **Device → Upload Game to Device** in the Simulator. The scripts find the SDK through `PLAYDATE_SDK_PATH` or `~/.Playdate/config`.

### Or use Git

A game can also depend on this repository, without a copy of the library. In its `package.blood`:

```blood
deps: [Dep {
    name: "playdate"
    source: .Git { url: "https://github.com/kubukoz/playdate-blood", rev: "d4c2ed634a70813dec787185057c82029ca69692", path: "playdate" }
    allow_ffi: true
}]
```

Then, in the game's folder:

```sh
blood pkg lock     # writes package.lock; run it again after changing `rev`
blood pkg fetch    # downloads the library into .blood/pkgs
"$(blood pkg info playdate | sed -n 's/^ *cached: *//p')/build.sh"
```

`new.sh` doesn't set this up, and has to be run from a clone. To convert a game it made, change `deps`, then delete the `playdate` folder and take it out of `workspace.blood`.

## What a game looks like

```blood
namespace my_game

@repr(C)
pub struct Game { pub x: f32 }

@export("pd_game_size")
pub fn size() -> u32 { std.mem.size_of<Game>().to_u32() }

@export("pd_game_start")
pub fn start(mut game: Game) needs { playdate.Api } { game.x = 200.0 }

@export("pd_game_update")
pub fn update(mut game: Game) -> bool needs { playdate.Api } {
    game.x += playdate.System.crank_change()
    playdate.Graphics.clear(playdate.WHITE)
    playdate.fill_circle(game.x.to_i32(), 120, 20, playdate.Color.shade(8))
    true
}

/// Never runs. A device build keeps only what `main` reaches, so this reaches every export.
pub fn main() -> u8 {
    provide { playdate.Api } {
        let game = Game { x: 0.0 }
        start(mut game)
        if update(mut game) && size() > 0 { 0 } else { 1 }
    }
}
```

- `Game` is all your state. It starts as zeros. It has to be flat: numbers, bools, handles, fixed arrays, and `@repr(C)` structs of those.
- `update` returns whether it drew anything.
- To hear about locking, pausing or quitting, export `pd_game_event` with `(mut game: Game, event: u32, arg: u32)`. The numbers are `playdate.Event`'s, in order. Call it from `main` too.
- If Blood traps on the console, on an overflow for example, the error screen names the trap.

## The API

[`playdate/src/api.blood`](playdate/src/api.blood) lists everything, with the C name of each function. There's a service for each table in the C API: `playdate->graphics->drawLine` is `playdate.Graphics.draw_line`, and `playdate->sound->synth->playNote` is `playdate.Synths.play_note`. `new` and `get` lose the rest of their names: `newSynth` is `Synths.new`, and `getCrankAngle` is `System.crank_angle`.

[`playdate/src/playdate.blood`](playdate/src/playdate.blood) adds shortcuts such as `buttons`, `draw_text`, `fill_circle`, `read_file` and `Bitmap.load`.

Of the SDK's 568 functions, 559 are here. The other nine are:

| Left out | Why |
| --- | --- |
| `setUpdateCallback` | The library calls it, and then your `pd_game_update` |
| `formatString`, `vaFormatString`, `parseString` | C's `printf` and `scanf`; Blood has string interpolation and `std.num` |
| two `setStencil`s, `setGenerator_deprecated`, `getTempo_deprecated`, `callFunction_deprecated` | The SDK deprecates them, and their replacements are here |

Some things differ from C:

- **Handles**, such as `playdate.Bitmap`, are plain values. Nothing frees them for you. A failed load gives one where `is_none()` is true.
- **Colors** are `playdate.BLACK` and friends, `Color.shade(0..16)`, or `Color.pattern(slot)` after `Graphics.set_pattern`.
- **Results that are arrays**, such as collisions, go into an array you pass. The function returns how many there were.
- **Raw memory**, such as an audio buffer, is read and written through `playdate.Memory`.

### Callbacks

C can call a Blood function marked `@c_fn`, and `@c_symbol` gets its address. List both names in `ffi.symbols` in `package.blood`.

```blood
extern service Callbacks {
    @c_symbol("my_on_menu") fn on_menu() -> std.ffi.CFn<fn(u32) -> ()>
}

@c_fn("my_on_menu")
pub fn on_menu(context: u32) needs { playdate.Memory } { playdate.Memory.set_global(0, 1) }

// in `start`, which now also needs { Callbacks }:
let _ = playdate.System.add_menu_item("Restart", .Some(Callbacks.on_menu()), 0)
```

A callback doesn't get your `Game`. It gets the `u32` you registered it with, and can leave a note for the next `update` in one of 64 `playdate.Memory` globals. Copy its type from `api.blood` exactly, since Blood doesn't check the function against it. Pointers have to stay bare `MutPtr`s; `playdate.Sprite.from_ptr` and its siblings turn them into handles.

[`examples/selftest`](examples/selftest) has working callbacks of most kinds.

### Lua

A game with a `main.lua` in `Source` can call Blood functions registered with `playdate.Lua`. Build it with `PD_CFLAGS=-DPDB_LUA`. `start` then runs once Lua is ready, and Lua has the update loop.

## Tests

```sh
./test.sh                   # the bindings are current, the Blood tests, the self test in the Simulator
./test.sh device            # the self test on a Playdate, connected over USB and unlocked
./test.sh network           # HTTP and TCP in the Simulator; press A when it asks for access
./test.sh device network    # HTTP and TCP on a Playdate; press A when it asks for access
```

Run the first two after changing the library, or updating Blood or the SDK. The device run takes about 40 seconds. It installs a test game, runs it, and removes it and its data again.

[`examples/selftest`](examples/selftest) makes 152 checks and calls 438 of the 613 C functions behind the bindings. All of them pass in the Simulator and on a Playdate. `examples/selftest/coverage.py -v` lists what isn't called.

The rest compile against the SDK's headers for both targets. Apart from networking, below, these are the big groups that no test runs:

- **Scoreboards, video, the microphone, and playing music files**: no tests.
- **Lua**: tried by hand in the Simulator only.

### Networking

[`examples/network`](examples/network) tests HTTP and TCP against a small server that `test.sh` runs on your computer, and HTTPS against example.com. It brings the count to 479 of 613. All 16 checks pass in the Simulator, and passed in 7 of the last 8 runs on a Playdate. The other run stopped after its first request, with no crash logged, and we don't know why. There are also two problems in Playdate OS 3.1.2 to work around. Both also happen in a plain C game without Blood or this library.

**Make a new HTTP connection for every request.** Every run that reused a connection crashed the console, nearly always on the second request, whatever the settings. With a new connection for each, nothing crashed. The docs say that a connection can be reused, and in the Simulator it mostly works, though requests sometimes get lost there.

**TCP can stop receiving.** The connection stays open, writes succeed and `Tcp.error` is 0, but nothing more arrives. Writing often seems to set it off. In 12-second runs of the C game, with a server sending 11 small messages a second:

| The game writes | Runs that stalled |
| --- | --- |
| Never | 0 of 1 |
| Only in a frame that just received something | 1 of 3 |
| Twice a second | 1 of 1 |
| 17 times a second | 3 of 3 |

What the game sent still reached the server, but the console stopped acknowledging what the server sent. Pausing the writes for 10 seconds didn't bring it back. The cause isn't known. So write rarely, preferably right after receiving, and have the server send something regularly, so that the game can notice silence and reconnect.

Smaller things:

- The HTTP connection-closed callback was never called, in the Simulator or on a Playdate. The TCP one works on both.
- On a Playdate, the request-complete callback didn't come for a response sent in chunks without a length. Stop when no more data comes for a while.
- The header callback's name and value are `Option`s, because the SDK can pass NULL on a reused connection.
- `Tcp.write` returns the number of bytes on a Playdate, but 0 in the Simulator.

### SDK surprises

The tests found some surprises in SDK 3.0.3 itself:

- `Sprites.all_overlapping` crashes the Simulator in a game without Lua.
- `Sprites.clear_stencil` makes the Simulator stop the game. So does `Sprites.clear_clip_rects_in_range` when no sprites have been added.
- On a Playdate, `System.delay` can return at once if a file was just written. Check the clock if the wait matters.
- Drawing a sprite after setting its tile map to `TileMap.none()` crashes the Simulator.

## How it works

The Simulator is easy: Blood builds a native static library, and C files connect it to the SDK.

The device has a Cortex-M7, which Blood can't target. It can target 32-bit WebAssembly, though, and it can print the LLVM IR for that. The two have the same pointer size, byte order and struct layout, so `build.sh`:

1. asks Blood for wasm32 LLVM IR, with SIMD off
2. rewrites it with [`retarget.awk`](playdate/tools/retarget.awk)
3. compiles it with Clang for `thumbv7em-none-eabihf`
4. links it with `arm-none-eabi-gcc` and the SDK's linker script

The rewrite is small:

- It changes the target triple and data layout.
- It drops the wasm CPU attributes. They override Clang's flags, and floats would silently be passed in the wrong registers.
- It turns thread-locals into plain globals.
- It removes the WebAssembly allocator and libc functions from Blood's runtime.
- It sends Blood's traps to the Playdate's error screen.

This relies on what Blood 0.0.19 happens to emit, so another version may need changes to the rewrite.

### The bindings

[`gen_bindings.py`](playdate/tools/gen_bindings.py) reads the SDK's headers and writes `api.blood` and the C functions behind it. Functions it can't work out are written by hand in [`extra.c`](playdate/c/extra.c). For a new SDK, run it again: it stops at any function or constant that is neither bound nor listed as left out.

Handles are 64-bit even on the console, because Blood 0.0.19 [can't lay out a 32-bit pointer in a C struct](https://github.com/anomalyco/blood/issues/654).

| Path | What's there |
| --- | --- |
| `playdate/` | The library, and all a game needs |
| `playdate/c/` | The C side: bindings, entry point and update loop |
| `playdate/template/` | What `new.sh` starts from |
| `examples/bloodstream/` | The game |
| `examples/selftest/` | The bindings' tests |
| `examples/network/` | A test of HTTP and TCP |
| `test.sh` | Runs the tests |

## License

[Apache 2.0](LICENSE)
