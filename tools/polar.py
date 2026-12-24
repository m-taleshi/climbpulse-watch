"""Gets the heart rate of one day from your own Polar account. Run tools/phone.py first.

    python3 tools/polar.py recordings/2026-12-22

It takes the workouts of the day, because they have a heart rate for every second. For the rest of the day Polar only has
one value every five minutes. Polar's own files can also hold your route. They are kept in the folder
watch/original/polar, which should never be shared. Only the heart rate around the recordings is written to
watch/polar.csv.

You need a token for your own account. docs/KEYS.md says how to get one and how to save it, once. It is read from the
macOS Keychain and only sent to Polar. Do this before you record: Polar only gives workouts that were synced after that,
and in the last 30 days.
"""
import base64
import datetime as dt
import json
import urllib.parse
import uuid

import account
import session

HOST = "https://www.polaraccesslink.com"
KEYCHAIN_ITEM = "Polar watch token (heart-rate comparison)"


def request(path, token, accept):
    return account.request("polar", HOST + path, [f"Authorization: Bearer {token}", f"Accept: {accept}"])


def permission_page(client):
    """Where you allow your own client to read your account."""
    return "https://flow.polar.com/oauth2/authorization?" + urllib.parse.urlencode({"response_type": "code", "client_id": client})


def new_token(client, secret, code):
    """The token for the account that allowed the access. It lasts about a year."""
    login = base64.b64encode(f"{client}:{secret}".encode()).decode()
    answer = account.request("polar", "https://polarremote.com/v2/oauth2/token",
                             [f"Authorization: Basic {login}", "Accept: application/json"], "POST",
                             urllib.parse.urlencode({"grant_type": "authorization_code", "code": code}))
    return json.loads(answer)["access_token"]


def register(token):
    """Makes the account a user of the client. Without this, Polar gives no workouts. 409 means that it is one already."""
    account.request("polar", HOST + "/v3/users", [f"Authorization: Bearer {token}", "Content-Type: application/json",
                                                  "Accept: application/json"], "POST",
                    json.dumps({"member-id": uuid.uuid4().hex}), accepted=("200", "409"))


def start(workout):
    """When a workout began, on the clock of this computer. tools/phone.py sorts the recordings into days by it too."""
    zone_of_the_watch = dt.timezone(dt.timedelta(minutes=workout["start_time_utc_offset"]))
    return dt.datetime.fromisoformat(workout["start_time"]).replace(tzinfo=zone_of_the_watch).astimezone()


def download(day, folder):
    """One file for each workout that began on this day."""
    folder.mkdir(parents=True, exist_ok=True)
    token = account.key("polar", KEYCHAIN_ITEM)
    workouts = [workout for workout in json.loads(request("/v3/exercises", token, "application/json"))
                if start(workout).date().isoformat() == day]
    for workout in workouts:
        file = folder / f"{workout['id']}.fit"
        if not file.exists():
            file.write_bytes(request(f"/v3/exercises/{workout['id']}/fit", token, "*/*"))
        print("workout:", f"{start(workout):%Y-%m-%d %H:%M:%S}", workout.get("sport"))
    if not workouts:
        print("No workout on this day yet. Save it on the watch and sync it with the Polar Flow app. "
              "Polar only gives workouts that were synced after you registered, and in the last 30 days.")


def main():
    folder = session.day_folder(__doc__)
    download(folder.name, folder / "watch/original/polar")
    print(account.save_heart_rate(folder, "polar"), "values around the recordings")


if __name__ == "__main__":
    main()
