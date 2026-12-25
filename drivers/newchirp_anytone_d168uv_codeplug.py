# Copyright (C) 2026 Veijo Arponen (OH7NFC)
# SPDX-License-Identifier: GPL-3.0-or-later
"""AnyTone AT-D168UV codeplug layout, from the D168UV Linux CPS.

Generated from github anytone-atd168uv-cps, branch master, commit
3736ef44bfd9f6a29483cb0ab5e6c642b93389f9: the listed functions of
d168dump.py, d168settings.py and d168cps.py, copied unchanged except that
read_everything() fetches records without decoding them. It registers
no radio; newchirp_anytone_d168uv.py uses it.

``Image`` is the sparse radio memory, ``{address: 16 bytes}``. The layout was
found by watching the vendor CPS 1.07 talk to an emulated radio.
"""
from collections import namedtuple


# Regions the vendor CPS (1.07) reads regardless of how many items exist.
# (address, length), taken from a trace of "Read from radio".
FIXED = [
    (0x00FC0800, 0x80), (0x00FC2800, 0x80), (0x01040000, 0x80),
    (0x01042000, 0x20), (0x01042080, 0x10), (0x01043000, 0x80),
    (0x01640000, 0x640), (0x01640800, 0x70), (0x01640880, 0x10),
    (0x02480000, 0x10), (0x02480200, 0x30), (0x024C0000, 0x20),
    (0x024C0C80, 0x10), (0x024C0D00, 0x200), (0x024C1000, 0xD0),
    (0x024C1100, 0x10), (0x024C1280, 0x20), (0x024C1300, 0x80),
    (0x024C1400, 0x20), (0x024C1440, 0x30), (0x024C1500, 0x240),
    (0x024C1800, 0x500), (0x024C2000, 0x3F0), (0x024C2400, 0x20),
    (0x024C2600, 0x10), (0x024C4000, 0x4020), (0x02500000, 0xF0),
    (0x02500100, 0x530), (0x02501000, 0x240), (0x02501280, 0x30),
    (0x02501400, 0x100), (0x02502000, 0x400), (0x02504800, 0x90),
    (0x025C0000, 0x860), (0x025C0B00, 0x30), (0x025C0C00, 0xFF0),
    (0x025C1C00, 0x20), (0x025C2000, 0x20), (0x025C2C80, 0x20),
    (0x02582000, 0x20), (0x02600000, 0x10), (0x02640000, 0x500), (0x02900000, 0x80),
    (0x02900100, 0x80), (0x02940000, 0x20), (0x02980000, 0x120),
    (0x02CC0000, 0x80), (0x02CC0100, 0x80), (0x02D00000, 0x20),
    (0x02FA0020, 0x10),
]


CHANNEL_BITMAP = 0x024C1500


ZONE_BITMAP = 0x024C1300


RADIO_ID_BITMAP = 0x024C1320


SCANLIST_BITMAP = 0x024C1340


GROUP_LIST_BITMAP = 0x025C0B10


FM_BITMAP = 0x02480210


ROAM_CHANNEL_BITMAP = 0x01042000


ROAM_ZONE_BITMAP = 0x01042080


MESSAGE_FLAGS = 0x01640800


CONTACT_BITMAP = 0x02640000  # inverted: a clear bit means "present"


MODES = ["Analog", "Digital", "A+D TX A", "D+A TX D"]


POWERS = ["Low", "Mid", "High", "Turbo"]


CALL_TYPES = {0: "Private", 1: "Group", 2: "All"}


def channel_address(i):
    return 0x00800000 + (i // 128) * 0x40000 + (i % 128) * 0x40


def zone_members_address(i):
    return 0x01000000 + i * 0x200


def zone_name_address(i):
    return 0x02540000 + i * 0x20


def radio_id_address(i):
    return 0x02580000 + i * 0x20


def contact_address(i):
    return 0x02680000 + (i // 1000) * 0x40000 + (i % 1000) * 100


class Image:
    """Sparse radio memory, filled from the radio or from a dump file."""

    def __init__(self, radio=None, blocks=None):
        self.radio = radio
        self.blocks = blocks or {}

    def get(self, address, length):
        first = address & ~15
        out = b""
        for block in range(first, address + length, 16):
            if block not in self.blocks:
                if not self.radio:
                    raise ValueError(f"dump lacks address {block:08x}")
                self.blocks[block] = self.radio.read_block(block)
            out += self.blocks[block]
        return out[address - first:address - first + length]


def indices(bitmap, inverted=False):
    return [i for i in range(len(bitmap) * 8)
            if bool(bitmap[i // 8] >> (i % 8) & 1) != inverted]


def bcd(data):
    return int(data.hex())


def text(data):
    return data.split(b"\0")[0].decode("ascii", "replace")


def channels(image):
    for i in indices(image.get(CHANNEL_BITMAP, 500))[:4000]:
        r = image.get(channel_address(i), 0x40)
        rx, offset = bcd(r[0:4]), bcd(r[4:8])
        shift = r[8] >> 6
        tx = rx + offset if shift == 1 else rx - offset if shift == 2 else rx
        yield {
            "number": i + 1,
            "name": text(r[0x23:0x33]),
            "rx_mhz": rx / 100000,
            "tx_mhz": tx / 100000,
            "mode": MODES[r[8] & 3],
            "power": POWERS[r[8] >> 2 & 3],
            "bandwidth": "25K" if r[8] >> 4 & 1 else "12.5K",
        }


def zones(image):
    for i in indices(image.get(ZONE_BITMAP, 32))[:250]:
        raw = image.get(zone_members_address(i), 0x200)
        members = [int.from_bytes(raw[n:n + 2], "little")
                   for n in range(0, 500, 2)]
        yield (i + 1, text(image.get(zone_name_address(i), 32)[:16]),
               [m + 1 for m in members if m != 0xFFFF])


def contacts(image):
    bitmap = image.get(CONTACT_BITMAP, 0x500)
    for i in indices(bitmap, inverted=True)[:10000]:
        r = image.get(contact_address(i), 100)
        yield (i + 1, text(r[1:17]), bcd(r[0x23:0x27]),
               CALL_TYPES.get(r[0], str(r[0])))


def radio_ids(image):
    for i in indices(image.get(RADIO_ID_BITMAP, 32))[:250]:
        r = image.get(radio_id_address(i), 0x20)
        yield i + 1, text(r[5:21]), bcd(r[0:4])


def read_everything(image):
    for address, length in FIXED:
        image.get(address, length)
    # Fetch each record that exists, without decoding it: one erased record
    # must not stop the whole read.
    for i in indices(image.get(CHANNEL_BITMAP, 500))[:4000]:
        image.get(channel_address(i), 0x40)
    for i in indices(image.get(ZONE_BITMAP, 32))[:250]:
        image.get(zone_members_address(i), 0x200)
        image.get(zone_name_address(i), 32)
    for i in indices(image.get(CONTACT_BITMAP, 0x500), inverted=True)[:10000]:
        image.get(contact_address(i), 100)
    for i in indices(image.get(RADIO_ID_BITMAP, 32))[:250]:
        image.get(radio_id_address(i), 0x20)
    # Second half of each channel record, which the CPS also reads.
    for i in indices(image.get(CHANNEL_BITMAP, 500))[:4000]:
        image.get(channel_address(i) + 0x2000, 0x40)
    for i in indices(image.get(SCANLIST_BITMAP, 32))[:250]:
        image.get(0x01080000 + (i // 16) * 0x40000 + (i % 16) * 0x200, 0x90)
    for i in indices(image.get(GROUP_LIST_BITMAP, 32))[:250]:
        image.get(0x02980000 + i * 0x200, 0x120)
    for i in [n for n in indices(image.get(FM_BITMAP, 16)) if n < 100]:
        image.get(0x02480000 + i * 4, 4)
    for i in indices(image.get(ROAM_CHANNEL_BITMAP, 32))[:250]:
        image.get(0x01040000 + i * 0x20, 0x20)
    for i in indices(image.get(ROAM_ZONE_BITMAP, 16))[:64]:
        image.get(0x01043000 + i * 0x80, 0x80)
    # In the message flags, 0x00 marks a message that exists.
    for i, flag in enumerate(image.get(MESSAGE_FLAGS, 100)):
        if flag == 0:
            image.get(0x02140000 + (i // 8) * 0x40000 + (i % 8) * 0x100, 0x100)


# address: one byte. choices: {stored value: text}, or "zone", "zone_or_off",
# "roam_zone", "offset" or "channel_a"/"channel_b" for lists that depend on the codeplug.
# mask: for a switch that is one bit of the byte.
Setting = namedtuple("Setting", "tab key label address choices mask")


BASE = 0x02500000


def numbered(*names, first=0):
    return dict(enumerate(names, first))


def span(low, high, text=str, first=None):
    """Values low..high, or first.. if the stored value differs from the text."""
    start = low if first is None else first
    return {start + n: text(v) for n, v in enumerate(range(low, high + 1))}


OFF_ON = numbered("Off", "On")


NONE_RING = numbered("None", "Ring")


COLOURS = numbered("Orange", "Red", "Yellow", "Green", "Turquoise", "Blue",
                   "White")


SECONDS_OR_OFF = {0: "Off", **span(1, 30)}


HOLD_TIMES = {**span(1, 30, "{}s".format), 31: "30min", 32: "Infinite"}


BACKLIGHT = numbered("Always", "5s", "10s", "15s", "20s", "25s", "30s", "1m",
                     "2m", "3m", "4m", "5m", "15m", "30m", "45m", "60m")


REPEATER_SHIFT = numbered("Off", "Positive", "Negative")


TIME_ZONES = numbered(*("UTC" + z for z in (
    "-12:00 -11:00 -10:00 -09:00 -08:00 -07:00 -06:00 -05:00 -04:00 -03:30 "
    "-03:00 -02:00 -01:00 . +01:00 +02:00 +03:00 +03:30 +04:00 +04:30 +05:00 "
    "+05:30 +05:45 +06:00 +07:00 +08:00 +08:30 +09:00 +10:00 +11:00 +12:00 "
    "+13:00").replace(".", "").split(" ")))


# Which function a programmable key has. Some numbers are unused on this model.
KEY_FUNCTIONS = {
    0: "Off", 1: "Voltage", 2: "Power", 3: "Repeater", 4: "Reverse",
    5: "Digital Encryption", 6: "Call", 7: "Vox", 8: "V/M", 9: "Sub PTT",
    10: "Scan", 11: "FM", 12: "Alarm", 13: "Record Switch", 14: "Record",
    15: "SMS", 16: "Dial", 18: "Monitor", 19: "Main Channel Switch",
    **{19 + n: f"Hot Key {n}" for n in range(1, 7)},
    26: "Work Alone", 27: "Nuisance Delete", 28: "Digital Monitor",
    29: "Sub CH Switch", 30: "Priority Zone", 31: "VFO Scan",
    32: "MIC Sound Quality", 33: "LastCall Reply", 34: "Channel Type Switch",
    36: "Roaming", 38: "Max Volume", 39: "Slot Switch", 41: "Zone Select",
    42: "Timed Roaming Set", 44: "Mute timing", 45: "CTC/DCS Set",
    46: "TBST Send", 47: "BT Wireless", 48: "Gps", 49: "Ch.Name",
    50: "CDT Scan", 51: "APRS Send", 52: "DIM Shut", 53: "GPS Roaming",
    54: "WX Alarm", 55: "Sq Level", 56: "CH Setting",
    57: "Satellite Predicting",
}


TABS = []


SETTINGS = []


def tab(name, *entries):
    TABS.append(name)
    for label, offset, choices, *mask in entries:
        key = f"{name}: {label}"
        SETTINGS.append(Setting(name, key, label, BASE + offset, choices,
                                mask[0] if mask else None))


tab("Power-on",
    ("Power-on interface", 0x06,
     numbered("Default Interface", "Custom Char", "Custom Picture")),
    ("Power-on password", 0x07, OFF_ON),
    ("Default startup channel", 0xD7, OFF_ON),
    ("Startup zone A", 0xD8, "zone"),
    ("Startup channel A", 0xDA, "channel_a"),
    ("Startup zone B", 0xD9, "zone"),
    ("Startup channel B", 0xDB, "channel_b"),
    ("Startup reset", 0xEC, OFF_ON))


tab("Work mode",
    ("Display mode", 0x01, numbered("Channel", "Frequency")),
    ("VFO/MR (A)", 0x15, numbered("MEM", "VFO")),
    ("Memory zone (A)", 0x1F, "zone"),
    ("VFO/MR (B)", 0x16, numbered("MEM", "VFO")),
    ("Memory zone (B)", 0x20, "zone"),
    ("Main channel", 0x2C, numbered("A", "B")),
    ("Sub-channel mode", 0x2D, OFF_ON),
    ("Working mode", 0x34, numbered("Amateur", "Professional")))


tab("Display",
    ("Brightness", 0x26, span(1, 5, first=0)),
    ("Auto backlight duration", 0x27, BACKLIGHT),
    ("Backlight delay of TX [s]", 0xE1, SECONDS_OR_OFF),
    ("Receive backlight delay [s]", 0xE6, {0: "Always", **span(1, 30)}),
    ("Menu exit time [s]", 0x37, span(1, 12, lambda n: str(n * 5), first=0)),
    ("Time display", 0x51, OFF_ON),
    ("Last caller", 0x4D,
     numbered("Off", "Display ID", "Display Callsign", "Show Both")),
    ("Call display mode", 0xAF,
     numbered("Turn off Talker Alias", "Call Sign Based", "Name Based")),
    ("Call sign display color", 0xBC, COLOURS),
    ("Display channel number", 0xB8,
     numbered("Actual Channel Number", "Sequence Number In Zone")),
    ("Display current contact", 0xB9, OFF_ON),
    ("Standby char color", 0xC0,
     numbered("White", "Black", "Orange", "Red", "Yellow", "Green",
              "Turquoise", "Blue")),
    ("Standby background picture", 0xC1,
     numbered("Default", "Custom1", "Custom2")),
    ("Show last call on launch", 0xC2, OFF_ON),
    ("Separate display", 0xE2, OFF_ON),
    ("CH switching keeps last caller", 0xE3, OFF_ON),
    ("A channel name color", 0xE4, COLOURS),
    ("B channel name color", 0x1439, COLOURS),
    ("Zone name color A", 0x143D, COLOURS),
    ("Zone name color B", 0x143E, COLOURS),
    ("Display channel type", 0x1440, OFF_ON, 0x01),
    ("Display time slot", 0x1440, OFF_ON, 0x02),
    ("Display color code", 0x1440, OFF_ON, 0x04),
    ("Date display format", 0x1442, numbered("yyyy/m/d", "d/m/yyyy")),
    ("Night mode", 0x1474, OFF_ON),
    ("Night start hour", 0x4800, span(0, 23)),
    ("Night start minute", 0x4801, span(0, 59)),
    ("Night end hour", 0x4802, span(0, 23)),
    ("Night end minute", 0x4803, span(0, 59)))


tab("Alert tone",
    ("SMS alert", 0x29, NONE_RING),
    ("Call alert", 0x2F, NONE_RING),
    ("Digital call reset tone", 0x32, OFF_ON),
    ("Call tone", 0x31,
     numbered("Off", "Digital", "Analog", "Digital & Analog")),
    ("Key tone", 0x00, OFF_ON),
    ("Digital idle channel tone", 0x36,
     numbered("Off", "Type 1", "Type 2", "Type 3")),
    ("Startup sound", 0x39, OFF_ON),
    ("Key sound adjustable", 0xBB, {0: "Adjustable", **span(1, 15)}),
    ("Analog idle channel tone", 0x1441, OFF_ON))


tab("Volume/Audio",
    ("Maximum volume", 0x3B, {0: "Indoors", **span(1, 8)}),
    ("Maximum headphone volume", 0x52, {0: "Indoors", **span(1, 8)}),
    ("Digital mic gain", 0x0F, numbered("1", "2", "3", "4", "5", "Auto")),
    ("Enhanced sound quality", 0x57, OFF_ON),
    ("Analog mic gain", 0x1443, numbered("1", "2", "3", "4", "5", "Auto")),
    ("TX noise reduction", 0x1470, OFF_ON),
    ("RX noise reduction", 0x1471, OFF_ON),
    ("Dynamic range control (RX AGC)", 0x1472, OFF_ON))


tab("Key function",
    ("Key lock", 0x02, numbered("Manual", "Auto")),
    ("PF1 short key", 0x10, KEY_FUNCTIONS),
    ("PF2 short key", 0x11, KEY_FUNCTIONS),
    ("PF1 long key 1", 0x12, KEY_FUNCTIONS),
    ("PF2 long key 1", 0x13, KEY_FUNCTIONS),
    ("PF1 long key 2", 0x41, KEY_FUNCTIONS),
    ("PF2 long key 2", 0x42, KEY_FUNCTIONS),
    ("Long key 2 time [s]", 0x46, span(1, 5, first=0)),
    ("Knob lock", 0xBE, OFF_ON, 0x01),
    ("Keyboard lock", 0xBE, OFF_ON, 0x02),
    ("Side key lock", 0xBE, OFF_ON, 0x08),
    ("Forced lock key", 0xBE, OFF_ON, 0x10))


tab("Digital",
    ("Group call hold time", 0x19, HOLD_TIMES),
    ("Private call hold time", 0x1A, HOLD_TIMES),
    ("Manual dial group TG hold time", 0x1437, HOLD_TIMES),
    ("Manual dial private TG hold time", 0x1438, HOLD_TIMES),
    ("Voice header repetitions", 0x146E, span(2, 8)),
    ("TX preamble duration", 0x1C,
     span(0, 40, lambda n: f"{n * 60}ms")),
    ("Filter own ID in missed calls", 0x38, OFF_ON),
    ("Digital remote kill", 0x3C, OFF_ON),
    ("Digital monitor", 0x49,
     numbered("Off", "Single Slot", "Double Slot")),
    ("Digital monitor color code", 0x4A, numbered("Any", "Same")),
    ("Digital monitor ID", 0x4B, numbered("Any", "Same")),
    ("Monitor slot hold", 0x4C, OFF_ON),
    ("Remote monitor", 0x3E, OFF_ON),
    ("SMS format", 0xC3, numbered("M-SMS", "H-SMS", "DMR Standard")))


tab("Auto repeater",
    ("Auto repeater A", 0x48, REPEATER_SHIFT),
    ("Auto repeater B", 0xD4, REPEATER_SHIFT),
    ("Auto repeater 1 offset (UHF)", 0x68, "offset"),
    ("Auto repeater 1 offset (VHF)", 0x69, "offset"),
    ("Auto repeater 2 offset (UHF)", 0x1422, "offset"),
    ("Auto repeater 2 offset (VHF)", 0x1423, "offset"),
    ("Repeater check", 0xDD, OFF_ON),
    ("Repeater check interval [s]", 0xDE,
     span(1, 10, lambda n: str(n * 5), first=0)),
    ("Repeater check reconnections", 0xDF, span(3, 5, first=0)),
    ("Out of range alert", 0xE5, numbered("Off", "Bell", "Voice")),
    ("Out of range reminders", 0xEA, span(1, 10, first=0)),
    ("Auto roaming", 0xE7, OFF_ON),
    ("Roaming zone", 0xDC, "roam_zone"),
    ("Roaming start condition", 0xE0,
     numbered("Fixed time", "Out Of Range")),
    ("Auto roaming interval [min]", 0xBA, span(1, 256, first=0)),
    ("Roaming effect wait time [s]", 0xBF, {0: "None", **span(1, 30)}))


tab("Record",
    ("Record function", 0x22, OFF_ON),
    ("Record delay", 0xAE, span(0, 25, lambda n: f"{n / 5:.1f}s")))


tab("Vox",
    ("VOX level", 0x0C, numbered("Off", "1", "2", "3")),
    ("VOX delay", 0x0D, span(0, 25, lambda n: f"{n / 10 + 0.5:.1f}s")),
    ("VOX detection", 0x33,
     numbered("Built-in Microphone", "External Microphone", "Both")))


tab("STE",
    ("STE type of CTCSS", 0x17,
     numbered("Off", "Silent", "120 Degree", "180 Degree", "240 Degree")),
    ("STE when no signal", 0x18, numbered("Off", "55.2Hz", "259.2Hz")),
    ("STE time", 0x1436, span(1, 100, lambda n: f"{n * 10}ms")),
    ("DCS STE", 0x146F, numbered("134.4Hz", "55.2Hz")))


tab("FM",
    ("FM VFO/MEM", 0x1E, numbered("MEM", "VFO")),
    ("FM monitor", 0x2B, OFF_ON))


tab("Power save",
    ("Auto shutdown", 0x03, numbered("Off", "10m", "30m", "60m", "120m")),
    ("Power save", 0x0B, numbered("Off", "1:1", "2:1")),
    ("Auto shutdown type", 0x143F,
     numbered("Affected by calls", "Not affected by calls")))


tab("GPS",
    ("Time zone", 0x30, TIME_ZONES))


tab("VFO scan",
    ("VFO scan type", 0x0E, numbered("TO", "CO", "SE")))


tab("Satellite",
    ("Satellite location", 0x1477,
     numbered("GPS", *[f"Fixed-{n}" for n in range(1, 9)])),
    ("Satellite TX power", 0x1478, numbered("Low", "Mid", "High", "Turbo")),
    ("Satellite analog squelch", 0x1479, span(0, 5)),
    ("Satellite AOS limit", 0x147A, span(0, 30)))


tab("Other",
    ("Send own code with address book", 0xD5, OFF_ON),
    ("Transmit time-out (TOT)", 0x04,
     {0: "Off", **span(1, 8, lambda n: f"{n * 30}s")}),
    ("TOT predict", 0x143B, OFF_ON),
    ("TX power AGC", 0x143C, OFF_ON),
    ("Frequency step", 0x08,
     numbered("2.5K", "5K", "6.25K", "8.33K", "10K", "12.5K", "20K", "25K",
              "30K", "50K")),
    ("Squelch level (A)", 0x09, {0: "Off", **span(1, 5)}),
    ("Squelch level (B)", 0x0A, {0: "Off", **span(1, 5)}),
    ("TBST", 0x2E, numbered("1000Hz", "1450Hz", "1750Hz", "2100Hz")),
    ("Analog call hold time [s]", 0x50, span(0, 30)),
    ("Call channel is maintained", 0x6E, OFF_ON),
    ("Priority zone A", 0x6F, "zone_or_off"),
    ("Priority zone B", 0x70, "zone_or_off"),
    ("Mute timing [min]", 0xE9, span(1, 256, first=0)),
    ("Encryption type", 0x143A, numbered("Common", "Extended")))


CTCSS = [float(t) for t in """
62.5 67.0 69.3 71.9 74.4 77.0 79.7 82.5 85.4 88.5 91.5 94.8 97.4 100.0 103.5
107.2 110.9 114.8 118.8 123.0 127.3 131.8 136.5 141.3 146.2 151.4 156.7 159.8
162.2 165.5 167.9 171.3 173.8 177.3 179.9 183.5 186.2 189.9 192.8 196.6 199.5
203.5 206.5 210.7 218.1 225.7 229.1 233.6 241.8 250.3 254.1""".split()]


# DCS codes are stored as their octal value; inverted codes add 512.
DCS_CODES = """023 025 026 031 032 036 043 047 051 053 054 065 071 072 073 074
114 115 116 122 125 131 132 134 143 145 152 155 156 162 165 172 174 205 212 223
225 226 243 244 245 246 251 252 255 261 263 265 266 271 274 306 311 315 325 331
332 343 346 351 356 364 365 371 411 412 413 423 431 432 445 446 452 454 455 462
464 465 466 503 506 516 523 526 532 546 565 606 612 624 627 631 632 654 662 664
703 712 723 731 732 734 743 754""".split()


TONES = (["Off"] + [f"{t:.1f}" for t in CTCSS]
         + [f"D{c}{p}" for p in "NI" for c in DCS_CODES])


def read_tone(kind, ctcss, dcs):
    if kind == 1 and ctcss < len(CTCSS):
        return f"{CTCSS[ctcss]:.1f}"
    if kind == 2:
        code = int.from_bytes(dcs, "little")
        return f"D{code % 512:03o}{'I' if code >= 512 else 'N'}"
    return "Off"


# Further channel options, edited in the channel dialog: (key, label, byte,
# mask, choices). The bytes and bits were found with the vendor CPS. Lists of
# names ("scan_list", "group_list") depend on the codeplug.
ON_OFF = ["Off", "On"]


EXTRA = [
    # one field, named differently by the vendor for analog / digital channels
    ("busy_lock", "Busy lock / TX permit", 0x1A, 0x03,
     ["Off / Always", "Repeater / Channel free",
      "Busy / Different color code", "Same color code"]),
    ("squelch", "Squelch mode", 0x19, 0x70, ["Carrier", "CTCSS/DCS"]),
    ("radio_id", "Radio ID", 0x18, 0xFF, "radio_id"),
    ("scan_list", "Scan list", 0x1B, 0xFF, "scan_list"),
    ("group_list", "Receive group list", 0x1C, 0xFF, "group_list"),
    ("dmr_mode", "DMR mode", 0x21, 0x0C,
     ["Repeater", "DCDM/Double Slot", "DCDM/TS split", "DMO/Simplex"]),
    ("scramble", "Scramble", 0x3E, 0x0F,
     "Off 3.5K 3.39K 3.3K 3.29K 3.2K 3.1K 3.0K 2.9K 2.8K 2.7K 2.6K 2.5K "
     "4.095K 3.458K Custom".split()),
    ("encryption", "Digital encryption key", 0x3A, 0xFF,
     ["Off"] + [str(n) for n in range(1, 33)]),
    ("ptt_prohibit", "PTT prohibit", 0x09, 0x20, ON_OFF),
    ("talk_around", "Talk around (simplex)", 0x09, 0x80, ON_OFF),
    ("reverse", "Reverse", 0x09, 0x10, ON_OFF),
    ("compander", "Compander", 0x34, 0x40, ON_OFF),
    ("call_confirm", "Call confirmation", 0x09, 0x40, ON_OFF),
    ("sms_confirm", "SMS confirmation", 0x21, 0x02, ON_OFF),
    ("sms_forbid", "SMS forbid", 0x3B, 0x04, ON_OFF),
    ("talker_alias", "Send talker alias", 0x3B, 0x10, ON_OFF),
    ("slot_suit", "Slot suit", 0x21, 0x10, ON_OFF),
    ("work_alone", "Work alone", 0x21, 0x80, ON_OFF),
    ("ranging", "Ranging", 0x34, 0x01, ON_OFF),
    ("no_roaming", "Exclude from roaming", 0x34, 0x04, ON_OFF),
    ("no_data_ack", "Data ACK disable", 0x34, 0x08, ON_OFF),
    ("auto_scan", "Auto scan", 0x34, 0x10, ON_OFF),
    ("idle_tx", "Idle TX", 0x34, 0x20, ON_OFF),
    ("crc_ignore", "DMR CRC ignore", 0x34, 0x80, ON_OFF),
]


# What the vendor CPS greys out: these matter only on digital or only on analog
# channels (the mixed modes use both)
DIGITAL_ONLY = {"contact", "rx_cc", "tx_cc", "slot", "radio_id", "group_list",
                "dmr_mode", "encryption", "call_confirm", "sms_confirm",
                "sms_forbid", "talker_alias", "slot_suit", "ranging",
                "idle_tx", "crc_ignore"}


ANALOG_ONLY = {"bandwidth", "decode", "encode", "squelch", "scramble",
               "reverse", "compander"}


def extra_choices(image, choices):
    """{stored value: text} for one of the further channel options."""
    if isinstance(choices, list):
        return dict(enumerate(choices))
    if choices == "radio_id":
        return {i: f"{i + 1}: {radio_id(image, i)[0]}"
                for i in radio_id_numbers(image)}
    found = {255: "None"}
    if choices == "scan_list":
        for n in scanlist_numbers(image):
            name = text(image.get(scanlist_address(n) + 0x0F, 16))
            found[n] = f"{n + 1}: {name}"
    else:
        for n in indices(image.get(GROUP_LIST_BITMAP, 32))[:250]:
            name = text(image.get(GROUP_LISTS + n * 0x200 + 0x100, 16))
            found[n] = f"{n + 1}: {name}"
    return found


def extra_values(image, record):
    values = {}
    for key, _, at, mask, choices in EXTRA:
        stored = (record[at] & mask) >> ((mask & -mask).bit_length() - 1)
        values[key] = extra_choices(image, choices).get(stored, f"({stored})")
    return values


def channel(image, i):
    """Return the editable fields of channel index i, as strings."""
    r = image.get(channel_address(i), 0x40)
    extra = image.get(channel_address(i) + 0x2000, 0x40)
    rx, offset = bcd(r[0:4]), bcd(r[4:8])
    shift = r[8] >> 6
    tx = rx + offset if shift == 1 else rx - offset if shift == 2 else rx
    return {
        "name": text(r[0x23:0x33]),
        "rx_mhz": f"{rx / 100000:.5f}",
        "tx_mhz": f"{tx / 100000:.5f}",
        "mode": MODES[r[8] & 3],
        "power": POWERS[r[8] >> 2 & 3],
        "bandwidth": "25K" if r[8] & 0x10 else "12.5K",
        "decode": read_tone(r[9] & 3, r[11], r[14:16]),
        "encode": read_tone(r[9] >> 2 & 3, r[10], r[12:14]),
        "rx_cc": str(r[0x20]),
        "tx_cc": str(extra[3]),
        "slot": str((r[0x21] & 1) + 1),
        "contact": contact_label(image, int.from_bytes(r[0x14:0x18], "little")),
        **extra_values(image, r),
    }


def to_bcd(number):
    return bytes.fromhex(f"{number:08d}")


def put(image, address, data):
    for n, byte in enumerate(data):
        a = address + n
        image.get(a, 1)  # make sure the block is present
        block = bytearray(image.blocks[a & ~15])
        block[a & 15] = byte
        image.blocks[a & ~15] = bytes(block)


def channel_numbers(image):
    return indices(image.get(CHANNEL_BITMAP, 500))[:4000]


def zone_numbers(image):
    return indices(image.get(ZONE_BITMAP, 32))[:250]


def scanlist_numbers(image):
    return indices(image.get(SCANLIST_BITMAP, 32))[:250]


def set_bit(image, bitmap, i, value):
    byte = image.get(bitmap + i // 8, 1)[0]
    byte = byte | 1 << i % 8 if value else byte & ~(1 << i % 8)
    put(image, bitmap + i // 8, bytes([byte]))


def new_block(image, address, data):
    """Store whole 16-byte blocks, which need not be in the image yet."""
    for n in range(0, len(data), 16):
        image.blocks[address + n] = bytes(data[n:n + 16])


def scanlist_address(i):
    return 0x01080000 + (i // 16) * 0x40000 + (i % 16) * 0x200


def member_list(image, address, count):
    raw = image.get(address, count * 2)
    values = [int.from_bytes(raw[n:n + 2], "little")
              for n in range(0, count * 2, 2)]
    return [v for v in values if v != 0xFFFF]


def put_members(image, address, count, members):
    put(image, address, b"".join(m.to_bytes(2, "little") for m in members)
        .ljust(count * 2, b"\xff"))


def zone(image, z):
    name = text(image.get(zone_name_address(z), 16))
    return name, member_list(image, zone_members_address(z), 250)


CONTACT_LIST = 0x02600000  # the slots in use, 4 bytes each


CONTACT_IDS = 0x04800000   # (DMR ID and type) -> slot, sorted


GROUP_LISTS = 0x02980000


# The VFOs are stored like channels, as numbers 4000 (A) and 4001 (B)
VFO_NUMBERS = (4000, 4001)


VFOS = tuple(map(channel_address, VFO_NUMBERS))


KINDS = ["Private", "Group", "All"]


def contact_numbers(image):
    return indices(image.get(CONTACT_BITMAP, 0x500), inverted=True)[:10000]


def contact(image, i):
    """(name, DMR ID, call type) of the contact in slot i."""
    r = image.get(contact_address(i), 100)
    return text(r[1:17]), bcd(r[0x23:0x27]), KINDS[min(r[0], 2)]


def contact_label(image, i):
    if i not in contact_numbers(image):
        return "None"
    return f"{i + 1}: {contact(image, i)[0]}"


def contact_choices(image):
    return [contact_label(image, i) for i in contact_numbers(image)]


ZONE_SELECTED = (0x02500100, 0x02500300)


BOOT_LINES = (0x02500600, 0x02500610)  # power-on text, 16 bytes each


def own_id_address(image):
    used = indices(image.get(RADIO_ID_BITMAP, 32))[:250]
    if not used:
        raise ValueError("The codeplug has no radio ID")
    return radio_id_address(used[0])


def settings(image):
    """The settings this editor knows, as strings. `call` and `dmr_id` are the
    radio's own entry in the radio ID list."""
    r = image.get(own_id_address(image), 0x20)
    line1, line2 = (text(image.get(a, 16)) for a in BOOT_LINES)
    return {"call": text(r[5:21]), "dmr_id": str(bcd(r[0:4])),
            "line1": line1, "line2": line2}


def set_settings(image, new):
    """Apply the settings that differ; all other bytes stay as they were."""
    old = settings(image)
    base = own_id_address(image)
    if new["call"] != old["call"]:
        name = new["call"].encode("ascii")
        if not 0 < len(name) <= 16:
            raise ValueError("Call sign must be 1 to 16 ASCII characters")
        put(image, base + 5, name.ljust(16, b"\0"))
    if new["dmr_id"] != old["dmr_id"]:
        value = new["dmr_id"].strip()
        number = int(value) if value.isdecimal() else 0
        if not 0 < number <= 16777215:
            raise ValueError("The DMR ID must be 1 to 16777215")
        put(image, base, to_bcd(number))
    for key, address in zip(("line1", "line2"), BOOT_LINES):
        if new[key] != old[key]:
            line = new[key].encode("ascii")
            if len(line) > 14:
                raise ValueError("Power-on lines can be at most 14 characters")
            put(image, address, line.ljust(16, b"\0"))


TONE_GROUPS = [("call", "Call tone", 0x02500072),
               ("idle", "Idle channel tone", 0x02500086),
               ("reset", "Call reset tone", 0x0250009A),
               ("alert_left", "Alert tone 1, left", 0x02501446),
               ("alert_right", "Alert tone 1, right", 0x0250145A)]


def tones(image, address):
    """[(Hz, ms), ...] of one group, as text."""
    raw = image.get(address, 20)
    value = [int.from_bytes(raw[n:n + 2], "little") for n in range(0, 20, 2)]
    return [(str(hz), str(ms * 10)) for hz, ms in zip(value[:5], value[5:])]


def set_tones(image, address, new):
    """Apply the values that differ; the limits are the vendor CPS's."""
    old = tones(image, address)
    for n, (before, after) in enumerate(zip(old, new)):
        for part, (was, text_) in enumerate(zip(before, after)):
            if text_ == was:
                continue
            value = int(text_) if text_.strip().isdecimal() else -1
            if part == 0:
                if not (value == 0 or 300 <= value <= 3000):
                    raise ValueError("A tone frequency is 0 or 300 to 3000 Hz")
            elif not (0 <= value <= 200 and value % 10 == 0):
                raise ValueError("A tone length is 0 to 200 ms, in steps of 10")
            put(image, address + part * 10 + n * 2,
                (value // 10 if part else value).to_bytes(2, "little"))


OFFSET_TABLE = 0x024C2000  # repeater offsets, 4 bytes each, in units of 10 Hz


def offsets(image):
    raw = image.get(OFFSET_TABLE, 250 * 4)
    values = [int.from_bytes(raw[n:n + 4], "little")
              for n in range(0, len(raw), 4)]
    return {i: f"{v / 100000:.5f} MHz" for i, v in enumerate(values)
            if 0 < v < 0xFFFFFFFF}


def setting_choices(image, s):
    """{stored value: text} for one setting of this codeplug."""
    if isinstance(s.choices, dict):
        return s.choices
    if s.choices == "offset":
        return {255: "Off", **offsets(image)}
    if s.choices == "roam_zone":
        return {z: f"{z + 1}: {roam_zone(image, z)[0]}"
                for z in roam_zone_numbers(image)}
    if s.choices in ("zone", "zone_or_off"):
        found = {z: f"{z + 1}: {zone(image, z)[0]}" for z in zone_numbers(image)}
        return {255: "Off", **found} if s.choices == "zone_or_off" else found
    # A startup channel is a position in the startup zone.
    z = image.get(BASE + (0xD8 if s.choices == "channel_a" else 0xD9), 1)[0]
    members = zone(image, z)[1] if z in zone_numbers(image) else []
    return {255: "VFO", **{n: f"{m + 1}: {channel(image, m)['name']}"
                           for n, m in enumerate(members[:255])}}


def setting_value(image, s):
    value = image.get(s.address, 1)[0]
    if s.mask:
        value = 1 if value & s.mask else 0
    return setting_choices(image, s).get(value, f"({value})")


def set_setting(image, s, text):
    if text == setting_value(image, s):
        return
    found = [v for v, t in setting_choices(image, s).items() if t == text]
    if not found:
        raise ValueError(f"{s.key}: {text!r} is not a valid choice")
    value = found[0]
    if s.mask:
        old = image.get(s.address, 1)[0]
        value = old | s.mask if value else old & ~s.mask
    put(image, s.address, bytes([value]))


PRIORITY = [("priority1", "Priority channel 1", 2),
            ("priority2", "Priority channel 2", 4)]


def radio_id_numbers(image):
    return indices(image.get(RADIO_ID_BITMAP, 32))[:250]


def radio_id(image, i):
    r = image.get(radio_id_address(i), 0x20)
    return text(r[5:21]), str(bcd(r[0:4]))


def roam_zone_numbers(image):
    return indices(image.get(ROAM_ZONE_BITMAP, 16))[:64]


def roam_zone(image, z):
    r = image.get(0x01043000 + z * 0x80, 0x50)
    members = list(r[:64])
    return text(r[64:80]), members[:members.index(0xFF)
                                   if 0xFF in members else 64]


def messages(image):
    return [i for i, flag in enumerate(image.get(MESSAGE_FLAGS, 100))
            if flag == 0]


def check_shape(image):
    """Refuse codeplugs whose write layout has not been compared with the CPS."""
    if messages(image) != list(range(len(messages(image)))):
        raise ValueError("Writing is not supported for a codeplug with gaps "
                         "between its messages. Use the vendor CPS.")


def write_set(image):
    """Block addresses the vendor CPS writes for this codeplug.

    `image` must hold exactly what read_everything() read.
    """
    blocks = set(image.blocks)
    count = len(messages(image))
    blocks -= set(range(0x01640000 + count * 16, 0x01640640, 16))
    for i in messages(image):
        at = 0x02140000 + (i // 8) * 0x40000 + (i % 8) * 0x100
        blocks -= set(range(at + 0xD0, at + 0x100, 16))
    blocks -= {0x026404F0, 0x02FA0020}
    blocks |= {0x01640870, 0x024C2420}
    table = (len(contact_numbers(image)) + 1) * 8
    blocks |= set(range(CONTACT_IDS, CONTACT_IDS + table, 16))
    blocks |= set(range(0x02600010, 0x02609C40, 16))
    return sorted(blocks)


def keep_selection(before, after):
    """A zone's selected A and B channel are stored as positions in the zone.
    When zones or their channels change or move, keep the same channel
    selected if possible."""
    def members(image, z):
        """Index and what identifies it, of each channel of a zone."""
        out = []
        for i in member_list(image, zone_members_address(z), 250):
            c = channel(image, i)
            out.append((i, (c["name"], c["rx_mhz"], c["tx_mhz"], c["mode"])))
        return out

    def named(image):
        return {zone(image, z)[0]: z for z in zone_numbers(image)}

    was = named(before)
    for name, z in named(after).items():
        y = was.get(name, z if z in zone_numbers(before) else None)
        new = members(after, z)
        old = [] if y is None else members(before, y)
        if y == z and old == new:
            continue
        for table in ZONE_SELECTED:
            position = 0
            if y is not None:
                position = int.from_bytes(before.get(table + y * 2, 2),
                                          "little")
            found = 0
            if position < len(old):
                index, identity = old[position]
                found = next((k for k, m in enumerate(new)
                              if m[1] == identity), None)
                if found is None:  # renamed or retuned: go by its number
                    found = next((k for k, m in enumerate(new)
                                  if m[0] == index), 0)
            put(after, table + z * 2, found.to_bytes(2, "little"))


def read_set(image):
    """The part of `image` that a read of a radio holding it would return."""
    class Trace(Image):
        def get(self, address, length):
            out = image.get(address, length)
            for a in range(address & ~15, address + length, 16):
                self.blocks[a] = image.blocks[a]
            return out

    trace = Trace()
    read_everything(trace)
    return Image(blocks=trace.blocks)
