# Baofeng UV-5R Mini with WaveX firmware

Profile: `drivers/newchirp_uv5r_mini_wavex.py`, driver ID
`Baofeng_UV-5R_Mini_WaveX`, shown as "Baofeng UV-5R Mini (WaveX)". Web
Programmer profile `baofeng-uv-5r-mini-wavex`.

## Evidence

- Source: github.com/uv32-wavex/wavex-uv5r-mini, release 1.0.7
  (2027-01-01), commit `c7329e5700e65c71c39c3ab3a10bb2fc1de384ee`. Built
  on Open UV-5R Mini; MIT with the Commons Clause, its CPS GPL-3.0. No
  code was copied.
- The firmware installs only on 5RMINI NRFB, V0.05, hardware V1.7.
- Static: the files below. Offline: WaveX's `tests/host/prog_host.c`
  compiled on macOS, driven by this driver (`NEWCHIRP_WAVEX_HOST`).
- Physical WaveX radio: none yet.

| File | SHA-256 |
| --- | --- |
| `firmware/src/wavex/prog.c` | `9ea826d5f6f41225c7a243212b8c25e8a823403d012d14513eaacddbefbb003e` |
| `firmware/src/wavex/proglink.c` | `ee412c056821160a0bcb438ecda5f5df6e106b6b5346ce47cf34f5d3b63747f5` |
| `firmware/src/wavex/zone.c` | `1124c1e3ffb2a8eb0f644d6e8c6559fb5ff5a08d7c6a837fb53db13070b800d8` |
| `firmware/docs/CPS-LINK.md` | `dfdb5564b04952182cf28093940e9ee2d3d09e7df1f9c2109892801d14537753` |
| `WaveX-Mini-1.0.7.wxmini` | `1faa5ed8a44a084cf11895075d4147f4e6c1385e66950fcaa5d94ca505a4c339` |
| `WaveX-Mini-1.0.7.zip` | `8910e30d1bc316696a1fda80c570ad4415549d1eba05e917f250bdf4d4d7a613` |

## Session

Hello, `F`, `M`, `SEND!`, `R`, `W` and `E` as in
`docs/BAOFENG_UV5R_MINI_OPEN_PROTOCOL.md`, with these differences:

- 0xC000-0xCFFF reads as FF and a `W` there is refused (`15`).
- VFO (0x8000) and settings (0x9000) writes must be exactly 64 bytes, so
  128-byte blocks cannot be used for them.
- A `W` whose sector could not be saved is reported by the next `W`.
- An empty battery refuses every write.

## X commands (not scrambled)

    request  58 op area off(u32 LE) len(u16 LE) [data, op 2] crc(u16 LE)
    answer   read, info: the 9-byte head, data, crc; write, commit: 06 or 15

CRC-16/XMODEM from the `58` on; at most 512 data bytes. Ops: 0 info,
1 read, 2 write, 3 commit (off = total length).

| Used | Request | Answer |
| --- | --- | --- |
| Info | op 0, all zero | 32 bytes: `WXM2`, version (16), caps u32 (bit 0: these areas) |
| Status | op 1, area 11, 8 bytes | battery % (byte 0), memory chip ok (byte 7) |
| Zones | area 2, 4096 bytes | the MMZ1 sector |

Info answers with area 0 and len 32. Zone writes go in order from offset
0, are staged in RAM and take effect at the commit, which checks the whole
table and journals it. Any command but info first saves the stock sector
buffer, so a read after the last `W` shows what reached the flash.

## Zone table

MMZ1 version 1, as for Open UV-5R Mini. WaveX also uses Codeplug Studio's
scan sets (MMZS version 1: 448 bytes at 0x040, 128 at 0x380), stamped with
the table's CRC (0 becomes 1, 0xFFFF becomes 0xFFFE). The driver rebuilds
them after a zone edit by `zone.c`'s rules: members keep their mark and a
new member scans.
