"""One WAV per clip with Kokoro (Heart), a sentence at a time: each sentence starts where its audio does, and a
mark inside a sentence is placed by the share of the sentence's sounds before it.

    python3 tts_kokoro.py [KEY ...]
Writes audio/KEY.wav and audio/lengths.json: {key: {"d": seconds, "marks": {mark: seconds}}}.
"""
import json
import pathlib
import re
import sys
import wave

import numpy as np
from kokoro_onnx import Kokoro

from narration import CLIPS, KOKORO_SOUNDS, spoken

from paths import WORK as V
VOICE, SPEED = "af_heart", 1.0
BETWEEN = 0.24           # silence between sentences
LEAD_IN = 0.05
k = Kokoro(str(V / "kokoro/kokoro-v1.0.onnx"), str(V / "kokoro/voices-v1.0.bin"))


def sounds(text):
    return len(re.sub(r"[\s.,:;!?—\-ˈˌ]", "", k.tokenizer.phonemize(text, "en-us"))) if text.strip() else 0


def trim(a, rate):
    """Cut the quiet before and after the speech, leaving a few milliseconds."""
    loud = np.where(np.abs(a) > 0.01)[0]
    if not len(loud):
        return a
    return a[max(0, loud[0] - int(.02 * rate)): loud[-1] + int(.06 * rate)]


out_path = V / "audio/lengths.json"
out = json.loads(out_path.read_text()) if out_path.exists() else {}
only = sys.argv[1:]
for key, say in CLIPS:
    if only and key not in only:
        continue
    text, marks = spoken(say, KOKORO_SOUNDS)
    words = text.split()
    # sentences as word ranges
    sents, start = [], 0
    for i, w in enumerate(words):
        if w.endswith((".", "!", "?")) or i == len(words) - 1:
            sents.append((start, i + 1))
            start = i + 1
    rate, pieces, t, got = 24000, [np.zeros(int(LEAD_IN * 24000), np.float32)], LEAD_IN, {}
    for a0, a1 in sents:
        sent = " ".join(words[a0:a1])
        audio, rate = k.create(sent, voice=VOICE, speed=SPEED, lang="en-us")
        audio = trim(audio.astype(np.float32), rate)
        dur = len(audio) / rate
        total = max(1, sounds(sent))
        for m, i in marks.items():
            if a0 <= i < a1:
                share = sounds(" ".join(words[a0:i])) / total
                got[m] = round(t + dur * share * 0.97, 3)
        pieces += [audio, np.zeros(int(BETWEEN * rate), np.float32)]
        t += dur + BETWEEN
    audio = np.concatenate(pieces[:-1])
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(V / f"audio/{key}.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    out[key] = {"d": len(audio) / rate, "marks": got}
    print(key, round(out[key]["d"], 1), got, flush=True)
out_path.write_text(json.dumps(out, indent=1))
print("total", round(sum(v["d"] for v in out.values()), 1))
