# Radtel RT-1000 Pro: protocol and memory map from the official CPS

Recovered from Radtel's own Windows CPS, decompiled with ILSpy (ilspycmd 11.2)
and never run. Evidence level: **E1** (static call path only). There is no
OEM serial capture and no physical-radio test.

In this file, "MF" means `DM550_NOLCD/MainForm.cs` in the V1.09 program as
decompiled by ILSpy, and the number is a line in that file. The decompiled
sources stay on the analysis machine; the archives are kept in the CPS
archive.

## 1. Download source and hashes

Source page: `https://www.radtels.com/pages/software-download`, section
"RT-1000/RT-1000PRO (1) CPS". It lists four versions:

- 71A: V1.06 260611
- 71B: V1.07 260722
- 71C: V1.08 260804
- 71D: V1.09 260806 (the newest)

The files are hosted on Radtel's Shopify CDN (`cdn.shopify.com/s/files/1/0564/8855/8800/files/`).

| Item | SHA-256 |
| --- | --- |
| `Radtel_RT-1000_Pro_CPS_260806.zip` (V1.09, `?v=1785980942`) | `afa7470c134255418d6a81e2a8658e0706c67f47509022ec66c9d5677fd54804` |
| `Radtel RT-1000 Pro CPS 260806.exe` (1,042,944 B) | `d1bd734958a70a1a3893142f42b1c52e5305d7d5b27116c9e0eaaf0b729d5543` |
| `Radtel_RT-1000_Pro_CPS_260611.zip` (V1.06, `?v=1781249720`) | `eb13a5f61780bf5c12719ae9e427fa748778af62152b16475bb0db5d9f5c4cf2` |
| `Radtel RT-1000 Pro CPS 260611.exe` (1,041,920 B) | `98fc4506ad61733173bca2e55f84646eebaa8507171da90947e11822d14dbbce` |

- **App type:** each zip holds a single .NET Framework 4 (v4.0.30319) PE32
  WinForms executable. There are no DLLs and no installer.
- **Assembly metadata:** name `UV100_LCD`, title `DMR_1_44LCD`, company
  "Iradio", version 1.0.0.1, namespace `DM550_NOLCD`. The program is
  descended from an Iradio DMR CPS. The DMR fields are still present but
  are hidden or fixed to analogue.
- **V1.06 to V1.09:** the serial state machine (`ProcessUartData`,
  `TaskProcessPCUart`), `SetChannel` and `SaveCHData` are byte-identical
  between the two versions. V1.09 adds only:
  - the "AM RX DAC" setting at `CFG_2+52` (`numAMDAC`)
  - one key function ("AM RX DAC Out")
  - a default change in `bufCFG_2_Init[52]` (0xFF to 0x0F)

## 2. Serial line

| Item | Value | Evidence |
| --- | --- | --- |
| Baud | 115200 by default; 256000 is selectable. The port dialog says 256000 needs the radio powered on with `#` held. | PortForm.cs `cboxBaud` items, `label3` text |
| Framing | .NET `SerialPort` defaults: 8 data bits, no parity, 1 stop bit, no handshake. Nothing overrides them. | No Parity/StopBits/Handshake assignments anywhere (grep) |
| DTR | Asserted (`DtrEnable = true`) | PortForm `btnEnsure_Click`; MF 17554 |
| RTS | Never set, so off | grep |
| Receive | `ReceivedBytesThreshold = 1`. `Comm_DataReceived` copies **one byte per event** into a 4 KB ring (`bufRecvPC`). A 1 ms timer (`timer2`, MF 12503) runs `TaskProcessPCUart`, which assembles frames. | MF 23758, 23721 |
| Timeouts / retries | **None.** `cntComTimer` is incremented by `CommRTimer`/`CommWTimer` but never tested. A missing reply stalls the CPS until the user closes the dialog. Nothing is ever retried. | ReadForm/WriteForm `Comm*Timer_Tick` |
| Inter-frame delay | None. The next request is written as soon as the previous frame is parsed. | MF 23283 onward |

## 3. Frame layer (radio to PC), `TaskProcessPCUart` (MF 23721)

The parser looks at the byte at the ring read pointer:

- If it is **not** `06`, `52`, `A4` or `4A`, it drops the byte and advances
  one position (resync).
- If it is `52` ('R'), the frame length is **1028**: `52 hi lo` + 1024
  data bytes + `sum8`. It waits until all 1028 bytes are buffered. If
  `byte[1027] != sum8(bytes[0..1026])`, it drops **one** byte and resyncs.
  It does not raise an error.
- Any other accepted start byte (`06`, `A4`, `4A`) is a 1-byte frame.
- Complete frames go to `ProcessUartData`. The handler acts on `06` and
  `52` only. `A4` and `4A` are accepted and then silently ignored, so the
  CPS stalls (probably NAK/busy codes; meaning unknown).
- The reply's `hi lo` address is **never compared** with the requested
  block. The state machine assumes it matches.
- Fragmentation is fully tolerated because assembly is byte-by-byte. A
  frame can arrive in any number of serial events. Replies always carry a
  full 1024-byte payload; there is no short-block or returned-length rule.

Checksum, used in both directions: `sum8` is the 8-bit sum of every
preceding byte of the frame, including the opcode (`GetArraySum`, MF 23275).

## 4. Protocol contract

The PC sends these commands:

| Name | Host bytes |
| --- | --- |
| CONNECT | `34 52 05 10 9B` (`"4R" 05 10` + sum8) (MF 1550) |
| END | `34 52 05 EE 79` (MF 1552) |
| READ | `52 hi lo sum8`, where `hi lo` is the absolute **1 KB block number** (address = block × 0x400) |
| WRITE | `op idxHi idxLo` + 1024 data + `sum8` (1028 bytes), where `idx` is a **region-relative** block index (see 4.3) |

The radio replies with these:

| Name | Bytes |
| --- | --- |
| ACK | `06` |
| Block | `52 hi lo` + 1024 data + `sum8` |

### 4.1 Read: `ReadForm.btnRead_Click`, then state 2 of `ProcessUartData` (MF 23288)

1. Open the port, set threshold 1, clear the ring, and send CONNECT.
2. RX `06`: send `52 00 08 5A` (block 8, configuration).
3. RX block 8: the **password check** (section 6) runs. On failure the CPS
   sends END and stops. On success it copies the 1024 bytes to
   `bufAllData[0x2000]` and requests block 16 (`52 00 10 62`).
4. Each later RX block is stored at `bufAllData[addrFlash*1024]`. The next
   block number is chosen as follows:
   - 63 → 112
   - 112 → 120
   - 247 → 960
   - 964 → 1016
   - otherwise +1
   - at 1020 or higher, stop
5. Stop: send END, decode (`DataToPanel`) and close the port. **The CPS
   does not wait for any reply to END.**

Exact read list (187 blocks; `prgRead.Maximum = 187`):

| Blocks | Bytes | Content |
| --- | --- | --- |
| 8 | 0x02000-0x023FF | CFG (settings, password, DTMF) |
| 16-63 | 0x04000-0x0FFFF | 1024 channels × 48 B |
| 112 | 0x1C000-0x1C3FF | 0x1C000-0x1C0FF unknown; VFO 0x1C100 (7 × 48 B); CFG_2 0x1C250 (56 B) |
| 120-247 | 0x1E000-0x3DFFF | 250 zones × 520 B (130,000 B used of 128 KB) |
| 960-964 | 0xF0000-0xF13FF | FM/SW/MW/LW broadcast presets 80 × 48 B in 960-963. **Block 964 is read but never decoded or written.** |
| 1016-1019 | 0xFE000-0xFEFFF | BT (0xFE000), GPS settings (0xFE400), APRS settings (0xFE800), block 1019 unknown |

Block 0 is **not** read by the read path.

### 4.2 Password and identity

There is no model or identity check of any kind. The only gate is the
password, which is compared **on the PC side**:

- The radio returns its stored password in plain sight in block 8 bytes
  0-11.
- The CPS compares those bytes with `bufOld`. `bufOld` is built in
  `txtOld_TextChanged` (MF 19094):
  `Base64(DES-CBC(key=IV="badworks", PKCS7, UTF-8 text))` with `+`
  replaced by `%`, truncated or padded with `0xFF` to 12 bytes. An empty
  password is 12 × `FF`.
- Typing the master password **`707070`** bypasses the comparison.
- The radio itself never refuses a read, so a driver can always read.

### 4.3 Write: `WriteForm.btnWrite_Click`, then state 3 (MF 23394)

1. Send CONNECT (`flgWriteASK = true`).
2. RX `06` while `flgWriteASK` is set: send `52 00 00 52` (**read block 0**).
3. RX block with `hi lo = 00 00`: the payload is **discarded**. Clear
   `flgWriteASK` and send `52 00 08 5A`.
4. RX block with `hi lo = 00 08`: the password check runs (on failure,
   send END and stop). The CPS then builds the CFG frame from its own
   image, merged with the live block it just received:
   - bytes **960-1023 are copied from the radio's live block 8**
     (radio-owned; contents unknown, possibly calibration or serial)
   - bytes **0-11** are the radio's current password, or the new
     password if "change password" is ticked
   - bytes **14-15 are forced to `FF`**
   - bytes 12-13 are `CD AB`, set by `SaveAllData` (MF 16969)

   It sends `90 00 00 <1024> sum8`.
5. Every later RX `06` increments `addrFlash` and sends the next frame:

| Step (`addrFlash`) | Opcode | idx | Source in the 1 MiB image |
| --- | --- | --- | --- |
| 0 | `0x90` | 0 | 0x02000 (CFG, merged as above) |
| 1-48 | `0x91` | 0-47 | 0x04000 + idx×0x400 (channels) |
| 49 | `0x92` | 0 | 0x1C000 (whole block 112: unknown + VFO + CFG_2) |
| 50-177 | `0x93` | 0-127 | 0x1E000 + idx×0x400 (zones) |
| 178-181 | `0x98` | 0-3 | 0xF0000 + idx×0x400 (FM/SW/MW/LW presets) |
| 182-185 | `0x99` | 0-3 | 0xFE000 + idx×0x400 (BT, GPS, APRS, block 1019) |
| 186-337 | `0x9A` | 0-151 | boot picture `bufStartPic` (152 KB). Only sent when "Follow program" (`flagFollow`) is ticked. |

6. After the ACK of the last frame (186 frames, or 338 with the picture):
   send END and close. There is no wait after END.

- Each frame requires a single `06` before the next one is sent.
- There is no per-frame verification and no read-back.
- Any reply other than `06` or a block leaves the CPS hung.

**Regions that are read but never written:** block 964, and CFG bytes
960-1023, which always come from the radio's live block.

**Regions that are never touched:** block 0 (read and discarded during
write), and the DMR-legacy areas:

| Area | Address |
| --- | --- |
| Contacts | 0x5E000 |
| TG lists | 0xC6000 |
| Encryption | 0xD0000 |
| SMS | 0xD6000-0xEFFFF |
| GPS track log | blocks 968-1015 |

Opcodes `0x94`-`0x97` are never used.

### 4.4 Other operations (not codeplug)

- **GPS record read** (state 4, MF 23578): CONNECT, `06`, block 8 with the
  password check, then blocks **968-1015** (48 KB into `bufGPSRec`), then
  END.
- **Boot picture write** (state 5, `BtnWritePIC_Click`/`FillPIC1`):
  CONNECT, then on each `06` send `9A idx` frames 0-151, then END after
  `WriteAddr >= 152`. This path does no block-0/block-8 reads and no
  password check.

### 4.5 Contract table

| Op | Host bytes | RX encoding | Completeness | Next state |
| --- | --- | --- | --- | --- |
| Connect | `34 52 05 10 9B` | binary `06` | 1 byte | read: request block 8; write: request block 0 |
| Read block | `52 hi lo s` | binary `52 hi lo`+1024+s | fixed 1028 bytes, sum8 checked; bad sum → resync 1 byte | table in 4.1 |
| Write block | `op ih il`+1024+s | binary `06` | 1 byte | table in 4.3 |
| End | `34 52 05 EE 79` | none awaited | n/a | close port |

## 5. Memory image

The CPS file format is the raw 1 MiB `bufAllData` written with absolute
addresses (`mbtnSave_Click`, MF 17615). The image addresses below are the
same as radio block number × 0x400.

| Name | Address | Size |
| --- | --- | --- |
| `ADDR_CFG` | 0x02000 | 1 KB |
| `ADDR_CH` | 0x04000 | 1024 × 48 |
| `ADDR_VFO` | 0x1C100 | 7 × 48 |
| `ADDR_CFG_2` | 0x1C250 | 56 |
| `ADDR_ZONE` | 0x1E000 | 250 × 520 |
| `ADDR_FM` | 0xF0000 | 80 × 48 |
| `ADDR_BT` | 0xFE000 | |
| `ADDR_GPS` | 0xFE400 | |
| `ADDR_APRS` | 0xFE800 | |

Source: MF 1572-1602.

### 5.1 Channel record (48 bytes)

Channel *n* (1-1024) is at `0x4000 + (n-1)*48`. The seven VFO rows use the
same format at 0x1C100. Decoder: `SetChannel` (MF 14629). Encoder:
`SaveCHData` (MF 16514).

| Byte | Bits | Field | Encoding / values |
| --- | --- | --- | --- |
| 0 | 7-6 | Valid | `01` = programmed. Anything else is shown empty. An empty record is written as 48 × `FF`. |
| 0 | 5-4 | RX/TX | 0 RX+TX, 1 Only RX, 2 Only TX |
| 0 | 3 | ID select (DMR legacy) | 0 radio ID, 1 channel ID |
| 0 | 2 | Dual-slot (DMR) | |
| 0 | 1 | Time slot (DMR) | |
| 0 | 0 | Promiscuous (DMR) | |
| 1 | 7-4 | Colour code (DMR) | new channel = 1 |
| 1 | 3-0 | Scrambler | 0 off, 1-8 |
| 2 | 7-6 | Power | 0 Low, 1 High (only 2 levels; no watts in the CPS) |
| 2 | 5-0 | TOT index | 0 Off, 1=5 s, 2=10, 3=15, 4=30, then +15 s per step up to 42=600 s. New channel = 14 (180 s). |
| 3 | 7 / 6 | Scan | **CPS mismatch:** the encoder writes "Remove" (index 1) at **bit 7** (`i<<7`); the decoder reads **bit 6** (`>>6 & 1`). 0 = Add, 1 = Remove. |
| 3 | 6-5 | Call / TX politely (DMR) | 0 allow, 1 channel free, 2 colour-code idle |
| 3 | 4-3 | Busy lock | 0 allow TX, 1 carrier busy, 2 CTCSS/DCS busy |
| 3 | 2-0 | Tail tone | 0 off, 1 55 Hz, 2 120°, 3 180°, 4 240°. **New channel = 1.** |
| 4 | 7-6 | Bandwidth | 0 wide, 1 narrow |
| 4 | 5-4 | Demodulation | 0 FM, 1 AM, 2 SSB |
| 4 | 3-1 | CTC/DCS type | 0 normal, 1-3 "encrypt 1-3", 4 "mute code" |
| 4 | 0 | Unused | 0 |
| 5-8 | | RX frequency | uint32 LE **binary**, 10 Hz units (e.g. 43012500 = 430.125 MHz) |
| 9-12 | | TX frequency | same encoding. The CPS never writes 0. |
| 13-14 | | RX tone | uint16 LE (see below) |
| 15-16 | | TX tone | uint16 LE |
| 17-18 | | TX contact (DMR) | LE index |
| 19 | | RX TG list (DMR) | |
| 20-21 | | DMR encryption | LE index |
| 22-25 | | Channel ID | 8-digit packed BCD LE. New channel = `01 00 00 00`. |
| 26-29 | | Mute code | uint32 LE, entered as hex. **CPS bug:** byte 29 is always written 0 (`(n & 0xFF0000) >> 24`). |
| 30-31 | | Unused | 0 |
| 32-47 | | Name | 16 bytes GBK, padded with `FF`. The editor counts ASCII as 1 byte and other characters as 2. |

**Tone word** (`SaveSubaudio` MF 13284, `SetSubaudio` MF 13309):

- `0x0000`: none
- `0x1000 | (Hz×10)`: CTCSS
- `0x2000 | code`: DCS normal
- `0x3000 | code`: DCS inverted

`code` is the octal DCS number taken as a binary integer, so D023 = 0o23
= 19. On decode, `hi & 0xF0 == 0x10` means CTCSS, `== 0x20` means DCS-N,
and `hi & 0x30 == 0x30` means DCS-I. The UI list has 50 standard CTCSS
tones, plus 105 DCS-N and 105 DCS-I. The CPS accepts any CTCSS from 60.0 to
299.9 typed in.

**New-channel defaults** (`txtRxFreq_VisibleChanged`, MF 19781):

| Field | Default |
| --- | --- |
| TX | = RX |
| RX/TX | RX+TX |
| Power | High |
| TOT | 180 s |
| Scan | Add |
| Name | "Channel N" |
| ID select | Radio ID |
| Channel ID | 1 |
| Colour code | 1 |
| Tones | None |
| CTC/DCS type | Normal |
| Mute code | 0 |
| Busy lock | Allow |
| Demodulation | FM |
| Tail tone | **55 Hz** |
| Scrambler | Off |
| Bandwidth | Wide |

**Frequency entry limits** (`CheckRxFreq`/`CheckTxFreq`, MF 13339):

- Accepted: 18.00000-660.00000 MHz and 840.00000-1000.00000 MHz, for both
  RX and TX.
- 5 decimals (10 Hz resolution).
- The CPS has **no regional TX tables**. TX legality is left to firmware
  plus the user band locks below.

### 5.2 VFO block (0x1C100, 7 × 48 B)

UI rows 0-6 use the channel format. Defaults in `bufVFOInit` (MF 1711):
430.125, 435.125, 438.500, 26.125, 27.125, 28.125 and 28.125 MHz,
with byte0=0x40, byte1=0x10, byte2=0x40, byte3=0x01 and ID=1.

### 5.3 Zones (0x1E000 + z×520, z = 0..249)

`SetZone` MF 14799, `SaveZone` MF 16759, `ResetZoneCH` MF 14385.

| Offset | Field |
| --- | --- |
| 0-1, 2-3, 4-5 | uint16 LE ×3: per-zone selected channel for A/B/C (`bufZoneCH`) |
| 6-19 | Name, 14 bytes GBK, padded with `FF` (UI default "ZoneN") |
| 20-519 | 250 × uint16 LE members: **0-based channel index**, `0xFFFF` = empty. The CPS compacts the list (no gaps) and drops members that point to empty channels. |

### 5.4 Settings mapped from `SaveAllData` (MF 16966)

All values are single bytes holding a list index unless noted.

**CFG (0x2000 + offset):**

| Offset | Field |
| --- | --- |
| 0-11 | password (section 4.2) |
| 12-13 | `CD AB` (magic) |
| 14-15 | `FF` |
| 16 | startup logo |
| 19 | startup tone |
| 20 | startup text |
| 21-22 | colour |
| 23-24, 25-26 | start line / column |
| 27 | startup password on/off |
| 28-43 | startup password (16 B) |
| 44-75 | startup text (32 B) |
| 76-91 | radio name (16 B) |
| 92 | voice prompt |
| 93 | key beep |
| 95 | lock timer |
| 96 | =1 |
| 97 | backlight 0-4 |
| 98 | LED/LCD timer |
| 99 | save mode (off, 1:1, 1:2, 1:3) |
| 100 | save start |
| 101 | menu timer |
| 103 | talkaround (off, talkaround, inverse) |
| 104 | alarm type |
| 105 | APO |
| 106-109 | APO time, u32 seconds |
| 110 | auto wake-up |
| 111-114 | AWU time, u32 seconds |
| 115 | work range (0 "64-999 MHz", 1 "18-64 MHz") |
| 126 | TX priority (edit, busy) |
| 127 | =0 |
| 130 | channel colour |
| 142-161 | **4 band locks**, each 5 bytes: mode (0 unlock, 1 RX only, 2 lock) + start MHz u16 LE + end MHz u16 LE (18-1000; default unlock 18-1000) |
| 163 | scan mode (CO, TO, SE) |
| 164 | scan return |
| 165 | scan dwell |
| 166 | scan interval |
| 169 | RSSI refresh |
| 233 | =5 |
| 234 | 6/8-digit frequency display |
| 241 | AM gain |
| 256-257 | single-tone frequency (u16) |
| 258 | squelch 0-10 |
| 261 | mic gain |
| 262 | speaker gain |
| 267 | TX start beep |
| 268 | roger beep (off, roger 1, roger 2, MDC1200, GPS) |
| 272 | detect range |
| 273 | relay delay |
| 275 | =0 |
| 276 | glitch |
| 277 | tone timer |
| 384-408 | fixed constants |
| 512-520 | DTMF: delay, duration, interval, mode, select, display, gain, decode threshold, remote |
| 522 + i×16 (i = 0..19) | DTMF codes: up to 14 bytes, padded with `FF`; byte 15 = length |
| 842 | channel direction |
| 843 | =0 |
| 844-847 | scan start (u32, 10 Hz) |
| 848-851 | scan end (u32, 10 Hz) |
| 852 | carrier LED |
| 960-1023 | radio-owned, preserved |

**CFG_2 (0x1C250 + offset):**

| Offset | Field |
| --- | --- |
| 0 | key lock |
| 1 | main range (A, B) |
| 2 | dual watch |
| 3 | =1 |
| 4 | scan direction |
| 5 | step (0.01K, 0.02K, 0.03K, 0.05K, 0.10K, 0.25K, 0.50K, 1.25K, 2.50K, 5.00K, 6.25K, 8.33K, 10.0K, 12.5K, 20.0K, 25.0K, 50.0K, 100K, 500K, 1M, 5M) |
| 8-11 | spectrum centre (u32, 10 Hz) |
| 12-15 | spectrum step (u32, 10 Hz) |
| 16 | spectrum RSSI |
| 18 | FM channel − 1 |
| 19 | FM standby |
| 20-22 | work mode A/B/C (freq, channel, zone) |
| 23-25 | display mode A/B/C (channel, freq, alias) |
| 26-28 | zone of A/B/C |
| 29-34 | channel A/B/C − 1 (u16 LE) |
| 35 | second PTT |
| 36-41 | FS1/FS2/alarm short and long |
| 42-51 | number keys 0-9 (key function list, 96 entries in V1.09) |
| 52 | AM DAC (V1.09) |

**GPS (0xFE400 + offset):**

| Offset | Field |
| --- | --- |
| 0 | GPS on |
| 1 | baud |
| 2 | UTC |
| 3 | degree format |
| 4 | record |
| 5-8 | record interval |
| 9 | W/E format |
| 10-12 | units |
| 17 | mileage |
| 18 | station |
| 19 | move alarm |
| 20-23 | move alarm timer |
| 24 | call-out alarm |
| 25-28 | call-out timer |

**APRS (0xFE800 + offset):**

| Offset | Field |
| --- | --- |
| 0-8 | on, station type, RX channel, RX gain, RX mute, demod tone, beacon show, beacon save, TX channel |
| 11 | PTT delay |
| 12 | TX gain |
| 13 | report voltage |
| 16-20 | star, mileage, PTT link, send after, timed beacon |
| 21-24 | timed-beacon timer |
| 25 | smart beacon |
| 26-27 | low speed |
| 28-29 | high speed |
| 30-33, 34-37, 38-41 | low / medium / high speed timers |
| 42-43 | angle |
| 44-50 | callsign (7 B, padded with spaces) |
| 51 | SSID |
| 52-53 | symbol |
| 54-181 | comment (128 B, padded with `FF`) |
| 182-183 | MIC-E |
| 184-189 / 190 | path 1 + count |
| 191-196 / 197 | path 2 + count |
| 198-215 | DIGI and repeat time |

**CPS settings-encoder bugs** (the decoder `DataToPanel` reads APRS+21..43
correctly):

- `SaveAllData` writes the APRS timed-beacon, low/high speed, speed timers
  and angle into **`ADDR_GPS`+21..43** instead of `ADDR_APRS`+21..43. This
  clobbers the GPS move/call-out alarm timers.
- It writes `numLowSpeedT` into all three speed-timer slots.
- It writes the call-out timer from `numMoveAlarm`.

**FM/SW/MW/LW preset** (0xF0000 + i×48, i = 0..79), from `SaveFMChInfo`
(MF 16795):

| Offset | Field |
| --- | --- |
| 0 | band index |
| 1-2 | frequency (u16) |
| 3 | SW demod + 1 |
| 4 | SW step |
| 5 | SW BW/AGC (CPS writes both to byte 5) |
| 7-8 | SW BFO + 32768 |
| 9-10 | SW frequency |
| 12-19 | MW fields |
| 21-28 | LW fields |

The remaining bytes were not mapped. An empty row is all `FF`.

## 6. Disagreements with the third-party GPL module

The module is `radtel_rt1000pro.py` from github.com/RevEngOps/CHIRP-Radtel-RT-1000-Pro-Plugin
(commit `d8787d3e4f48a3d31494e1afb40705e674a1adfc`, 2026-07-03), read only and never run. NewChirp's driver does not use its code.

The module was clearly built from this CPS (V1.06). Its frame format,
opcodes, read list, write list, write order, channel offsets, tone and
frequency encoding, and zone layout all **match** the CPS. Differences:

### Write path (safety-relevant)

1. **The CFG block is sent verbatim.** `do_upload` sends image 0x2000-0x23FF
   as-is. It performs the block-0 and block-8 reads but **throws both
   away**. The CPS instead merges the live block 8 into the frame:
   - bytes **960-1023 from the radio** (radio-owned data)
   - password bytes 0-11 from the radio
   - bytes 14-15 = `FF`

   Uploading an image taken from another radio, or a CPS file, would
   therefore overwrite this radio's bytes 960-1023 and its password. A
   NewChirp driver should do what the CPS does: write block 8's bytes
   960-1023 and 0-11 from the live block, and force 14-15 to `FF`.
2. **No password handling.** The module neither checks nor preserves the
   password, so it writes to a password-protected radio unconditionally.
   The CPS refuses unless the password matches or `707070` is entered.
   This is client-side only, so it is not a radio-safety issue, but it
   changes user-visible behaviour.
3. **Bytes 12-13 are not normalised.** The CPS always writes `CD AB` there;
   the module writes whatever the image holds. With an image read from the
   radio this is the same.
4. **Extra strictness in the module:**
   - 8-10 s timeouts (the CPS has none)
   - raises on a bad checksum (the CPS resyncs one byte)
   - checks the reply block address (the CPS does not)
   - treats `A4`/`4A` as an error (the CPS ignores them and hangs)

   These are acceptable and safer, but none of them is CPS behaviour.
5. **Region lists:** the write list matches exactly (186 frames: `90`×1,
   `91`×48, `92`×1, `93`×128, `98`×4, `99`×4; no `9A`). Block 964 is read
   and never written by both. The boot picture is never written by the
   module. No disagreement.

### Channel decode / encode

6. **Scan/skip bit.**
   - The module reads and writes byte3 **bit 6** (1 = skip).
   - The CPS writes "Remove" to **bit 7** and reads bit 6. Bit 6 also
     belongs to the CPS's (DMR) call-priority field (bits 5-6).
   - A channel set to "Remove" by the CPS therefore shows as *not skipped*
     in the module.
   - The module's `rec[3] & 0x3F` also clears bit 7 on every channel write.

   Which bit the firmware honours is **unresolved**. It needs a hardware
   test: set scan-remove on the radio's own menu, then read it.
7. **New-channel defaults.** When a slot was empty, the module starts from
   48 zero bytes. The CPS defaults are:
   - TOT 14 (180 s); the module writes 0 = Off
   - tail tone 1 (55 Hz); the module writes 0 = off
   - colour code 1; the module writes 0
   - channel ID BCD `01 00 00 00`; the module writes 0
8. **Empty test.** The module also treats RX frequency 0 as empty. The CPS
   uses only byte0 bits 7-6 == `01`.
9. **RX-only and TX-only.** The module maps duplex `off` to RX/TX = 1 and
   keeps the old TX frequency, which is good. It clears bits 5-4, so
   "Only TX" (2) is lost on write.
10. **Bands.**
    - The module's RX `VALID_BANDS` include 153 kHz-32 MHz and continuous
      64-999 MHz. The CPS accepts only **18-660 MHz and 840-1000 MHz** for
      channels, for RX and TX alike. Sub-18 MHz broadcast reception lives
      in the FM/SW/MW/LW preset table, not in channels.
    - The module's `TX_VALID_BANDS` (26-30, 108-174, 350-390, 400-470 MHz)
      have **no CPS basis**. The CPS has no TX table; TX limits are
      firmware plus the user band locks at CFG+142..161.
11. **Modes.** SSB decodes as USB (there is one CPS SSB value), which is
    acceptable. "NFM" is defined as FM plus band bit = 1. The CPS also
    allows AM/SSB with narrow, which the module normalises.
12. **Power.** Both use 2 levels. The module's watt values (1 W / 5 W) are
    not in the CPS.
13. **Unmodelled CPS fields.** The module does not expose tail tone, TOT,
    busy lock, scrambler, CTC/DCS type, mute code or RX/TX = TX-only. It
    preserves them on edit, except the scan bit 7 and RX/TX bits noted
    above.

### Settings

14. **APRS timers.** The module reads and writes APRS timers at
    `APRS`+21..43. That matches the CPS *decoder*. The CPS *encoder* writes
    them to `GPS`+21..43 (a CPS bug), so radios last written by the CPS may
    hold stale APRS timers and clobbered GPS alarm timers. The module's
    choice is the sensible one.
15. **Option lists.** Several module lists are generic 0-255 or 0-63
    ranges, or invented labels:
    - `RANGE_AB_C` for CFG_2+1, where the CPS has only A/B
    - voice prompt shown as 0-63, where the CPS has off/on
    - talkaround shown as off/on, where the CPS has 3 values

    Offsets agree with the CPS throughout.

## 7. Open items before a write-enabled driver

- Scan bit (6 or 7): needs a hardware read of a radio-set skip.
- Contents of block 0, of 0x1C000-0x1C0FF, of block 964, of block 1019 and
  of CFG 960-1023. Preserve all of them; never write CFG 960-1023 from a
  file.
- Meaning of the `A4` and `4A` replies (the CPS ignores them).
- Whether the radio needs any delay after END. The CPS closes the port
  immediately.
- An OEM serial capture (E3) of one read and one write.

## 8. NewChirp driver

- File `drivers/newchirp_radtel_rt1000pro.py`, driver ID `Radtel_RT-1000_Pro`
  (the same ID and 1 MiB image layout as the GPL module, so its images open).
- Read: the 187 CPS blocks in CPS order. Stricter than the CPS: a 3 s timeout
  per reply, the returned block number and checksum are checked, and a block
  is requested up to three times (a read changes nothing in the radio).
  `A4`/`4A` are reported as a refusal. END is always sent, also after an error.
- Channels: every field in 5.1 except the DMR leftovers, channel ID and mute
  code, which are preserved. SSB is shown as USB. Skip is shown from byte 3
  bit 7 (the CPS's write bit) until a hardware read settles 6 versus 7.
- Zones: shown as 250 banks (names and members), read-only.
- Write: implemented as in 4.3 (`do_upload`, `upload_frames`, with the CFG
  merge: password and bytes 960-1023 from the live block, 12-13 `CD AB`,
  14-15 `FF`) and covered by tests, but **disabled**
  (`NEWCHIRP_WRITE_DISABLED`; `set_memory` and `sync_out` refuse).
- Tests: `test/radtel_rt1000pro_driver_test.py` (fake radio).
