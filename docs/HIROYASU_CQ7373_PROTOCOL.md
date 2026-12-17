# Hiroyasu CQ-7373 programming protocol

Status: **static analysis only.** Nothing here has been checked against a
radio, a replay, or a capture of the OEM software. The desktop driver
`drivers/newchirp_hiroyasu_cq7373.py` and the Web Programmer profile
`hiroyasu-cq-7373` implement it as an experimental read and write.

The CQ-7373 is a 50 W VHF/UHF mobile with a detachable front panel, 1000
channels and 108-615 MHz receive. Seller listings say it is programmed over a
USB-C cable connected to the DATA port on the back of the radio body.
Hiroyasu sells one USB-C cable for the IC-980Pro and the CQ-7373, but the two
radios do **not** share a protocol: the IC-980Pro uses the Abbree SF-8118
software (USB HID, product `ASER-471`, docs/ABBREE_AR8118_PROTOCOL.md), and
the CQ-7373 software below has no HID code at all.

## Evidence

| Artifact | SHA-256 | Notes |
|---|---|---|
| `hiroyasu-cq-7373-eng-cps-setup-v1.00.zip` | `ba9d319a589bd15e0084a4bad85edeb6ce3949699406771b87269856b0d46b2b` | Downloaded 2026-12-17 from simonthewizard.com (radio-mods site; linked from its "Mods I" page). No download on a Hiroyasu website was found. Archived in ~/Downloads. |
| `HIROYASU CQ-7373 Eng CPS Setup v1.00.exe` | `2761a3ad71bd05c64761010f3b77919f9d7fa24ff56b3b3e7406ffe3b66a4754` | Zip self-extracting installer (2024-12-11). Unpacked with 7-Zip only; never run. |
| `CPS.exe` (payload `4`) | `d2fb5fae21c78b9bc88324397a596988a76d605873ce3a493ceb7f8598338da2` | 32-bit MFC application, 2024-10-17. Decompiled with Ghidra 12.2 headless; spot-checked with `objdump`. |
| `HIROYASU CQ-7373.ini` (payload `3`) | `303a8baad6417a85f2ecf487a7c60e43afd054b73ce873a20d72fb59cf3f0926` | `_config.ini`: `RadioType=HIROYASU CQ-7373`, `CommType=1`, `CommPort=1`, `[modelU]` 300-616 MHz, `[modelV]` 108-300 MHz. |
| English language file (payload `2`) | `f968a96af644f18bae04673ca3013b870435fd5e8ac1be223db488497ce523e1` | Column and option names (`DCH_GRID_COL`, `TXPOWER`, `WN`, `PTTID`). |
| Chinese language file (payload `1`) | `8f4a9940c8bb615ba0f97b27bb708948bbe19f9c3ef78c6ac01e4e1b14dac5f1` | |

Addresses below are virtual addresses in `CPS.exe` (image base 0x400000).
The same CPS also contains an "Update" (firmware) path; NewChirp does not
implement it.

## Transport: USB device opened by VID/PID, most likely USB CDC

- `0x42E780` calls `SetupDiGetClassDevsA` with
  `{A5DCBF10-6530-11D2-901F-00C04FB951ED}` (GUID_DEVINTERFACE_USB_DEVICE,
  stored at 0x5AB33C) and opens the first interface whose path starts with
  `\\?\usb#vid_0483&pid_5770` (0x5AB34C), with `CreateFileA(...,
  GENERIC_READ|GENERIC_WRITE, share 3, OPEN_EXISTING, FILE_FLAG_OVERLAPPED)`.
- `0x42EF30` writes with overlapped `WriteFile` (waits 500 ms for
  completion). `0x42EFF0` calls `ClearCommError` and then loops overlapped
  `ReadFile` calls until the requested byte count arrives or the timeout
  passes (each `ReadFile` waits up to 2000 ms).
- There is no `SetCommState`, baud rate, DTR or RTS call anywhere in the
  program, and no `hid.dll` import or HID GUID. The `CommType`/`CommPort`
  keys in the ini file are leftovers from the CPS framework.

`ReadFile`/`WriteFile` on a USB device interface only work when the
function driver implements them; with no driver in the package, the likely
one is Windows' built-in `usbser.sys` for a USB CDC-ACM device. NewChirp
therefore treats the radio as a virtual serial port (macOS
`/dev/cu.usbmodem*`, Linux `/dev/ttyACM*`, Windows `COMn`), leaves DTR and
RTS low as the CPS does, and ignores the baud rate. **This is an inference.**
If the radio shows no serial port when connected, the owner's USB device
listing (VID 0483, PID 5770, its interface class) is the next evidence
needed.

## Protocol contract

No programming-mode handshake, no checksum. Each request is one write.

| Action | Host bytes | Response | Length / completion | Failure handling (CPS) | Evidence |
|---|---|---|---|---|---|
| Read block | `52 FF 00 <addr lo> <addr hi> 20` | binary, `<echo 6 bytes> + 32 data bytes` | read until 0x26 bytes or 2000 ms; fewer than 0x26 = failure | reply[1], reply[2], reply[3] must equal the request's; reply[0] and reply[4..5] are not checked. Any failure closes the device and ends the session (state 0x0C), no retry | `0x42ED60` |
| Write block | `57 FF 00 <addr lo> <addr hi> 20` + 32 bytes (0x26 total) | `06` | read 1 byte, 500 ms | anything but `06` ends the session (state 0x0E), no retry | `0x42EE70` |
| End (after write) | `00 FF FF 00 00 00` | none awaited | | sent only after the last write block; 100 ms later the device is closed | `0x42E910`, `0x414FB5` |

Session (`0x414AE0`, worker thread; mode 0 = read, 1 = write):

1. Open the device (`0x42E780`). Failure: "port connection" error.
2. Read block `0x0340`. Bytes 0-7 are the read password, 8-15 the write
   password (ASCII, `%s`). Byte `0x18` = `A5` means a write password is set;
   byte `0x19` = `A5` means a read password is set. When the relevant flag is
   set the CPS asks for the password and compares it in the PC
   (`_mbscmp`); `588999` is accepted as a master password. The radio is never
   sent a password, so the lock is enforced only by the CPS. NewChirp refuses
   a locked radio rather than bypass the lock.
3. For address `0x0300` to `0xBFFF` in 32-byte steps, skipping
   `0x1F00`-`0x2FFF` (the loop jumps to `0x3000`), read or write the block.
   That is 1376 blocks. Read data is stored at the same offset in a 0xC000
   image.
4. Write only: send the end frame.

The CPS writes back every block it reads, including the password block and
all settings, from its in-memory image.

## Memory map

The CPS document keeps the image at object offset 0xD8; record accessors use
`(index + 0x182) * 0x20` for channel index 0-999 (`0x3040 + index * 0x20`),
with indices 1000-1003 at `0x3000`, `0x3020` (VFO A/B) and `0xAD40`,
`0xAD60`.

| Range | Contents |
|---|---|
| 0x0300-0x033F | Radio settings (not decoded) |
| 0x0340-0x035F | Passwords and lock flags (above) |
| 0x0360-0x1EFF | Settings, keys, signalling lists (not decoded) |
| 0x3000 / 0x3020 | VFO A / VFO B records |
| 0x3040-0xAD3F | Channels 1-1000, 32 bytes each |
| 0xAD40 / 0xAD60 | Two more channel-format records (not decoded) |
| 0xAD80-0xBFFF | Not decoded; kept as read |

Channel record (offsets in the record):

| Bytes | Field | Encoding | Evidence |
|---|---|---|---|
| 0-3 | RX frequency | little-endian BCD, 10 Hz units (`%x%x.%x%02x%02x`). Empty when byte 3 >= 0x9A or bytes 2-3 are 0; the CPS clears it to `FF FF FF FF`. New values are rounded to 6.25 or 2.5 kHz. | `0x41D6C0`, `0x41D810` |
| 4-7 | TX frequency | same | `0x41E070` (arg 0 -> +4) |
| 8-9 | RX tone (grid "Rx QT/DQT") | little-endian 16 bits. High byte < 0x80: CTCSS BCD in 0.1 Hz (`%x%x.%x`). 0x80-0xBF: DCS normal, 0xC0-0xFF: DCS inverted, low nibble of the high byte and the low byte are the three octal digits (`D%x%02xN/I`). High byte 00 or FF, or `FF FF`: none. | `0x41E230`, `0x41E3C0` |
| 10-11 | TX tone (grid "Tx QT/DQT") | same | same |
| 12 | flags | bits 0-1 power (0 Low, 1 Middle, 2 High); bits 2-3 channel spacing (0 12.5 kHz, 1 20 kHz, 2 25 kHz; 3 is shown as 25 kHz); bits 4-5 PTT-ID (Off/BOT/EOT/Both); bit 6 busy lockout | `0x41E760`, `0x4427E0`, `0x41E920`, `0x41EA90` |
| 13 | flags | bit 7 TX prohibited (greys out TX frequency, TX tone and power); bits 0-1, 5, 6 unknown | `0x41EDC0` |
| 14 | flags | bit 6 scan skip; bits 3-5 and 7 unknown | `0x41EF00` |
| 15-20 | unknown | kept as read | |
| 21-30 | name | 10 bytes, NUL padded; all `FF` when cleared; first byte 00 or FF = no name | `0x41D240`, `0x41D340` |
| 31 | unknown | kept | |

New-channel defaults (`0x41CA20`): spacing 25 kHz, power High, PTT-ID off,
busy lockout off, bytes 13-15 bits cleared as listed above.

## Frequency limits

The CPS accepts 108-300 MHz (`[modelV]`) and 300-616 MHz (`[modelU]`), with
the same values built in (`0x41B2F0`). It does not limit transmit
frequencies; the radio decides where it may transmit. AM for airband is not
a channel field in this CPS.

## Unresolved

- Whether the radio enumerates as USB CDC (inferred, see Transport).
- Settings at 0x0300-0x1EFF and 0xAD80-0xBFFF are not decoded; NewChirp
  writes them back unchanged.
- Power in watts for Low/Middle/High (the driver shows 10/25/50 W as
  nominal labels only).
- Unknown bits in bytes 13-15 and 31 (likely talkaround, scrambler,
  compander, squelch mode and signalling options from the channel dialog).

## Validation

- Offline: `test/hiroyasu_cq7373_driver_test.py` (simulated radio built
  from this document) and the website's
  `scripts/test-hiroyasu-cq7373-web.mjs`.
- Physical read: none.
- Physical write and read-back: none.
