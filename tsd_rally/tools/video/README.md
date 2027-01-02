# Tutorial videos

Scripts that make the tutorial videos: an animated walk-through of the real app, with a pointer, highlights and captions drawn over the pages, and a narration voice. So far there's one video, **Create a group drive, with Map & Measure** ([YouTube](https://youtu.be/DeONcCeObVQ), embedded in the Group drive tutorial).

Because the video is filmed from the running app, re-filming after a screen changes means running the scripts again.

## What each script does

| Script | What it does |
| --- | --- |
| `narration.py` | The narration, one clip per step, and the route text the video types. `@name:` before a word marks when an action happens. |
| `tts_kokoro.py` | Records each clip with the Kokoro voice "Heart", and the time of each mark. |
| `serve.py` | A throwaway CarRallys on `127.0.0.1:5077`: a fresh database, a Premium account signed up, and the road map. |
| `film.py` | Drives headless Chrome through the steps, timed to the clips, with the pointer, rings, captions and cards from `overlay.js`, and records a 1920×1080 screencast. |
| `assemble.py` | Joins the frames (30 fps) and the narration into `GroupDrive-tutorial.mp4`, and writes `GroupDrive-tutorial.srt`. |
| `tiles.py` | Optional: draws street-map tiles for the Cameron Park area from the road map, for machines that can't reach OpenStreetMap's tiles. |
| `paths.py` | Where everything goes: the work folder and the road map. |

Everything the scripts make or download goes in the work folder, `tools/video/work/` (or `VIDEO_WORK`), which git ignores.

## Setup

```
pip install playwright kokoro-onnx soundfile numpy pillow
python -m playwright install chromium
```

You also need `ffmpeg`, and the road map Map & Measure uses (`RALLY_ROAD_MAP`, default `tsd_rally/instance/maps/norcal.sqlite`).

The voice's model files go in `work/kokoro/`:

```
curl -L -o work/kokoro/kokoro-v1.0.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
curl -L -o work/kokoro/voices-v1.0.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
```

## Making the video

Run these from `tsd_rally/tools/video/`:

1. **Record the narration:** `python tts_kokoro.py`. Add clip names (`python tts_kokoro.py outro`) to record only those again.
2. **Start the app:** `python serve.py &`. Start it again before each film, because the film saves the route it builds.
3. **Check the steps:** `python film.py --stills` writes a screenshot at the end of each clip. Add clip names (`python film.py --stills place use`) to run only those steps, on a route typed in for you.
4. **Film:** `python film.py`. It takes as long as the video. A line like `optional: the step ran 1.2 s past its clip` means that step's actions outlasted its words, which leaves a pause in the narration.
5. **Assemble:** `python assemble.py`.

## Changing the words

Edit the clip in `narration.py`, record it again, then film and assemble. Keep each `@name:` mark on the word its action should happen on: the steps in `film.py` wait for their marks (`at("c")`). A mark inside a sentence is placed by how far through the sentence it is, so it can be a little early or late.

Words the voice says badly go in `SOUNDS` in `narration.py` as respellings (`"Meder": "Meeder"`). The subtitles switch them back, with `subtitle()`.
