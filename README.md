# audiosort

Records whatever Windows is playing (any output device, or a microphone), then cuts the recording
into separate sounds at the silences (`1.wav`, `2.wav`, ...) and lets you name each one.

## Status

v0.1.0, alpha. Recording, splitting, renaming, playback and deleting work. Tested on Windows 11
with Python 3.13.

## Screenshots

![Picking a source](docs/screenshot-source.png)

![A finished split](docs/screenshot.png)

## Getting Started

### Quick start

1. Download the repo as a zip and extract it anywhere.
2. Double-click `Setup.cmd`. It checks for Python 3.10+ and the two packages, and asks before
   installing anything. If something fails it prints one line and keeps the details in `setup.log`.
3. Double-click `AudioSort.cmd`.

### Step by step

Prerequisites: Windows 10 or 11, Python 3.10 or newer (tested on 3.13).

1. Check Python:
   ```
   > py --version
   Python 3.13.14
   ```
   If `py` isn't found, install Python from python.org (tick "Add to PATH"), or use `python` in
   place of `py` below. If `python` opens the Microsoft Store, that's Windows' alias. Install
   real Python, or turn the alias off under Settings > Apps > Advanced app settings > App
   execution aliases.
2. Install the packages (numpy and PyAudioWPatch):
   ```
   > py -m pip install -r requirements.txt
   ```
3. Run the self-check:
   ```
   > py test_split.py
   PASS test_split
   ```
4. Start it: `py audiosort.py`, or double-click `AudioSort.cmd` (no console window).

## Usage

1. Pick a **Source**. It starts on your default output. `Output:` entries record what plays
   through that device, and `Input:` entries record a microphone or line in. Mixer software that
   adds virtual outputs (Music, Game, Voice Chat...) lists each one, so you can record a single
   channel. The list updates when you open it, so a device you've just plugged in shows up.
   **Stop after** is optional: leave it empty to record until you click Stop, or enter minutes
   (`45`), `m:ss` (`3:30`) or `h:mm:ss`, and the recording stops and splits on its own when the
   time is up.
2. Click **● Record**. The status line shows elapsed time and the level in dBFS. If it stays at
   -99 while something plays, the sound is going to a different source.
3. Play the sounds, then click **■ Stop**. The recording is split straight away, using an
   automatic threshold.
4. Every row in the list is one sound. The **Name** box is focused, so type a name and press
   **Enter**. The file is renamed and the next clip is selected, so you can name a whole set
   without touching the mouse.
   - **Ctrl+Space** or double-click plays the selected clip. **Up** and **Down** move through
     the list. **Delete** removes a clip from disk.
   - Characters Windows doesn't allow in file names (`<>:"/\|?*`) become `_`.
5. If the cuts are wrong, change the settings and click **Re-split**:
   - **Silence below dB**: anything quieter counts as silence. Raise it (e.g. -30) if
     background audio joins everything into one clip. **Auto** picks the level that best
     separates the quiet parts of the recording from the loud ones.
   - **Min gap ms** (default 300): silences shorter than this don't split a sound. Players
     leave as little as 0.4 s between tracks, so keep it under that for music. With the
     automatic threshold near digital silence, a song's own quiet passages rarely count as a
     gap. Raise it if one song still comes out in pieces.
   - **Min sound ms**: shorter blips are dropped.

   If the audio never goes quiet (music, or a game with a soundtrack behind the sounds), you get
   one long clip and a note saying how quiet the quiet parts were. Splitting needs real gaps.

   Re-split replaces every clip, renamed ones included, and asks first if you've renamed any.
6. **Open folder** shows the files. Each session is
   `%USERPROFILE%\Music\audiosort\<date_time>\`, with `recording.wav` (the full capture) and
   `clips\`.

**Open WAV…** splits an existing 16-bit WAV in the same way, without recording.

If a recording stops on its own (a device unplugged, a full disk), audiosort says so, keeps what
it got and splits it. If audiosort itself is closed or killed mid-recording (for example when
Windows runs out of memory), the WAV up to that moment is still valid, and the next start offers
to split it. Each recording's start and stop, and any errors, go to
`%USERPROFILE%\Music\audiosort\audiosort.log`.

How the recorder deals with WASAPI loopback, and why the threshold is automatic:
[docs/loopback.md](docs/loopback.md).

## Building from source

There is nothing to build. `audiosort.py` is the whole program, and `test_split.py` is its
self-check.

## License

MIT, see [LICENSE](LICENSE). Dependencies: numpy (BSD-3-Clause) and PyAudioWPatch (Apache-2.0),
installed from PyPI and not bundled.
