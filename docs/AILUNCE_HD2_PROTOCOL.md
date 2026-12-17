# Ailunce HD2 (V3 firmware) programming protocol

Driver: `drivers/newchirp_ailunce_hd2.py` (`Ailunce_HD2`), experimental and
read-only. Last updated: 2026-12-17.

## Credit and sources

The starting point is the contributor's open-source **Massi CPS**
(<https://github.com/massieffect/ailunce-hd2-cps>), MIT licensed, pinned by
its author for this work at commit
`735391dc2048feffd106f3fc9eb4b3dd5f7a62bd` (ledger item
`w-20261201-d219`, mailbox UIDs 1160, 1175, 1186). Its `PROTOCOL.md`,
`src/protocol/rdtp.ts`, `src/codeplug/layout.ts` and `src/codeplug/hd2.ts`
gave the frame format, CRC, block table and channel/zone field map. The
driver is an independent Python implementation (no Massi CPS code is
copied) and credits the project, its commit and its MIT `LICENSE`. The
author reports read, write and power-cycle read-back of the full codeplug on
his own stock V3.1.9 radio with that software.

| Evidence | SHA-256 |
| --- | --- |
| Massi CPS `LICENSE` (MIT) | `56cb4f35632e550e485600fc49f8169b7773cb47c10e38e0b3af3c8deb04e7e1` |
| Massi CPS `PROTOCOL.md` | `68b3729d922ac37338c0955a26c2017fcd946b47797bc2bec7c32c43c459e97b` |
| Massi CPS `src/protocol/rdtp.ts` | `312cfb3f8615aa6e8ebdf114ab612c482c815087eff3fc2433cdb9fa0f4728c6` |
| Massi CPS `src/codeplug/layout.ts` | `2b5fa5fe527c05156b3d1f5ddf3c29cd6d3bf933132c722d02690675b22febb8` |
| Massi CPS `src/codeplug/hd2.ts` | `a9c6952437181c699b66b6fbaee776df86e73cdacc0f1230c7aacaeb8bd302b5` |
| Official CPS installer `RetevisCps_Client_V1-4-7_X86_20261124134038257.exe` (res.retevis.com, linked from ailunce.com Supports/HD2/Software) | `a17bb4bd4ea99a4b3f673d01d5cc0fabf1c0159b17162323352a3779be183703` |
| `RetevisCps.dll` 0.1.430 (from the .NET single-file bundle) | `60e26d617e880be15b5df6279e5d1b32b966ed6b235db98aeefda4ad29d2a87b` |
| `CpsHelper.dll` | `c52b2b983604c553d9b4f8d7ce197ec8e301abc8a4e68581dbe960f5fc928ab6` |
| `RetevisCps.Model.dll` | `4b6cc01fdd204d340f385c7b0bb13df8adff7d5f42e67908fb93ca1775d7bcee` |
| `RetevisCps.Utils.dll` | `523e28ee02f27e30862ef8b818d2a03e5f22d959fdcfd6e3036332a7797bb641` |
| Contributor's stock-firmware sample read (local only, not committed; mailbox UID 1186) | `ccef031229261b28510039efe8f46af4b9964be0a1c8010013077595a27ec4f3` |
| Contributor's decoded reference JSON (local only) | `7b96fee30ba7382da55a94549cc6fa34e6f2302dfdc8fbbeb89621f5e9772382` |

The official CPS was extracted from its single-file bundle and decompiled
with ILSpy for static reading only; it was never run. Evidence level
(REA playbook): E1 (static call path in the official CPS) plus E2 (replayed
synthetic transport in `test/ailunce_hd2_driver_test.py`). The contributor's
sample read is real radio data (not a capture of the exchange). No E3
capture and no E4/E5 NewChirp read on hardware yet.

## Link

USB programming cable, 115200 8N1, no flow control. The official CPS opens
the port with RTS on (`SerialOperationStreamUtil.SerialOpen`). Firmware
updates use a separate YMODEM path that this driver never touches.

## Frame

Both directions (`CommUtil`, `RDTP_RRCP_ReadAndWrite.GetStepReadStr`,
`CommUtil.BuildPacket`):

```
0   4  "RDTP"
4   8  01 00 00 00 00 00 00 00
12  2  body length, little-endian
14  N  body
14+N 2 CRC-16/ARC (reflected poly 0xA001, init 0) of bytes 0..13+N, low byte first
16+N 1 FF
```

`CRCUtil.CalculateCRC16` prints `crc/256 + (crc%256)*256` as hex, which puts
the low byte first on the wire; `BuildPacket` writes
`BitConverter.GetBytes(crc)`, the same order. Check value
`CRC("123456789") = 0xBB3D`.

A reply is complete when the CRC over everything but the last three bytes
matches (`CommUtil.RDTP_PageDataCrc16Ver`). The CPS accumulates bytes until
that holds; the driver scans for `RDTP`, waits for `14 + length + 3` bytes
and drops a frame whose CRC fails (the request is then retried).

## Handshake

`HD2Cps.StartHandshake` -> `GetHandshakeByRadioStr(pwd, "HD2  ")`:

```
body = 00 00 00 00 01 00
       "HD2  " zero-padded to 32 bytes
       00 + read password (ASCII) zero-padded to 8 bytes   (PasswordUtil.GetPwd, IsRead)
```

47 body bytes, 64 on the wire. The Massi CPS sends the same frame without
the 9-byte password field; NewChirp follows the official CPS.

Reply (`HandleConnectEvent`): body[0] = 00 and body[1] = 01. Then:

- body[6] = 01: wrong or missing password. NewChirp stops and tells the
  user to remove the read password with the official CPS.
- body[6..8] = `HD2`: accepted.
- anything else: another radio (e.g. `RB48D`, `RT81S`), refused.

The CPS tries 15 times, waiting up to 1 s (10 x 100 ms) for each reply with
60 ms between tries. NewChirp does the same.

## Read

`HD2Cps.Read` -> `ReadAllBytes(list)` -> `GetStepReadStr(type, page)`:

```
request body = type, 02, 00 00 01 00, page (u16 LE)        (8 bytes)
reply body   = type, 03, page (u16 LE), total pages (u16 LE), data
```

The reply is accepted when body[0] is the requested type and body[1] is 3
(`StepHandleReciverFeedbackEvent`); data is the rest of the body (frame
length - 23), concatenated page after page. Pages are 1024 bytes. Each
request is sent up to five times, waiting 2.5 s (50 x 50 ms) for each.
Reading is side-effect free, so the retry is safe.

The CPS reads every page of every type in `NewCloneTypeEnum` order and
copies each type to its `NewFileAddrReadEnum` offset in a 1,065,300-byte
image. NewChirp builds the same image (unread bytes 0xFF) and reads only:

| Type | Block | Image offset | Length | Pages read |
| --- | --- | --- | --- | --- |
| 3 | radio info (model string) | 14 | 68 | all |
| 4 | radio version | 82 | 10 | all |
| 7 | zones | 240 | 3202 | all (4) |
| 8 | channels | 3442 | 198002 | index (6) + up to the highest used slot |
| 11 | scan lists | 201644 | 3618 | all |
| 30 | DMR radio IDs | 205346 | 770 | all |
| 32 | favourite contacts | 206116 | 350002 | index (10) + up to the highest used slot |
| 33 | RX group lists | 556118 | 69502 | index + up to the highest used slot |

Settings (6, holds the read/write/power-on passwords), VFO, DMR basics,
encryption keys (35), quick text, one-touch, alarms, DTMF, FM and the bulk
address book (31) are never read.

Stopping a type early is what the official CPS does for the address book
(`ReadAddrBookContactCount` reads type 31 page 0 only, then
`ReadItemBytes(31, n)` reads `n` pages), and the Massi CPS does it for types
8, 32 and 33 on hardware. Each page is an independent request.

End of session: `SendFinishHandle` sends `GetStepReadStr(111, 0, 0)` (body
`6F 00 00 00 01 00 00 00`) after every read, write or error and waits
100 ms. NewChirp sends it in a `finally` after any session that got past the
handshake.

## List blocks

`[u16 count][max x u16 slot][max x record]`. The official CPS
(`ByteFieldHelper.ToListFromByteArray`) takes entry *i* < count from
`record[slot[i]]`; the Massi CPS assumes slot = i. NewChirp follows the
official CPS.

| Block | max | record |
| --- | --- | --- |
| channels | 3000 | 64 |
| favourite contacts | 5000 | 68: alias 16, call type (byte 16 low nibble), DMR ID u24 LE |
| RX group lists | 250 | 276: alias 16, member count, members |
| scan lists | 16 | 224: name 14, ... |
| radio IDs | 32 | 22: alias 16, ID u32 LE |

A channel's number in NewChirp is its slot + 1; zones, scan lists and the
band A/B settings refer to channels by slot (`ChNum`).

## Channel record (64 bytes, `HD2_Channel`)

Fields NewChirp reads. Multi-byte values are little-endian unless marked BE;
BE fields are declared `IsLittleEndian = false` in the official CPS.

| Offset | Field |
| --- | --- |
| 0-13 | name, ASCII, 00/FF padded |
| 14 bits 4-7 | mode: 0 analog, 1 digital |
| 15 bits 0-1 | bandwidth (analog): 1 = 12.5 kHz, 3 = 25 kHz (`ChannelItems.BandWidthList`) |
| 15 bits 2-3 | power: 0 Low, 1 Middle, 2 High; byte 30 bit 0 set = Extra Low (`ChannelPower = OneHalfPower ? 0 : ChPower + 1`) |
| 16-19 | RX frequency, Hz |
| 20-23 | TX frequency, Hz |
| 24-25 (BE) | RX tone: bits 14-15 type (0 off, 1 CTCSS, 2 DCS normal, 3 DCS inverted), bits 0-11 value (CTCSS Hz x 10; DCS code as octal), bit 13 not shown by the CPS |
| 26 | squelch level |
| 27-28 (BE) | TX tone, same encoding |
| 29 bits 6-7 | TX admit: Always, Color code match, Channel free, Receive only |
| 32 bits 0-6 | scan list position (127 = off) |
| 37 bits 0-3 / bit 4 | color code / time slot (0 = TS1) |
| 38 | RX group list position + 1 (0 = off) |
| 39-41 (BE) | TX contact: bits 0-18 index, bit 19 address book, bit 20 none |
| 42 | radio ID slot + 1 |
| 43 bit 4 | encryption on |

Differences from the Massi CPS field map, settled by the official CPS and
confirmed on the contributor's sample read:

- **Bandwidth.** Massi maps 0/1/3 to 25/20/12.5 kHz; the CPS list is
  1 = 12.5 kHz, 3 = 25 kHz. On the sample, the 22 FRS channels hold 1 and the
  GMRS/MURS channels 3, as FRS (narrow) and GMRS (wide) require.
- **Tone words are big-endian.** Read little-endian, the sample has
  CTCSS 187.8, 136.3, 315.6 Hz and DCS codes such as 5527; read big-endian,
  every tone on all 199 channels is a standard CTCSS tone or DCS code (for
  example 165.5, 88.5, 114.8, 199.5 Hz) and repeater channels show the usual
  TX-only tone.
- **TX contact is big-endian.** Little-endian gives indices 65728-262336 in a
  13-contact list; big-endian gives contacts 1-4 of that list.

## Zones (`HD2_Zone`, type 7)

Stock: `[u16 count][64 x u16 slot]`, records of 48 bytes at block offset
130: name 14, channel count u16 at 14, up to 16 channel slots (u16 LE) at 16.
The MassiOS custom firmware keeps the index and block size but uses
80-byte records with 32 channels (38 zones fit). NewChirp uses the stock
layout unless only the MassiOS layout parses (names printable, counts in
range); the contributor's sample read is in the MassiOS layout. Settings
show which layout was found.

## Write (traced, not enabled)

`HD2Cps.Write` rebuilds every block from the CPS model
(`HD2WriteUtil.GetWriteBytesByData`, which also rewrites cross-references
such as zone members, band A/B channels and scan-list channels) and sends
each whole type with `CommUtil.BuildPacket(0, type, page, pageCount,
data)`: body `type, 00, page u16 LE, page count u16 LE, data`. Any
CRC-valid reply is taken as the acknowledgement, and an unanswered page is
re-sent every 400 ms for 2 s. Writing the channel block means rewriting all
198,002 bytes. Before NewChirp writes anything it needs a capture or
hardware test that shows the acknowledgement contents, whether a single
type (channels plus zones) can be written alone on stock firmware, and that
a re-sent flash page is safe.

## Not implemented

- Writing (see above).
- Read password: refused with a clear message.
- Radio settings, VFO channels, DMR basic settings, encryption keys,
  address book, quick text, alarms, DTMF and FM.
- HD2 V1 firmware (`.tw` codeplugs, different C7000 protocol) and the
  related Retevis RB48D / RT81S models.
