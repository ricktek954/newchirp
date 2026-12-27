# Baofeng DM-32UV with OpenDMR firmware

`drivers/newchirp_dm32_opendmr.py` (`Baofeng_DM-32UV_OpenDMR`, shown as
"Baofeng DM-32UV (OpenDMR)") programs the channels and zones of a DM-32 that
runs OpenDMR, the replacement firmware from github.com/va3bpf/OpenDMR. It is a
memory programmer only. It never installs or updates firmware.

OpenDMR answers Baofeng's `PSEARCH` with a single `-`, which the stock DM-32UV
profile reports as no response. That error now names this profile.

## Evidence

Static reading of OpenDMR 0.13.1 (commit `c1a03b8`, released 2026-12-26) and
its web CPS 0.15.1, plus offline tests against a fake radio written from that
source. OpenDMR's code was not compiled or run. No capture from, and no test
on, a physical radio exists yet.

| Item | Origin | SHA-256 |
| --- | --- | --- |
| `OpenDMR-0.13.1.zip` (release package) | GitHub release; matches its SHA256SUMS | `30c776ef41451770bdabeca73d4fcea44facc7527351cbcdf8626596c9030e15` |
| `opendmr-cps.html` (CPS 0.15.1) | same; matches its SHA256SUMS | `4132f09381063430e734144e31b64ccc0a748f1cad555d7214d27e268cef62b6` |
| Source archive | GitHub, tag of 0.13.1 | `26bd5a4672fea31e17174f77dc0256073100b6b4016a4c6001b9bbcd532b573e` |
| `src/services/cable_link.c` (cable protocol) | source archive of 0.13.1 | `6816b410b08526bf267caf14bb392e73255ca5acfa5d5bdb2026614e60307c3a` |
| `src/services/codeplug.c` (codeplug) | source archive of 0.13.1 | `6c2124f1857d5e8cea94e13348d4bea825b1f3383e25d965cf00ff592a9f20e2` |
| `src/services/codeplug.h` (record layout) | source archive of 0.13.1 | `d7f569206fd012eaa66a5a4499115a7f6a92d66a773c72e19a27e4c887f0832f` |
| `docs/cli.md` (command line) | source archive of 0.13.1 | `62fbe2931c76467cbca86510e165b31717f42c5ee44139de7ac835bd344a68da` |

Licence: OpenDMR's source is under a BSD-style licence that also forbids
commercial use without the author's written permission. The driver is an
independent implementation. It uses addresses, field meanings and message
formats; no code, text or data file was copied. Do not paste OpenDMR code here.

## Transport

- Programming cable, 115200 8N1. The radio is switched on normally. Hotspot
  must be Off and GPS must not be set to NMEA, because both use the cable. A
  radio locked with a PIN answers nothing.
- Numbers in messages are big-endian. The radio drops an unfinished request
  after 200 ms. `-` means refused or not understood.

| Request | Answer | Use |
| --- | --- | --- |
| `R` 09, address u32 0, length u16 0 | `R`, length u16, data | radio info: structure version (3), radio type (11 = DM-32), git revision, build time |
| `R` 01, address u32, length u16 | `R`, length u16, data | read flash |
| `D` `t`, length u16, `version` | `D` `t`, length u16, text with `proto=` | tells OpenDMR from OpenGD77 |
| `D` `K`, address u32 | `D` `K`, CRC-32 u32 | checksum of a 4 KB sector |
| `X` 01, sector u24 | `X` 01 | load a sector into the radio's buffer |
| `X` 02, address u32, length u16, bytes | `X` 02 | change bytes in the buffer |
| `X` 03 | `X` 03 | save the buffer |
| `C` 05 | `-` | close the transfer screen |
| `C` 06 01 | `-` | restart, so the radio loads the new channels |

Never sent: the firmware update, baud rate, calibration, language and debug
commands, and every other command-line request.

A radio is refused unless the info answer has structure version 3 and radio
type 11, the version text has `proto=`, and the checksum command works.

## Codeplug (GD-77 / OpenGD77 style)

| Address | Content | NewChirp |
| --- | --- | --- |
| 0x3780 | in-use bits (16 bytes), then channels 1-128 | written |
| 0x9B1B0 | seven more banks of bits and 128 channels | written |
| 0x8010 | zone in-use bits (32 bytes) | written |
| 0x8030 | 68 zones: name (16), channel numbers u16 | written |
| 0xA7620 | 1024 contacts of 24 bytes | read only |
| 0xAD620 | TG list lengths (76), then lists of 80 bytes from 0xAD6A0 | read only |

Zones hold 80 channels, or 16 in the older format. The firmware decides by the
byte at 0x806F: 0-4 means 80. NewChirp keeps the format it finds.

Channel, 56 bytes: name 0-15 (FF padded); rx and tx u32 at 16 and 20, BCD in
10 Hz steps; digital flag at 24; power at 25; timeout at 27 (15 s steps); rx
and tx tone u16 at 32 and 34 (BCD 0.1 Hz, DCS 0x8000 | code, 0x4000 inverted,
FFFF none); mode tag at 37 (A1 AM, A2 USB, A3 LSB, A4 P25, A5 NXDN, A6 M17,
A7 YSF, A8 D-STAR, A9 TETRA); own-ID flag bit 7 at 38 and ID at 39-41; code
tag at 42; TG list at 43; code at 44 (color code, NAC, RAN, CAN, DG-ID or
D-STAR repeater); contact u16 at 46; timeslot bit 6 at 49; mode options at 50;
flags at 51 (40 VOX, 20 zone skip, 10 skip everywhere, 04 receive only, 02
25 kHz); squelch at 55.

Modes map to CHIRP as FM, NFM, AM, USB, LSB, DMR, P25, NXDN, DN (YSF), DV
(D-STAR) and DIG, where an extra field picks M17 or TETRA.

## Read and write policy

- Read: 0x3000-0x5FFF, 0x8000-0xAFFF and 0x9B000-0xAEFFF. Each sector must
  match the radio's CRC-32. If a channel in use has no usable receive
  frequency the codeplug is refused as an unknown layout.
- Edit: only the bytes of a changed field are replaced, so what NewChirp does
  not show survives. Changing the mode clears the old mode's options.
- Write: each sector is read first. Only bytes that differ inside the channel
  and zone ranges are sent; everything else in a sector stays as the radio has
  it. The sector's checksum is checked after the save, with up to three tries.
- Order: channel banks from the last to the first, so records are in place
  before the bits that show them, and zones last. An interrupted upload can be
  repeated.
- An upload with no differences sends nothing and does not restart the radio.

## Known limitations

- Settings, DMR ID, contacts and TG lists cannot be edited. Contacts and list
  names are shown.
- The Web Programmer shows a channel's first zone, can move the channel and
  can add a zone; it cannot rename or reorder zones. The desktop app can.
- OpenDMR is new and changes often. A later version with another structure
  version or radio type is refused; a changed channel layout under the same
  numbers would be caught only by the frequency check.

## Next milestone

An owner's read, compared with OpenDMR's own CPS, then one channel write that
reads back the same after a power cycle, with zones and settings intact.
