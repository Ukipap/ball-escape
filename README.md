# Ball Escape

A "satisfying" physics game in a single HTML file, built to produce vertical videos for YouTube Shorts
and TikTok. A ball is trapped inside a spiral of spinning rings, each with a gap. Every bounce changes
its path, and the round ends when it breaks out of the last ring.

The repo also contains the post-production script that turns a recorded round into a finished Short with
a voice-over and word-by-word karaoke subtitles.

<p align="center"><img src="docs/screenshot.png" width="620" alt="Menu and gameplay"></p>

## Features

**Game**
- Physics with delta-time integration: launch speed, gravity, bounce deviation, ring spin speed, gap size
- Ball growth over time and shrink-on-hit
- Obstacle modes: hard mode, synchronized or varied ring speeds, reverse spin on every hit, ring spin transferred to the ball
- Visuals: rainbow or gradient rings, ring "squeeze" on impact, ring counter, custom on-screen text
- Endless mode (fullscreen 1440p) and an optional 60-second countdown

**Recording**
- Built-in recorder: offline **WebCodecs** renderer for true constant-frame-rate video, with a MediaRecorder fallback
- Frames stream to disk while recording, so long takes don't run out of memory
- Auto-record from the start, a fixed duration, rejecting bad takes, and numbered files (`ball-escape-0001.webm`, …)
- Pick a save folder once (File System Access API) and every take lands there automatically

`ball_chaos_formula_demo.html` is a small interactive demo of the "chaos" formula used on every bounce
(random bounce deviation plus Perlin noise), with sliders for each parameter.

## Play it

No install needed: download `ball-escape.html` and open it in **Google Chrome** or **Edge**.
Recording to a folder needs a Chromium browser, because Firefox and Safari don't support the
File System Access API.

## Video pipeline (`video-pipeline/`)

`merge.py` takes a recorded round, drops in a random variant of each voice line at fixed timestamps,
transcribes the voice with [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and burns in
two-words-at-a-time karaoke subtitles (yellow on the word being spoken). The result is a ready-to-upload MP4.

### Requirements

- Python 3.9+
- `pip install faster-whisper`
- `ffmpeg.exe` and `ffprobe.exe` next to `merge.py` (Windows builds: https://www.gyan.dev/ffmpeg/builds/ or https://github.com/BtbN/FFmpeg-Builds/releases)

The Whisper `base` model downloads automatically on the first run and runs on the CPU.

### Folder layout

```
video-pipeline/
  merge.py
  run.bat
  ffmpeg.exe, ffprobe.exe
  NonReady/  ball-escape-0001.webm      ← recordings from the game
  Voice/
    Intro/1/1/line.mp3                  ← variants 1..4 of each line, one audio file per folder
    Intro/1/2/line.mp3
    1q/1/1/...   2q/...   3q/...   4q/...   Outtro/...
  Ready/     ready-0001.mp4             ← output
```

Sections and their start times are set in the `SECTIONS` list at the top of `merge.py`. That's also where
you set the game and voice volume, target FPS, output quality (CRF / preset) and subtitle colours.

### Run

```bash
python merge.py 1          # processes NonReady/ball-escape-0001.(webm|mp4)
```

On Windows you can double-click `run.bat` instead. It asks for the video number in a loop.
