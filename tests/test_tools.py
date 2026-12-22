"""Checks the tools with a computed session, so no recordings are needed.

A pulse slows down after exercise. The phone sees it through a finger, a watch follows 6 seconds later, and a
chest strap sends the time of every beat.

    replay/build.sh
    python3 -m unittest discover tests
"""
import contextlib
import datetime as dt
import io
import json
import pathlib
import shutil
import struct
import sys
import tempfile
import unittest
import zipfile

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "tools"))
import compare  # noqa: E402
import fit  # noqa: E402
import garmin  # noqa: E402
import session  # noqa: E402

BEGIN = dt.datetime(2026, 1, 5, 10, 0, tzinfo=dt.timezone.utc).timestamp()
WATCH_DELAY = 6
# Seconds that a beat needs from the heart to the finger.
TRAVEL_TIME = 0.45


def heart_rate(seconds):
    return 95 + 55 * np.exp(-np.maximum(seconds, 0) / 60)


def heartbeats(end):
    """Times of the beats. A little irregular, like those of a real heart."""
    times, random = [-20.0], np.random.default_rng(1)
    while times[-1] < end:
        middle = times[-1] + 30 / heart_rate(times[-1])
        times.append(times[-1] + 60 / heart_rate(middle) * (1 + 0.02 * random.normal()))
    return np.array(times)


def fit_file(rates, intervals):
    """An activity file with these heart rates (time, bpm) and times between beats in seconds."""
    def layout(local, number, fields):
        return bytes([0x40 | local, 0, 0]) + struct.pack("<HB", number, len(fields)) + b"".join(map(bytes, fields))

    body = layout(0, fit.RECORD, [(fit.TIME, 4, 0x86), (fit.HEART_RATE, 1, 0x02)])
    for time, bpm in rates:
        body += bytes([0]) + struct.pack("<IB", int(time) - fit.EPOCH, round(bpm))
    body += layout(1, fit.HRV, [(fit.HRV_TIMES, 10, 0x84)])
    for i in range(0, len(intervals), 5):
        five = [round(interval * 1000) for interval in intervals[i:i + 5]]
        body += bytes([1]) + struct.pack("<5H", *five, *[0xFFFF] * (5 - len(five)))
    return struct.pack("<BBHI4sH", 14, 0x20, 2132, len(body), b".FIT", 0) + body + b"\0\0"


def write_phone(folder, beats):
    """190 seconds of light in the format of the test version. The app measures from second 8."""
    random = np.random.default_rng(2)
    time = np.arange(0, 190, 1 / 30) + random.normal(0, 0.001, 5700)
    blood = sum(np.exp(-((time - beat - TRAVEL_TIME) / 0.09) ** 2) + 0.35 * np.exp(-((time - beat - TRAVEL_TIME - 0.25) / 0.1) ** 2)
                for beat in beats)
    red = 145 - 2.5 * blood + 3 * np.sin(2 * np.pi * 0.03 * time) + random.normal(0, 0.15, len(time))
    green = 0.32 - 0.13 * blood + random.normal(0, 0.01, len(time))
    rows = [f"{1000 + t},{r},{g},{int(t > 8)},0,{BEGIN + t + random.exponential(0.02)}" for t, r, g in zip(time, red, green)]
    name = f"{dt.datetime.fromtimestamp(BEGIN + 190, dt.timezone.utc):%Y-%m-%dT%H-%M-%SZ}"
    folder.mkdir(parents=True)
    (folder / f"{name}.csv").write_text("\n".join(["finished,100,Good,180,single", "time,red,green,measuring,live,clock", *rows]))

    packets = ["clock,sensor,bpm,intervals"]
    for second in np.arange(-15, 200, 1.0):
        new = [i for i in np.flatnonzero((beats > second - 1) & (beats <= second)) if i]
        intervals = ";".join(f"{1000 * (beats[i] - beats[i - 1]):.1f}" for i in new)
        packets.append(f"{BEGIN + second + 0.1},Strap,{heart_rate(second):.0f},{intervals}")
    (folder / f"{name}.sensor.csv").write_text("\n".join(packets))


class ToolsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.folder = pathlib.Path(cls.temporary.name) / "2026-01-05"
        beats = heartbeats(230)
        write_phone(cls.folder / "phone", beats)
        cls.recording, = session.recordings(cls.folder)

        cls.rates = [(BEGIN + second, heart_rate(second - WATCH_DELAY)) for second in range(-60, 240)]
        cls.intervals = np.diff(beats)
        original = cls.folder / "watch/original"
        original.mkdir(parents=True)
        with zipfile.ZipFile(original / "1.zip", "w") as archive:
            archive.writestr("1_ACTIVITY.fit", fit_file(cls.rates, cls.intervals))
        day = [[(BEGIN + 60 * minute) * 1000, 70] for minute in range(-120, 121, 2)] + [[(BEGIN + 60) * 1000, None]]
        (original / "day.json").write_text(json.dumps({"userProfilePK": 1, "heartRateValues": day}))
        garmin.save_heart_rate(cls.folder)

        cls.phone = compare.read_phone(cls.recording)
        live, _ = compare.replay(cls.recording)
        cls.live = np.array([time + cls.phone["shift"] for time, _, _ in live]), np.array([bpm for _, bpm, _ in live])
        cls.references, cls.beats = compare.read_references(cls.folder, cls.recording)

    def test_activity_file_is_read_back(self):
        rates, intervals = fit.read(self.folder / "watch/original/1.zip")
        self.assertEqual(rates, [(int(time), round(bpm)) for time, bpm in self.rates])
        np.testing.assert_allclose(intervals, self.intervals, atol=0.00051)

    def test_only_the_heart_rate_around_the_recording_is_kept(self):
        text = (self.folder / "watch/heart-rate.csv").read_text()
        self.assertEqual(text.splitlines()[0], "clock,bpm,source")
        self.assertEqual(len(compare.read_heart_rate(self.folder, "activity")), len(self.rates))
        day = compare.read_heart_rate(self.folder, "day")
        self.assertEqual(len(day), 10)
        self.assertTrue(all(abs(clock - session.saved_at(self.recording)) < 600 for clock, _ in day))

    def test_clocks_of_camera_and_phone_agree(self):
        self.assertAlmostEqual(self.phone["clock"][0], BEGIN, delta=0.01)

    def test_live_heart_rate_and_the_delay_of_the_watch(self):
        shown = np.isfinite(self.live[1])
        self.assertGreater(shown.mean(), 0.95)
        times, bpm = self.live[0][shown], self.live[1][shown]
        reference = self.references["watch, activity file"]
        delay = compare.best_delay(times, bpm, reference)
        self.assertAlmostEqual(delay, WATCH_DELAY - TRAVEL_TIME, delta=1)
        self.assertLess(abs(compare.differences(times, bpm, reference, 10, delay)).mean(), 1.5)

    def test_every_beat_is_found(self):
        measuring = self.phone["measuring"]
        own = compare.beat_times(self.phone["clock"][measuring], self.phone["red"][measuring], self.live)
        strap = self.beats["Strap"]
        pairs, share = compare.match_beats(own, strap[(strap > own[0] - 3) & (strap < own[-1] + 3)])
        self.assertGreater(share, 0.97)
        self.assertLess(abs(pairs[:, 0] - pairs[:, 1]).mean(), 12)

    def test_a_paused_activity_is_reported(self):
        paused = pathlib.Path(self.temporary.name) / "2026-01-06"
        shutil.copytree(self.folder / "phone", paused / "phone")
        recording, = session.recordings(paused)
        recording.with_name(recording.name.replace(".csv", ".sensor.csv")).unlink()
        (paused / "watch").mkdir()
        (paused / "watch/heart-rate.csv").write_text(f"clock,bpm,source\n{BEGIN - 60},150,activity\n{BEGIN + 60},75,day\n")
        with contextlib.redirect_stdout(io.StringIO()) as output:
            compare.compare(recording, paused)
        self.assertIn("no heart rate during this recording", output.getvalue())
        self.assertRegex(output.getvalue(), r"values of the day: \d\d:\d\d 75")

    def test_the_comparison_draws_a_figure(self):
        compare.compare(self.recording, self.folder)
        self.assertTrue((self.folder / "results" / f"{self.recording.stem}.png").exists())


if __name__ == "__main__":
    unittest.main()
