# Conveyor Bork

A casual Playdate game written in Blood, using [the library](../../README.md).

![The autopilot playing Conveyor Bork](docs/bork.gif)

A shiba sits at a conveyor belt of snacks and has opinions. Crank the belt until the right dish is in front of them, then pass it.

- **Give them what's in the bubble.** Later they want two or three things, in any order. Their eyes follow the nearest dish they're after.
- **Keep them happy.** The bar at the top right drains, and faster as you go. When it's empty, they turn their back on you.
- **Eight right in a row start a feast.** For six seconds, any treat will do.
- **Never pass chocolate or onions**, not even in a feast. They're bad for dogs, and the shiba knows it.
- **Every five in a row** raise what a treat is worth, up to ×5.

The crank moves the belt, or left and right on the D-pad. A passes the dish; B does the same.

## Build

```sh
../../playdate/build.sh     # Simulator and device; or add `sim` or `device`
blood test bork             # the rules, and whether the autopilot can keep up
tools/gif.sh                # record the GIF above again
```

| Path | What's there |
| --- | --- |
| `src/world.blood` | The rules: the belt, wishes, mood, feasts, scoring, autopilot |
| `src/draw.blood` | The shiba, the food and the shop, all drawn in code |
| `src/music.blood` | The tune |
| `src/kit.blood` | Fonts, sounds and the saved score |
| `src/main.blood` | The functions the library calls |
| `tools/art.py` | Draws the launcher's icon and card, and the splash, into `Source/launcher` |
