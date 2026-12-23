# Build and test

1. `uv run --locked pytest -q`
2. A new behaviour comes with a test that fails without it.
3. Test films and pictures are drawn by the tests (ffmpeg and Pillow). No file from any real production goes in here.
4. Dependencies: Pillow and NumPy, ffmpeg from outside. A new one needs a reason in the change.
