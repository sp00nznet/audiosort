"""Self-check for the splitter: synthesize tones with gaps, split, count. Run: py test_split.py"""
import tempfile
from pathlib import Path

import numpy as np

from audiosort import auto_threshold, clean_name, find_sounds, fmt_time, frame_db, parse_duration, split_file, write_wav

RATE = 48000


def tone(sec, hz=440, amp=0.5):
    t = np.arange(int(sec * RATE)) / RATE
    return (amp * 32767 * np.sin(2 * np.pi * hz * t)).astype(np.int16)


def silence(sec):
    return np.zeros(int(sec * RATE), np.int16)


def stereo(x):
    return np.stack([x, x], axis=1)


# 3 sounds separated by 0.5 s gaps, plus a 0.1 s gap inside sound 2 that must NOT split it
mono = np.concatenate([silence(0.3), tone(0.4), silence(0.5), tone(0.2), silence(0.1), tone(0.2),
                       silence(0.5), tone(0.3, amp=0.01), silence(0.4), tone(0.02)])
data = stereo(mono)
s = find_sounds(data, RATE, thresh_db=-50, min_gap_ms=300, min_len_ms=80, pad_ms=0)
assert len(s) == 3, s  # the 20 ms blip is dropped by min_len_ms
assert abs(s[0][0] / RATE - 0.3) < 0.011 and abs(s[0][1] / RATE - 0.7) < 0.011, s[0]
assert abs((s[1][1] - s[1][0]) / RATE - 0.5) < 0.02, s[1]  # 0.2 + 0.1 gap + 0.2 kept together
# a quiet sound (-46 dBFS RMS) disappears when the threshold is raised
assert len(find_sounds(data, RATE, thresh_db=-40, pad_ms=0)) == 2
# smaller gap setting splits sound 2 in two
assert len(find_sounds(data, RATE, min_gap_ms=50, pad_ms=0)) == 4
assert find_sounds(stereo(silence(1)), RATE) == []
assert find_sounds(stereo(silence(0)), RATE) == []

# background playing at ~-33 dBFS under three beeps: Auto must pick a threshold between them
rng = np.random.default_rng(0)
noisy = np.concatenate([silence(1), tone(0.3), silence(0.8), tone(0.3), silence(0.8), tone(0.3), silence(1)])
noisy = np.clip(noisy + rng.normal(0, 700, noisy.size), -32768, 32767).astype(np.int16)
th = auto_threshold(stereo(noisy), RATE)
assert 20 * np.log10(700 / 32768) < th < -10, th  # above the bed (-33.4 dB), below the beeps
assert len(find_sounds(stereo(noisy), RATE, thresh_db=th)) == 3

# sound wall to wall (a music bed with a beat, no gaps): the old floor+12 dB rule put the
# threshold above every frame and returned zero clips. Auto must still return the sound.
bed = rng.normal(0, 1000, 20 * RATE)
beat = np.zeros(20 * RATE)
for i in range(0, 20 * RATE, RATE // 2):
    beat[i : i + RATE // 20] = 6000
wall = np.concatenate([silence(1), np.clip(bed + beat * np.sign(rng.normal(size=bed.size)), -32768, 32767)
                       .astype(np.int16), silence(0.5)])
assert len(find_sounds(stereo(wall), RATE, thresh_db=auto_threshold(stereo(wall), RATE))) == 1

with tempfile.TemporaryDirectory() as d:
    src = Path(d) / "rec.wav"
    write_wav(src, data, RATE)
    clips = split_file(src, Path(d) / "clips")
    assert [p.name for p, _, _ in clips] == ["1.wav", "2.wav", "3.wav"], clips

assert clean_name('drum: "kick"?.wav') == "drum_ _kick__"
assert clean_name("  laser.  ") == "laser"

assert parse_duration("") is None and parse_duration("  ") is None
assert parse_duration("45") == 2700 and parse_duration("0.5") == 30
assert parse_duration("3:30") == 210 and parse_duration("1:02:00") == 3720
for bad in ("0", "abc", "-5", "1:2:3:4", "3:"):
    try:
        parse_duration(bad)
        raise AssertionError(bad)
    except ValueError:
        pass
assert fmt_time(210) == "3:30" and fmt_time(3720) == "1:02:00"

# frame_db works in 10-minute blocks; 11 minutes crosses a block edge and must match the one-shot math
long = rng.integers(-3000, 3000, size=(11 * 60 * RATE + 123, 2), dtype=np.int16)
db, hop = frame_db(long, RATE)
n = len(long) // hop
x = np.abs(long[: n * hop].astype(np.float32)).max(axis=1).reshape(n, hop) / 32768.0
assert np.allclose(db, 20 * np.log10(np.sqrt((x * x).mean(axis=1)) + 1e-10))
print("PASS test_split")
