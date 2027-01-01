# romtools

Tools and make rules shared by `mdrsys/`, `rwg/` and `falcon_ise/`.

| File | Does |
|---|---|
| `combine.c` | Interleaves low and high byte-wide dumps into a little-endian 16-bit image |
| `checksum.c` | Prints the 16-bit sum of a file's bytes, in hex |
| `bin2abs.c` | Converts an image to PDP-11 absolute loader format, given load and start addresses |
| `rom.mk` | Builds the tools here, and gives each directory `rom_interleave`, `check` and `clean` |

`make check` compares each `*_cs<hex>.bin` dump's checksum with the
`<hex>` in its name, which is the one on the chip's label.
