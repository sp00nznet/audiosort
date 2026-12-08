# Changelog

## [Unreleased]


### Added
- Optional **Stop after** timer: record for a set time (minutes, `m:ss` or `h:mm:ss`), then stop
  and split on its own.
- Source picker: record any output (through loopback) or any input (microphone, line in), not
  just the default output.
- CI on push and PR (ruff and the self-check, on Windows), `CONTRIBUTING.md`, `SECURITY.md`.

### Fixed
- Auto threshold returned zero clips when sound ran wall to wall: floor + 12 dB landed above
  every frame. It now uses an Otsu split of the frame-level histogram.
- A split that finds no clips, or only one, now says why instead of showing an empty list.
- A recording that stopped writing (a write error, a device that went away, a stuck writer)
  failed silently: the file stopped growing and nothing was split. It is now detected within
  3 seconds, stopped, split up to that point, and reported.
- Closing the window during a recording now asks first, instead of quietly ending it unsplit.
- If audiosort was killed mid-recording (seen when Windows ran out of commit memory and
  Python exited without a crash report), the recording was left unsplit. On the next start it
  now offers to split the newest unsplit recording.
- Errors no longer vanish under `pythonw`: they're shown, and written with recording start and
  stop times to `Music\audiosort\audiosort.log`.
- Splitting a 2-hour recording needed about 7 GB of RAM; level detection now works in 10-minute
  blocks.

## [0.1.0] - 2026-12-05

### Added
- Records the default output device through WASAPI loopback into a 16-bit WAV, filling the
  stretches where the stream delivers nothing with silence, so the gaps survive.
- Splits the recording at silences into `1.wav`, `2.wav`, ... with a threshold, minimum gap
  and minimum length you can set, plus an automatic noise-floor threshold.
- A clip list for naming the clips: type, press Enter, move to the next. Also play, delete and
  open the folder.
- Open WAV… to split an existing file.
- `Setup.cmd` quick start, `AudioSort.cmd` launcher, `test_split.py` self-check.
