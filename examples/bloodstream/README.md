# Bloodstream

A Playdate game written in Blood, and an example of using [the library](../../README.md).

![The autopilot playing Bloodstream](docs/bloodstream.gif)

You are a white blood cell racing down an artery. The crank is your position on the vessel wall, and the heartbeat sets the pace. A darksynth beat plays along, and its bass gets brighter as you charge up.

- **Eat viruses.** Each one in a row is worth more, up to ×9. Miss one and the combo is gone.
- **Dodge plaque.** Three hits and you flatline.
- **Fill the charge bar** by eating, then press A to dissolve everything in the vessel. Viruses it reaches count as eaten, and plaque scores by your combo, so save it for a crowd.
- **Catch oxygen** to get a life back.

Steer with the crank, or with left and right on the D-pad. A starts the game and releases the charge; B does the same.

**[Download it](https://github.com/kubukoz/playdate-blood/releases/latest)**, unzip it, and either open it in the Simulator or [sideload it](https://play.date/account/sideload/).

## Tiny and quick

**The game itself is 15,734 bytes on the device.** That's `pdex.bin`, compressed by the SDK's `pdc`: code, runtime, graphics and music, since everything is drawn and played in code. The launcher's animated card and other pictures add 108 KB. The GIF above is 96 times bigger.

After a one-line edit it builds in 1.0 s for the Simulator, 3.3 s for the device, or 4.0 s for both. These are medians of three runs on a busy M1 Max.

## Build

```sh
../../playdate/build.sh     # Simulator and device; or add `sim` or `device`
blood test bloodstream      # game rules, and whether every wave can be survived
tools/gif.sh                # record the GIF above again
```

| Path | What's there |
| --- | --- |
| `src/world.blood` | The rules: movement, waves, collisions, scoring, autopilot |
| `src/draw.blood` | Drawing, and which sounds to play |
| `src/music.blood` | The music: notes, instruments and timing |
| `src/kit.blood` | Fonts, synths, shades and the saved score |
| `src/main.blood` | The functions the library calls |
| `tools/art.py` | Draws the launcher's icon and card, and the splash, into `Source/launcher` |
