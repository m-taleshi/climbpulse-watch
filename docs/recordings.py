"""Writes the recordings that the website plays, docs/recordings.js, from the sample data of 23 December 2026.

    python3 docs/recordings.py

Run replay/build.sh first. For every recording the file has the heart rate of each device, one value a second, and the
pulse wave: the green light of the camera, 30 values a second. The wave is filtered as in tools/compare.py, points up
with every beat, and is scaled over 4 seconds, so that every beat can be seen. The watches go on for 20 seconds more,
because the website can move them back in time.
"""
import base64
import json
import pathlib
import sys

import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import butter, sosfiltfilt

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import compare  # noqa: E402
import session  # noqa: E402

DAY = ROOT / "data/2026-12-23"
SECONDS, LATER, FRAMES = 180, 20, 30


def heart_rate(times, bpm, seconds):
    """One value for each second. 0 where the device has none."""
    nearest = np.abs(times[:, None] - seconds).argmin(axis=0)
    values = [round(float(bpm[i]), 1) if abs(times[i] - second) <= 0.5 else 0 for i, second in zip(nearest, seconds)]
    return [int(value) if value == int(value) else value for value in values]


def pulse_wave(phone, start):
    """The light from the start on, as one byte for each value. 128 is the middle."""
    grid = start - 3 + np.arange((SECONDS + 6) * FRAMES + 1) / FRAMES
    light = np.interp(grid, phone["clock"][phone["measuring"]], phone["green"][phone["measuring"]])
    wave = -sosfiltfilt(butter(2, [0.6, 7], "band", fs=FRAMES, output="sos"), light)
    wave /= 2.6 * np.sqrt(uniform_filter1d(wave ** 2, 4 * FRAMES))
    inside = wave[3 * FRAMES:3 * FRAMES + SECONDS * FRAMES + 1]
    return base64.b64encode(np.uint8(np.round(128 + 127 * np.clip(inside, -1, 1)))).decode()


def recording(path):
    phone = compare.read_phone(path)
    live, _ = compare.replay(path)
    times, bpm = (np.array(column) for column in list(zip(*live))[:2])
    start = round(times[0] + phone["shift"] - 10)
    seconds = start + np.arange(SECONDS + LATER + 1)
    watches = {name.lower(): heart_rate(*rates, seconds) for name, rates in compare.read_references(DAY, path)[0].items()}
    own = heart_rate(times + phone["shift"], bpm, seconds[:SECONDS + 1])
    # The phone shows a heart rate once a second too, but not on the full second.
    offset = round(float(times[0] + phone["shift"] - 10 - start), 2)
    return dict(clock=start, offset=offset, phone=own, **watches, light=pulse_wave(phone, start))


if __name__ == "__main__":
    rows = ",\n".join("  " + json.dumps(recording(path), separators=(",", ":")) for path in session.recordings(DAY))
    file = ROOT / "docs/recordings.js"
    file.write_text(f"// Made by docs/recordings.py from data/{DAY.name}. Change nothing here.\nconst recordings = [\n{rows}\n];\n")
    print(file.relative_to(ROOT), f"{file.stat().st_size / 1000:.0f} kB")
