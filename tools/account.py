"""What the tools for the watches share: the key of your account, a request to it, and saving the heart rate.

A watch has one name everywhere, such as "garmin": in the macOS Keychain, in tools/garmin.py, in watch/garmin.csv and
in watch/original/garmin.
"""
import csv
import subprocess
import sys
import urllib.parse

import fit
import session

# How far from the end of a recording a heart rate is still of use.
MINUTES_AROUND = 10


def key(watch, keychain_item):
    """The key of your account, from the macOS Keychain."""
    found = subprocess.run(["security", "find-generic-password", "-a", watch, "-s", keychain_item, "-w"],
                           capture_output=True, text=True)
    return found.stdout.strip() or sys.exit(f"There is no {watch.title()} key in the Keychain. See the top of tools/{watch}.py.")


def request(watch, address, headers, method="GET"):
    """The body of the answer. Anything else than a complete answer with the code 200 ends the tool."""
    # The key goes in through standard input. As an argument it would show in the list of processes.
    config = [f'url = "{address}"', f'request = "{method}"', *(f'header = "{header}"' for header in headers),
              "silent", "max-time = 60", 'write-out = "\\n%{http_code}"']
    done = subprocess.run(["curl", "-K", "-"], input="\n".join(config).encode(), capture_output=True)
    if done.returncode:
        # Half a file also comes with the code 200. Once saved, it would never be downloaded again.
        sys.exit(f"The connection to {watch.title()} failed (curl error {done.returncode}). Try again.")
    body, _, code = done.stdout.rpartition(b"\n")
    path = urllib.parse.urlsplit(address).path
    return body if code == b"200" else sys.exit(f"{watch.title()} answered {code.decode()} to {path}")


def save_heart_rate(folder, watch, values_of_the_day=()):
    """One row for each value in the activity files, and for each (time, bpm) of the day. Returns how many there are.

    Only values around the recordings are kept, so that your other workouts of the day stay private.
    """
    files = [file for file in (folder / "watch/original" / watch).iterdir() if file.suffix in (".fit", ".zip")]
    rows = {(clock, bpm, "activity") for file in files for clock, bpm in fit.read(file)[0] if bpm}  # 0 is a lost pulse
    rows |= {(clock, bpm, "day") for clock, bpm in values_of_the_day}

    recorded = [(session.began_at(recording), session.saved_at(recording)) for recording in session.recordings(folder)]
    near = [row for row in rows
            if any(begin <= row[0] <= end or abs(row[0] - end) < 60 * MINUTES_AROUND for begin, end in recorded)]
    with open(folder / "watch" / f"{watch}.csv", "w", newline="") as file:
        csv.writer(file).writerows([("clock", "bpm", "source"), *sorted(near)])
    return len(near)
