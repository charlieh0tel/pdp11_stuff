# PDP-11/03 front panel

| Path | What |
|---|---|
| `board/` | the front panel board, a KiCad 10 project |
| `firmware/pdp11_03_panel_emulator/` | Arduino panel emulator (with a Makefile using arduino-cli) |
| `firmware/pdp11_03_panel_emulator_atx/` | the emulator's variant for ATX power |

Custom symbols, footprints and 3D models come from
[kicad_libs](https://github.com/charlieh0tel/kicad_libs): clone it (with
`git-lfs`) and set the KiCad path variable `CH_KICAD` to the clone.

Moved here from [ee_stuff](https://github.com/charlieh0tel/ee_stuff) with
history.
