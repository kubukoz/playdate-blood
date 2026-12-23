# Bloodstream

A game for the [Playdate](https://play.date), written in [Blood](https://github.com/anomalyco/blood).

![The autopilot playing Bloodstream](docs/bloodstream.gif)

You are a white blood cell racing down an artery. The crank is your position on the vessel wall, and the heartbeat sets the pace.

- **Eat viruses.** Each one in a row is worth more, up to ×9. Miss one and the combo is gone.
- **Dodge plaque.** Three hits and you flatline.
- **Fill the charge bar** by eating, then press A to dissolve everything in the vessel.
- **Catch oxygen** to get a life back.

Steer with the crank, or with left and right on the D-pad. A starts the game and releases the charge; B does the same.

It runs on a real Playdate as well as in Playdate Simulator. **[Download it](https://github.com/kubukoz/playdate-blood/releases/latest)**, unzip it, and either open it in the Simulator or [sideload it](https://play.date/account/sideload/).

## Tiny and quick

**The whole game is 12,107 bytes on the device.** That's `pdex.bin`, compressed by the SDK's `pdc`: code, runtime and graphics, since everything is drawn in code. The GIF above is 89 times bigger.

It never allocates from the heap, and it builds about as fast as you can say "bloodstream":

| Build | From scratch | After a one-line edit |
| --- | --- | --- |
| Simulator | 1.4 s | 0.8 s |
| Device | 2.8 s | 2.7 s |
| Both | 3.7 s | 3.9 s |

These are medians of three `./build.sh` runs on a busy M1 Max. "From scratch" is a fresh clone with Blood's object cache off, though Blood's standard library comes precompiled. Device builds gain little from caching because the script always recompiles all the retargeted IR.

## Build

You need:

- Blood 0.0.19
- the [Playdate SDK](https://play.date/dev/) (built with 3.0.3)
- Clang with the ARM backend; Apple's works
- for the device, `arm-none-eabi-gcc`

```sh
./build.sh          # Simulator and device
./build.sh sim      # Simulator only
./build.sh device   # device only
```

This makes `Bloodstream.pdx`. Open it in Playdate Simulator, and choose **Device → Upload Game to Device** to install it. The build script has only been run on an Apple silicon Mac.

The script finds the SDK through `PLAYDATE_SDK_PATH` or `~/.Playdate/config`.

```sh
blood test          # game rules, and whether every wave can be survived
tools/gif.sh        # record the GIF above again
```

## How Blood gets onto a Playdate

The Simulator is easy: Blood builds a native static library, and a C file connects it to the SDK.

The device has a Cortex-M7, which Blood can't target. It can target 32-bit WebAssembly, though, and it can print the LLVM IR for that. The two have the same pointer size, byte order and struct layout, so `build.sh`:

1. asks Blood for wasm32 LLVM IR, with SIMD off
2. rewrites it with [`tools/retarget.awk`](tools/retarget.awk)
3. compiles it with Clang for `thumbv7em-none-eabihf`
4. links it with `arm-none-eabi-gcc` and the SDK's linker script

The rewrite is small:

- It changes the target triple and data layout.
- It drops the wasm CPU attributes. They override Clang's flags, and floats would silently be passed in the wrong registers.
- It turns thread-locals into plain globals.
- It removes the WebAssembly allocator and libc functions from Blood's runtime.
- It sends Blood's traps to the Playdate's error screen, so an overflow reports its name instead of crashing the console.

The device code comes to about 12 KB and never uses the heap: the whole game state is one flat struct in a static buffer.

This relies on what Blood 0.0.19 happens to emit, so another version may need changes to the rewrite.

## Layout

| Path | What's there |
| --- | --- |
| `src/world.blood` | The rules: movement, waves, collisions, scoring, autopilot |
| `src/draw.blood` | Drawing and sound |
| `src/main.blood` | The functions C calls |
| `platform/playdate.c` | The adapter between those and the Playdate SDK |
| `Source/` | What `pdc` packages |

## License

[Apache 2.0](LICENSE)
