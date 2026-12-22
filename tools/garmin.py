"""Gets the heart rate of one day from your own Garmin account. Run tools/phone.py first.

    python3 tools/garmin.py recordings/2026-12-22

Garmin's own files also hold your route, your profile and the whole day. They are kept in the folder watch/original,
which should never be shared. Only the heart rate around the recordings is written to watch/heart-rate.csv.

The key of your account comes from https://connect.garmin.com/app/settings/personalApiToken and is read from the
macOS Keychain. It is only sent to Garmin, and the token that Garmin returns stays in memory. Save it once with:

    security add-generic-password -a garmin -s "Garmin watch key (heart-rate comparison)" -w
"""
import csv
import json
import subprocess
import sys

import fit
import session

HOST = "https://personal.connectapi.garmin.com"
KEYCHAIN_ITEM = "Garmin watch key (heart-rate comparison)"
# How far from a recording a value of the day is still of use.
MINUTES_AROUND = 10


def key():
    found = subprocess.run(["security", "find-generic-password", "-a", "garmin", "-s", KEYCHAIN_ITEM, "-w"],
                           capture_output=True, text=True)
    return found.stdout.strip() or sys.exit("There is no Garmin key in the Keychain. See the top of tools/garmin.py.")


def request(path, authorization, method="GET"):
    # The key goes in through standard input. As an argument it would show in the list of processes.
    config = [f'url = "{HOST}{path}"', f'request = "{method}"', f'header = "Authorization: {authorization}"',
              "silent", "max-time = 60", 'write-out = "\\n%{http_code}"']
    answer = subprocess.run(["curl", "-K", "-"], input="\n".join(config).encode(), capture_output=True).stdout
    body, _, code = answer.rpartition(b"\n")
    return body if code == b"200" else sys.exit(f"Garmin answered {code.decode()} to {path.split('?')[0]}")


def download(day, folder):
    """The heart rate of the day as day.json, and one file for each activity."""
    folder.mkdir(parents=True, exist_ok=True)
    token = request("/personalapitoken-service/personal-api/personal-api-key/token", "ApiKey " + key(), "POST").decode().strip()
    access = "Bearer " + token
    (folder / "day.json").write_bytes(request(f"/wellness-service/wellness/dailyHeartRate?date={day}", access))
    activities = json.loads(request("/activitylist-service/activities/search/activities"
                                    f"?start=0&limit=20&startDate={day}&endDate={day}", access))
    for activity in activities:
        file = folder / f"{activity['activityId']}.zip"
        if not file.exists():
            file.write_bytes(request(f"/download-service/files/activity/{activity['activityId']}", access))
        print("activity:", activity.get("startTimeLocal"), (activity.get("activityType") or {}).get("typeKey"))
    if not activities:
        print("No activity on this day yet. Save it on the watch and open Garmin Connect, so that it syncs.")


def save_heart_rate(folder):
    """One row for each value. An activity has about one a second, the day one every two minutes."""
    original = folder / "watch/original"
    rows = {(clock, bpm, "activity") for file in original.glob("*.zip") for clock, bpm in fit.read(file)[0]}
    day = original / "day.json"
    values = json.loads(day.read_text()).get("heartRateValues") or [] if day.exists() else []
    moments = [session.saved_at(recording) for recording in session.recordings(folder)]
    rows |= {(milliseconds / 1000, bpm, "day") for milliseconds, bpm in values
             if bpm and any(abs(milliseconds / 1000 - moment) < 60 * MINUTES_AROUND for moment in moments)}
    with open(folder / "watch/heart-rate.csv", "w", newline="") as file:
        csv.writer(file).writerows([("clock", "bpm", "source"), *sorted(rows)])
    return len(rows)


def main():
    folder = session.day_folder(__doc__)
    download(folder.name, folder / "watch/original")
    print(save_heart_rate(folder), "values around the recordings")


if __name__ == "__main__":
    main()
