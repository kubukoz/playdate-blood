# Updog

A Playdate platformer that only goes up, written in Blood, using [the library](../../README.md).

![The autopilot playing Updog](docs/updog.gif)

A shiba climbs a tower that has no top. The faster you run, the higher you jump, up to four floors at once.

- **Bounce off the walls.** They turn you round and leave you nearly all of your speed, which is how to get enough of it.
- **Keep going.** From the fifth floor on, the view climbs without you, and faster every 25 seconds. It's over when not even your ears show.
- **Skip floors for a combo.** Two jumps or more in a row that each go up two floors or more, with at most 3 seconds between them, pay the square of the combo: 10 pays 100. Going up just one floor ends it. Falling doesn't, but floors only count once.
- **Do tricks for more.** Bouncing off a wall during the jump adds 2 to the combo, and so does going up four floors at once.

Left and right on the D-pad run, and A or B jumps. Hold it to jump again on landing. On the title and after the end, B shows what earns points.

Every fifty floors, the tower looks different.

## Build

```sh
../../playdate/build.sh     # Simulator and device; or add `sim` or `device`
blood test updog            # the rules, and whether the autopilot finds a way up
tools/gif.sh                # record the GIF above again
```

| Path | What's there |
| --- | --- |
| `src/world.blood` | The rules: running, jumping, walls, floors, combos, scoring |
| `src/pilot.blood` | The autopilot, which tries out jumps and keeps the best |
| `src/draw.blood` | The shiba and the tower, all drawn in code |
| `src/music.blood` | The tune, which speeds up with the view |
| `src/kit.blood` | Fonts, sounds and the saved score |
| `src/main.blood` | The functions the library calls, and the controls |
| `tools/art.py` | Draws the launcher's icon and card, and the splash, into `Source/launcher` |
