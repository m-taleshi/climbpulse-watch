"""Compares the heart rate of the phone with watches or a chest strap, for every recording of one day.

    python3 tools/compare.py recordings/2026-12-22

Prints the differences and draws one figure for each recording, and one for the agreement of the whole day, in the
folder results. Run replay/build.sh first.
"""
import csv
import datetime as dt
import itertools
import pathlib
import subprocess
import sys

import matplotlib
import numpy as np
from scipy.interpolate import CubicSpline
from scipy.signal import butter, find_peaks, sosfiltfilt

import session

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

REPLAY = pathlib.Path(__file__).parent.parent / "replay/build/replay"

# The app shows a heart rate of the last 10 seconds while it measures, and saves one of 30 seconds.
LIVE_SECONDS, RESULT_SECONDS = 10, 30


# Reading the files. All times are seconds since 1970.

def read_phone(path):
    """The light of a recording."""
    result, *table = path.read_text().splitlines()
    rows = list(csv.DictReader(table))
    column = {name: np.array([float(row[name] or "nan") for row in rows]) for name in rows[0]}
    if "clock" in column:
        # Camera times count from the start of the phone. Where both clocks are closest, a frame came without delay.
        shift = np.min(column["clock"] - column["time"])
    else:
        shift = session.saved_at(path) - column["time"][-1]
    return dict(result=result.split(","), shift=shift, clock=column["time"] + shift, red=column["red"],
                green=column["green"], measuring=column["measuring"] == 1)


def read_heart_rate(folder, source):
    """The "activity" or the "day" of every watch, as {name: [(time, bpm)]}. The file garmin.csv gives the name "Garmin"."""
    watches = {}
    for file in sorted(folder.glob("watch/*.csv")):
        rows = csv.DictReader(file.read_text().splitlines())
        watches[file.stem.title()] = [(float(row["clock"]), float(row["bpm"])) for row in rows if row["source"] == source]
    return watches


def read_references(folder, recording):
    """Every reference as {name: (times, bpm)}, and the times of its beats as {name: times} if it sends them."""
    rates, beats = {}, {}
    for name, activity in read_heart_rate(folder, "activity").items():
        rates[name] = tuple(np.reshape(activity, (-1, 2)).T)
    file = recording.with_name(recording.name.replace(".csv", ".sensor.csv"))
    rows = list(csv.DictReader(file.read_text().splitlines())) if file.exists() else []
    for name in sorted({row["sensor"] for row in rows}):
        own = [row for row in rows if row["sensor"] == name and int(row["bpm"]) > 0]
        if not own:
            print(f"  {name} is connected over Bluetooth, but sends no heart rate")
            continue
        rates[name] = np.array([float(row["clock"]) for row in own]), np.array([float(row["bpm"]) for row in own])
        packets = [(float(row["clock"]), [float(ms) / 1000 for ms in row["intervals"].split(";")]) for row in own if row["intervals"]]
        if packets:
            # A packet comes shortly after its last beat. The one that came fastest sets the clock for all.
            times = np.cumsum([interval for _, intervals in packets for interval in intervals])
            last = np.cumsum([len(intervals) for _, intervals in packets]) - 1
            beats[name] = times + np.min(np.array([clock for clock, _ in packets]) - times[last])
    return rates, beats


# The phone

def replay(path, stage="before"):
    """Runs the heart-rate code of the app: (time, bpm, light) every second, and (time, bpm, bpm of the beat count) every 5."""
    if not REPLAY.exists():
        sys.exit("Run replay/build.sh first.")
    lines = subprocess.run([REPLAY, path, stage], capture_output=True, text=True, check=True).stdout.splitlines()
    rows = [line.split(",") for line in lines]

    def number(text):
        return float(text) if text else np.nan

    live = [(number(row[1]), number(row[2]), row[4]) for row in rows if row[0] == "live"]
    results = [(number(row[1]), number(row[2]), number(row[5])) for row in rows if row[0] == "part"]
    return live, results


def beat_times(clock, light, live):
    """When each beat arrives in the finger: where the light falls fastest. Between frames by a smooth curve.

    Every 10 seconds are read on their own, because the heart rate can fall by a third within minutes. The live
    heart rate (times, bpm) only says how close two beats can be.
    """
    grid = np.arange(clock[0], clock[-1], 1 / 30)
    even = sosfiltfilt(butter(2, [0.6, 7], "band", fs=30, output="sos"), np.interp(grid, clock, light))
    fine = np.arange(grid[0], grid[-1], 1 / 240)
    fall = -CubicSpline(grid, even)(fine, 1)
    known = np.isfinite(live[1])
    beats = []
    for begin in np.arange(fine[0], fine[-1], 10):
        near = (fine >= begin - 5) & (fine < begin + 15)
        bpm = np.interp(begin + 10, live[0][known], live[1][known]) if known.any() else 70
        found, _ = find_peaks(fall[near], distance=int(240 * 0.6 * 60 / bpm), height=0.35 * np.percentile(fall[near], 97))
        beats += [time for time in fine[near][found] if begin <= time < begin + 10]
    beats = np.array(beats)
    return beats[np.insert(np.diff(beats) > 0.2, 0, True)] if len(beats) else beats


# The comparison

def mean_heart_rate(times, values, end, seconds):
    """The mean of a reference over the seconds before a time. Nothing if it has no values there."""
    moments = np.arange(end - seconds, end, 0.5) + 0.25
    near = times[(times > moments[0] - 3) & (times < moments[-1] + 3)]
    if len(near) < 2 or near[0] > moments[0] + 2 or near[-1] < moments[-1] - 2:
        return np.nan
    return np.interp(moments, times, values).mean()


def differences(times, bpm, reference, seconds, delay=0):
    """The phone minus the reference, over the same seconds."""
    return np.array([value - mean_heart_rate(*reference, time + delay, seconds) for time, value in zip(times, bpm)])


def best_delay(times, bpm, reference):
    """A watch smooths its heart rate, so it follows some seconds later. The delay at which the differences vary least.

    With the smallest differences instead, a longer delay would hide a watch that always shows more, because the heart
    rate falls after exercise.
    """
    delays = np.arange(0, 20.5, 0.5)
    apart = [differences(times, bpm, reference, LIVE_SECONDS, delay) for delay in delays]
    # A watch that pauses early has few values left for the long delays, and a few always vary little.
    left = [np.isfinite(row).sum() for row in apart]
    spread = [np.nanstd(row) if count and 2 * count >= max(left) else np.inf for row, count in zip(apart, left)]
    return delays[int(np.argmin(spread))]


def match_beats(phone, reference):
    """The time between beats on the phone and on the reference in milliseconds, for beats that both have."""
    shifts = np.arange(-3, 3.001, 0.02)
    apart = [np.median(np.abs(reference[None, :] + shift - phone[:, None]).min(axis=1)) for shift in shifts]
    moved = reference + shifts[int(np.argmin(apart))]
    index = np.abs(moved[None, :] - phone[:, None]).argmin(axis=1)
    near = np.abs(moved[index] - phone) < 0.25 * np.median(np.diff(moved))
    pairs = [(phone[i + 1] - phone[i], moved[index[i + 1]] - moved[index[i]])
             for i in range(len(phone) - 1) if near[i] and near[i + 1] and index[i + 1] == index[i] + 1]
    return np.array(pairs) * 1000, near.mean()


def summary(errors):
    errors = errors[np.isfinite(errors)]
    if not len(errors):
        return "nothing to compare"
    return f"mean error {np.mean(abs(errors)):.1f}, bias {np.mean(errors):+.1f}, largest {np.max(abs(errors)):.1f} BPM, n {len(errors)}"


def drop_paused(rates, folder, begin, end):
    """Takes out every reference without a heart rate during the recording, and says what its watch has instead."""
    for name, (times, _) in list(rates.items()):
        # Auto Pause comes some seconds after you sit down. The few values before it are not enough to compare.
        if not ((times > begin + LIVE_SECONDS) & (times < end - LIVE_SECONDS)).any():
            print(f"  {name}: no heart rate during this recording. Was a workout running, and not paused?")
            del rates[name]
    for name, day in read_heart_rate(folder, "day").items():
        near = [f"{dt.datetime.fromtimestamp(clock):%H:%M} {bpm:.0f}" for clock, bpm in day if begin - 90 < clock < end + 90]
        if near and name not in rates:
            print(f"  {name}: only the values of the day: {', '.join(near)}")


def live_means(reference, moments):
    """A reference as the app would show it at these moments: the mean of the last 10 seconds."""
    return np.array([mean_heart_rate(*reference, moment, LIVE_SECONDS) for moment in moments])


def compare_references(rates, moments):
    """How far the references are from each other, at the moments when the phone shows a heart rate.

    It is the yardstick for the phone: when two watches disagree, the phone cannot be close to both.
    """
    means = {name: live_means(reference, moments) for name, reference in rates.items()}
    for one, other in itertools.combinations(means, 2):
        pair = f"{one} minus {other}, 10 s"
        print(f"  {pair:39s} | same time: {summary(means[one] - means[other])}")


def compare(path, folder):
    """Prints and draws one recording. Returns the live heart rate, and every reference with its delay."""
    phone = read_phone(path)
    print(f"\n{path.name}  app: {' '.join(phone['result'][:3])}")
    live, results = replay(path)
    rates, beats = read_references(folder, path)
    if not results:
        print("  shorter than 30 seconds")
        return None
    measured = phone["clock"][phone["measuring"]]
    drop_paused(rates, folder, measured[0], measured[-1])
    if not rates:
        print("  nothing to compare the phone with")

    live = np.array([time + phone["shift"] for time, _, _ in live]), np.array([bpm for _, bpm, _ in live])
    ends = np.array([time + phone["shift"] for time, _, _ in results])
    shown = np.isfinite(live[1])
    print(f"  live heart rate in {shown.mean():.0%} of the seconds")
    compared = {}
    for name, (times, bpm) in rates.items():
        inside = (times > ends[0] - 40) & (times < ends[-1] + 25)
        reference = times[inside], bpm[inside]
        if np.isnan(differences(*live, reference, LIVE_SECONDS)).all():
            print(f"  {name}: nothing to compare at the same time")
            continue
        delay = best_delay(live[0][shown], live[1][shown], reference)
        compared[name] = (times, bpm), delay
        print(f"  {name}: {reference[1].min():.0f} to {reference[1].max():.0f} BPM, best fit {delay:.1f} s later than the phone")
        for label, moments, values, seconds in (
            ("live, 10 s", *live, LIVE_SECONDS),
            ("result, 30 s", ends, np.array([bpm for _, bpm, _ in results]), RESULT_SECONDS),
            ("beat count in green, 30 s", ends, np.array([bpm for _, _, bpm in results]), RESULT_SECONDS),
        ):
            ok = np.isfinite(values)
            at_once, later = (summary(differences(moments[ok], values[ok], reference, seconds, wait)) for wait in (0, delay))
            print(f"    {label:26s} {ok.mean():4.0%} shown | same time: {at_once} | with the delay: {later}")
    compare_references(rates, live[0][shown])

    own = beat_times(measured, phone["red"][phone["measuring"]], live)
    for name, times in beats.items():
        times = times[(times > own[0] - 3) & (times < own[-1] + 3)]
        if len(times) > 10:
            pairs, share = match_beats(own, times)
            print(f"  beat by beat, {name}: {share:.0%} of {len(own)} beats found in both, "
                  f"time between beats differs by {np.mean(abs(pairs[:, 0] - pairs[:, 1])):.0f} ms on average")
    draw(folder / "results" / f"{path.stem}.png", live, own, rates)
    return live, compared


def agreement(day):
    """The phone next to every reference, over all recordings of a day.

    day is a list of what compare() returned. Returns {reference: [(begin, phone, reference)]}, for each recording with
    one mean for every 10 seconds, so that no second counts twice. A watch keeps its usual delay, the median of the day:
    when it loses the pulse, the delay that fits best in that one recording means nothing.
    """
    pairs = {}
    for name in sorted({name for _, compared in day for name in compared}):
        delay = np.median([compared[name][1] for _, compared in day if name in compared])
        pairs[name] = []
        for (times, bpm), compared in day:
            if name in compared:
                own = bpm[::LIVE_SECONDS]
                other = live_means(compared[name][0], times[::LIVE_SECONDS] + delay)
                both = np.isfinite(own) & np.isfinite(other)
                pairs[name].append((times[0] - LIVE_SECONDS, own[both], other[both]))
    return pairs


def limits_of_agreement(recordings):
    """The mean of phone minus reference, and the limits around it that hold 95% of normally distributed differences."""
    apart = np.concatenate([own - other for _, own, other in recordings])
    mean, spread = np.mean(apart), 1.96 * np.std(apart, ddof=1)
    return mean, mean - spread, mean + spread


# The figures

INK, QUIET, GRID = "#1f2328", "#656d76", "#e6e8eb"
PHONE = "#d8250f"
# A watch looks the same in every figure and on the website. Bluetooth sensors are dark and differ by their line.
# All colors are far enough apart for color-blind readers too.
WATCHES = {"Garmin": ("#5b55d6", "-"), "Polar": ("#0b8f86", "--")}
SENSORS = [(INK, ":"), (INK, "-.")]


MARKERS = "o^sDvP*X"


def style(axis):
    axis.grid(axis="y", color=GRID)
    axis.set_axisbelow(True)
    axis.tick_params(colors=QUIET)
    axis.spines[["top", "right", "left"]].set_visible(False)


def draw(file, live, beats, rates):
    start = live[0][0] - LIVE_SECONDS
    figure, axis = plt.subplots(figsize=(9, 4.2), layout="constrained")
    between, middle = np.diff(beats), (beats[1:] + beats[:-1]) / 2
    expected = 60 / np.interp(middle, live[0] - LIVE_SECONDS / 2, live[1])
    usual = np.abs(between / expected - 1) < 0.35  # without a missed beat
    axis.plot(middle[usual] - start, 60 / between[usual], ".", color=PHONE, alpha=0.25, markersize=4, label="phone, every beat")
    axis.plot(live[0] - start, live[1], color=PHONE, linewidth=2, label="phone, live in the app")
    sensors = itertools.cycle(SENSORS)
    for name, (times, bpm) in rates.items():
        color, line = WATCHES.get(name) or next(sensors)
        inside = (times > start - 5) & (times < live[0][-1] + 5)
        if inside.any():
            axis.plot(times[inside] - start, bpm[inside], line, color=color, linewidth=2, label=name)
    axis.set_xlabel("seconds", color=QUIET)
    axis.set_ylabel("beats per minute", color=QUIET)
    axis.set_title(f"{dt.datetime.fromtimestamp(start):%d.%m.%Y, %H:%M}", loc="left", color=INK)
    style(axis)
    axis.legend(frameon=False, labelcolor=INK, ncols=4, loc="upper center", bbox_to_anchor=(0.5, -0.16))
    file.parent.mkdir(exist_ok=True)
    figure.savefig(file, dpi=160)
    plt.close(figure)


def draw_agreement(file, pairs):
    """A Bland-Altman plot for every reference, with the same scales. Each recording has its own marker."""
    figure, axes = plt.subplots(1, len(pairs), figsize=(9, 4.2), sharex=True, sharey=True, squeeze=False, layout="constrained")
    sensors = itertools.cycle(SENSORS)
    handles = {}
    for axis, (name, recordings) in zip(axes[0], pairs.items()):
        color, _ = WATCHES.get(name) or next(sensors)
        for marker, (begin, own, other) in zip(itertools.cycle(MARKERS), recordings):
            points, = axis.plot((own + other) / 2, own - other, marker, color=color, alpha=0.6, markersize=5, markeredgewidth=0)
            handles[f"{dt.datetime.fromtimestamp(begin):%H:%M}"] = points
        mean, low, high = limits_of_agreement(recordings)
        axis.axhline(mean, color=INK, linewidth=1.5)
        for limit in (low, high):
            axis.axhline(limit, color=QUIET, linewidth=1, linestyle="--")
        numbers = f"mean {mean:+.1f}, limits {low:+.1f} to {high:+.1f}".replace("-", "\N{MINUS SIGN}")
        axis.set_title(f"{name}\n{numbers}", loc="left", color=INK, fontsize=10)
        axis.set_xlabel("mean of both, beats per minute", color=QUIET)
        style(axis)
    axes[0][0].set_ylabel("phone minus reference", color=QUIET)
    legend = figure.legend(handles.values(), handles, frameon=False, labelcolor=INK, ncols=8, loc="outside lower center")
    for handle in legend.legend_handles:
        handle.set_color(QUIET)
    figure.savefig(file, dpi=160)
    plt.close(figure)


def main():
    folder = session.day_folder(__doc__)
    found = session.recordings(folder)
    if not found:
        sys.exit("No recordings of this day. Run tools/phone.py first.")
    pairs = agreement([result for recording in found if (result := compare(recording, folder))])
    if not pairs:
        return
    print("\nPhone minus reference, all recordings, one mean for every 10 seconds, with the usual delay of the reference")
    for name, recordings in pairs.items():
        mean, low, high = limits_of_agreement(recordings)
        count = sum(len(own) for _, own, _ in recordings)
        print(f"  {name:10s} {mean:+.1f} BPM, limits of agreement {low:+.1f} to {high:+.1f} BPM, n {count}")
    draw_agreement(folder / "results/agreement.png", pairs)


if __name__ == "__main__":
    main()
