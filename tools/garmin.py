"""Gets the heart rate of one day from your own Garmin account. Run tools/phone.py first.

    python3 tools/garmin.py recordings/2026-12-22

Garmin's own files also hold your route, your profile and the whole day. They are kept in the folder
watch/original/garmin, which should never be shared. Only the heart rate around the recordings is written to
watch/garmin.csv.

The key of your account comes from https://connect.garmin.com/app/settings/personalApiToken and is read from the
macOS Keychain. It is only sent to Garmin, and the token that Garmin returns stays in memory. Save it once with:

    security add-generic-password -a garmin -s "Garmin watch key (heart-rate comparison)" -w
"""
import json

import account
import session

HOST = "https://personal.connectapi.garmin.com"
KEYCHAIN_ITEM = "Garmin watch key (heart-rate comparison)"


def request(path, authorization, method="GET"):
    return account.request("garmin", HOST + path, [f"Authorization: {authorization}"], method)


def download(day, folder):
    """The heart rate of the day as day.json, and one file for each activity."""
    folder.mkdir(parents=True, exist_ok=True)
    key = account.key("garmin", KEYCHAIN_ITEM)
    token = request("/personalapitoken-service/personal-api/personal-api-key/token", "ApiKey " + key, "POST").decode().strip()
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
    """An activity has about one value a second, the day one every two minutes."""
    day = folder / "watch/original/garmin/day.json"
    values = json.loads(day.read_text()).get("heartRateValues") or [] if day.exists() else []
    return account.save_heart_rate(folder, "garmin", [(milliseconds / 1000, bpm) for milliseconds, bpm in values if bpm])


def main():
    folder = session.day_folder(__doc__)
    download(folder.name, folder / "watch/original/garmin")
    print(save_heart_rate(folder), "values around the recordings")


if __name__ == "__main__":
    main()
