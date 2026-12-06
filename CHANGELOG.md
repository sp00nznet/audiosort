# Changelog

## [Unreleased]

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
