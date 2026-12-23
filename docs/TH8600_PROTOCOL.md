# TYT TH-8600 protocol (OEM CPS reverse-engineering report)

Driver: `drivers/newchirp_tyt_th8600.py`. Status: docs/DRIVER_STATUS.md.

Date: 2026-12-22. Method: static analysis only (installer unpacked with 7z,
.NET assembly decompiled with `ilspycmd`, raw IL checked where the decompiler
dropped calls). Nothing was executed natively; no hardware or OEM capture.
Follows `docs/REA_PLAYBOOK.md`. Paths under `cps/`, `upstream/` and `rea_scripts/` refer to the
machine-local `build_support/th8600/` working folder, which is not in Git.

Evidence labels used below:

- **E0** string/label only; **E1** static call path with constants/offsets
  (this report, unless stated); **E2** synthetic replay (the vectors in
  `rea_scripts/vectors.py`); **E3c** community hardware reports in
  `upstream/issue4851.html` (not an OEM capture); **IMG** the two community
  radio images.

## 1. CPS identity

| Item | Value |
| --- | --- |
| Download | `TH8600 New.zip` (TYT mini-CD), SHA-256 `126ac0046a71a2b8f73d3bf32a400caa40b525acfb22b57e1f6e7a1e41927651` (archived in ~/Downloads) |
| Installer | `TH8600 .exe`, Setup2Go stub with an appended ZIP at file offset 64828, SHA-256 `534b63972558551cba2af464eac4cc0785857c5f0f9b96ac6ce630a72901143a` |
| Program | `%AppDir%\TH_8600\TH-8600.exe`, 1,401,856 bytes, SHA-256 `7b228d0d90aef8c24dc4e50a08470fea54f420810e472e70f820c4810976f68f`, ZIP date 2017-05-09 |
| Default codeplug | `TH_8600\DefaulFile.icf`, SHA-256 `0654a5b9947f6f50c8a5167de4b16974f7e85bbc2b519f80ebdaff65f254566f` |
| Config | `TH_8600\setting.ini`, SHA-256 `8eb29882089e160840b0e6abf17fe650b35e2815f5ee0f0ff62932d0d17325ce` |
| Other payload | `logo.ico` (7b84552a…), `pictureBoxImag.jpg` (bb692b91…), `Usb\PL2303_Prolific_DriverInstaller_v10518.exe` (45d5fef7…, 3,175,920 B), `uninstall.exe` (a4f68a9e…) |
| Runtime | .NET Framework 2.0 (`TargetFramework net20`), C# WinForms, unobfuscated. Assembly name `TH-8600`, namespace/product `_8890DTest` ("8890DTest", © CHINA 2013) — a fork of TYT's 8890D CPS. AssemblyVersion 1.0.0.0 |
| Version shown | `Class1.SoftVer = "Ver1.2"`, `CompleteTime = "2017.05.29"` (defaults), overwritten at start-up from setting.ini: `Ver1.0`, `2016.08.05` |

Extracted tree: `cps/extracted/TH_8600/` (named payload), `cps/extracted/raw/`
(as stored), decompiled source `cps/extracted/src/_8890DTest/`, full IL
`cps/extracted/il_full.txt`.

Decompiler caveat (checked in IL): ILSpy dropped every
`Control.Invoke(new EventHandler(...))` in `TongXun.serialPort1_DataReceived`.
The IL (il_full.txt ~154761-155091) shows `Read` → `Invoke(DisplayText)`
(parse + state change) → send next command, and `Invoke(LoadCodeWindow*)` (password
dialog) before sending the password. The flow below is from the IL.

### Serial settings (TongXun.serialPortResSetPro / OpenWkorkComPro)

- 9600 baud, 8 data bits, no parity, 1 stop bit, Handshake none (default),
  **RtsEnable = true, DtrEnable = true**. The port is reopened at 9600 for
  every Read/Write session.
- Optional baud switch (see §2, `E6`) to 19200/38400/56000/57600 after the
  identity exchange.
- **The OEM Read uses the menu baud** (`FatherWin.baudradio`, loaded from
  setting.ini line `Baudradio=57600`, default install = **57600**). **The OEM
  Write never sets `BaudRadio`** (`FatherWin.WriteCommunicationPro`), so
  writes always run at **9600** with no baud command. (E1)
- The `38400` on line 3 of every `.icf` is never parsed (data rows start at
  `FielBegRow = 3`); it is not a baud setting. That explains the "34800?" note
  in the issue.
- Timeout: `System.Timers.Timer`, restarted to **3000 ms** on every send
  (`SendComDatPro`) and every parsed reply (`DisplayText`). On expiry: port
  closed, error dialog. **No retries anywhere**; any bad reply aborts.
- Receive assembly: `serialPort1.ReceivedBytesThreshold` is set to the exact
  expected reply length before each write; `DataReceived` does
  `Read(RxBuffer, 0, threshold)` once. All replies are fixed length. Echo mode
  (`Class1.GbOnlyOneLine`) is hard-wired false (only assignment: `.cctor`).
- No inter-block delay: the next request is sent from the receive handler.

## 2. Transport

Every command uses the 5-byte prefix `FE FE EE EF <cmd>`; every radio reply
starts `FE FE EF EE <code>` and must end `FD` (`DisplayText` checks the last
byte first, then the header). `26 98` appears in all session commands
(model/family code; the same constants exist in the CPS test-mode commands).

### Protocol contract

| Step | Host bytes (len) | Reply len | Reply check in CPS | Next |
| --- | --- | --- | --- | --- |
| Identify (`ConHandCom`) | `FE FE EE EF E0 26 98 00 00 FD` (10) | 36 | last byte `FD`; first 9 bytes `FE FE EF EE E1 26 98 00 00`. Bytes 29-30 copied to `ConCodeBuf`; nothing else is checked | baud≠9600 → baud switch; else password check |
| Baud switch (`SendBaudComDatPro`) | `FE FE EE EF E6 26 98 00 00 <b> FD` (11), `<b>` binary: 00=9600, 01=19200, 02=38400, 03=56000, 04=57600 | 7 | `FE FE EF EE E6 00 FD` | CPS closes the port right after `Write`, reopens at the new baud, waits for the 7-byte ack at the new rate |
| Programming password (only if ident bytes 29-30 = `34 35`, ASCII "45") | `FE FE EE EF E7 <8 ASCII chars> FD` (14) | 7 | `FE FE EF EE E6 00 FD`, else "Code Error" | enter read/write |
| Enter read (`ConEntReadCom`) | `FE FE EE EF E2 26 98 00 00 FD` (10) | 7 | `FE FE EF EE E6 00 FD` | first block at 0x0000 |
| Enter write (`ConEntWriteCom`) | `FE FE EE EF E3 26 98 00 00 FD` (10) | 7 | same | first block at 0x0000 |
| Read block (`SendReadDatAddComPro`) | `FE FE EE EF EB` + ASCII `"%04X%02X" % (addr, 0x20)` + `FD` (12) | 78 = 14 + 2·32 | last `FD`, first 5 bytes `FE FE EF EE E4`. **Address, length and checksum are not validated** | addr += 32 |
| Write block (`SendWriteDatAddComPro`) | `FE FE EE EF E4` + ASCII hex of `addr_hi addr_lo 0x20 data[32] cs` + `FD` (78) | 7 | `FE FE EF EE E6 00 FD` | addr += 32 |
| Exit (`ConEndCom`) | `FE FE EE EF E5 26 98 00 00 FD` (10) | 7 | `FE FE EF EE E6 00 FD` | done ("Succeed!") |

Wire encoding: the 6-char address/length field and the whole write payload
are **uppercase ASCII hexadecimal** (`Class1.StrToAscii` upper-cases and then
emits one byte per character). Read replies are also ASCII hex:
`DisplayText` hex-dumps the 78 bytes, drops the 5-byte header, converts byte
pairs back to characters (`AllAsciiToStr`), giving the 72-char text
`AAAA LL <64 data hex> CC`. It drops the 2 checksum characters and stores the
rest as an `.icf` row. Reply layout:

```text
RX 78 bytes: FE FE EF EE E4 | 'A''A''A''A' 'L''L' | 64 ASCII hex data | 'C''C' | FD
```

Length rule: fixed. The CPS always requests 0x20 and sets the threshold to
78. A shorter reply never completes (timeout), and a longer one leaves bytes
that corrupt the next frame. The read rows are placed into the template by
matching the returned `"AAAA20"` text (`SaveReadDataPro`), so the returned
address must be correct and its length field must be `20`. Hex letters are
compared upper-case (template rows are upper-case). Whether the radio ever
sends lower case is unknown; accept both.

Checksum (`TongXun.GetChkSum_AddrPro` + `Class1.GetChkSumPro`), E1:

```text
cs = (256 - ((addr_hi + addr_lo + 0x20 + sum(data[0:32])) & 0xFF)) & 0xFF
```

It covers the 35 raw bytes (address, length, data) before ASCII conversion.
It is computed on writes only; the CPS ignores the returned read checksum.

### Address ranges (E1, replayed in `rea_scripts/vectors.py`)

- `ConMaxReadAdrr = ConMaxWriteAdrr = 8864 = 0x22A0`, block 0x20.
- **Read**: 0x0000-0x16BF, then jumps (`IicAddress == 5824 → 6464`) to
  0x1940-0x229F. 182 + 75 = **257 blocks**. 0x16C0-0x193F and everything at or
  above 0x22A0 are never read.
- **Write**: 0x0000-0x167F, then (`IicAddress == 5760 → 6464` unless
  `Class1.EditEn`) 0x1940-0x229F. **255 blocks**. With `EditEn` (hidden band-edit mode: press `p` in
  "Frequency Range", password `8600TH` or `13636922224`) it also writes
  0x1680 and 0x16A0 (then `5808 <= addr < 6464 → 6464`). That writes the band
  table **and 0x16B0-0x16BF, the first 16 calibration bytes**.
- Write rows are taken by position (`WriteDataBuf[addr/32 + 3]`), not by the
  address text in the row.

### Differences from the beta driver (`th8600_v2025_01_05b.py`)

| Item | CPS | Beta | Verdict |
| --- | --- | --- | --- |
| Serial | 9600 8N1, DTR+RTS on; read at 57600 after `E6` (default install); write at 9600 | 9600, no control-line setup, no baud switch | 9600-only works (E3c). Keep 9600 to start; 57600 read is an optional later speed-up (fixes the "slower than factory" report) |
| `_do_ident` | accepts any 36-byte reply with the 9-byte header and `FD`; reads password flag at bytes 29-30 | requires 33 exact bytes (`…E1 26 98 00 00` + 20×`31` + `34 33 34 45`) | Beta rejects any radio whose bytes 9-32 differ, including every radio with a programming password ("45"), and gives no useful message |
| Password | `E7` + 8 ASCII chars when flagged | none | missing |
| `_make_read_frame` | ASCII `%04X%02X` | identical | same (vectors match byte-for-byte) |
| Read reply length | 78 fixed | 78 (`BLOCK_SIZE*2+14`) | same |
| Read reply checks | header, `FD`; no address/len/cs check | header and `FD` only warn; checksum over addr+len+data only warns | the beta's read checksum formula matches the CPS write formula. Make the address/length checks hard errors |
| `_make_write_frame` | checksum over **addr+len+data** | checksum over **data only** (`_calculate_checksum(data)`) | **Wrong checksum on every block** (e.g. 0x0000: CPS `26`, beta `46`; 0x1160: `CD` vs `5E`). Uploads still worked (E3c), so the radio evidently does not reject on checksum. Use the CPS formula |
| Write ack | exactly `FE FE EF EE E6 00 FD` | same (`startswith`) | same |
| Read range | 0x0000-0x16BF + 0x1940-0x229F | 0x0000-0x23FF (288 blocks) | beta also reads calibration 0x16C0-0x193F and 0x22A0-0x23FF. The radio answers (IMG), but the CPS never asks |
| Write range | 0x0000-0x167F + 0x1940-0x229F | 0x0000-0x167F + **0x1940-0x23FF** | **Beta writes 11 blocks (0x22A0-0x23FF) the CPS never writes** — unsafe (region content `19…19 FF…` on the radio, purpose unknown) |
| Skip 0x1680-0x193F | yes (normal mode) | yes | same |
| Exit | `E5`, waits for 7-byte ack | `E5`, then flushes after 5 ms | harmless but the ack may arrive later; read it |
| Retries | none | none | same |
| Progress | 257/255 blocks | 288/266 | cosmetic |

"CLONE OUT 104" on the radio display cannot be explained statically (the CPS
has no matching counter).

## 3. Memory map as decoded by the CPS

Constants: `Class1` static fields (`ConOneChDatCt = 21`,
`ConOneChNameDatCt = 10`, `ChInfNameAddr = 0x1960`, `ChinfBegAddr = 0x1180`,
`ChSkipBegAddr = 0x11A0`, `ConSetBegAddr = 0x1160`, `FreBandBegAddr = 0x1680`,
`OpenRadioNameAddr = 0x1940`, `ConFreCodeBegAddr = 0x2160`,
`ConGpsBegAdd = 0x2180`, `ConGpsSetBegAdd = 0x2280`, VFO addresses
4284…4389).

### Region map

| Range | Content | CPS R/W |
| --- | --- | --- |
| 0x0000-0x10BB | 204 × 21-byte records: 0-199 memories, 200 L1, 201 U1, 202 L2, 203 U2 (scan-edge pairs, labels from `ChInformtion.LoadFileDataDisPro`) | R/W |
| 0x10BC-0x1139 | 6 × 21-byte VFO records: 204 A-VHF ("A_150M"), 205 A-220 (unused by UI), 206 A-UHF ("A_450M"), 207 B-VHF, 208 B-220 (unused), 209 B-UHF | R/W |
| 0x113A-0x115F | unknown; radio changes 0x114A itself (05→01 after an upload, also with the OEM CPS per issue note 17) | R/W (from file) |
| 0x1160-0x117F | basic settings (below) | R/W |
| 0x1180-0x1199 | "channel valid" bitmap, 204 bits, bit `i%8` of byte `i/8` (LSB first) | R/W |
| 0x119A-0x119F | unknown (`72 49 F3 08 F1 41` in all samples) | preserve |
| 0x11A0-0x11B9 | scan bitmap, 1 = scan ("Allow"), 0 = skip, same bit order | R/W |
| 0x11BA-0x11BF | unknown (`F1 01 04 00 00 00`) | preserve |
| 0x11C0-0x129F | DTMF codes, 13 bytes each (`ConDtmfChBegAddr`) | R/W |
| 0x12A0-0x12FF | DTMF settings (`ConDtmfSetAddr`) | R/W |
| 0x1300-0x13BF | 2-tone entries, 11 bytes each (`Tone2BegAddr`) | R/W |
| 0x13C0-0x13DF | 2-tone RX (`Tone2RxAddr`) | R/W |
| 0x13E0-0x15DF | 5-tone TX, 32 bytes each (`Tone5TxBegAddr`) | R/W |
| 0x15E0-0x15FF | 5-tone settings | R/W |
| 0x1600-0x167F | 5-tone RX, 16 bytes each | R/W |
| 0x1680-0x16AF | band limits: 3 rows (VHF, 220, UHF) × {RX low, RX high, TX low, TX high}, ul32 in 10 Hz, `FFFFFFFF` = band absent (`Class2.GetRfRangPro`) | read; written only in hidden EditEn mode |
| 0x16B0-0x193F | **factory calibration** (`TestModWin.ConTetBegAdd = 5808 = 0x16B0`, `模拟参数总体调节.ConAdjTetBegAdd = 6400 = 0x1900`; IMG differs from the template in 636 bytes = unit-specific) | 0x16B0-0x16BF read; rest never read; never written in normal mode |
| 0x1940-0x195F | power-on text: line 1 (16 B) + line 2 (16 B), GBK, space padded | R/W |
| 0x1960-0x2157 | names 6-15 for records 0-203, 10 bytes each | R/W |
| 0x2158-0x215F | unknown | R/W (from file) |
| 0x2160-0x2163 | programming password, 8 DTMF digits as nibbles, `FFFFFFFF` = none (`编程密码`) | R/W |
| 0x2164-0x217F | unknown (template leftovers) | R/W (from file) |
| 0x2180-0x227F | GPS entries, 8 bytes each | R/W |
| 0x2280-0x229F | GPS settings | R/W |
| 0x22A0-0x23FF | not addressed by the CPS (radio returns `19`×27 then `FF`) | **never** |

### 21-byte channel record (ChInformtion.DisdataGridViewPro / ChgChStringPro, ChinfDetail.DisCurrChPro / ChgChStringPro)

Bit numbers: 7 = MSB.

| Byte | Field | Encoding |
| --- | --- | --- |
| 0-3 | RX freq | ul32, units of 10 Hz (`StringChgFrePro(…,5)`), rounded `MHz*100000` |
| 4-7 | TX freq | ul32, 10 Hz; `FFFFFFFF` = no TX frequency (blank in CPS) |
| 8-9 | RX tone word | ul16. bits 0-11 = value; bits 12-15 = **scrambler** index (`ScrChSet` OFF,01-08,DEF; UI hidden) |
| 10-11 | TX tone word | ul16. bits 0-11 = value; bit 12 = RX-GPS flag; **bit 14 = RX DCS inverted; bit 15 = TX DCS inverted** |
| 12 | flags A | bit0 TX inhibit; bit1 reverse; bits2-3 busy lock (0 OFF, 1 Sub/QT, 2 Carrier); bits4-5 bandwidth (0 Wide, 1 Mid, 2 Narrow); bits6-7 power (0 High, 1 Mid, 2 Low) |
| 13 | flags B | bit0 TX-GPS; bit1 talk-around ("Talk Off"); bit2 display name (CPS sets 1 iff the 16-byte name is not all spaces); bits3-4 optional signalling (0 OFF, 1 DTMF, 2 2TONE, 3 5TONE); bits5-7 squelch mode (0 SQ, 1 CT, 2 Tone, 3 CT/Tone, 4 CT&Tone; ≥5 shown as SQ) |
| 14 | flags C | bits0-3 step index (2.5, 5, 6.25, 7.5, 8.33, 10, 12.5, 15, 20, 25, 30, 50 kHz); bits4-5 DTMF PTT-ID; bits6-7 5-tone PTT-ID (0 OFF, 1 BEGIN, 2 END, 3 BOTH) |
| 15-20 | name chars 0-5 | GBK bytes, space padded |
| 0x1960+10·i | name chars 6-15 | records 0-203 only |

Tone value rule (`Class2.Rx_TxChgToSubDataPro`): `v = word & 0xFFF`;
`v > 2600` → OFF (CPS writes `0FFF`); `v > 511` → CTCSS in 0.1 Hz;
else DCS, code = octal of `v & 0x1FF`. Polarity for both directions comes
from the TX word (bits 14/15). The CPS tone list has 51 entries: CHIRP's 50
plus 62.5, and **169.9 in place of 167.9** (a TYT table typo). The combo box
is editable, so any tenths value can be stored. The DCS list is exactly
CHIRP's 104 codes.

Squelch mode is derived in the UI (`ChinfDetail.comboBox6/7/1_SelectedIndexChanged`):
no RX tone + no signalling → SQ; RX tone + no signalling → CT; signalling on →
Tone (no RX tone) or CT/Tone (with RX tone). CT&Tone is selectable by hand.

Names: 16 bytes, GBK (`hanziTOGbk_ChangePro(text, 8)`), so 16 ASCII or 8
hanzi, space padded (`StrAutoAdd0X20Pro`). Decode: a byte ≥ 0xA1 starts a
2-byte GBK char, otherwise ASCII; trailing spaces trimmed
(`GBKTOHanzi_ChangePro`). Lower case is preserved (IMG has "call v").

Valid/empty (`Class1.SavOneChgDatPro`, i < 204): non-empty → valid bit set
**and** scan bit cleared, then `SavOneChgSkipSttPro` sets the scan bit from the
Scan combo. Empty → valid bit cleared and scan bit set. Records 200-203 (scan
edges) use the same bitmaps and the name block.

VFO records (`VFO_4.DisCurrCh_XPro` / `ChgChStringXPro`): same bytes 0-14;
**bytes 15-18 = offset (ul32, 10 Hz), 19-20 = 0x0000; no name**. Shift
direction is implied by RX vs TX (`+` if TX > RX). The CPS edits only 204,
206, 207 and 209.

Known CPS bugs (do not copy): the grid editor (`ChInformtion.ChgChStringPro`)
builds byte 14 from **byte 12's** high nibble (`text.Substring(24,2)`), which
overwrites the PTT-ID bits. The detail dialog reads the TX polarity from bit 14
instead of 15. A power-on line 1 longer than 12 characters makes
`RadioSet.GetSetDataStringPro` produce a settings row longer than 32 bytes,
which shifts the bytes from 0x116C on.

### Basic settings 0x1160-0x117F (RadioSet.DisSetDataPro / GetSetDataStringPro; combo↔label mapped by control position)

| Addr | Bits | Field (CPS options) |
| --- | --- | --- |
| 0x1160-0x116B | — | copy of power-on line 1, 12 ASCII bytes, **upper-cased** by `StrToAscii` |
| 0x116C | 0-4 | squelch level (OFF, 1-9) |
| | 5-7 | sub-screen (OFF, Frequency, Voltage) |
| 0x116D | 0 | TX channel select (Last CH, Main CH) |
| | 1-2 | always written 0 by the CPS |
| | 3-4 | **power-on screen (OFF, Char String, Picture)**; values > 2 shown as 1 |
| | 5-6 | tone burst (1750, 2100, 1000, 1450) |
| | 7 | key beep (OFF, On) |
| 0x116E | 0-4 | TOT (OFF, 1-30 min) |
| | 5-7 | auto power-off (OFF, 30 min, 1 h, 2 h) |
| 0x116F | 0 | inhibit menu/background setup ("Inhibit To Setup Background Operations") |
| | 1 | inhibit initialise (reset) |
| | 2-3 | squelch tail elimination (OFF, Frequency, No Frequency) |
| | 4 | voice/menu language (Chinese, English); combo disabled |
| | 5 | left dial (Frequency, Volume); hidden unless factory mode |
| | 6-7 | PTT release tone (OFF, BEGIN, END, BOTH) |
| 0x1170 | 0-1 | LED/backlight (On, 5 s, 10 s) |
| | 2-3 | scan type (TO, CO, SE) |
| | 4-5 | display mode (Frequency, Channel, Name) |
| | 6-7 | scan resume (2, 5, 10, 15 s) |
| 0x1171 | — | CPS always writes `01` (radios read `00`); meaning unknown, preserve |
| 0x1172 | 4 | logo (Com logo, TYT logo) |
| | 6 | eliminate squelch tail with no CT/DCS (checkbox enabled only when tail elim ≠ OFF; CPS writes 0 when disabled) |
| | 7 | power-on password enable |
| | 0-3,5 | preserved |
| 0x1173 | — | preserved |
| 0x1174 | 0-3 / 4-7 | LO key / Mz key (A/B, Low, MONI, SCAN, TONE, M/V, MHZ, MUTE) |
| 0x1175 | 0-3 / 4-7 | CT key / V/M key |
| 0x1176 | 0-4 | volume 0-15 |
| | 5-7 | A/B key |
| 0x1177-0x1179 | — | preserved, unknown |
| 0x117A-0x117F | — | power-on password, 6 ASCII digits, space padded |

### Comparison with the beta MEM_FORMAT

Correct in the beta: rx/tx freq; byte 12 power/bandwidth/busy-lock/REV/TxInh
bit positions; byte 13 sqlmode/signal/display/talkoff; byte 14
step/DTMF/5-tone PTT-ID; name split 6 + 10 at 0x1960; bitmaps at
0x1180/0x11A0 and their polarity; VFO record addresses; settings at
0x116C-0x1176 (positions and options match within the used values; the CPS
fields for squelch, auto-power-off and volume are wider); band table layout;
intro lines at 0x1940.

Missing or wrong in the beta:

1. **RX DCS polarity**: the beta uses `rxtone` bit 15. The CPS stores it in
   **TX word bit 14**, and RX bits 12-15 are the scrambler. A reversed RX DCS
   written by the beta sets scrambler "08" and leaves the radio decoding
   normal polarity.
2. Tone words are not masked: `== 0xFFF` and `> 500` tests break when bits
   12-15 are set (RX-GPS, inversion flags, scrambler). Any TX word with bit 14
   (RX DCS inverted) set is misread as CTCSS "1638.x". Use `v = w & 0xFFF`,
   `v > 2600` → off, `v > 511` → CTCSS.
3. Cross-mode DCS polarity indices are swapped in `_set_memory` (RX uses
   `dtcs_polarity[0]`, TX uses `[1]`).
4. `MODES = ['WFM','FM','NFM']`: the radio values are Wide/Mid/Narrow
   (25/20/12.5 kHz class), not broadcast WFM. Map 0 → FM, 2 → NFM, and treat 1
   (Mid) as an extra setting or a third mode.
5. `set_raw("\x00"*21)` on every edit clears REV, TX-inhibit, talk-around,
   GPS flags and scrambler, and sets step to 2.5 kHz for new channels (the CPS
   template uses 12.5 kHz: `…000406`). Preserve the unknown and unedited bits instead.
6. VFO records: the beta decodes bytes 15-20 as a name; they hold the offset.
7. Scan edges 200-203: the beta ignores their valid and scan bits and their
   names (the CPS uses both).
8. Deleting a channel: the CPS also sets the scan bit; the beta leaves it.
9. Names: the beta uses `chr()` per byte. Decode GBK/ASCII as the CPS does.
10. Settings: `introScreen` at 0x1177 is wrong. The power-on screen is 0x116D
    bits 3-4, with options OFF/Char String/Picture (the beta's commented code
    has Picture/String swapped). Also missing: language (0x116F b4), left dial
    (b5), logo (0x1172 b4), intro lines 1/2 at 0x1940 and the 12-byte copy at
    0x1160, and the programming password at 0x2160. `powerOnPw` is not padded
    to 6 characters. `unky` (0x1171) should be preserved.
11. Band limits: the beta hard-codes 136-174 / 400-480. The CPS validates
    entries against the radio's own table at 0x1680, with 220 MHz enabled when
    its row is not `FFFFFFFF`.
12. `MEM_SIZE = 0x2400` comes from the template `.icf` (288 rows). The radio
    protocol range is 0x22A0.

## 4. `.icf` format and the default file

- Text, `\r`-separated rows (`\r\n` in the shipped file; written as `\r` +
  next row starting `\n`), optional UTF-8 BOM (`GetFreDefFilePro` writes one).
- Row 0 `COM1`, row 1 `#Comment=TYT INC.(C)  2013  #MapRev=1`, row 2 `38400`
  (unused). Data rows from row 3: `AAAALL` + `2·LL` hex chars, LL = `20`.
- Row index `3 + addr/32` maps to image offset `addr`. The CPS indexes rows by
  position, so a file must be contiguous from 0x0000.
- `DefaulFile.icf` has 288 rows = 0x0000-0x23FF, exactly the CHIRP image
  size (9216). A read replaces only rows whose `AAAA20` matches a reply. Rows
  0x16C0-0x193F and 0x22A0-0x23FF keep template contents.

Decoded default (rea_scripts/chans.py, dump.py): ch0 431.10000 (step 10 kHz) and ch1
145.10000 (step 12.5 kHz), High, Wide, no tones; VFOs
145.1/245.0/431.1; band table VHF 136-174 RX/TX, 220 absent, UHF 400-480;
settings `TH-8600` intro, sql 5, sub-screen Frequency, password `000000`,
intro lines "TH-8600" / "VHF_UHF"; programming password none (`FFFFFFFF`).

Layout match: both `.img` files have the same layout as the `.icf`
(image offset = `.icf` offset). Band table 0x1680-0x16AF is identical in
all three. The images differ from the template in calibration (0x16B0-0x193F,
636 bytes, same in both images = same radio) and at 0x22A0+ (radio: `19`×27 +
`FF`; template: leftover channel data). The images match the CPS decode:
`call v`/`call u` names with display bit set; bandwidth Mid on several channels.

## 5. Models, variants, identification

- The CPS has **no model or variant check**. Identity is only the 9-byte
  header `FE FE EF EE E1 26 98 00 00` plus `FD`. Bytes 29-30 = password flag
  (`34 33` "43" none, `34 35` "45" password set). Bytes 9-28 (20 × `31` on the
  sample radio) and 31-34 (`34 45 ? ?`) are ignored. The CPS initialises
  kill/stun codes (`3445`, `3533`, `3442`) but never fills them from the reply
  (verified: only `.cctor` stores `ConKiilCodeBuf`), so those paths are dead.
  The meaning of bytes 9-28 and 31-34 cannot be determined statically.
- Band variants (VHF/UHF, optional 220 MHz, "unlocked" radios, Radioddy/Retevis
  rebrands, TH-8600WP) are distinguished only by the radio's band-limit table
  at 0x1680. The CPS hint ranges (`Class1.FreBand`) are 134-174 / 200-260 /
  400-520. There are no "WP" strings in the program.
- `setting.ini` flags change the UI only: `Gpsmode` shows GPS checkboxes;
  `Factory=FactoryEn` and `testmode=TestAll` unlock tuning menus and need
  `C:/Program Files/Setting_TH8600.dll`. The "Radio Information" menu is hidden
  and has no handler.
- Power level watts are not in the CPS (labels High/Mid/Low only). The beta's
  25/10/5 W cannot be confirmed statically. The "pasted channels become Low"
  report was user error: an HT CSV with 5 W
  (issue note on 5.0 W vs 50 W), which CHIRP's `find_closest_power` maps to Low.

## 6. Recommendations for a NewChirp TH-8600 driver

Keep from the beta: 9600 8N1 session, the command bytes, the 36-byte ident
read, 78-byte ASCII-hex read framing, 7-byte acks, record layout, bitmaps,
name split, VFO addresses, the settings it already maps.

Fix:

1. Transport layer as in §2: set DTR and RTS high. Ident must check length 36,
   the 9-byte header and the trailing `FD`. Do not require bytes 9-32 (log
   them as evidence). Parse the password flag: if `45`, stop with a clear
   message, or later send `E7` with a user code. Do not attempt writes in that state.
2. Read reply: hard-fail on a bad header or `FD`, a returned address ≠
   requested, length ≠ `20`, or non-hex characters. Accept either hex case.
   Verify the checksum with the CPS formula and warn only (the CPS ignores
   it). Read the 7-byte exit ack.
3. Write frame checksum: use `256 - (addr_hi + addr_lo + 0x20 + sum(data))`.
4. Read exactly the CPS ranges (0x0000-0x16BF, 0x1940-0x229F). Keep a
   0x2400-byte image for compatibility with CHIRP/beta `.img` files and
   `.icf` import, but never transmit outside the write list.
5. Decoder fixes 1-12 from §3. Preserve all bits the driver does not model.
6. Valid bands from the image's 0x1680 table, falling back to 136-174 /
   400-480; enable 220 MHz only if its row is set.
7. Add `.icf` import/export (positional rows, BOM-tolerant).
8. Optional later: the 57600 read speed-up (`E6 04`, reopen, 7-byte ack),
   only after a capture or hardware confirmation of the switch timing.

Write safety rules:

- Write only 0x0000-0x167F and 0x1940-0x229F, in ascending 0x20 blocks, as
  the CPS does. **Never write 0x1680-0x193F** (band table and factory
  calibration) or **anything ≥ 0x22A0**. Do not offer the EditEn band-table
  write at all, because the CPS's own version also writes the calibration
  bytes 0x16B0-0x16BF.
- Upload only an image that came from a read of the connected radio
  (or a NewChirp-created image whose 0x1680-0x16AF band table matches the
  radio's ident session). Abort before entering write mode if the ident
  header or password flag is wrong.
- Abort on the first non-ack, as the CPS does. Always send `E5` on exit.
- Before write: check every channel and VFO frequency against the image's band
  table, and check tone values (CTCSS 512-2600 tenths, DCS ≤ 0x1FF).
- Keep the driver Experimental until a physical read is compared with OEM CPS
  output and a channel edit reads back after a power cycle (E4/E5). The beta's
  community upload reports (issue 4851) are E3c and do not count.

Unknowns (static analysis cannot settle these): meaning of ident bytes 9-28
and 31-34; whether the radio validates the write checksum (evidence says no);
what the radio does with the `E6` baud switch timing; content and purpose of
0x113A-0x115F, 0x119A-0x119F, 0x11BA-0x11BF, 0x1171, 0x1177-0x1179,
0x22A0+; watt values; whether 167.9 Hz (absent from the CPS list) is accepted;
detailed field layout of the DTMF/2-tone/5-tone/GPS blocks (addresses and
record sizes only are listed above).

## Files

- `cps/extracted/` — payload, decompiled source, IL.
- `rea_scripts/icf.py` (`.icf` parser), `cmp.py` (image/template diff),
  `dump.py` (hex dump of ranges), `chans.py` (CPS-rule channel decoder),
  `vectors.py` (read/write frame, checksum and block-sequence replay vs the beta).
  Run with `python3 -I`.
