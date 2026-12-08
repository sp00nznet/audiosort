# Security

## What audiosort touches

- **Records** the selected source while Record is on: everything playing through that output
  device (voice calls, notifications, anything else playing at the time), or a microphone.
- **Writes** recordings and clips under `%USERPROFILE%\Music\audiosort\`, and `audiosort.log`
  there: when each recording started and stopped, its device and file path, and any errors.
- **Deletes** only: a clip you delete, the clips a Re-split replaces (it asks first if any were
  renamed), and the empty session a recording
  that failed to start leaves behind. It never deletes a recording that captured audio, or
  a WAV opened with Open WAV….
- No network access and no telemetry.

## Reporting a problem

Open a GitHub issue. For something that shouldn't be public, use GitHub's private
vulnerability reporting on this repo (Security tab > Report a vulnerability).
