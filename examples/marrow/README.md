# Bone Marrow

A turn-based Playdate game written in Blood, using [the library](../../README.md).

![The autopilot playing Bone Marrow](docs/marrow.gif)

You are a stem cell, eight floors deep in the bone, looking for the way into the blood. Nothing moves until you do. **Crank back to take turns back**, even the one that killed you.

- **Going back uses up marrow**, a drop's worth of 3 turns at a time. Looking around in the past is free; you pay once you take a turn there.
- **Let them come to you.** Whoever closes the gap gets hit first.
- **Bacteria** come straight for you. **Viruses** wander half of the time. **Osteoclasts** move every second turn, take two hits and give two, and eat their way through the bone. Their mouths open before they move.
- **Red cells** give health back, and wait for you if you don't need them yet.

The D-pad moves and strikes, and A waits a turn. B takes a turn back too, for when the crank is docked. The game saves your run when you leave.

## What it's an example of

- **Sprites, image tables and a tile map.** Everything on the screen is a sprite, in `src/stage.blood`, and `tools/art.py` draws the images.
- **Drawing only when something changes.** Between turns, `update` returns `false`.
- **Undo.** A `World` is flat, so a copy of it is all it takes to come back. `src/timeline.blood` keeps the last 64.
- **Saving a run**, with a version, in a file that can be damaged without breaking the game.
- **Rules that don't know about the Playdate**, so the tests can play whole runs.

## Build

```sh
../../playdate/build.sh     # Simulator and device; or add `sim` or `device`
blood test marrow           # the rules, undo and saves, and whether the autopilot gets out
tools/gif.sh                # record the GIF above again
```

| Path | What's there |
| --- | --- |
| `src/world.blood` | The rules: digging floors, turns, and what each foe does |
| `src/timeline.blood` | Going back, and what it costs |
| `src/save.blood` | A run as bytes, and back |
| `src/pilot.blood` | The autopilot, which looks four turns ahead |
| `src/stage.blood` | The sprites, the bar and the cards |
| `src/kit.blood` | Fonts, sounds and the best run |
| `src/main.blood` | The functions the library calls, and the controls |
| `tools/art.py` | Draws the images, the launcher's icon and card, and the splash |
