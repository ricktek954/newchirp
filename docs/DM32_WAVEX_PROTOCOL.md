# Baofeng DM-32UV with WaveX 1.7 / 1.8 firmware

`drivers/newchirp_dm32_wavex.py` (`Baofeng_DM-32UV_WaveX`, shown as
"Baofeng DM-32UV (WaveX)") programs the channels and zones of a DM-32 that
runs WaveX, the free GPL-3.0 replacement firmware from wavexradio.com/dm32.
It is a memory programmer only. It never installs or updates firmware.

WaveX ignores Baofeng's `PSEARCH`, so the stock DM-32UV profile sees a
silent radio. That error now names this profile.

## Evidence

Static reading of the project's source and web CPS, plus offline tests
against a fake radio written from that source. WaveX's code was not compiled
or run. No capture from, and no test on, a physical radio exists yet.

| Item | Origin | SHA-256 |
| --- | --- | --- |
| `src/port.c` (PC link) | github.com/uv32-wavex/wavex-dm32 at `c245d15b` (release 1.8) | `5495a1b9216c0deda189e29aa4f323d62fe42ddffebad295f4008c6bb4a483c4` |
| `src/chans.c` (zones and records) | same | `ca48814f8315e8e10ac62037c9f0f7404278d4a84b2e2190160b160a6ba27273` |
| `src/chans.h` (flash layout) | same | `0e6fe8df87b685bec9f7505157e85355da38476fd71c550febf200fffb74e2e0` |
| `src/chmode.c` (per-mode settings) | same | `79de3f60c953edf1f4447dea08acaba3bbe0ebc51b79d44c0ac75af1e31e41d2` |
| `src/pcread.c` (sector checksums) | same | `8518b8d2f638a35c567cf999a110f57abc41dc858468f55cc3c9a6f862954b2d` |
| `firmware/wavex-dm32-1.8.bin` (not analysed) | same | `7e1d506737a5b6b68bd24eaea0ce215451dd5142e6a0803c305776e35c0e87c0` |
| Web CPS link layer `wx-core.js` | wavexradio.com/dm32/cps, fetched 2026-12-26 | `05e79bb9ba40e56b9e6934e59c007811322fbcd4754f30c9e4a19c9d63bd1d40` |
| Web CPS `cps.js` | same | `e20ce33e00c8e8ac8f28001e67e69b594f459bb71b59630ecbf5f708a02bfc92` |

Archive of the clone and web files:
`~/Downloads/wavex-dm32-c245d15b-with-web-programmer.tar.gz`
(`76be39ec95fb7eb317ae3c9dc1485c6e5d6308f285f2ec74b6da393afbc234b2`).

The channel layout is the same in 1.7 and 1.8. 1.6 has no per-mode settings.
Every other version is refused before anything but `I` is sent.

## Transport

- Programming cable, 115200 8N1. The radio is switched on normally, with
  Settings > Scan & more > Cable set to PC link.
- Frame: `AB CD`, command letter, length (u16 LE), payload, then the 8-bit
  sum of command..payload. The answer carries command | 0x80. A one-byte
  `00` payload is a refusal.
- Frames over 64 bytes go out in 16-byte pieces 3 ms apart, as WaveX's CPS
  does. Three tries per command; every command used is safe to repeat.

| Command | Payload | Answer | Use |
| --- | --- | --- | --- |
| `I` | none | 40 bytes, `WAVEX DM-32 1.8` | identity and version |
| `N` | none | 14 bytes or more; byte 12 = 1, byte 13 bit 2 = checksums | capability check |
| `h` | `00` | `00 30` + 48 CRC-32 (LE) | sector checksums |
| `L` | sector u16, part 0-3 | 1024 bytes | read |
| `H` | sector u16, part, 1024 bytes | `01` | write; saved after part 3 |

Never sent: `Y` (it erases all of sector 0, receive lists included), or any
settings, key, contact, ID, satellite or firmware command.

## Channel area (48 sectors of 4 KB)

| Sector | Content | NewChirp |
| --- | --- | --- |
| 0 | `WXC1`, zone count, channel count; 128 zones of 24 bytes; from 0xC10 the 16 receive lists | zones written; receive lists kept |
| 1-2 | 4096 zone members (u16 record number) | written |
| 3-42 | 4000 records of 40 bytes | written |
| 43-45 | unused | untouched |
| 46-47 | talk group names | untouched |

Record: name 0-13; rx Hz u32 at 14; tx Hz u32 at 18 (0 = receive only);
rx/tx tone u16 at 22/24 (CTCSS in 0.1 Hz, DCS 0x8000 | code, 0x4000
inverted); flags at 26 (bit 0 wide, 1 group call, 2-3 AM/SSB, 4-5 power,
6 skip); mode at 27 (0 FM, 1 DMR, 2 NXDN, 3 P25, 4 NXDN 9600, 5 dPMR, 6 YSF,
7 M17, 8 D-STAR); color code, timeslot and "own settings" bit 7 at 28;
squelch at 29; talk group u32 at 30; receive list at 34; per-mode data at
22-25 and 35-39. A free record is all FF.

Modes map to CHIRP as FM, NFM, AM, USB (WaveX "SSB"), DMR, P25, NXDN, DN
(YSF), DV (D-STAR) and DIG, where an extra field picks M17, dPMR or NXDN 9600.

## Read and write policy

- Read: sectors 0-2, then only the record sectors that zones point at. Each
  sector must match the radio's CRC-32. Records in no zone are leftovers the
  radio never shows and read as empty.
- Edit: only the bytes of a changed field are replaced, so settings NewChirp
  does not show survive. Changing the mode clears the old mode's settings.
- WaveX shows channels only through zones. A channel in no zone goes into a
  zone named "My channels" at upload.
- Write: receive lists and the end of sector 42 are taken from the radio at
  upload time. Equal checksums mean nothing is sent. Otherwise a zone table
  with no zones goes first, then the changed sectors 1-42, a checksum check
  with one repeat, and the real zone table last, checked again.
- An interrupted upload leaves the radio showing no zones of its own until
  the next upload. It never leaves zones pointing at half-written channels.
- An image with no channels is refused.

## Known limitations

- Settings, IDs, contacts, talk group names and receive list contents are not
  shown. Zones left by Baofeng's firmware and built-in zones are not shown.
- Kept but not editable: D-STAR routing, M17 and YSF reflectors and rooms,
  selective receive.
- The Web Programmer shows a channel's first zone and can move the channel;
  it cannot rename or reorder zones. The desktop app can.

## Next milestone

An owner's read of WaveX 1.7 or 1.8, then one channel write that reads back
the same after a power cycle, with zones and receive lists intact.
