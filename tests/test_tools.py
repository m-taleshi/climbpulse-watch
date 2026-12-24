"""Checks the tools with a computed session, so no recordings are needed.

A pulse slows down after exercise. The phone sees it through a finger, two watches follow 6 seconds later, and a
chest strap sends the time of every beat. The accounts of the watches are computed too, so no key is needed.

    replay/build.sh
    python3 -m unittest discover tests
"""
import contextlib
import csv
import datetime as dt
import io
import json
import pathlib
import random
import re
import shutil
import string
import struct
import subprocess
import sys
import tempfile
import unittest
import uuid
import warnings
import zipfile
from time import tzset
from unittest import mock

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "tools"))
import account  # noqa: E402
import check_private  # noqa: E402
import compare  # noqa: E402
import fit  # noqa: E402
import garmin  # noqa: E402
import phone  # noqa: E402
import polar  # noqa: E402
import save_key  # noqa: E402
import session  # noqa: E402

BEGIN = dt.datetime(2026, 1, 5, 10, 0, tzinfo=dt.timezone.utc).timestamp()
WATCH_DELAY = 6
# How much more Polar shows than Garmin.
POLAR_MORE = 4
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


def zipped(activity):
    """An activity file as Garmin sends it."""
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as archive:
        archive.writestr("1_ACTIVITY.fit", activity)
    return file.getvalue()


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
        original = cls.folder / "watch/original/garmin"
        original.mkdir(parents=True)
        (original / "1.zip").write_bytes(zipped(fit_file(cls.rates, cls.intervals)))
        day = [[(BEGIN + 60 * minute) * 1000, 70] for minute in range(-120, 121, 2)] + [[(BEGIN + 60) * 1000, None]]
        (original / "day.json").write_text(json.dumps({"userProfilePK": 1, "heartRateValues": day}))
        garmin.save_heart_rate(cls.folder)
        original = cls.folder / "watch/original/polar"
        original.mkdir(parents=True)
        (original / "A.fit").write_bytes(fit_file([(time, bpm + POLAR_MORE) for time, bpm in cls.rates], []))
        account.save_heart_rate(cls.folder, "polar")

        cls.phone = compare.read_phone(cls.recording)
        live, _ = compare.replay(cls.recording)
        cls.live = np.array([time + cls.phone["shift"] for time, _, _ in live]), np.array([bpm for _, bpm, _ in live])
        cls.references, cls.beats = compare.read_references(cls.folder, cls.recording)

    def test_activity_file_is_read_back(self):
        rates, intervals = fit.read(self.folder / "watch/original/garmin/1.zip")
        self.assertEqual(rates, [(int(time), round(bpm)) for time, bpm in self.rates])
        np.testing.assert_allclose(intervals, self.intervals, atol=0.00051)

    def test_only_the_heart_rate_around_the_recording_is_kept(self):
        text = (self.folder / "watch/garmin.csv").read_text()
        self.assertEqual(text.splitlines()[0], "clock,bpm,source")
        self.assertEqual(len(compare.read_heart_rate(self.folder, "activity")["Garmin"]), len(self.rates))
        day = compare.read_heart_rate(self.folder, "day")["Garmin"]
        self.assertEqual(len(day), 10)
        self.assertTrue(all(abs(clock - session.saved_at(self.recording)) < 600 for clock, _ in day))

    def test_clocks_of_camera_and_phone_agree(self):
        self.assertAlmostEqual(self.phone["clock"][0], BEGIN, delta=0.01)

    def test_live_heart_rate_and_the_delay_of_the_watch(self):
        shown = np.isfinite(self.live[1])
        self.assertGreater(shown.mean(), 0.95)
        times, bpm = self.live[0][shown], self.live[1][shown]
        reference = self.references["Garmin"]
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
        (paused / "watch/garmin.csv").write_text(f"clock,bpm,source\n{BEGIN - 60},150,activity\n{BEGIN + 60},75,day\n")
        with contextlib.redirect_stdout(io.StringIO()) as output:
            compare.compare(recording, paused)
        self.assertIn("no heart rate during this recording", output.getvalue())
        self.assertRegex(output.getvalue(), r"values of the day: \d\d:\d\d 75")

    def test_a_pause_of_one_watch_does_not_stop_the_other(self):
        paused = pathlib.Path(self.temporary.name) / "2026-01-07"
        shutil.copytree(self.folder / "phone", paused / "phone")
        shutil.copytree(self.folder / "watch", paused / "watch")
        # The app measures from second 8. Garmin pauses three seconds later.
        rows = "".join(f"{BEGIN + second},140,activity\n" for second in range(-60, 12))
        (paused / "watch/garmin.csv").write_text(f"clock,bpm,source\n{rows}{BEGIN + 60},75,day\n")
        with contextlib.redirect_stdout(io.StringIO()) as output:
            compare.compare(*session.recordings(paused), paused)
        self.assertIn("Garmin: no heart rate during this recording", output.getvalue())
        self.assertRegex(output.getvalue(), r"Garmin: only the values of the day: \d\d:\d\d 75")
        self.assertRegex(output.getvalue(), r"Polar: \d+ to \d+ BPM")

    def test_a_recording_without_a_heart_rate_is_reported(self):
        live, results = compare.replay(self.recording)
        nothing = [(moment, np.nan, "") for moment, _, _ in live]
        with (mock.patch.object(compare, "replay", return_value=(nothing, results)),
              contextlib.redirect_stdout(io.StringIO()) as output):
            compare.compare(self.recording, self.folder)
        self.assertIn("Garmin: nothing to compare", output.getvalue())

    def test_the_references_are_compared_with_each_other(self):
        live, results = compare.replay(self.recording)
        # The app shows no heart rate in the first minute.
        late = [(moment, np.nan, "") for moment, _, _ in live[:60]] + live[60:]
        with (mock.patch.object(compare, "replay", return_value=(late, results)),
              contextlib.redirect_stdout(io.StringIO()) as output):
            compare.compare(self.recording, self.folder)
        pairs = dict(re.findall(r"(\w+ minus \w+), 10 s +\| same time: (.*)", output.getvalue()))
        self.assertEqual(list(pairs), ["Garmin minus Polar", "Garmin minus Strap", "Polar minus Strap"])
        more = f"{POLAR_MORE}.0"
        self.assertEqual(pairs["Garmin minus Polar"], f"mean error {more}, bias -{more}, largest {more} BPM, n {len(live) - 60}")
        self.assertNotIn("only the values of the day", output.getvalue())

    def test_a_watch_is_read_like_the_app_as_the_mean_of_10_seconds(self):
        seconds = np.arange(100)
        rising = seconds, 60 + seconds
        np.testing.assert_allclose(compare.live_means(rising, [30, 50]), [60 + 25, 60 + 45])

    def test_a_pause_of_a_watch_has_no_heart_rate(self):
        seconds = np.array([second for second in range(200) if not 50 <= second < 150])
        means = compare.live_means((seconds, 60 + seconds), [50, 60, 100, 150, 160])
        np.testing.assert_array_equal(np.isfinite(means), [True, False, False, False, True])

    def test_the_delay_of_a_watch_that_pauses_early(self):
        times, bpm = self.references["Garmin"]
        early = times < BEGIN + 30
        paused = times[early], bpm[early]
        # Nothing is left for the long delays. A Python warning about that would end up in the table.
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            delay = compare.best_delay(*self.live, paused)
        left, at_once = (np.isfinite(compare.differences(*self.live, paused, 10, wait)).sum() for wait in (delay, 0))
        self.assertGreaterEqual(2 * left, at_once)

    def test_a_watch_looks_the_same_in_every_figure(self):
        def looks(*names):
            with mock.patch.object(compare.plt, "close"):  # so that the figure can still be read
                compare.draw(self.folder / "results/looks.png", self.live, self.beats["Strap"],
                             {name: self.references[name] for name in names})
            lines = compare.plt.gca().lines
            compare.plt.close()
            return {line.get_label(): (line.get_color(), line.get_linestyle()) for line in lines}

        together = looks("Garmin", "Polar", "Strap")
        self.assertEqual(looks("Garmin")["Garmin"], together["Garmin"])
        self.assertEqual(looks("Polar")["Polar"], together["Polar"])
        self.assertEqual(len(set(together.values())), len(together))

    def test_the_agreement_of_a_day(self):
        with (mock.patch("sys.argv", [compare.__file__, str(self.folder)]), contextlib.redirect_stdout(io.StringIO()) as output):
            compare.main()
        for figure in (f"{self.recording.stem}.png", "agreement.png"):
            self.assertTrue((self.folder / "results" / figure).exists(), figure)
        table = output.getvalue().split("all recordings")[1]
        number = r"([+-]\d+\.\d)"
        lines = re.findall(rf"(\w+) +{number} BPM, limits of agreement {number} to {number} BPM, n (\d+)", table)
        self.assertEqual([name for name, *_ in lines], ["Garmin", "Polar", "Strap"])
        for name, mean, low, high, count in lines:
            with self.subTest(name):
                self.assertAlmostEqual(float(mean), -POLAR_MORE if name == "Polar" else 0, delta=1)
                self.assertLess(float(low), float(mean))
                self.assertGreater(float(high), float(mean))
                self.assertEqual(int(count), 18)  # 180 seconds

    def test_the_delay_does_not_hide_a_constant_difference(self):
        delays = [compare.best_delay(*self.live, self.references[name]) for name in ("Garmin", "Polar")]
        self.assertAlmostEqual(*delays, delta=0.5)

    def test_a_watch_keeps_its_usual_delay_when_it_loses_the_pulse(self):
        times = np.arange(100, 200)
        own = times, 260.0 - times
        watch = np.arange(80, 230), 268.0 - np.arange(80, 230)  # the same heart rate, 8 seconds later
        lost = watch[0], np.full(150, 95.0)
        pairs = compare.agreement([(own, {"Watch": (watch, 8)}), (own, {"Watch": (watch, 8)}), (own, {"Watch": (lost, 20)})])
        apart = [phone - reference for _, phone, reference in pairs["Watch"]]
        # The phone shows the mean of the last 10 seconds. Here its values are those of the moment, 5 BPM less.
        np.testing.assert_allclose(apart[:2], -5)
        np.testing.assert_allclose(apart[2], 260.0 - times[::10] - 95)

    def test_the_limits_of_agreement(self):
        other = np.full(4, 100.0)
        mean, low, high = compare.limits_of_agreement([(0, other + [1, 3, 1, 3], other)])
        self.assertAlmostEqual(mean, 2)
        self.assertAlmostEqual(high - mean, 1.96 * np.std([1, 3, 1, 3], ddof=1))
        self.assertAlmostEqual(mean - low, high - mean)


# A key of Garmin has 132 characters. The prompt of the Keychain would only keep 128 of them.
KEY, TOKEN = "computed-key" * 11, "computed-token"
GARMIN, POLAR = "https://personal.connectapi.garmin.com", "https://www.polaraccesslink.com"


def run(tool, argument, answers, keychain=None):
    """Runs a tool with computed answers {"GET address": body}, or (body, code), in the place of the network.

    The Keychain is a dictionary {(watch, item): key}. Without one, it has the key of the tool.
    Returns what the tool prints, and every process that it starts as (arguments, standard input).
    """
    processes = []
    if keychain is None:
        keychain = {(tool.__name__, tool.KEYCHAIN_ITEM): KEY}

    def start(arguments, input=b"", **_):
        input = input if isinstance(input, str) else input.decode()
        processes.append((arguments, input))
        if arguments == ["security", "-i"]:
            watch, item, key = re.fullmatch('add-generic-password -U -a (.*) -s "(.*)" -w "(.*)"\n', input).groups()
            keychain[watch, item] = key
            return subprocess.CompletedProcess(arguments, 0)
        if arguments[0] == "security":
            return subprocess.CompletedProcess(arguments, 0, stdout=keychain.get((arguments[3], arguments[5]), "") + "\n")
        config = dict(re.findall('(request|url) = "(.*)"', input))
        asked = f"{config['request']} {config['url']}"
        answer = answers.get(asked, (b"", b"404"))
        body, code = answer if isinstance(answer, tuple) else (answer, b"200")
        return subprocess.CompletedProcess(arguments, 0, stdout=body + b"\n" + code)

    with (mock.patch("subprocess.run", start), mock.patch("sys.argv", [tool.__file__, str(argument)]),
          contextlib.redirect_stdout(io.StringIO()) as output):
        tool.main()
    return output.getvalue(), processes


def garmin_answers(activity):
    """One activity on 5 January, and a value every two minutes."""
    day = [[(BEGIN + 60 * minute) * 1000, 70] for minute in range(-120, 121, 2)]
    return {
        f"POST {GARMIN}/personalapitoken-service/personal-api/personal-api-key/token": TOKEN.encode(),
        f"GET {GARMIN}/wellness-service/wellness/dailyHeartRate?date=2026-01-05": json.dumps({"heartRateValues": day}).encode(),
        f"GET {GARMIN}/activitylist-service/activities/search/activities?start=0&limit=20&startDate=2026-01-05&endDate=2026-01-05":
            json.dumps([{"activityId": 1}]).encode(),
        f"GET {GARMIN}/download-service/files/activity/1": zipped(activity),
    }


def polar_answers(activity, **workouts):
    """Workouts as name=(time on the watch, how many minutes it is ahead of UTC). All of them have the same file."""
    listed = [{"id": name, "start_time": start, "start_time_utc_offset": ahead, "sport": "OTHER"}
              for name, (start, ahead) in workouts.items()]
    return {f"GET {POLAR}/v3/exercises": json.dumps(listed).encode(),
            **{f"GET {POLAR}/v3/exercises/{name}/fit": activity for name in workouts}}


class AccountTest(unittest.TestCase):
    """The computer is in Athens, two hours ahead of UTC."""

    def setUp(self):
        athens = mock.patch.dict("os.environ", TZ="Europe/Athens")
        athens.start()
        tzset()
        self.addCleanup(tzset)
        self.addCleanup(athens.stop)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = pathlib.Path(temporary.name) / "2026-01-05"
        # A recording of 15 minutes. Its name is the end.
        (self.folder / "phone").mkdir(parents=True)
        (self.folder / "phone/2026-01-05T10-15-00Z.csv").write_text("finished,70,Good,180,single\ntime,red\n1000,1\n1900,1")
        # Three hours of activity, beginning an hour before the recording.
        self.activity = fit_file([(BEGIN + second, 70) for second in range(-3600, 7200)], [])
        self.accounts = {garmin: garmin_answers(self.activity),
                         polar: polar_answers(self.activity, one=("2026-01-05T11:00:00", 120))}

    def test_polar_takes_the_workouts_of_the_day(self):
        printed, _ = run(polar, self.folder, polar_answers(
            self.activity,
            athens=("2026-01-05T12:00:00", 120),
            new_york=("2026-01-04T17:01:00", -300),  # 00:01 in Athens
            new_york_later=("2026-01-05T17:01:00", -300),  # 00:01 in Athens, on the next day
            tokyo=("2026-01-05T06:59:00", 540),  # 23:59 in Athens, on the day before
        ))
        files = {file.name for file in (self.folder / "watch/original/polar").iterdir()}
        self.assertEqual(files, {"athens.fit", "new_york.fit"})
        self.assertIn("workout: 2026-01-05 12:00:00 OTHER\nworkout: 2026-01-05 00:01:00 OTHER\n", printed)

    def test_a_day_without_a_workout(self):
        printed, _ = run(polar, self.folder, polar_answers(self.activity, other=("2026-01-04T12:00:00", 120)))
        self.assertIn("No workout on this day yet", printed)
        self.assertEqual((self.folder / "watch/polar.csv").read_text().split(), ["clock,bpm,source"])

    def test_a_refused_request_ends_the_tool(self):
        with self.assertRaisesRegex(SystemExit, "Polar answered 404 to /v3/exercises"):
            run(polar, self.folder, {})

    def test_a_download_that_breaks_off_ends_the_tool(self):
        # The server began with the code 200, then the connection broke off.
        half = subprocess.CompletedProcess("curl", 18, stdout=self.activity[:1000] + b"\n200")
        with mock.patch("subprocess.run", return_value=half), self.assertRaisesRegex(SystemExit, "connection to Polar failed"):
            account.request("polar", POLAR, [])

    def test_the_headers_of_every_request(self):
        expected = {
            garmin: [f"Authorization: ApiKey {KEY}"] + 3 * [f"Authorization: Bearer {TOKEN}"],
            polar: [f"Authorization: Bearer {KEY}", "Accept: application/json", f"Authorization: Bearer {KEY}", "Accept: */*"],
        }
        for tool, headers in expected.items():
            with self.subTest(tool.__name__):
                _, processes = run(tool, self.folder, self.accounts[tool])
                self.assertEqual(re.findall('header = "(.*)"', "\n".join(given for _, given in processes)), headers)

    def test_the_key_is_never_an_argument_of_a_process(self):
        for tool, answers in self.accounts.items():
            with self.subTest(tool.__name__):
                _, processes = run(tool, self.folder, answers)
                self.assertTrue(any(KEY in given for _, given in processes))
                for arguments, _ in processes:
                    self.assertNotIn(KEY, " ".join(arguments))
                    self.assertNotIn(TOKEN, " ".join(arguments))

    def test_a_lost_pulse_is_not_a_heart_rate_of_0(self):
        run(polar, self.folder, polar_answers(fit_file([(BEGIN, 0), (BEGIN + 1, 70)], []), one=("2026-01-05T12:00:00", 120)))
        self.assertEqual(compare.read_heart_rate(self.folder, "activity"), {"Polar": [(BEGIN + 1, 70)]})

    def test_only_values_around_the_recordings_are_kept(self):
        for tool, answers in self.accounts.items():
            with self.subTest(tool.__name__):
                run(tool, self.folder, answers)
                rows = csv.DictReader((self.folder / f"watch/{tool.__name__}.csv").read_text().splitlines())
                clocks = [float(row["clock"]) for row in rows]
                # From the beginning of the recording to ten minutes after its end.
                self.assertEqual((min(clocks), max(clocks)), (BEGIN, BEGIN + 900 + 599))


class SaveKeyTest(unittest.TestCase):
    """Somebody saves the key of their own account."""

    GARMIN_KEY = f"POST {GARMIN}/personalapitoken-service/personal-api/personal-api-key/token"
    POLAR_TOKEN, POLAR_USER = "POST https://polarremote.com/v2/oauth2/token", f"POST {POLAR}/v3/users"

    def save(self, watch, answers, secret, typed=()):
        """What is in the Keychain afterwards, what was printed, the processes, and the page that opened."""
        keychain = {}
        with (mock.patch("getpass.getpass", return_value=secret), mock.patch("builtins.input", side_effect=typed),
              mock.patch("webbrowser.open") as browser):
            try:
                printed, processes = run(save_key, watch, answers, keychain)
            finally:
                self.keychain = keychain
        return keychain, printed, processes, browser

    def test_a_garmin_key_is_saved_whole(self):
        keychain, printed, processes, _ = self.save("garmin", {self.GARMIN_KEY: TOKEN.encode()}, f" {KEY}\n")
        self.assertEqual(keychain, {("garmin", garmin.KEYCHAIN_ITEM): KEY})
        self.assertNotIn(KEY, printed + str([arguments for arguments, _ in processes]))

    def test_a_key_that_garmin_refuses_is_not_saved(self):
        with self.assertRaisesRegex(SystemExit, "Garmin answered 401"):
            self.save("garmin", {self.GARMIN_KEY: (b"", b"401")}, KEY)
        self.assertEqual(self.keychain, {})

    def test_something_else_than_a_key_is_not_sent(self):
        for pasted in ("", "two words", 'end"\nurl = "https://example.com'):
            with self.subTest(pasted), self.assertRaisesRegex(SystemExit, "does not look like a key"):
                self.save("garmin", {self.GARMIN_KEY: TOKEN.encode()}, pasted)

    def test_a_polar_client_becomes_a_token(self):
        # 409: the account is a user of this client already.
        for registered in (b"{}", (b"", b"409")):
            with self.subTest(registered):
                keychain, printed, processes, browser = self.save(
                    "polar", {self.POLAR_TOKEN: json.dumps({"access_token": TOKEN}).encode(), self.POLAR_USER: registered},
                    "computed-secret", ["computed-client", "http://localhost:5000/oauth2_callback?state=&code=computed-code"])
                self.assertEqual(keychain, {("polar", polar.KEYCHAIN_ITEM): TOKEN})
                browser.assert_called_once_with("https://flow.polar.com/oauth2/authorization?response_type=code&client_id=computed-client")
                given = "\n".join(given for _, given in processes)
                self.assertIn('data = "grant_type=authorization_code&code=computed-code"', given)
                self.assertIn(f'header = "Authorization: Bearer {TOKEN}"', given)
                shown = printed + str([arguments for arguments, _ in processes])
                for secret in ("computed-secret", TOKEN):
                    self.assertNotIn(secret, shown)

    def test_an_address_without_a_code(self):
        with self.assertRaisesRegex(SystemExit, "no code"):
            self.save("polar", {}, "computed-secret", ["computed-client", "http://localhost:5000/?error=access_denied"])

    def test_the_guide_names_every_command(self):
        guide = (pathlib.Path(__file__).parent.parent / "docs/KEYS.md").read_text()
        for tool in (garmin, polar):
            self.assertIn(f"python3 tools/save_key.py {tool.__name__}", guide)
            self.assertIn(f'security delete-generic-password -a {tool.__name__} -s "{tool.KEYCHAIN_ITEM}"', guide)


class PhoneTest(unittest.TestCase):
    def test_an_app_that_you_signed_with_your_own_id_is_found(self):
        apps = [{"name": "Another", "bundleIdentifier": "another"}, {"name": "ClimbPulse", "bundleIdentifier": "jyu.ClimbPulse.me"}]
        with mock.patch("phone.devicectl", return_value={"apps": apps}):
            self.assertEqual(phone.climbpulse("iphone"), "jyu.ClimbPulse.me")
        with mock.patch("phone.devicectl", return_value={"apps": apps[:1]}), self.assertRaisesRegex(SystemExit, "not on this iPhone"):
            phone.climbpulse("iphone")


class PrivateTest(unittest.TestCase):
    """Something that must not be public gets into a small project."""

    DAY = "data/2026-01-05"

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = pathlib.Path(temporary.name) / "project"
        self.write("README.md", "# A project")
        self.git("init", "-q")
        self.commit()
        # Computed, so that nothing that looks like a key is written here.
        computed = random.Random(1)
        self.polar_token, self.polar_secret = f"{computed.getrandbits(128):032x}", str(uuid.UUID(int=computed.getrandbits(128)))
        self.garmin_key = "".join(computed.choices(string.ascii_letters + string.digits + "-_.+", k=132))

    def git(self, *arguments):
        settings = ("user.name=Computed", "user.email=computed@example.com", "commit.gpgsign=false")
        subprocess.run(["git", "-C", self.folder, *(part for setting in settings for part in ("-c", setting)), *arguments],
                       check=True, capture_output=True)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "A change")

    def write(self, name, content):
        file = self.folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content if isinstance(content, bytes) else content.encode())

    def problems(self):
        return check_private.problems(self.folder)

    def test_the_files_of_this_project_are_fine(self):
        private = shutil.ignore_patterns(".git", ".venv", "recordings", "build", "results")
        shutil.copytree(pathlib.Path(__file__).parent.parent, self.folder, ignore=private, dirs_exist_ok=True)
        self.write(f"{self.DAY}/watch/garmin.csv", "clock,bpm,source\r\n1767607200,60,activity\r\n")
        self.write(f"{self.DAY}/phone/2026-01-05T10-15-00Z.csv", "cancelled,,,,single\ntime,red,green,measuring,live\n0,9,9,0,0")
        self.write("docs/PICTURE.md", f"![A picture](https://github.com/user-attachments/assets/{self.polar_secret})")
        self.write("recordings/2026-01-05/watch/original/garmin/1.fit", fit_file([(BEGIN, 60)], []))
        self.assertEqual(self.problems(), [], "git ignores the recordings, so they are not shared")

    def test_private_files_are_found_under_any_name(self):
        activity = fit_file([(BEGIN, 60)], [])
        for name, content, reason in (
                ("notes.txt", activity, "activity of a watch"),
                ("route.xml", "<" + "gpx version='1.1'>", "activity of a watch"),
                ("course.kml", "<" + "kml>", "stay on your computer"),
                ("backup", zipped(activity), "compressed"),
                (f"{self.DAY}/watch/original/garmin/day.txt", "60", "stay on your computer"),
                ("export.csv", "Name,Weight", "stay on your computer"),
                (f"{self.DAY}/watch/route.csv", "clock,bpm,source", "data/ only has"),
                (f"{self.DAY}/watch/garmin.csv", "clock,bpm,source,latitude\n1,60,activity,62.2", "other columns"),
                (f"{self.DAY}/watch/polar.csv", "clock,bpm,source\n1,60,activity,62.2", "other columns"),
                (f"{self.DAY}/phone/2026-01-05T10-15-00Z.csv", "finished,60,Good,30,single\ntime,red,green,place", "other columns")):
            with self.subTest(name):
                self.write(name, content)
                problems = self.problems()
                self.assertTrue(problems and all(problem.startswith(name + ": ") for problem in problems), problems)
                self.assertIn(reason, " ".join(problems))
                (self.folder / name).unlink()

    def test_every_kind_of_key_is_found_and_never_shown(self):
        letters = self.polar_token.upper()
        for kind, key in {"Polar token": self.polar_token, "Polar secret": self.polar_secret, "Garmin": self.garmin_key,
                          "GitHub": "ghp_" + letters, "AWS": "AKIA" + letters[:16], "private": "-----BEGIN " + "PRIVATE KEY",
                          "access token": f"eyJ{letters[:12]}.{letters[12:]}"}.items():
            self.write("tools/polar.py", f'# My own tool\nKEY = "{key}"\n')
            with self.subTest(kind), mock.patch("check_private.REPOSITORY", self.folder):
                with contextlib.redirect_stdout(io.StringIO()) as output, self.assertRaises(SystemExit) as end:
                    check_private.main()
                self.assertEqual(output.getvalue(), "", "GitHub mixes the lines of two outputs")
                where, advice = end.exception.code.split("\n\n")
                self.assertEqual(where, "tools/polar.py: something in line 2 looks like a key")
                self.assertIn("delete it at Garmin or Polar", advice)
                self.assertNotIn(key, advice)

    def test_a_key_that_was_removed_again_stays_in_the_history(self):
        self.write("notes.txt", f"token {self.polar_token}")
        self.commit()
        self.write("notes.txt", "token")
        self.commit()
        self.assertEqual(self.problems(), ["notes.txt, in an older version: something in line 1 looks like a key"])

    def test_a_key_that_is_only_staged_is_found(self):
        self.write("notes.txt", self.garmin_key)
        self.git("add", "notes.txt")
        self.write("notes.txt", "nothing")
        self.assertEqual(self.problems(), ["notes.txt, in an older version: something in line 1 looks like a key"])

    def test_a_copy_without_the_history_is_refused(self):
        copy = self.folder.parent / "copy"
        self.write("another.txt", "a second commit")
        self.commit()
        self.git("clone", "-q", "--depth", "1", self.folder.as_uri(), str(copy))
        with self.assertRaisesRegex(SystemExit, "only a part of the history"):
            check_private.problems(copy)


if __name__ == "__main__":
    unittest.main()
