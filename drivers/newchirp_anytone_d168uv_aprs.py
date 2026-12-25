# Copyright (C) 2026 Veijo Arponen (OH7NFC)
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Copied unchanged from anytone-atd168uv-cps, branch master, commit
# 3736ef4; newchirp_anytone_d168uv.py uses it. It registers no radio.
"""The APRS settings ("APRS" in the vendor CPS, after Tool > Options > APRS).

Addresses and encodings were found by changing bytes and reading the values the
vendor CPS 1.07 showed, or by changing its controls and comparing its writes.
Every value is handled as the text shown in the editor.
"""

BASE = 0x02501000
TEXT_AT = 0x02501200              # the beacon's comment text
NAMES_AT = 0x02504804             # fixed point names, 17 bytes apart
BEACON_AT = 0x02501477            # also the satellite location setting
CURRENT_CHANNEL = 4002            # 4000 and up are not channel numbers
RECORDS = [(BASE, 0x110), (TEXT_AT, 0x40), (BEACON_AT, 1), (0x02504800, 0x90)]

OFF_ON = ["Off", "On"]


def put(image, address, data):
    for n, byte in enumerate(data):
        at = (address + n) & ~15
        block = bytearray(image.blocks[at])
        block[(address + n) & 15] = byte
        image.blocks[at] = bytes(block)


def byte(image, offset):
    return image.get(BASE + offset, 1)[0]


class Field:
    """One value: its caption, how to show it and how to store it."""

    def __init__(self, label, get, set_, choices=None):
        self.label, self.get, self.set, self.choices = label, get, set_, choices


def listed(label, offset, choices, address=None):
    """A byte that counts through `choices`."""
    at = BASE + offset if address is None else address

    def get(image):
        value = image.get(at, 1)[0]
        return choices[value] if value < len(choices) else f"({value})"

    def set_(image, text):
        if text not in choices:
            raise ValueError(f"{label}: choose a value from the list")
        put(image, at, bytes([choices.index(text)]))

    return Field(label, get, set_, choices)


def number(label, offset, low, high, step=1):
    """A byte holding the value divided by `step`."""
    def get(image):
        return str(byte(image, offset) * step)

    def set_(image, text):
        value = int(text)
        if not low <= value <= high or value % step:
            raise ValueError(f"{label}: {low} to {high}"
                             + (f" in steps of {step}" if step > 1 else ""))
        put(image, BASE + offset, bytes([value // step]))

    return Field(label, get, set_)


def string(label, address, size, longest=None):
    """NUL-padded ASCII in `size` bytes."""
    longest = size if longest is None else longest

    def get(image):
        return image.get(address, size).split(b"\0")[0] \
            .split(b"\xff")[0].decode("ascii", "replace")

    def set_(image, text):
        data = text.encode("ascii")
        if len(data) > longest:
            raise ValueError(f"{label}: at most {longest} characters")
        put(image, address, data.ljust(size, b"\0"))

    return Field(label, get, set_)


def bcd(label, address, scale, shown):
    """Eight decimal digits, such as a frequency in units of 10 Hz."""
    def get(image):
        digits = image.get(address, 4).hex()
        return shown(int(digits) / scale) if digits.isdigit() else ""

    def set_(image, text):
        value = round(float(text) * scale)
        if not 0 <= value <= 99999999:
            raise ValueError(f"{label}: out of range")
        put(image, address, bytes.fromhex(f"{value:08d}"))

    return Field(label, get, set_)


def angle(label, degrees_at, minutes_at, hundredths_at, limit):
    """Degrees as a decimal number; stored as degrees and minutes."""
    def get(image):
        value = byte(image, degrees_at) + (byte(image, minutes_at)
                                           + byte(image, hundredths_at) / 100) / 60
        return f"{value:.5f}"

    def set_(image, text):
        value = float(text)
        if not 0 <= value <= limit:
            raise ValueError(f"{label}: 0 to {limit} degrees; the side of the "
                             "equator or meridian is chosen separately")
        total = round(value * 6000)  # hundredths of a minute
        for at, part in ((degrees_at, total // 6000),
                         (minutes_at, total // 100 % 60),
                         (hundredths_at, total % 100)):
            put(image, BASE + at, bytes([part]))

    return Field(label, get, set_)


def altitude():
    def get(image):
        return str(int.from_bytes(image.get(BASE + 0xA6, 2), "little"))

    def set_(image, text):
        value = int(text)
        if not 0 <= value <= 65535:
            raise ValueError("Altitude: 0 to 65535 feet")
        put(image, BASE + 0xA6, value.to_bytes(2, "little"))

    return Field("Altitude (feet)", get, set_)


def dcs():
    def show(value):
        return f"D{value % 512:03o}{'I' if value >= 512 else 'N'}"

    def get(image):
        return show(int.from_bytes(image.get(BASE + 0x08, 2), "little"))

    def set_(image, text):
        text = text.upper()
        code = text[1:4]
        if len(text) != 5 or text[0] != "D" or text[4] not in "NI" \
                or any(c not in "01234567" for c in code):
            raise ValueError("DCS: as in D023N or D023I")
        value = int(code, 8) + (512 if text[4] == "I" else 0)
        put(image, BASE + 0x08, value.to_bytes(2, "little"))

    return Field("DCS", get, set_)


def report_channel(image, n):
    """Where report channel `n` (0 to 7) sends: the current channel or one."""
    names = {i: f"{i + 1}: {image.channel_name(i)}"
             for i in image.channel_list()}
    at = BASE + 0x40 + n * 2

    def get(image):
        value = int.from_bytes(image.get(at, 2), "little")
        return names.get(value, "Current channel")

    def set_(image, text):
        found = [i for i, name in names.items() if name == text]
        if not found and text != "Current channel":
            raise ValueError("Choose a channel from the list")
        value = found[0] if found else CURRENT_CHANNEL
        put(image, at, value.to_bytes(2, "little"))

    return Field("Report channel", get, set_,
                 ["Current channel", *names.values()])


def talk_group(n):
    field = bcd("Talk group", BASE + 0x50 + n * 4, 1, lambda v: str(int(v)))

    def set_(image, text):
        if not text.isdigit() or not 0 < int(text) < 16777216:
            raise ValueError("Talk group: a DMR ID")
        field.set(image, text)

    return Field(field.label, field.get, set_)


def sections(image, ctcss, names, numbers):
    """(name, fields) of everything on the APRS page. `ctcss` lists the tone
    frequencies; `names(i)` and `numbers` describe the channels."""
    image.channel_name, image.channel_list = names, lambda: numbers
    tones = [f"{f:.1f}" for f in ctcss]
    ssid = ["0"] + [f"-{n}" for n in range(1, 16)]

    out = [("Station", [
        string("Your call sign", BASE + 0x1D, 6),
        listed("Your SSID", 0x23, ssid),
        string("To call", BASE + 0x16, 6),
        listed("To call SSID", 0x1C, ssid),
        string("Signal path", BASE + 0x24, 21, 20),
        string("Symbol table", BASE + 0x39, 1),
        string("Map icon", BASE + 0x3A, 1),
        string("Comment text", TEXT_AT, 64, 60),
    ]), ("Beacon", [
        listed("Fixed location beacon", None,
               ["Off"] + [str(n) for n in range(1, 9)], BEACON_AT),
        number("Manual TX interval (s)", 0x0A, 0, 255),
        number("Auto TX interval (s, 0 = off)", 0x0B, 0, 7650, 30),
        altitude(),
    ]), ("Analog transmit", [
        listed("Transmit power", 0x3B, ["Low", "Mid", "High", "Turbo"]),
        listed("Width", 0xAA, ["Narrow", "Wide"]),
        listed("TX tone", 0x0C, OFF_ON),
        number("Transmit delay (ms)", 0x05, 0, 5100, 20),
        number("Prewave time (ms)", 0x3C, 0, 2550, 10),
        listed("Send sub tone", 0x06, ["Off", "CTCSS", "DCS"]),
        listed("CTCSS", 0x07, tones),
        dcs(),
        listed("Pass all", 0xAB, OFF_ON),
    ]), ("Frequencies", [
        bcd(f"Frequency {n + 1} (MHz)", BASE + 0xAC + n * 4, 100000,
            lambda v: f"{v:.5f}") for n in range(8)])]

    for n in range(8):
        # the first point is stored apart, the others column by column
        at = (range(0x0E, 0x16) if n == 0 else
              [start + n - 1 for start in (0xCD, 0xD4, 0xDB, 0xE2,
                                           0xE9, 0xF0, 0xF7, 0xFE)])
        out.append((f"Fixed point {n + 1}", [
            string("Name", NAMES_AT + n * 17, 17, 16),
            angle("Latitude", at[0], at[1], at[2], 90),
            listed("North or south", at[3], ["N", "S"]),
            angle("Longitude", at[4], at[5], at[6], 180),
            listed("East or west", at[7], ["E", "W"]),
        ]))

    for n in range(8):
        out.append((f"Digital report {n + 1}", [
            report_channel(image, n),
            listed("Time slot", 0x79 + n, ["Channel slot", "Slot 1", "Slot 2"]),
            talk_group(n),
            listed("Call type", 0x70 + n,
                   ["Private Call", "Group Call", "All Call"]),
        ]))

    out.append(("Other", [
        listed("Support for roaming", 0x78, OFF_ON),
        listed("Repeater activation delay (ms)", 0x81,
               ["Off"] + [str(n * 100) for n in range(1, 11)]),
        listed("Display time (s)", 0x82, [str(n) for n in range(3, 16)]),
    ]))
    return out
