# Roadmap

## Next
- A real screenshot in the README, captured with offstage or on a netlab test VM.
- A waveform view with the cut points marked, so you can see why a split landed where it did.

## Deferred
- Choosing a device other than the default output. Add it when someone records from a second
  interface.
- Streaming the split for very long recordings. It currently holds the whole file in memory,
  about 700 MB per stereo hour (see `read_wav`).
- Export formats other than WAV (FLAC, OGG).

## Out of scope
- Recording the microphone or mixing several inputs.
- Editing inside a clip (trim or fade). Use an audio editor.
