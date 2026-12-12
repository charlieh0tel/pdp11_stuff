# Emulex UC07

`frd_start.py` starts the UC07's firmware-resident diagnostics (FRD) on
a PDP-11 halted at the console ODT prompt (`@`), over a serial port.
It uses only the Python standard library.

Given a device, nothing else may have the serial port open while it
runs: a terminal program or console logger would take the echoes.
Close or stop them first, and reattach afterward.  With `--stdio`, it
runs inside minicom instead.

```
uv run frd_start.py /dev/ttyUSB0 [--baud 9600] [--csr 172150] [--watch 5] [--dry-run]
uv run frd_start.py --stdio [--csr 172150]
```

| Option | Meaning |
|---|---|
| `--baud` | Port speed; the port is set raw, 8N1, no flow control, no hangup on close |
| `--csr` | The UC07's 16-bit CSR, in octal; IP is at the CSR, SA at CSR+2 |
| `--watch` | Seconds to copy the FRD's output to stdout before exiting |
| `--dry-run` | Prints the ODT lines and exits, opening nothing |
| `--stdio` | Uses stdin and stdout as the port, in place of a device; leaves the port's settings alone and ignores `--baud` and `--watch` |

It types one character at a time and waits for each echo, then:

| ODT line | Check |
|---|---|
| CR | Waits for `@` |
| `17772150/1` | |
| `17772152/` CR, repeated | Until SA reads `005400` |
| `17772152/30003` | SA reads `005400` |
| `17772152/` CR, repeated | Until SA reads `000400` |
| `17772152/42000` | SA reads `000400` |
| `17772152/` CR, repeated | After `PAUSE_SECONDS`, until SA reads `002000` |
| `200G` | Does not wait for the `G`'s echo |

Each poll of SA gives up after `SA_TIMEOUT_SECONDS`; until then, any
other reading is taken as the UC07 not having reached that step yet.

Each line ends with CR and the address is retyped, in place of the
manual's LF and `/`.  It stops with an error, before `200G`, on a
missing or wrong echo, a `?` from ODT, a missing prompt or an
SA poll's timeout.  It logs each location's contents to stderr.
The eighth bit of what ODT sends is ignored.

## Minicom

A file transfer protocol entry runs it from minicom, which keeps the
port, its settings and any capture.  In Ctrl-A O, File transfer
protocols, add:

| Name | Program | Name | U/D | FullScr | IO-Red. | Multi |
|---|---|---|---|---|---|---|
| `uc07 frd` | `python3 /path/to/uc07/frd_start.py --stdio` | N | D | N | Y | N |

It is a download entry, like `rz`, so that minicom asks for no file.
With the PDP-11 at `@`, Ctrl-A R and `uc07 frd` start it.  Minicom
shows its log, on stderr, in a window, and the FRD's output in the
terminal once it exits.

`make check` runs ruff, mypy and pytest.  The tests drive a fake ODT on
a pty.

## Source

Sequence and SA readings: Emulex UC07 manual, UC0751001-F, section
5.4.2, "Starting F.R.D. on an LSI-11 System".  Other CSRs: its table
5-3.
