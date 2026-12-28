# Baofeng UV-32 with WaveX 9 firmware

`drivers/newchirp_uv32_wavex.py` (`Baofeng_UV-32_WaveX`, shown as
"Baofeng UV-32 (WaveX)") programs the channel list of a UV-32 that runs
WaveX, the free GPL-3.0 replacement firmware from wavexradio.com. It is a
memory programmer only. It never installs or updates firmware.

WaveX does not answer Baofeng's `PROGRAMCOLORPROU` handshake. Instead it
prints a status line on the cable about once a second (`#st m=0 f=00dda248
rssi=...`, `src/main.c` main loop), which is what mailbox UIDs 1481, 1498
and 1507 showed. The stock UV-32 handshake error now names this profile
when it sees `#st `.

## Evidence

All of it is static reading of the project's own source. Nothing was
executed, and no capture from a real radio exists yet.

| Item | Origin | SHA-256 |
| --- | --- | --- |
| `src/main.c` (WaveX 9.0 release source) | github.com/uv32-wavex/wavex-uv32 at `678ec87f` (9.0 source commit `047fd2f`; later commits only change the pager build) | `7b61388070691d193400f272c14f50ad44cc9f31ba6da9266055599d313f488f` |
| `src/chans.h` (`Chan` record) | same | `f8030320b6a07cf7af02f603ed606d9ea63c73bec14a025ddfeb1b37c26a9ffe` |
| `docs/HARDWARE.md` | same | `f381e314acd94b4c9c89ca6682b4b8379edb9cd2d473e00407c72ce6c1a1da74` |
| `docs/BLUETOOTH.md` | same | `cc665f12ce5963406faeeef6db811ddcfae3939bcf9b14d59121f455d78778d4` |
| `firmware/wavex-uv32-9.0.bin` (not analysed beyond strings) | same | `70d8f96955522fc78226e72eff444682b2d0d9102a1599a7993815beb809cc5f` |
| Web programmer link layer `assets/radio.js` | wavexradio.com, fetched 2026-12-17 | `3577498ba16f98d6537d6cbbfd8285f3ff278517b372e875ae743cc57ac10f83` |
| Channel editor `assets/channels.js` | same | `29d92e838e142541594afe79ddab24c594af857b9c2cd0b80eae49b0a7e305cf` |
| My radio page `assets/myradio.js` | same | `8546ed3901bed317e76b2fde54017665f20cc8d1dd859191916bc6380d77c0ff` |

Archive of the clone and the web files:
`~/Downloads/wavex-uv32-678ec87f-with-web-programmer.tar.gz`
(`d9be9d7a52350595c980b64f660e68a3c7fbe208c1ea14a7cdcfa630d5d6cec1`).

Call paths traced:

- UI to serial: channels.js `chSend` → radio.js `session` → `connect`
  (knock, `H`, `V`) → `link.vacant` → `link.write(CHX)` → `link.write(ZON)`
  → `finish` (`Q`). myradio.js `myChan` reads the list back the same way.
- Serial to decoder: main.c main loop `poll()` counts `FF` bytes →
  `lk_run(2)` parses frames → `xw_erase` / `xw_page` (read back and
  compare) → `restart()` after `Q` if anything changed → `chx_init()` reads
  the head and builds the channel keys → `chp()`/`CH(i)` serve records to
  `cur_tone`, `cur_dcs`, `rx_tone`, `rx_dcs`, `dcs_pol`, `ch_mp`.

## Transport

- Programming cable (CH340, Kenwood two-pin), 115200 8N1, no flow control.
- Opening: a run of at least 24 `FF` bytes opens the link when the radio is
  on its home screen, not transmitting and without a Bluetooth phone link.
  NewChirp sends 2048 `FF` and then `H`, as radio.js does, up to 12 times
  with a 1.2 s wait for the first answer byte. The link closes by itself
  after about 4 s if no frame follows the knock, and on Back.
  TOOLS > Website link opens it by hand.
- Frame: `5A A5`, command letter, 3-byte address, 2-byte length, data (at
  most 256 bytes), CRC-16/XMODEM (poly 0x1021, init 0) over command..data.
  Address, length and CRC are big-endian.
- Answer: `06` and the reply, or `15` and a reason: `C` bad CRC, `A`
  address not allowed, `T` chip timeout, `V` read-back differs, `F`
  unknown command.

| Cmd | Data | Answer (after `06`) | NewChirp timeout |
| --- | --- | --- | --- |
| `H` hello | none | chip id (3 bytes) and status byte | 1.2 s |
| `V` version | none | 7 bytes: major, minor, caps (bit 0 read, bit 1 Studio), channel count (u16 LE), 2 spare. 9.0 sends `09 00 03 nn nn 00 00`; 8.5 sends `08 05 ..`; 8.4 answers `15 F` | 0.6 s |
| `R` read | count, u16 BE, 1..256 | the bytes, then their CRC-16 (BE). Chip `000000-1FFFFF`, program `801000-81FFFF` | 0.8 s, 0.5 s between bytes |
| `E` erase | none | 4 KB sector; only `180000-1FFFFF`, sector-aligned | 2.5 s |
| `W` write | up to 256 bytes inside one 256-byte page | radio programs, reads back and compares; only `180000-1FFFFF` | 1.2 s |
| `T` theme | 1 byte | **never sent** (writes processor-flash settings) | |
| `Q` finish | none | radio leaves the link; restarts if `E`/`W`/`T` ran | 0.6 s |

Retries follow radio.js: a frame is resent up to three times on silence,
a damaged answer or `15 C`; a read is retried up to four times on a CRC
mismatch. Every retried command is idempotent (a read, an erase of the
same sector, or the same bytes into the same NOR page, which the radio
compares). `15 A/T/V/F` stop the transfer. `Q` is always sent on the way
out, also after an error.

Never sent by NewChirp: the update loader's `AA 42 00 00 00 83 F4 EF`
(restarts into the loader), the Bluetooth text commands (`U` firmware
update, `L`, `K`, `F`, `T`, `N`), and `T` theme. The driver refuses any
erase or write outside `1F0000-1F6D6F` (list) and `1F8000-1F8FFF` (zones).

## Memory chip areas

| Address | Content | NewChirp |
| --- | --- | --- |
| below `0x170000` | Factory settings, calibration, fonts, voice, picture | Never touched (radio refuses too) |
| `0x170000` | Heard log | Not read |
| `0x180000-0x1EDFFF` | Picture, Studio, satellites, repeaters | Not read or written |
| `0x1EE000` / `0x1EF000` | Spare sector and `JRNL` note for on-radio edits | Journal read before upload; upload refused if a note is present |
| `0x1F0000` | Channel list: `CHXB`, count (u32 LE, 1..1000), 8 spare, then 28-byte records | Read and written |
| `0x1F8000` | Zone names: `WXZN`, 15 x 12 bytes | Read; written only when changed |

When `0x1F0000` holds no valid `CHXB` head, the radio uses the list built
into the program: `CHTB`, count (u32 LE, up to 128), 128 records, found
4-byte aligned in `0x801000-0x81EFFF`. NewChirp reads the program in 256-byte
pieces until the table is complete (myradio.js does the same) and marks the
image "Built-in list". An upload then creates a `CHXB` list, as editing a
channel on the radio does (`ch_edit`).

## Channel record (28 bytes, little-endian, `Chan` in chans.h)

| Offset | Field | Meaning |
| --- | --- | --- |
| 0 | u32 `f` | receive frequency, 10 Hz units; 0 or `FFFFFFFF` = empty place |
| 4 | s32 `shift` | transmit = f + shift (10 Hz units) |
| 8 | u16 `num` | channel number; NewChirp writes the memory number |
| 10 | u16 `dcs` | bits 0-8: DCS code as its octal digits (023 = `0x13`); bits 9-14: receive CTCSS index (1-50) |
| 12 | u8 `tone` | transmit CTCSS index 1-50 into the 50 standard tones, 0 none |
| 13 | u8 `flags` | 1 skip, 2 listen only (no TX), 4 sends its DCS code, 8 the channel says what it receives (9.0), 16 ... on its DCS code (else the CTCSS in bits 9-14), 32 DCS sent inverted, 64 DCS received inverted (9.0c) |
| 14 | char[12] | name, NUL-terminated (website: 11 characters, ASCII, `;` excluded) |
| 26 | u8 `zone` | bits 0-3: zone 1-15, 0 none |
| 27 | u8 `mp` | bits 0-1 power (0 radio setting, 1 Low, 2 Mid, 3 High); bits 2-4 mode (0 Auto, 1 FM, 2 NFM, 3 AM, 4 USB) |

Tone rules from main.c: transmit DCS is the code when flag 8 is clear and
the code is non-zero, or when flags 8 and 4 are both set; otherwise the
`tone` byte. With flag 8 the receive side is the DCS code (flag 16), the
CTCSS index in bits 9-14, or nothing. Without flag 8 the radio's
Settings > CTCSS > Ch squelch decides whether the channel listens for the
code it sends. One DCS code per channel: DTCS->DTCS with two different
codes is rejected.

CHIRP mapping (same as channels.js `fromRows`/`chipImage`): Tone, TSQL,
DTCS and every Cross mode set flag 8; an empty tone mode leaves it clear.
The per-channel extra "Receive tone from: Radio (Ch squelch)" keeps a
channel without flag 8 (how older lists and the built-in list store Tone
and DTCS). DTCS polarity letters map to flags 32 (send) and 64 (receive).
Split is stored as a shift. Unknown flag bits (128) and the top bits of
`zone` and `mp` are kept. Frequencies are limited to 100-600 MHz, as the
channel editor does.

## Upload order (radio.js `link.write`)

1. `H`, `V` (9.0 only), chip id must report a 2-32 MB chip.
2. Read `JRNL` (refuse if present), the `CHXB` head (refuse unless blank or
   `CHXB`), the zone block.
3. Erase `ceil((16 + count x 28) / 4096)` sectors from `0x1F0000`, write
   every page except the first 16 bytes, then the 16-byte head last.
   A transfer cut short leaves no valid head: the radio uses its built-in
   list until the next upload.
4. If the zone names changed: erase `0x1F8000`, write bytes 16-183, then
   the head.
5. `Q`: the radio restarts and reads the new list.

## Version policy

WaveX 9.0, 9.2, 9.3 and 9.4 are accepted, for reading and writing. The
source tags v9.2, v9.3 and v9.4 (`0463390`) were compared with v9.0 on
2026-12-28: the `Chan` record, its flags, `CHX_BASE`, `CHX_MAX`, `ZON_BASE`,
`JRN_SEC` and the `H`/`V`/`R`/`E`/`W`/`Q` handling are unchanged. 9.2 uses a
second spare sector (`0x1ED000`) and a longer `JRNL` note with the same
first word, so the pending-note check still works. 9.4 adds `P` (progress
on the radio's screen, capability bit 2) and an optional data byte on `Q`;
NewChirp sends neither. 9.1 was never released on its own. 8.4
(no `V`, no read-back) and 8.5 (no receive tones or polarity bits) are
refused with a message to update, and any later version is refused until
its source is checked. The NewChirp image stores the version and refuses
images from versions it does not accept.

## NewChirp image (0x6E50 bytes)

`0x0000` `WAVEXUV32\0`, major, minor, caps, list source (1 chip, 0
built-in); `0x0010` chip id; `0x0020` the `CHXB` head; `0x0030` 1000
records; `0x6D90` the zone block (184 bytes).

## Validation

Offline only: `test/uv32_wavex_driver_test.py` models the radio side of
`lk_run` byte for byte (knock, CRC, allowed areas, NOR programming,
read-back). No physical radio has been read or written with this profile.
