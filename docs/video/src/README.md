Motion-graphics source for docs/video/Foreman-demo.mp4.

* video.html: deterministic HTML/JS animation, render(t) draws one frame. Numbers come from data.js, which is the JSON of a real `python -m foreman run` (alpha, plus a real crash-and-resume log).
* shots/: real dashboard screenshots used as layers.
* warp.js / warp.json: maps the animation clock to the narration audio, so captions and cues land on the spoken phrases.
* audio.py: synthesized bed and sound effects (numpy, no samples). mix.sh: loudness-normalizes the narration, ducks the bed under it, mixes.
* render.py: drives headless Chrome frame by frame into ffmpeg.
