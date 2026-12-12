# pdp11_stuff

PDP-11 sundries.

| Directory | Contents |
|---|---|
| `front_panel/` | A PDP-11/03 front panel board (KiCad) and its Arduino panel emulator firmware |
| `bsd/` | Builds 2.11BSD disk images and a cross-compiling sysroot in SIMH |
| `mdrsys/` | EEPROM images and tools for an MRV11-C card from a Mark Document Reader system |
| `rwg/` | EEPROM images and tools for an MRV11-C card from a Reticon Width Gauge |
| `uc07/` | Starts the Emulex UC07's firmware-resident diagnostics through console ODT |

Each directory has its own README.  `.github/workflows/lint.yml` runs
actionlint on the workflows.
