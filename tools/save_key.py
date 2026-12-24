"""Saves the key of your own Garmin or Polar account. You need this once for each watch.

    python3 tools/save_key.py garmin
    python3 tools/save_key.py polar

It asks for what docs/KEYS.md tells you to get. Your key goes to the macOS Keychain and to no file, and it is only sent
to Garmin or Polar.
"""
import argparse
import getpass
import sys
import urllib.parse
import webbrowser

import account
import garmin
import polar


def ask(what):
    """Something secret. It is not shown while you paste it."""
    return account.checked(getpass.getpass(f"Paste your {what} here, then press Return. It stays hidden: ").strip())


def garmin_key():
    key = ask("Garmin key")
    garmin.access_token(key)  # Ends the tool if Garmin refuses the key.
    return key


def polar_token():
    client, secret = input("Paste your Polar client ID here: ").strip(), ask("Polar client secret")
    print("\nYour browser opens Polar. Sign in and allow the access. Then it goes to an address that does not open.\n"
          "That is fine. Copy the whole address. It works for 10 minutes, and only once.\n")
    webbrowser.open(polar.permission_page(client))
    address = urllib.parse.urlsplit(input("Paste that address here: ").strip())
    code = urllib.parse.parse_qs(address.query).get("code") or sys.exit("There is no code in this address. Start again.")
    token = polar.new_token(client, secret, code[0])
    polar.register(token)
    return token


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("watch", choices=["garmin", "polar"])
    watch = parser.parse_args().watch
    if watch == "garmin":
        account.save_key(watch, garmin.KEYCHAIN_ITEM, garmin_key())
    else:
        account.save_key(watch, polar.KEYCHAIN_ITEM, polar_token())
    print(f"It works, and it is saved in your Keychain. Now tools/{watch}.py can read your account.")


if __name__ == "__main__":
    main()
