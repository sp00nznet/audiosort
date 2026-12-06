# Security

## What audiosort touches

- **Records** whatever plays through the default Windows output device while Record is on.
  That can include voice calls, notification sounds, or anything else playing at the time.
- **Writes** recordings and clips under `%USERPROFILE%\Music\audiosort\`.
- **Deletes** files only in the session's `clips\` folder: a clip you delete, or the clips a
  Re-split replaces (it asks first if any were renamed). It never deletes `recording.wav` or
  a WAV opened with Open WAV….
- No network access and no telemetry.

## Reporting a problem

Open a GitHub issue. For something that shouldn't be public, use GitHub's private
vulnerability reporting on this repo (Security tab > Report a vulnerability).
