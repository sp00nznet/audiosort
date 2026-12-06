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

## Minimum gap: 300 ms, not 1000

For one release the default was 1000 ms, to stop songs being cut at their own pauses. The next
real capture, 7 tracks from a music player, came out as 4 files. The gaps between tracks at the
auto threshold (-57 dB) were:

```
490, 2350, 1430, 2280, 730, 440 ms     (2026-12-06 capture, 7 tracks)
1880, 1340, 1400, 880, 2660 ms         (2026-12-05 capture, 6 tracks)
```

300 ms splits both captures correctly. A song's own pause rarely falls below -57 dB, so the
low threshold, not a long gap, is what keeps songs whole.

## Microphones and slow devices

The source picker also offers WASAPI inputs. Testing them exposed two bugs in the gap filling.
Neither shows up on loopback:

- **Opening a mic can take about 2 s.** The fill clock started before `pa.open`, so the first
  check filled the whole open time with silence: a 1 s mic test came out at 3.34 s. The clock
  now restarts after the stream opens.
- **At 8 kHz, one 1024-frame buffer lasts 128 ms**, longer than the 100 ms idle limit. Silence
  was being inserted between real buffers (1 s became 1.45 s). The idle limit is now at least
  three buffers long (`self.idle`).

After both fixes, 1 s of recording measured 1.00 s (48 kHz mic), 0.90 s (8 kHz mic; the last
partial buffer is dropped at stop) and 0.91 s (an idle loopback channel).

## Why PyAudioWPatch and not soundcard

`soundcard` 0.4.6 was tried first. On Python 3.13 with numpy 2.4 its loopback recorder
killed the process with `0xC0000374` (heap corruption) on the first `record()` call.
PyAudioWPatch (Apache-2.0) has prebuilt Windows wheels and exposes
`get_default_wasapi_loopback()`. It worked on every run here.

## Background audio and the threshold

The first split after a recording uses `auto_threshold`. Two simpler rules each failed on a real
recording before it settled:

1. **Floor + 12 dB** (20th-percentile 10 ms frame + 12 dB). It worked on beeps over a -30 dB
   background, picking -21.5 dB. Then a real 209 s capture of music never dropped below -40 dB
   between 1.5 s and 205 s, so the "floor" was the music itself. The threshold landed at
   -16.2 dB, above 99.9% of frames, and the split returned **zero clips** without saying so.
2. **Midpoint of the 1st and 99th percentiles.** It fixed the music (-56 dB, one clip), but on
   the beep test it sank into the background bed and merged two of the three beeps.

Now it uses **Otsu's method** on a 1 dB histogram of frame levels, clipped to [-100, 0]: the cut
that best separates a quiet class from a loud class, clamped to [-60, -10]. Results on the same
recordings:

```
auto -60.0 [(1.9, 206.6)]                              # music, no gaps: one clip
auto -50.0 []                                          # 0.6 s of digital silence
auto -21.0 [(1.0, 1.2), (2.1, 2.3), (3.2, 3.4)]        # three beeps over a -30 dB bed
```

Splitting by silence can't separate sounds that never go quiet. When a split finds zero clips
or one, the app says how loud the quiet parts were rather than showing an empty list.
