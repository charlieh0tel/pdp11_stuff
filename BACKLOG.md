# Backlog

## pdp1153 line clock runs at 50 Hz

pdp1153's clock runs at 5/6 speed: it gained 495 s while the host gained
595 s, and was 3 days 23 hours behind on 2026-11-27.  `ntpd` cannot correct
an error this large.

- Cause: the 11/53's line clock (BEVNT) comes from the front panel emulator,
  `ee_stuff/pdp/pdp11_03_panel_emulator/pdp11_03_panel_emulator.ino`, which
  sets `line_clock_freq_hz = 50` because MsTimer2's 1 ms resolution cannot
  make a 60 Hz half-period (8.33 ms).  The kernel has `LINEHZ 60`.
- Fix: the sketch now runs MsTimer2 every 1 ms and toggles BEVNT when a
  phase accumulator, incremented by 120 each tick, reaches 1000.  The
  half-periods run 8, 8, 9 ms, averaging exactly 60 Hz.  Not yet flashed.
- Check, after flashing: the Uno's oscillator accuracy, which may be a
  ceramic resonator (about 0.1 to 0.5%).  Measure the rate against `chronos`
  and trim the accumulator if needed.
- Related: both machines' cron runs `ntp -s moe` hourly, and `moe` does not
  resolve, so that job never sets the clock.
