"""Frames + narration -> GroupDrive-tutorial.mp4 (1920x1080, 30 fps) and its .srt subtitles."""
import json, subprocess, wave, re, pathlib
import numpy as np
from narration import CLIPS, subtitle
from paths import WORK as V
t = json.loads((V / "timeline.json").read_text())
frames, clips = t["frames"], t["clips"]
t0 = frames[0][0]
end = max(c["t"] + c["d"] for c in clips) - t0 + 1.8
# video: 30 fps, each output frame the latest screencast frame at its time
import bisect
times = [ts - t0 for ts, _ in frames]
n_out = int(end * 30)
p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", "30", "-c:v", "mjpeg",
                      "-i", "-", "-vf", "scale=1920:1080:flags=lanczos,format=yuv420p", "-c:v", "libx264",
                      "-preset", "veryfast", "-crf", "20", "-tune", "stillimage", "-r", "30", "-movflags", "+faststart",
                      str(V / "video.tmp.mp4")], stdin=subprocess.PIPE)
cache = {}
for k in range(n_out):
    i = max(0, bisect.bisect_right(times, k / 30) - 1)
    name = frames[i][1]
    if name not in cache:
        cache.clear(); cache[name] = (V / "frames" / name).read_bytes()
    p.stdin.write(cache[name])
p.stdin.close()
assert p.wait() == 0
pathlib.Path(V / "video.tmp.mp4").rename(V / "video.mp4")
# narration: each clip at its moment
rate = 24000
track = np.zeros(int((end + 1) * rate), dtype=np.float32)
for c in clips:
    with wave.open(str(V / "audio" / f"{c['key']}.wav")) as w:
        assert w.getframerate() == rate
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    i = int((c["t"] - t0) * rate)
    track[i:i + len(a)] += a
peak = np.abs(track).max()
track = track / peak * 0.89
with wave.open(str(V / "narration.wav"), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
    w.writeframes((track * 32767).astype(np.int16).tobytes())
out = V / "GroupDrive-tutorial.mp4"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(V / "video.mp4"), "-i", str(V / "narration.wav"),
                "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", "aresample=48000,loudnorm=I=-16:TP=-1.5:LRA=11",
                "-c:a", "aac", "-b:a", "160k", "-t", f"{end:.2f}", "-movflags", "+faststart", str(V / "out.tmp.mp4")], check=True)
pathlib.Path(V / "out.tmp.mp4").rename(out)
# subtitles: sentence by sentence, timed by length
say = dict(CLIPS)
def ts(s):
    h, s = divmod(s, 3600); m, s = divmod(s, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s % 1) * 1000)) % 1000:03d}"
n, lines = 1, []
for c in clips:
    text = subtitle(say[c["key"]])
    parts = [p for p in re.split(r"(?<=[.:!?])\s+", text) if p]
    total = sum(len(p) for p in parts)
    s = c["t"] - t0
    for p in parts:
        d = c["d"] * len(p) / total
        lines.append(f"{n}\n{ts(s)} --> {ts(s + d - .05)}\n{p}\n")
        n += 1; s += d
(V / "GroupDrive-tutorial.srt").write_text("\n".join(lines))
print("done", round(end, 1), "s")
