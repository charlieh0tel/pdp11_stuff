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
- Takes commands on the second serial line: BUBBLE, CAL1, CAL2,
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

## Firmware

From a partial reading of the disassembly.  All addresses and sizes are
octal.  Roles marked "probably" are inferred, not traced.

### Layout

| Address | Contents |
|---|---|
| 000000-000377 | Vectors |
| 000400-003617 | Startup, message and serial routines, scheduler |
| 003620-005425 | Debug monitor |
| 005426-007331 | Interrupt handlers |
| 007332-057571 | Compiled code (probably C), with its strings and switch tables |
| 057572-057643 | Task table: last task number, then number, entry, stack top and flags for each |
| 057644 | Initial data: two byte counts, then 1422 bytes copied to 104262; the next 4314 bytes of RAM are cleared |
| 071324, 072726 | State tables for tasks 4 and 2 |

### Tasks

A small preemptive kernel runs five tasks.  The highest-numbered ready
task runs.

| Task | Entry | Role |
|---|---|---|
| 0 | 003614 | Idle loop |
| 1 | 021640 | Not identified |
| 2 | 017742 | PCBA link, on the console serial line |
| 3 | 023416 | Commands from the second serial line; also prints the other tasks' errors |
| 4 | 013726 | Measurement and fluid cycles |

- 002044 posts a message to a task, now or after a delay.  002466 waits
  for one.
- A message is one word.  The high byte is its source: `A` and `M` are
  lines from the console and second serial lines, with the length in
  the low byte; a digit is the sending task.
- Error messages are chosen by sending task and a letter, through the
  switch table at 031326.  Example: task 2 `b` is "NO PCBA REPLY".

### State tables

- A state is: next state, first transition, name.
- A transition is: next transition, message, new state, three
  functions, three arguments.  007544 interprets them.
- Task 2 states: `WFACS`, `TWAIT`, `RSLT1`-`RSLT2`, `RSET0`-`RSET4`.  It
  sends `S` and waits for results, or `R` to reset the PCBA and check
  its version.
- Task 4 states are named for the cycle: `CALO`, `CALT` (probably
  calibrators one and two), `SAMP`, `REFS`, `BUBL`, `COND`, `PRIM`,
  `RINS`, `WASH`, `VENT`, `TRIM`, `QUIK`, `SXRF`.  `WFFSI` is idle and
  `ENDCY` ends a cycle.

### Commands

The table at 057660 (104272 in RAM) has 56 entries of 20 bytes: a name,
and a code at offset 16.  Input is folded to upper case and searched in
order.

### Hardware use

- 176200-176206 is programmed as an 8255: ports A, B and C, then
  control.
- The vector 134 handler is the clock tick.  Each tick it uses port B to
  select registers and port A to move data, including 8 input channels
  read in turn.
- Vector 100 points at an RTI.
- Vectors 4, 30, 34 and 140 lead to the debug monitor, which has
  ODT-style commands on the second serial line and keeps its data at
  173644-173776.

### Not known

- What the lower-case `a`, `b` and `r` in the message strings mean.  They
  are literal letters, probably format codes for the receiver.
- What is at the other end of the second serial line.
