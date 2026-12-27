# Abbree AR-8118 programming protocol

Status: **read and channel write confirmed on a radio.**

- 2026-11-29 (mailbox UID 1123): the radio enumerates as HID product
  `ASER-471` and answers "PROGR81\xff" with "S" (it beeps), then stays
  silent when sent `02`.
- 2026-12-01 (mailbox UID 1184): full read of a GMRS AR-8118 through the
  Web Programmer (37 channels, GMRS plan correct).
- 2026-12-17: write path, settings range and the Hiroyasu IC-980Pro CPS
  recovered statically (below). The desktop driver
  `drivers/newchirp_abbree_ar8118.py` and the HID transport
  `scripts/newchirp_usb_hid.py` implement both.
- 2026-12-23 (mailbox UIDs 1655 and 1688): Web Programmer channel write read
  back identical and survived a power cycle.
- 2026-12-27 (forum post, Ubuntu desktop app): reads and writes work, but a
  write right after a read failed on the first request with `[Errno 71]
  Protocol error` until the radio was power-cycled. NewChirp now reopens the
  interface and repeats that request only.

The AR-8118 is a 25 W VHF/UHF mobile. A third-party manual (PA0SNY, mailbox
UID 1050) says it is functionally the same as the Hiroyasu IC-980 Pro, the
"Mobile TM8118" and the KSUN 5200D, and that it is programmed over a USB-C
data cable with Abbree's SF-8118 software.

## Evidence

Both packages were downloaded from abbree.com/pages/abbree on 2026-11-27.
Copies are archived in ~/Downloads.

| Package | SHA-256 | Contents |
|---|---|---|
| `8118_136-174M_400-470M.rar` ("UV Dual Band AR-8118") | `9f94cedfce439bc820c4cf7574844bb6ece154de15fe06e35d4e8b67d14ffd68` | Two copies of `8118.exe` and `_config.ini`. **The outer `8118.exe` (SHA-256 `8db617348fdc0cca396074952b640a575e3316f63645c8979cff51e85975f62e`) is infected with the Synaptics/XRed worm** (xred.mooo.com, Synaptics.rar, EXEVSNX). The inner folder's `8118.exe` and both `._cache_8118.exe` files are the clean original (SHA-256 `48f29ab2c4bd02d50d8e6756d341e2cb11a13ce2311ea87ba1d35fdc23958cc3`). |
| `GMRS AR-8118 Programming Software.rar` ("GMRS AR-8118") | `2b9e552a9fe2c8df303b0cd15cf2816eedc9b9891c70006c879df9763e8c5dcd` | Inno Setup 5.5.0 installer `SF-8118.exe` (SHA-256 `26e194f3fbd93a1300b90cd62d7d4f8eab959490683ed1f4e1bce437087970e6`), which unpacks to `app/SF-8118.exe` (SHA-256 `e4ff298ff75334d4d8f200153c1795419859b4b51b88c805a1ea35db2a0e024f`) and `app/_config.ini` (`31a1b719734bfa431ed22607c92e61d5f33426f66b12dd39eb6a9608a24f7773`). No infection markers. |
| `Hiroyasu_IC-980Pro_Official_Version.zip` (Hiroyasu IC-980Pro CPS, dated 2024-04-20) | `1bb3a8d7c95a98e8b2e599c27b6fa1a52247a09ce2452e1c27375a2884944f85` | Downloaded 2026-12-17 from the link Hiroyasu's Facebook support group publishes (vriezenet.nl/downloads/; the owner's notes, mailbox UID 1148). No download on a Hiroyasu website was found. Inno Setup 5.5.0 installer `Hiroyasu IC-980Pro.exe` (`447cd8d76084646a29945617bb15398b59119f548602f1a79fd4db453890aeed`), which unpacks to `app/Hiroyasu IC-980Pro.exe` (`4a19c91b56c9ad51bc5f544ee26712f54b2dd0a255f0a908091b10619f81b754`) and `app/_config.ini` (`f1a45175dae3fd02097321063112b1f553e0e85c18332d29217020ec36d6e054`). Not run; archived in ~/Downloads. |

All three programs are Borland C++ Builder applications with the same protocol
constants. The clean dual-band `8118.exe` was decompiled with Ghidra 12.2
headless. Published method names come from the VCL method table (for
example `ProgramStartClick` 0x41BE60, `Agr_HidWrite` 0x41BF54,
`Timer_RxTimer` 0x41FB78, `Read` 0x41DDB0, `Write` 0x41DBFC).

## Transport: USB HID, not serial

The CPS still links a serial component (YbCommDevice and VictorComm32), but
all traffic goes through `Agr_HidWrite`, which calls JVCL
`TJvHidDevice.WriteFile`. Replies arrive in the `OnDeviceData` handler
(`ShowRead` 0x41FAE4), which appends each input report to a receive buffer.

- **Finding the device:** `HidCtlEnumerate` (0x420428) picks the HID
  device whose product string is `ASER-471` and whose manufacturer string is
  `ASER _HID`. The CPS doesn't check VID or PID; it only shows them in its
  device list. The VID/PID is still unknown.
- **Output report size:** taken from `GetCaps` (OutputReportByteLength).
  The CPS fills it as `00` (report ID 0) followed by up to 0x40 payload
  bytes, zero padded.
- **Payloads over 0x40 bytes:** split into 0x3D-byte pieces, each sent as
  `00 4D <count> <index> <61 bytes>`. Channel and settings frames are at
  most 30 bytes, so normal reads and writes never use this.
- **Timeouts:** each step re-arms a 5000 ms timer (`Timer_TimeOut`). The
  connection request is retried 3 times before the CPS gives up.

## Session

| Step | CPS sends | Radio must answer |
|---|---|---|
| 1. Program request | `50 52 4F 47 52 38 31 FF` ("PROGR81\xff") | first byte `53` ("S") |
| 2. ID/password block | `52 C0 00 10`, `52 C0 10 10` | each `57 C0 xx 10` + 16 data bytes |
| 3. Reads or writes | see below | see below |
| 4. End | `45` ("E") | nothing |

**No identity step.** `Timer_RxTimer` (0x41FB78) has states for `02` ->
"P3207" (constant at 0x519CC8, state 1) and `06` -> `06` (0x519CD1, state 2),
but state 0 moves straight to state 3 (ID block) once the first reply byte
equals "S" (0x519CC5), or to state 4 for modes 0x0B/0x0C. Nothing sets
state 1, so read and write sessions never send `02` or `06`. The first
NewChirp Web Programmer profile sent them and the radio fell silent after
"S" (2026-11-29, UID 1123); the profile now goes straight to the ID block.
Replies are appended to one receive buffer (`ShowRead` 0x41FAE4) and each
state waits for its byte count (state 3: more than 0x13 bytes).

Other magic strings in the same table are used by other modes and must not
be sent by NewChirp: `PROCODE\xff` (mode 0x0B, "DL") and `SROAPP\x01\xff`
(mode 0x0C, MCU firmware update).

**Password:** byte 0 of the 0xC000 block is the password length; `00` or
`FF` means no password. Otherwise the CPS decodes the block and asks the
user for the password (`Agr_PasswordError`). NewChirp should refuse a radio
with a password rather than try to bypass it.

**Read frame:** `52 hi lo len` ("R"). The reply is `57 hi lo len` + `len`
data bytes ("W"). The CPS checks only that the first reply byte is `57`, so
NewChirp should also check the address and length.

**Write frame:** `57 hi lo len` + data. The radio must answer `06`.

## Read and write order (CPS)

Read (`Read` 0x41DDB0 in 8118.exe):

1. 0x0000-0x001F in 0x10-byte blocks: the channel-used bitmap.
2. 0xA000-0xA05F in 0x10-byte blocks: VFO A at 0xA000, VFO B at 0xA030.
3. 0xB000 onward in 0x10-byte blocks: settings, including band limits at
   0xB048-0xB057. The dual-band 8118.exe loops while address < 0xB0AA
   (11 blocks, to 0xB0AF). The GMRS SF-8118 (`Read` 0x41E0B8) and the
   Hiroyasu IC-980Pro (`Read` 0x41E3E0) loop while address < 0xB0B6
   (12 blocks, to 0xB0BF): they add a 10-character power-on text at 0xB0AB
   (used when 0xB0B5 = 1, instead of the 8-character text at 0xB006) and a
   setting at 0xB0AA. The owner's GMRS radio holds "WELCO..." at 0xB0AB
   (UID 1184), so it has the newer layout. NewChirp reads 12 blocks.
4. Only the channels marked used in the bitmap, each a 0x1A-byte read.

Write (`Write` 0x41DBFC in 8118.exe; 0x41DF04 SF-8118; 0x41E22C IC-980Pro).
Before the first frame the CPS rebuilds its whole 64 KB buffer from the
edited fields (`FUN_0041c6f8`: zero fill, bitmap, every used channel, VFOs,
settings, a write time stamp), then runs the same session as a read:

1. "PROGR81\xff" -> "S", then `R C000`/`R C010` (the ID and password block;
   `Timer_RxTimer` state 3 runs in every mode). A password stops the
   session unless the user enters it.
2. State 4 sends the frames one at a time. Each frame is
   `57 hi lo len` + `len` data bytes in one output report
   (`FUN_0041f9d0`); it sets the expected reply length to 1 and waits for
   one byte `06` (the byte at 0x519CD2). Anything else, or 5000 ms of
   silence, ends the session with an error. There is no retry, no checksum
   and no delay between frames beyond the 3 ms poll timer.
3. Order: every used channel 1-240 (0x1A bytes each, ascending), then the
   bitmap 0x0000-0x001F, 0xA000-0xA05F, then 0xB000 to the read limit above,
   and 0xC000-0xC00F only when the user changed the password
   (`DAT_0057a9a3`). Unused channels are never written: the bitmap alone
   hides them.
4. `45` ("E", 0x519CD5), Sleep(10), done. The radio sends nothing back.

The time stamp at 0xB000-0xB005 is year (big endian), month, day, hour and
minute of the write (the owner's radio holds `07 EA 08 03 12 0A`).

NewChirp follows this exactly, with three deliberate differences:

- Settings bytes the CPS does not map are written back as read, instead of
  the CPS's zero fill (for example 0xB0AA-0xB0AF when the older 8118.exe
  writes a newer radio).
- The 0xB0B0 block is written only when it was read (an image saved by the
  Web Programmer, which reads only 11 settings blocks, has it as 0xFF).
- 0xC000 is never written, and a radio with a password is refused.

**Channel address** for channel n (1-240):
`0x1000 + (n // 31) * 0x1000 + (n % 31) * 0x1A`.
`FUN_0041b490` treats channels 241 and 242 as used, but the read and write
loops stop at 240, so neither is ever transferred. The real radio's bitmap
also has bits 248-255 set (UID 1184); NewChirp keeps every bit above 240 as
read.

**Bitmap:** channel n is used when `bitmap[n >> 3] & (1 << (n & 7))` is set.

## Channel record (0x1A bytes)

| Offset | Field |
|---|---|
| 0-3 | RX frequency, u32 little-endian, Hz |
| 4-7 | TX frequency, u32 little-endian, Hz |
| 8-9 | RX tone word, u16 little-endian |
| 10-11 | TX tone word, u16 little-endian |
| 12 | bits 0-2: squelch/signalling mode (raw; values 0-4 seen in the CPS); bits 3-4: busy lock |
| 13 | bit 0: unknown toggle; bit 1: compander; bits 2-3: encryption; bit 4: 1 = wide, 0 = narrow; bit 5: 1 = high power, 0 = low; bit 7: 1 = scan add |
| 14 | bits 0-3: scrambler (0 = off) |
| 15 | bits 4-5: RX tone type; bits 6-7: TX tone type |
| 16-25 | Name, 10 bytes, zero padded (`FUN_00410960` clears the 10 bytes before copying the edited text) |

**Frequency entry:** the CPS rounds to 5 kHz when the value divides evenly,
otherwise to 6.25 kHz. It clamps to the radio's band limits:

- VHF: from the u32 at 0xB048 to the u32 at 0xB04C.
- UHF: from the u32 at 0xB050 to the u32 at 0xB054.

The dual-band package name says 136-174 / 400-470 MHz. Another routine
clamps to 134-520 MHz.

**Tone type** (2 bits):

- 0: off. The radio's own channels hold `0000` here (UID 1184); NewChirp
  writes `0000`.
- 1: CTCSS; the word is Hz × 10. The CPS accepts 30.0-259.9.
- 2: DCS normal; the word is `0x2800 +` the three-digit octal code.
- 3: DCS inverted; same encoding as normal.

**Channel encoding in the CPS pack routine** (`FUN_0041c6f8`, identical in
all three programs): bytes 0-3 and 4-7 from the RX/TX frequency fields,
8-9 RX tone word, 10-11 TX tone word, 12-14 copied from the channel's three
flag bytes, 15 = TX type << 6 | RX type << 4 | the low nibble kept. A TX
frequency of 0 is a receive-only channel (GMRS 8-14 and the NOAA channels
on the owner's radio).

## Hiroyasu IC-980Pro

The IC-980Pro CPS is the same program as Abbree's GMRS SF-8118 under
another title:

- Same HID identity (product `ASER-471`, manufacturer `ASER _HID`) and the
  same handshake and command bytes (`PROGR81`, `P3207`, `PROCODE`,
  `SROAPP`, `R`/`W`/`E`/`06`). The CPS cannot tell the two radios apart and
  neither can NewChirp.
- `Read`, `Write`, `Timer_RxTimer`, `ShowRead`, `ProgramStartClick` and
  `Agr_HidWrite` decompile to the same code once addresses are normalised.
- The channel pack/unpack routines are identical. The settings pack
  differs in one byte: the IC-980Pro CPS also maps 0xB088. NewChirp keeps
  that byte as read, so the round trip is the same.
- Its `_config.ini` adds only `AgrOption=0`; it has no [Band] section.

So NewChirp lists the IC-980Pro as an alias of the AR-8118 driver with the
same experimental read/write policy. A write confirmed on either radio
exercises the same code path; the alias still needs its own read report
before anyone calls it hardware-tested.

## Radio settings map

Recovered 2026-12-27 from the pack routines (`FUN_0041c984` in SF-8118.exe,
`FUN_0041cc94` in the IC-980Pro CPS, `FUN_0041c6f8` in the clean dual-band
8118.exe) and the control handlers. The three packers store every setting at
the same address. Only two things differ: the IC-980Pro CPS also maps 0xB088
(1750 Hz tone hold, Off or 1-5 s), and the dual-band program has no 0xB0AA,
0xB0AB or 0xB0B5.

| Address | Setting | Stored value |
|---|---|---|
| B006, 8 bytes; B0AB, 10 bytes | Power-on message | CPS writes both from one text and sets B0B5 = 1; zero padded |
| B038, 8 bytes; B08C, 20 bytes | Power-on message 2 | both from one text |
| B040, 8 bytes | User / call sign | zero padded |
| B00E u16 | Transmit time-out | seconds: 0, 30-270 in steps of 30 |
| B010 | Time-out warning | seconds, 0-10 |
| B011 | Scan resume | 0 time, 1 carrier, 2 seek |
| B012 u16 | Priority scan channel | 0 off, 1-240 |
| B014 | Backlight | seconds 5/10/15/20, FF always on |
| B015 | Key lock | 0 manual, 1 auto |
| B016 u16 | Automatic power off | minutes: 0, 10, 30, 60-720 in steps of 60 |
| B018 | Key beep | 0/1 |
| B01B | Squelch | 0-9 |
| B01C | VOX | 0 off, 1-9 |
| B01D u16 | VOX delay | ms: 300, 500, 1000, 1500, 2000, 3000 |
| B01F | Show channel names | 0/1 |
| B021 | A/B switch | 0 auto, 1 on, 2 off |
| B025 | Lock in channel mode | 0/1; CPS also sets both VFO modes to 1 and needs a channel |
| B026 | "Menu" | 0/1; the CPS default is 1 |
| B030 | Language | 0 Chinese, 1 English |
| B086 | Roger beep | 0-3 |
| B0A4 u16 | Home channel | 1-240 |
| B0A6 | Single frequency display | 0/1 |
| B0A7 | Microphone | 0 in hand, 1 radio body |
| B0A8 | Microphone noise reduction | 0/1 |
| B0A9 | Double watch | 0/1 |
| B0AA | Power-on mode | 0 off, 1 on, 2 auto (only when B0B5 = 1) |

VFO A is at A000 and VFO B at A030: +0D flags (bit 5 power, bit 4 wide, bit 1
compander), +1E mode (0 frequency, 1 channel, 2 channel and frequency), +1F
u32 step in Hz (2500, 5000, 6250, 10000, 12500, 20000, 25000, 30000, 50000).

The CPS text boxes refuse the characters 0x21-0x29 and 0x7B-0x7E.

NewChirp edits only these fields. It does not offer the controls the CPS
hides (colours, battery saver ratio, FM radio, alarm mode, clock, DTMF/ANI,
key assignments), the band limits at B048-B057, or 0xB088, because the
AR-8118 and the IC-980Pro cannot be told apart. VFO frequency, tones, offset,
busy lock, encryption and scrambler are also left as read. A stored value the
CPS never writes is shown as "Radio value N" and kept.

## Third-party file-format cross-check

On 2026-11-28 the AR-8118 owner (mailbox UID 1086) pointed to a public
converter for the CPS's saved `.Ysf` files
(github.com/rulerofoz/CHIRP---Hiroyasu-IC-980-PRO-KSUN-5200D-ABBREE-AR-8118,
a fork of lu7cgj's IC-980 Pro converter). Its decoder was read as text, not
run. It works on the CPS file (240 records of 76 bytes from offset 1440),
not on radio memory, but its field rules agree with the static analysis
above:

- frequencies are u32 little-endian Hz;
- tone words are CTCSS Hz × 10, or DCS `0x2800 +` the octal code (D023 =
  10259 = 0x2813), with a type of 1 (CTCSS), 2 (DCS normal) or 3 (DCS
  inverted);
- the flags byte (radio record byte 13) has bit 5 high power, bit 4 wide,
  bit 7 scan add and bit 1 compander. It calls bits 2-3 "Special DCS"
  where this document says encryption;
- the byte before it (record byte 12) uses bit 3 and bit 4 for busy lock
  (it labels them "DQT" and "CAT"); the scrambler is the byte after it;
- names are 10 ASCII bytes.

This is community file-format evidence, not radio evidence.

## Still to confirm on a radio

- A write, read back after a power cycle (the first desktop write).
- The desktop HID transport on Windows, macOS and Linux (the confirmed read
  used the browser's WebHID). Linux needs read/write access to the radio's
  `/dev/hidraw*` node.
- The USB VID/PID and the HID report sizes (the CPS and NewChirp use the
  sizes the operating system reports; 64 bytes if it reports none).
- The meaning of byte 12 bits 0-2 and byte 13 bit 0, and whether byte 13
  bits 2-3 are encryption or "Special DCS". NewChirp keeps them as read.
- Every edited setting below: the map is static CPS evidence, checked only
  against the values in the owner's saved images (mailbox UID 1655). No
  settings write has been tried on a radio.
- A read from an IC-980Pro.
