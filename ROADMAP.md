# Roadmap

## Next
- A waveform view with the cut points marked, so you can see why a split landed where it did.

## Deferred
- Streaming the split for very long recordings. It currently holds the whole file in memory,
  about 700 MB per stereo hour (see `read_wav`).
- Remembering the last source between runs (device indexes change when hardware does).
- Export formats other than WAV (FLAC, OGG).

## Out of scope
- Recording several sources at once and mixing them.
- Editing inside a clip (trim or fade). Use an audio editor.
