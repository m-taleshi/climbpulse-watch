# Use your own watch

The tools read the heart rate from your own Garmin or Polar account. For that you need a key of your own. There is no key in this repository, and you never write one into a file.

You do this once for each watch, **before you record**. It takes a few minutes.

| | Garmin | Polar |
| --- | --- | --- |
| Works with | Watches that sync with Garmin Connect. Tested with a fenix 6 | Watches that sync with Polar Flow. Tested with a Vantage V2 |
| You get | A personal key | A client of your own, and with it a token |
| Valid for | 30 days to one year, as you choose | About one year |

A chest strap needs no key. The phone listens to it over Bluetooth.

## Garmin

1. Open your [Personal API Key page](https://connect.garmin.com/app/settings/personalApiToken) and sign in to Garmin Connect.
2. Select **Create Key**, read and accept the conditions, choose how long the key is valid, and select **Create**.
3. Copy the key. Garmin only shows it once.
4. Run this command, and paste the key when it asks for it. Nothing shows on the screen while you paste.

```bash
python3 tools/save_key.py garmin
```

```text
Paste your Garmin key here, then press Return. It stays hidden:
It works, and it is saved in your Keychain. Now tools/garmin.py can read your account.
```

Garmin explains the key in its [guide](https://developer.garmin.com/gc-developer-program/personal/personal-api) and [FAQ](https://developer.garmin.com/gc-developer-program/personal/personal-faq/). It is for your own data and for personal use, not for commercial use.

## Polar

1. Sign in at [admin.polaraccesslink.com](https://admin.polaraccesslink.com) with your Polar Flow account, and create a client. As the redirect URL, enter `http://localhost:5000/oauth2_callback`.
2. Polar shows a **client ID** and a **client secret**. Keep the page open.
3. Run this command, and paste both when it asks for them.

```bash
python3 tools/save_key.py polar
```

4. Your browser opens Polar. Sign in and allow the access.
5. The browser then goes to an address that begins with `http://localhost:5000` and does not open. That is fine. Copy the whole address from the address bar, and paste it into the terminal. It works for 10 minutes, and only once.

```text
Paste your Polar client ID here: YOUR_CLIENT_ID
Paste your Polar client secret here, then press Return. It stays hidden:

Your browser opens Polar. Sign in and allow the access. Then it goes to an address that does not open.
That is fine. Copy the whole address. It works for 10 minutes, and only once.

Paste that address here: http://localhost:5000/oauth2_callback?state=&code=YOUR_CODE
It works, and it is saved in your Keychain. Now tools/polar.py can read your account.
```

Polar only gives workouts that you sync after this, and only for 30 days. The [guide of Polar](https://www.polar.com/accesslink-api/) explains each step.

## Where your key is

- In the Keychain of your Mac, like your other passwords. Not in a file, and not in the history of your terminal.
- The tools read it from there, and only send it to Garmin or Polar.
- Never paste a key into the code, an issue, or a chat. If it happened, delete that key at Garmin or Polar and create a new one. A key that was pushed once stays public, also when the next commit removes it.
- `python3 tools/check_private.py` finds a key before you commit.

To remove a key from your Mac:

```bash
security delete-generic-password -a garmin -s "Garmin watch key (heart-rate comparison)"
security delete-generic-password -a polar -s "Polar watch token (heart-rate comparison)"
```

You can also delete a Garmin key on the page where you created it. Then it stops working everywhere.
