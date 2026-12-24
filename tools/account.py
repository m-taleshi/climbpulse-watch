"""What the tools for the watches share: the key of your account, a request to it, and saving the heart rate.

A watch has one name everywhere, such as "garmin": in the macOS Keychain, in tools/garmin.py, in watch/garmin.csv and
in watch/original/garmin.
"""
import csv
import json
import re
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
    return found.stdout.strip() or sys.exit(f"There is no {watch.title()} key in your Keychain yet. "
                                            f"Save your own with: python3 tools/save_key.py {watch}")


def checked(secret):
    """Lets nothing through that would end the quotation marks around it, here or in request()."""
    if not re.fullmatch(r"[\w.~+/=-]+", secret, re.ASCII):
        sys.exit("This does not look like a key. Copy it again, without spaces or quotation marks.")
    return secret


def save_key(watch, keychain_item, secret):
    """Keeps a key in the macOS Keychain, in the place of an old one."""
    # Through standard input, like in request(). The prompt of this command would cut off everything after 128
    # characters without a word, and a key of Garmin is longer.
    subprocess.run(["security", "-i"], input=f'add-generic-password -U -a {watch} -s "{keychain_item}" -w "{checked(secret)}"\n',
                   capture_output=True, text=True)
    if key(watch, keychain_item) != secret:
        sys.exit("The Keychain did not keep the key. Try again.")


def request(watch, address, headers, method="GET", data=None, accepted=("200",)):
    """The body of the answer. Anything else than a complete answer with an accepted code ends the tool."""
    # The key goes in through standard input. As an argument it would show in the list of processes.
    config = [f'url = "{address}"', f'request = "{method}"', *(f'header = "{header}"' for header in headers),
              "silent", "max-time = 60", 'write-out = "\\n%{http_code}"', *([f"data = {json.dumps(data)}"] if data else [])]
    done = subprocess.run(["curl", "-K", "-"], input="\n".join(config).encode(), capture_output=True)
    if done.returncode:
        # Half a file also comes with the code 200. Once saved, it would never be downloaded again.
        sys.exit(f"The connection to {watch.title()} failed (curl error {done.returncode}). Try again.")
    body, _, code = done.stdout.rpartition(b"\n")
    path = urllib.parse.urlsplit(address).path
    return body if code.decode() in accepted else sys.exit(f"{watch.title()} answered {code.decode()} to {path}")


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
