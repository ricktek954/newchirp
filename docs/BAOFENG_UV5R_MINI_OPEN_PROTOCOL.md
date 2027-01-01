# Baofeng UV-5R Mini with Open UV-5R Mini firmware

Profile: `drivers/newchirp_uv5r_mini_open.py`, driver ID
`Baofeng_UV-5R_Mini_Open_FW`, shown as "Baofeng UV-5R Mini (Open FW)".
Web Programmer profile `baofeng-uv-5r-mini-open-fw`.

## Evidence

Built from static reading. Core read and write were then confirmed on a
physical UV-5R Mini on this firmware on 2026-12-24 (cable, macOS): read,
channel and zone write, read-back and power cycle.

- Project: github.com/MegaTheLEGEND/Open-UV5R-Mini (MIT with the Commons
  Clause and a credit condition). Release v1.0.26, published 2026-12-17,
  built at `963775362930e43c36f070701e8ef6d66576660b`; NRF radios
  (`5RMINI NRF`, stock V0.27, hardware V1.7). NRFB (V0.04/V0.05) builds
  exist. No firmware binaries were downloaded.
- Files read on `main` (2026-12-24): `src/app/program.c`,
  `src/store/zones.h`, `src/store/zones.c`, `src/store/channels.h`,
  `src/store/channels.c`, `tests/chirp_host.py`, `docs/ROADMAP.md`,
  `docs/UPDATE-MODE.md`, `LICENSE.md`. `src/driver/extflash_map.h`
  (`EXTFLASH_ZONES_LO/HI`) was not read; the 0xC000-0xCFFF zone range
  comes from the `program.c` and `zones.h` comments and the host test.
- The project's own host test drives CHIRP's unchanged `UV5RMini` class
  against `program.c` compiled for the PC. It has not been run on a radio
  by the project either.

## Transport

Cable (or the firmware's BT CHIRP Bluetooth bridge), 115200 8N1.

| Step | Host sends | Radio replies |
| --- | --- | --- |
| Hello | `PROGRAMCOLORPROU` (matched in a sliding 16-byte window) | `06` |
| F | `46` | 16 bytes from external flash 0xF230 ("as stock") |
| M | `4D` | 15 bytes: `5RMINI  +L` then 5 bytes from 0xF251 |
| SEND | `SEND!` + 20 bytes (CHIRP's `UV17_SEND`) | `06` |
| Read | `52 hi lo len`, len <= 0x80 | `52 hi lo len` + len scrambled bytes |
| Write | `57 hi lo len` + len scrambled bytes | `06`, or `15` when refused |
| End | `45` | none; also ends after 3000 ms idle |

The `M` reply is the identification this profile relies on. `program.c`:
"Stock's first 6 bytes come from RAM 0x198C0+295 (not traced); ours name
the radio instead." The profile stops before the first block when the
reply does not start with `5RMINI  +L`.

That text is not proof. On 2027-01-01 a stock NRF V0.27 (hardware V1.7)
radio answered `M` with `5RMINI  +L00000`. Stock firmware did not answer
`R` between `M` and `SEND!`, while `program.c` answers it at any time, so
the profile now requires an answer to one `R` there. It then sends WaveX's
11-byte info request (`58`, eight `00`, `D8 25`): every byte is unknown to
`program.c` and dropped, and a WaveX radio is sent to its own profile.
Only NRF V0.27 stock firmware has been checked; NRFB stock is not known.

Scramble: XOR with `C`, `O`, ` `, `7` by byte index within the block; a
byte is left as is when the key byte is a space or the data byte is 0x00,
0xFF, the key byte or its inverse. This is CHIRP's UV-17Pro symbol index 1
(`CO 7`), so the stock encryption is used unchanged. A write longer than
0x80 bytes gets no reply.

## Memory map (radio addresses)

| Range | Read | Write | Content |
| --- | --- | --- | --- |
| 0x0000-0x7FDF | yes | yes, in place | 999 channels x 32 bytes, stock layout |
| 0x8000-0x803F | yes | yes | VFO A and B |
| 0x9000-0x903F | yes | yes | settings (stock raw block) |
| 0x9040-0x9043 | yes | no | `T`, TX lock mode, region, 0 (not read by NewChirp) |
| 0xA000-0xAFFF | yes | yes, in place | DTMF/ANI; NewChirp uses 0xA000-0xA1BF like stock |
| 0xC000-0xCFFF | yes | yes, in place | zone table (MMZ1) |
| other | 0xFF fill | refused (`15`) | |

Channels and 0xA000 are written through a 4 KB sector buffer; a sector is
erased only when a byte in it changed. A write that starts exactly at
0xC000 empties the whole zone sector first.

Channel record (stock): 0-3 RX lbcd (10 Hz), 4-7 TX lbcd or `FF FF FF FF`
for receive only, 8-9 / 10-11 RX/TX tone, 12 signal code, 13 PTT-ID, 14
power, 15 narrow/scan flags, 16-19 firmware's own (stock and CHIRP keep
them), 20-31 name (12 ASCII). Empty when byte 0 is 0xFF.

## Zone table (MMZ1 version 1, MM9PDY's Codeplug Studio layout)

| Offset | Size | Content |
| --- | --- | --- |
| 0x000 | 64 | `MMZ1`, 1, count 0-24, 0, 0 (not checked), u16 LE 999, zeros, CRC at 62-63 (LE) |
| 0x200 | 16 x 24 | name (12 printable ASCII, zero padded, not empty), u16 member count, 0, 0 |
| 0x400 | 128 x 24 | bitmap: bit `n & 7` of byte `n >> 3` is channel n (0-based); channel 999's bit and bytes 125-127 must be 0 |

CRC-16/XMODEM (init 0, poly 0x1021) over header bytes 0-61, then the
counted zones' 16-byte name entries, then their bitmaps. A table that
fails any check is ignored by the firmware (no zones), and NewChirp shows
it the same way. `MMZS`/`MMZO` blocks that may follow are not read by the
firmware; NewChirp keeps every byte of the sector it does not rebuild.

## NewChirp policy

- Image: the stock UV-5R Mini image (0x8240 bytes) followed by the zone
  sector, 0x9240 bytes in all. A stock UV-5R Mini image opened with this
  profile gets an erased (no zones) sector.
- Read: stock UV-5R Mini block walk with the CPS-style re-request (up to
  six requests a block), then 0xC000-0xCFFF in 0x40-byte blocks; each
  reply header must match the request.
- Write: same addresses in order, the zone sector last from 0xC000, so
  the sector is rewritten whole with the bytes that were read. The zone
  table is rebuilt only when a zone name or membership is edited; zones
  are kept without gaps up to the last one with a member or a non-default
  name. A `15` reply stops the upload; the message notes that builds
  without `SETTINGS_ENABLE_SAVE` refuse every write.
- Every read and write ends with `E`. The firmware only leaves a session
  on `E` or after 3000 ms of silence, and inside a session it parses a new
  hello as commands (in `PROGRAMCOLORPROU` that is two reads, `R 41 4D 43`
  and `R 50 52 4F`; a `P` frame that starts `PRO` is dropped), so a write
  started straight after a read got no ACK on hardware. If the hello still
  goes unanswered, the driver waits 3.5 s and tries once more.
- Never sends `P`/`Q` (power-on picture), never touches 0x9040, 0x9044,
  the names window 0xD000-0xEFFF or the update mode.
- Zones appear as 24 banks; one channel may be in several zones.

## Not covered

- The optional 16-character channel names (`CHANNEL_NAMES16` builds,
  off by default).
- Firmware settings that differ from stock in the 0x9000 block: the stock
  UV-5R Mini settings page is shown as is.
