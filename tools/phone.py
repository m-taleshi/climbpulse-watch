"""Copies the raw recordings of one day from the iPhone. Connect it with the cable first.

    python3 tools/phone.py recordings/2026-12-22

They are made with the test version of ClimbPulse, see phone/build.sh.
"""
import datetime as dt
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

import session

RAW_RECORDINGS = "Library/Caches/RawPulse"


def devicectl(*arguments):
    with tempfile.NamedTemporaryFile(suffix=".json") as answer:
        done = subprocess.run(["xcrun", "devicectl", *arguments, "--json-output", answer.name], capture_output=True, text=True)
        if done.returncode:
            sys.exit(done.stderr.strip()[:400] or "The iPhone did not answer.")
        return json.loads(pathlib.Path(answer.name).read_text())["result"]


def connected_iphone():
    for device in devicectl("list", "devices")["devices"]:
        kind = device["hardwareProperties"]
        if kind.get("deviceType") == "iPhone" and kind.get("reality") == "physical":  # not a simulator
            return device["identifier"]
    sys.exit("No iPhone found.")


def climbpulse(iphone):
    """The id of the app. It is not the one of the source code if you had to change it to sign the app yourself."""
    for app in devicectl("device", "info", "apps", "--device", iphone)["apps"]:
        if app["name"] == "ClimbPulse":
            return app["bundleIdentifier"]
    sys.exit("ClimbPulse is not on this iPhone. Install the test version with phone/build.sh.")


def main():
    folder = session.day_folder(__doc__)
    (folder / "phone").mkdir(parents=True, exist_ok=True)
    iphone = connected_iphone()
    with tempfile.TemporaryDirectory() as copy:
        devicectl("device", "copy", "from", "--device", iphone, "--domain-type", "appDataContainer",
                  "--domain-identifier", climbpulse(iphone), "--source", RAW_RECORDINGS, "--destination", copy)
        for file in sorted(pathlib.Path(copy).rglob("*.csv")):
            day = dt.date.fromtimestamp(session.saved_at(file))
            if day.isoformat() == folder.name and not (folder / "phone" / file.name).exists():
                shutil.copy(file, folder / "phone")
                print("new:", file.name)
    print(len(session.recordings(folder)), "recordings of this day")


if __name__ == "__main__":
    main()
