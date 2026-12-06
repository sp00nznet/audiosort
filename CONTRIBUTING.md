# Contributing

Issues and pull requests are welcome.

## Before you open a PR

1. `py test_split.py` prints `PASS test_split`.
2. `py -m ruff check .` passes.
3. If the change affects recording, record something real and say what you tested it on
   (Windows version, output device, sample rate).
4. Update `CHANGELOG.md` under `Unreleased`, and `README.md` or `docs/` if behavior changed.

Keep it small. `audiosort.py` is one file on purpose, and a new dependency needs a reason that a
few lines of code can't cover.

## Where your code comes from

audiosort is MIT. Code copied or adapted from GPL, LGPL, MPL or non-commercial projects can't
come in, and that includes porting an approach line by line from one (for example Audacity's
silence finder, which is GPL). Write it from documentation or from scratch, and say in the PR
where anything unusual came from.

AI-assisted contributions are welcome, provided a human understood and checked the change.
