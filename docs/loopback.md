# Recording loopback audio on Windows

Code: `Recorder` in [`audiosort.py`](../audiosort.py).

## WASAPI loopback goes quiet when nothing plays

A WASAPI loopback stream only delivers packets while something is rendering to the device.
During silence the callback just stops firing, so a recorder that writes what it gets turns
`beep . . . beep . . . beep` into `beepbeepbeep`, and there is no gap left to split on.

`Recorder` keeps a wall-clock mark of how far the file is filled. A background thread checks
every 50 ms. Once no callback has arrived for 100 ms (`IDLE`), it writes zeros up to the current
time. Padding happens only while the stream is idle, never mid-audio, so clock drift between
the sound card and `perf_counter` can't put dropouts into a sound.

Measured on the workstation (48 kHz stereo, 1 s of silence then three beeps):

```
wall 4.81s  file 4.80s  device Speakers (High Definition Audio Device) [Loopback]
```

## Why PyAudioWPatch and not soundcard

`soundcard` 0.4.6 was tried first. On Python 3.13 with numpy 2.4 its loopback recorder
killed the process with `0xC0000374` (heap corruption) on the first `record()` call.
PyAudioWPatch (Apache-2.0) has prebuilt Windows wheels and exposes
`get_default_wasapi_loopback()`. It worked on every run here.

## Background audio and the threshold

The first live test split one 4.8 s blob instead of three beeps. Something else was playing at
about -30 dBFS, far above the -50 dB default. So the first split after a recording uses
`auto_threshold`: the 20th-percentile 10 ms frame level plus 12 dB, clamped to [-60, -10].
With true digital silence that comes out at -60; with a background bed it sits just above the
bed. On the test recording it picked -21.5 dB and found all three beeps.
