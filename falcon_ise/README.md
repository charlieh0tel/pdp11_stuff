# Falcon ISE - Clinical Analyzer Ion-Selective Electrode Firmware

These images are from a pair of EPROMs labeled 260032-006 and
260032-106.  The strings in the ROM identify it as "FALCON 1.8" with
an ISE, an ion-selective electrode module as used in clinical
chemistry analyzers.  The analyzer maker is unknown.

The checksums match the labels on the chips, and repeated reads match;
they are believed to be good.

## Chips

| File | Label | Socket | Byte | Checksum |
|---|---|---|---|---|
| `260032-106_u4l_csfbe2.bin` | 260032-106 FBE2 U4 02/06/91 | U4 | low | FBE2 |
| `260032-006_u3h_csf6d5.bin` | 260032-006 F6D5 U3 02/06/91 | U3 | high | F6D5 |

Each is 16K x 8.  The visible markings suggest AMD AM27C128-250DC.
The checksum is the 16-bit sum of the bytes.

`make` builds the combined image, `falcon_ise_le16.bin`.  `make check`
verifies the checksums.

## What it does (speculation)

- Measures chloride, potassium and sodium with ion-selective
  electrodes.  Uses two calibrators ("CAL1", "CAL2") and checks
  electrode slope and drift.
- Retries or asks for reconditioning when a slope is out of range
  ("ISE SLOPE RETRY", "ISE RECONDITION REQUIRED").
- Detects bubbles in the sample path, with separate liquid and air
  thresholds ("BUBBLE DETECT").
- Calibrates a pump at slow and fast settings ("PUMP TRIM").
- Talks to a second processor, the "PCBA", and checks its version and
  checksums ("WRONG PCBA VERSION", "BAD RESET CHECKSUM").
- Has a table of what look like console commands: BUBBLE, CAL1, CAL2,
  CODE, COND, DIAG, DOWN, ECHO, FAST, HRESET, INVENTORY, ISEINFO,
  MSTATUS, POLL, RECON, RINSE, SAMPLE, SLOPE, SLOW, START, STOP,
  TRIMHIGH, TRIMLOW, VALVE, VENT, WASH and others.

## Hardware notes

All addresses are octal.

- Address 0 holds 000137 000400 (JMP @#400); address 4 holds
  000137 003656 (JMP @#3656).
- Vectors in use: 30, 34, 60, 64, 100, 120, 124, 134, 140.
- Device registers in use: 177560-177566 (console serial line),
  176540-176546 (second serial line), 176200-176206 (parallel port).
- Startup clears memory from 100000 to 157776 and puts the stack at
  the top.
- The serial line registers and vectors match a DEC Falcon SBC-11/21
  (T-11 processor), which fits "FALCON" and the two-ROM set.  It is
  not known whether the board was a Falcon or a Falcon Plus.
