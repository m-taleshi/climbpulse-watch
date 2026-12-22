"""Reads the heart rate and the time between beats from the activity file (.fit) of a watch.

Only the few messages that are needed here. The format: https://developer.garmin.com/fit/protocol/
"""
import pathlib
import struct
import zipfile

# FIT counts the seconds from 31 December 1989, 00:00 UTC.
EPOCH = 631065600

# How each FIT type is read by struct, and the value that means "nothing".
TYPES = {0x00: "B", 0x01: "b", 0x02: "B", 0x83: "h", 0x84: "H", 0x85: "i", 0x86: "I", 0x88: "f", 0x89: "d",
         0x0A: "B", 0x8B: "H", 0x8C: "I", 0x0D: "B", 0x8E: "q", 0x8F: "Q", 0x90: "Q"}
NOTHING = {"B": 0xFF, "b": 0x7F, "h": 0x7FFF, "H": 0xFFFF, "i": 0x7FFFFFFF, "I": 0xFFFFFFFF}

# Numbers of the messages, and of the fields in them.
RECORD, HEART_RATE, TIME = 20, 3, 253
HRV, HRV_TIMES = 78, 0
BEAT_INTERVALS, BEAT_INTERVALS_TIMES = 290, 1


def messages(data):
    """Every message as (number, {field: values}). A compressed time is filled in as the field TIME."""
    position, end = data[0], data[0] + struct.unpack_from("<I", data, 4)[0]
    layouts, clock = {}, 0
    while position < end:
        head = data[position]
        position += 1
        is_compressed = bool(head & 0x80)
        if head & 0x40 and not is_compressed:
            layouts[head & 15], position = read_layout(data, position, has_developer_fields=bool(head & 0x20))
            continue
        order, number, fields, skipped = layouts[(head >> 5) & 3 if is_compressed else head & 15]
        values = {}
        for field, size, kind in fields:
            code = TYPES.get(kind)
            if code and size % struct.calcsize(code) == 0:
                read = struct.unpack_from(f"{order}{size // struct.calcsize(code)}{code}", data, position)
                values[field] = [value for value in read if value != NOTHING.get(code)]
            position += size
        position += skipped
        if values.get(TIME):
            clock = values[TIME][0]
        elif is_compressed:
            clock += ((head & 31) - clock) & 31
            values[TIME] = [clock]
        yield number, values


def read_layout(data, position, has_developer_fields):
    """What the next messages of one kind look like: byte order, number, fields, and bytes to skip at the end."""
    order = ">" if data[position + 1] else "<"
    number, count = struct.unpack_from(order + "HB", data, position + 2)
    position += 5
    fields = [tuple(data[position + 3 * i:position + 3 * i + 3]) for i in range(count)]
    position += 3 * count
    skipped = 0
    if has_developer_fields:
        skipped = sum(data[position + 2 + 3 * i] for i in range(data[position]))
        position += 1 + 3 * data[position]
    return (order, number, fields, skipped), position


def read(path):
    """Returns the heart rates as [(seconds since 1970, bpm)], and the times between beats in seconds."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            data = archive.read(next(name for name in archive.namelist() if name.lower().endswith(".fit")))
    else:
        data = pathlib.Path(path).read_bytes()
    rates, intervals = [], []
    for number, values in messages(data):
        if number == RECORD and values.get(HEART_RATE) and values.get(TIME):
            rates.append((values[TIME][0] + EPOCH, values[HEART_RATE][0]))
        elif number == HRV:
            intervals += [value / 1000 for value in values.get(HRV_TIMES, [])]
        elif number == BEAT_INTERVALS:
            intervals += [value / 1000 for value in values.get(BEAT_INTERVALS_TIMES, [])]
    return rates, intervals
