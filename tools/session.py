"""One day of recordings: the folder that every tool takes as its argument, and the names of the files in it."""
import argparse
import datetime as dt
import pathlib


def day_folder(description):
    """Reads the folder of the day from the command line. Its name is the date, such as recordings/2026-12-22."""
    parser = argparse.ArgumentParser(description=description.strip().splitlines()[0])
    parser.add_argument("day", type=pathlib.Path, help="folder of the day. Its name is the date, such as recordings/2026-12-22")
    folder = parser.parse_args().day
    try:
        dt.date.fromisoformat(folder.name)
    except ValueError:
        parser.error(f"the folder must be named like 2026-12-22, not {folder.name}")
    return folder


def recordings(folder):
    """The recordings of the phone, the first one first."""
    return sorted((folder / "phone").glob("*Z.csv"))


def saved_at(recording):
    """When a recording was saved, right after its end. In seconds since 1970."""
    time = dt.datetime.strptime(recording.name[:20], "%Y-%m-%dT%H-%M-%SZ")
    return time.replace(tzinfo=dt.timezone.utc).timestamp()


def began_at(recording):
    """When a recording began. Its first column has the time of each camera frame in seconds."""
    frames = recording.read_text().splitlines()[2:]
    first, last = (float(frame.split(",")[0]) for frame in (frames[0], frames[-1]))
    return saved_at(recording) - (last - first)
