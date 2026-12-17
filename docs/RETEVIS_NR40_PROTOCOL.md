# Retevis NR40 CPS Protocol

Last updated: 2026-12-17

Evidence behind `drivers/newchirp_retevis_nr40.py` (ledger
`w-20261217-d31c`). Everything here is static analysis of Retevis's own
programming software (evidence level E1) plus synthetic replay tests (E2).
No OEM serial capture and no physical-radio read exist yet.

## Artifact inventory

- Official download page: <https://www.retevis.com/downloads/software>,
  entry "NR40 / NR40-Programming-Software" (dated 2026-07-15, file UUID
  `d0c079320c044799a60a7c3170741d60`, served from Retevis's OSS bucket).
- Package `NR40-Programming-Software.zip`, SHA-256
  `c7bf6f9aedc78964fae80ee4f691526f275cdfa8fd2c2eedcb639b8b4ab3e6d5`
- Inner program `RetevisCps_Client_V1.3.8_X86.exe` (a .NET 8 single-file
  bundle, file version 1.3.8.0), SHA-256
  `7b80afb82a6dbf51aeca1f35c23addf900c050aa7408924c089d720a6cf54927`
- Bundle members (unpacked from the bundle manifest without running it):
  - `CpsHelper.dll` (all radio protocols), SHA-256
    `0e7af4a46a8c5aea09d35d37718726c68c0733c25836e9f43d5cf70b3bebd1b9`
  - `RetevisCps.dll` (UI), SHA-256
    `c6d4d2e17f05df1678fd23a23dc1f685ed5b9e31893a1f4c3dc329839be21539`
  - `RetevisCps.Utils.dll` (serial, CRC), SHA-256
    `3d6d74e4b59489cc79c8f6c07cabd44d8eb1e52478825ade9bab18f7755189a9`
  - `RetevisCps.Model.dll`, SHA-256
    `a80a38683cb53afa1e6d2c8717fc58210886af789f7b45a641e6267f086a6d43`
  - `Assets/Resource/FactoryData/NR40_出厂设置参数.json` (factory
    defaults), SHA-256
    `51ec815e336f80efd14c8dc470978c61e6fc01fdc8b884859aeec4d9dbbae5ba`
- Owner's codeplug: a CPS-saved JSON file read from the radio, mailbox
  INBOX UID 445 (`NR40_20261105_135135.json`, SHA-256
  `c70bfb8064af073c1290fbc042c8588090fd1a1eea4ec484af429d5a7861423b`).
  Firmware `V2.01.07BB`, main version `V1.01.01.17`, data version `V1.1`,
  one enabled band 400-470 MHz, 5 channels (4 digital, 1 analog), 2 zones.
  It is the CPS's decoded table, not a raw image, and is not committed.

The CPS is one program for about 30 Retevis models. `CpsService` picks
`CpsHelper.Spec.<model>Cps` by name; the NR40 class is `NR40Cps`, a
subclass of `CpsHelper.Comm.RDTP_RRCP_ReadAndWrite`. The same RDTP base is
used by the HA1G/HA1UV, HD2, HA2, C3, EZTALK, RB48D, RB58F and RM15
classes. Pinned upstream CHIRP's `retevis_ha1g.py` speaks the same frame
format, which confirms the framing and CRC on hardware for a sibling; the
NR40 handshake body, region types and memory layout are its own.

## Serial set-up

`SerialOperationStreamUtil.SerialOpen` (RJCP SerialPortStream): 115200
baud (`NR40CpsModel.NewBaudRate`, `InitSerialOperationStream`), 8 data
bits, no parity, 1 stop bit, `Handshake.None`, read timeout 1000 ms; RTS
is set on after opening. DTR is not touched. The CPS closes and reopens the
port between the handshake and the read; NewChirp keeps it open.

## Frame format (`RDTP_RRCP_ReadAndWrite`, `CommUtil`)

```text
offset  size  field
0       12    "RDTP" 01 00 00 00 00 00 00 00
12      2     u16 LE: payload length + 6
14      1     type (region / command)
15      1     code: host 00 write/command, 02 read; radio 01 ack, 03 data
16      2     u16 LE page index
18      2     u16 LE page count
20      N     payload
20+N    2     CRC-16/ARC (poly 0xA001 reflected, init 0) of bytes 0..19+N,
              low byte first (CRCUtil.getCRCBytes / CalculateCRC16)
22+N    1     FF
```

Frame length is therefore `length field + 17`. The CPS accumulates serial
callbacks until `RDTP_PageDataCrc16Ver` sees enough bytes and a matching
CRC, so a reply may arrive in several pieces. Its own sanity check uses
255 as the high-byte multiplier for the NR40 (`PageLength = 255`); NewChirp
uses the exact length field.

## Operations

| Action | Host bytes | Reply | Completion / retry | Evidence |
| --- | --- | --- | --- | --- |
| Handshake (Read or Write button, `ToolBar.Connect` -> `CpsService.HandShake` -> `Handshake` -> `NR40Cps.StartHandshake`) | type 00, code 00, index 0, count 1, payload 32 x 00 + `00` + 8-byte read password (ASCII, zero-padded; `PasswordUtil.GetPwd`; a write uses `01` + write password). Length field 0x2F | type 00 code 01. Byte 20 = 01: password refused. Otherwise bytes 20.. must start "NR40" (`HandleConnectEvent`) | up to 15 sends, 60 ms apart; each waits up to ~1 s (`HandShakeDone`, 10 x 100 ms). Stops on success or on a wrong model/password | `NR40Cps.StartHandshake`, `RDTP_RRCP_ReadAndWrite.Handshake`/`HandleConnectEvent` |
| Read region (`NR40Cps.Read` -> `NewRead` -> `ReadAllBytes(list)`) | type T, code 02, index 0, count 1, payload u16 LE page number (`GetStepReadStr(T, page)`; length field 8) | type T code 03, page count in bytes 18-19, data 20..-3 (`StepHandleReciverFeedbackEvent`) | pages 0..count-1; each send waits up to 2.5 s (50 x 50 ms), up to 5 sends, then the read fails and the exit frame is sent. A CRC-valid reply of another type/code ends the page without data | `RDTP_RRCP_ReadAndWrite.ReadAllBytes<T>(List<T>)` |
| End of read | type 6F (111), code 00, index 0, count 1, payload 00 00 (`GetStepReadStr(111, 0, 0)`) | none awaited | sent twice by the CPS (`HandleReciverEvent` and `SendFinishHandle`); NewChirp sends it once, like CHIRP's HA1G driver | `NR40Cps.SendFinishHandle`, `HandleReciverEvent` |
| Write region (not implemented) | type T, code 00, page index/count, up to 1024 data bytes (`GetStepWirteStr`) | type T code 01 | resend every 400 ms, fail after ~2 s | `WriteByOperationType<T,S>(List<T>, S, 1024)` |

Region types read, in order (`NewCloneTypeEnum` values after skipping
`All` and `CommHead`, 17 items), and where the CPS stores each in its
`NewProgramData` structure (`NewFileAddrReadEnum`):

| Type | Region | Offset | Slot bytes |
| --- | --- | --- | --- |
| 3 | ModeInfo | 14 | 68 |
| 4 | VerInfo | 82 | 10 |
| 5 | GroupNumberInfo (record counts) | 92 | 80 |
| 6 | CommSetting | 172 | 436 |
| 7 | ZoneData | 608 | 592 |
| 8 | ChannelData | 1200 | 32832 |
| 9 | VFOChannelData | 34032 | 128 |
| 11 | ScanData | 100686 | 72000 |
| 13 | EmergencyData | 189102 | 2304 |
| 20 | WorkAlone | 189070 | 32 |
| 30 | RadioIDData | 34176 | 8222 |
| 32 | ConcatData (DMR contacts) | 42398 | 23040 |
| 33 | RxGroupListData | 65438 | 17408 |
| 34 | BasicDMR | 34160 | 16 |
| 35 | EncryptListData | 82846 | 2048 |
| 36 | QuickTextData | 84894 | 3200 |
| 37 | OneTouchCall | 191406 | 144 |

NewChirp's image is the same 191,550-byte layout (zero-filled, each region
clipped to its slot); the returned length of each region is saved in the
image metadata (`nr40_region_lengths`). Firmware (`DownFirmware`, `0223eb..`
frames, "Update" wake-up), recordings (types 43/45), boot image and voice
data paths exist in the CPS and are never used by NewChirp.

## Channel layout (ChannelData, type 8)

64-byte bitmap (bit clear = slot used, `NR40CpsUtil.GetChannelNumList`),
then 64-byte `StChanel` records; slot n is channel n+1. The CPS writes 64 +
256 x 64 = 16,448 bytes (`ChannelDataNewPageLen`) and adds and shows at
most 128 channels (`Chanel.AddChannel`, `GetChannelList().Take(128)`).

| Offset | Field | Decode (`ChannelUtil.GetNewChannelItem`) |
| --- | --- | --- |
| 0 | alias[16] | ASCII 0x20-0x7F (GB2312 pairs also allowed by the CPS) |
| 16 | u32 RX | 10 Hz units |
| 20 | u32 TX | 10 Hz units |
| 31 | scan list | 0 = none |
| 32 | CH_FLAG1 | bits 0-1 type (0 analog, 1 digital, 2 mixed analog, 3 mixed digital); 2-3 power (0 low, 2 high); 4-5 busy lock; 6-7 reversal/talkaround |
| 33 | CH_FLAG2 | bit 1 TX prohibit; bits 4-6 optional signalling |
| 34 | CH_FLAG3 | bits 0-1 RX tone type (0 off, 1 CTCSS, 2 DCS N, 3 DCS I); 2-3 PTT ID; 4-7 emergency/data flags |
| 35 | CH_FLAG4 | bits 0-1 TX tone type; 2-4 RX squelch mode; 5 lone worker; 6-7 squelch level |
| 36 | CH_FLAG5 | bits 0-1 reset mode; 6-7 bandwidth (0 12.5 kHz, 1 25 kHz) |
| 40 / 42 | u16 RX / TX tone | CTCSS Hz x 10; DCS code as binary of the octal digits (0o023 = 19) |
| 51 | CH_FLAG6 | bits 0-3 color code |
| 52 | CH_FLAG7 | bits 0-1 DMR mode; 6 time slot (0 TS1, 1 TS2); 7 encryption |
| 53 | radio ID index | |
| 56 | u16 TX contact (low 16 bits) | bits 16-18 in byte 59 bits 0-2 |
| 62 | RX group list | |

## Why writing stays disabled

- `NR40Cps.Write` rebuilds the whole structure from the CPS table
  (`NR40NewWriteUtil.GetAllInfo`) and rewrites 16 regions (types 4-37,
  including VerInfo and GroupNumberInfo). Several are truncated to lengths
  computed from the GroupNumberInfo counters (`NR40ReadAndWriteModel`).
- Those lengths disagree with the CPS's own structures: zones are written
  as 292 bytes each but decoded with a 296-byte stride; CommSetting is
  written as 420 bytes but occupies 436. Without an OEM capture the radio's
  real record sizes are unknown.
- A safe write needs either an OEM write capture or a confirmed NewChirp
  read to compare region lengths first.

## Unresolved

- Zone, scan list, contact and settings decoding (not exposed).
- Whether the radio needs the port closed/reopened between handshake and
  read, as the CPS does.
- Read passwords: NewChirp sends an empty password and reports a refusal.
- Power wattage: the CPS only says Low/High; the driver's 1 W / 2 W values
  are nominal and only order the two levels.
