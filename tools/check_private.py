"""Looks for keys and private watch files in every file that git would share.

    python3 tools/check_private.py

It reads the files that you could commit now, and every older version of every file, because a file that you delete
stays in the history. It says where something is, but never shows it. GitHub runs it on every pull request.
"""
import io
import os
import pathlib
import re
import subprocess
import sys

REPOSITORY = pathlib.Path(__file__).parent.parent

# The original files of a watch, your own recordings, and what belongs to an Apple developer account.
PRIVATE_NAME = re.compile(r"(^|/)(original|recordings|xcuserdata)/"
                          r"|\.(fit|tcx|gpx|kml|zip|json|env|p8|p12|pem|cer|mobileprovision)$", re.IGNORECASE)

# What a day in data/ can have, and the columns that the tools and the app write.
SHARED_NAME = re.compile(r"data/(LICENSE|\d{4}-\d\d-\d\d/(phone/[\dT-]+Z(\.sensor)?\.csv|watch/(garmin|polar)\.csv))")
COLUMNS = {"clock,bpm,source", "clock,sensor,bpm,intervals", "time,red,green,measuring,live",
           "time,red,green,measuring,live,torch,iso,exposure,mode,redGain,clock"}

KEYS = [
    r"-----BEGIN [A-Z ]*PRIVATE KEY",
    r"\b(gh[a-z]_|github_pat_)\w{20}",  # GitHub
    r"\bAKIA[0-9A-Z]{16}\b",  # AWS
    r"\beyJ[\w-]{10,}\.[\w-]{10,}",  # an access token
    r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])",  # a token of Polar
    r"(?<![\w/])[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}\b",  # a client secret of Polar, not the address of a picture
]
# A key of Garmin has 132 characters. The data of the website has thousands.
LONG_WORD = r"(?<![\w.~+/=-])[\w.~+/=-]{40,400}(?![\w.~+/=-])"


def is_random(word):
    """Small letters, capitals and digits, all mixed. In an address or a file name, few digits are beside a letter."""
    beside = len(re.findall("(?i)(?=[a-z][0-9]|[0-9][a-z])", word))
    return beside > 0.08 * len(word) and all(re.search(kind, word) for kind in ("[a-z]", "[A-Z]", "[0-9]"))


def keys(text):
    """Where something looks like a key."""
    found = [match for pattern in KEYS for match in re.finditer(pattern, text, re.ASCII)]
    found += [match for match in re.finditer(LONG_WORD, text, re.ASCII) if is_random(match.group())]
    return [match.start() for match in found]


def has_other_columns(text):
    """A recording of the phone has its result in the first line, before the columns."""
    columns, *rows = re.sub(r"\A(finished|failed|cancelled),.*\n", "", text).splitlines() or [""]
    return columns not in COLUMNS or any(row.count(",") != columns.count(",") for row in rows)


def reasons(name, content):
    """Why a file must not be public."""
    text, in_data = content.decode("latin-1"), name.startswith("data/")
    if PRIVATE_NAME.search(name) or name.lower().endswith(".csv") and not in_data:
        yield "files of this kind stay on your computer"
    elif in_data and not SHARED_NAME.fullmatch(name):
        yield "data/ only has the .csv files that the tools write"
    elif name.endswith(".csv") and has_other_columns(text):
        yield "has other columns than the tools write"
    if content[8:12] == b".FIT" or re.search(r"<(gpx|kml|TrainingCenterDatabase)\b", text):
        yield "is an activity of a watch, with your route and profile"
    if content.startswith((b"PK\3\4", b"\x1f\x8b")):
        yield "is compressed, so nobody sees what is in it"
    for position in keys(text):
        yield f"something in line {text.count(chr(10), 0, position) + 1} looks like a key"


def git(folder, *arguments, given=None):
    return subprocess.run(["git", "-C", folder, *arguments], input=given, stdout=subprocess.PIPE, check=True).stdout


def files_now(folder):
    """What the next commit could have: the files in git and the new ones, without the ignored ones."""
    for name in git(folder, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0"):
        file = folder / os.fsdecode(name)
        if file.is_file():
            yield os.fsdecode(name), file.read_bytes()


def all_versions(folder):
    """Every version of every file in the history, and what is staged for the next commit."""
    if git(folder, "rev-parse", "--is-shallow-repository").strip() == b"true":
        sys.exit("This copy has only a part of the history. Get all of it with: git fetch --unshallow")
    changes = git(folder, "diff-tree", "--stdin", "--root", "-r", "-m", "-z", "--no-renames", "--no-commit-id",
                  given=git(folder, "rev-list", "HEAD"))
    changes += git(folder, "diff-index", "--cached", "-z", "--no-renames", "HEAD")
    # A change is ":<old mode> <new mode> <old id> <new id> <kind>", and then the name. 10 is a file, 12 a link.
    versions = sorted(set(re.findall(rb":\d+ 1[02]\d+ \w+ (\w+) \w\0([^\0]+)", changes)))
    contents = io.BytesIO(git(folder, "cat-file", "--batch", given=b"\n".join(id for id, _ in versions)))
    for _, name in versions:
        size = int(contents.readline().split()[-1])
        yield os.fsdecode(name), contents.read(size)
        contents.read(1)


def problems(folder):
    """One line for everything that must not be public."""
    now, ever = ({(name, reason) for name, content in files for reason in reasons(name, content)}
                 for files in (files_now(folder), all_versions(folder)))
    return [f"{name}: {reason}" for name, reason in sorted(now)] + [
        f"{name}, in an older version: {reason}" for name, reason in sorted(ever - now)]


def main():
    found = problems(REPOSITORY)
    if found:
        sys.exit("\n".join(found) + "\n\n"
                 "This must not become public. Take it out, and out of the older versions too, for example with a new branch.\n"
                 "Was a key pushed already? Then delete it at Garmin or Polar and create a new one. Others may have it.")
    print("No key and no private file, now and in all older versions.")


if __name__ == "__main__":
    main()
