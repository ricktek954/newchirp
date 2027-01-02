# NewChirp driver work ledger

Generated from `database/driver_work/` by `python3 scripts/driver_work.py export`.

Use `python3 scripts/driver_work.py show <id>` for event history.

## Abbree

### AR-152 Pro

- **#w-20261209-2bdd bug | awaiting_user | normal:** No response with the UV-5R model
  Windows 1.0.90 COM4, Baofeng UV-5R model, radio settings read: no byte back to any UV-5R handshake. The original AR-152 is a UV-5R clone; Baofeng's BF-UVs Pro CPS v1.4.7 lists an AR-152 among its PROGRAMCOLORPROU (UV-17 Pro family, 115200) radios. Asked the owner to try the UV-17 Pro and 5RH Pro models and to reseat the plug.
  Source: `mailbox:UID 1364` 

### AR8118

- **#w-20261227-e2f0 bug | fix_committed | normal:** Linux: no HID access, and [Errno 71] writing right after a read
  Ubuntu owner needed a hand-made udev rule for hidraw, and had to power-cycle the radio between a read and a write because PROGRAM_REQUEST failed with EPROTO.
  Source: `forum` forum:ABBREE AR-8118 Ubuntu NewChirp (2026-12-27)
- **#w-20261227-7de1 bug | pending_validation | high:** Write refused on radios with opened band limits
  macOS 1.0.105/1.0.106: read works (40 channels), write stops with 'This image has no AR-8118 settings from a radio read'. The radio stores 110-299.9999 and 300-590 MHz; the blank-image check only accepted 100-200 and 300-600 MHz.
  Source: `email` mailbox UID 1771, 1789
- **#w-20261227-4e88 bug | pending_validation | normal:** Web Programmer reads but cannot reopen the radio to write
  The radio restarts when a session ends, so the browser's HIDDevice is dead and open() fails before the write or before the read-back. Separately, a deleted channel's leftover bytes caused a false read-back mismatch.
  Source: `email` mailbox UID 1798
- **#w-20270102-81e4 bug | released | high:** GMRS radio with equal VHF/UHF limits refused on write
  462.55-467.725 MHz in both bands failed the blank-image check. Each pair is now checked on its own, desktop and web. Owner's file passes offline.
  Source: `email` mailbox UID 1971
- **#w-20261223-cf1f enhancement | pending_validation | normal:** AR-8118 radio settings page
  Owner asked for a settings tab like the UV-5R's (UID 1655). Driver exposes channels only (has_settings False); settings live at 0xB000+ per docs/ABBREE_AR8118_PROTOCOL.md
  Source: `email` mailbox:UID-1655
- **#w-20261126-044a new_driver | released | normal:** Support request: Abbree AR8118
  Requested via a Baofeng 5RM bug report (no other details). Not in CHIRP (Abbree AR-518/AR-63/AR-730/AR-869 are) and no public CPS found. Asked for label photo/FCC ID, firmware, and the programming software that came with it.
  Source: `email` mailbox:UID 1035

## Ailunce

### HD2

- **#w-20261201-d219 new_driver | fix_committed | normal:** Ailunce HD2 stock-firmware driver from contributor's MIT open-source CPS
  Contributor's TypeScript CPS (MIT) reads/writes the full HD2 codeplug on stock V3.1.9 with power-cycle read-back. Protocol documented in PROTOCOL.md (CRC-16/ARC byte-swapped). Plan: protocol layer read-only first, then capture-documented field map.
  Source: `email` mailbox:UID 1160

## Alinco

### DJ-W70T

- **#w-20261228-a95c new_driver | open | normal:** DJ-W70T support
  Owner request. Not in CHIRP or NewChirp. No programming software located yet.
  Source: `email` mailbox:1878

### DR-735

- **#94 bug | pending_validation | high:** DR-735T read fails after about one second on MX Linux
  Forum report: NewChirp sees the USB serial port but Read from radio fails after ~1 s. Stock CHIRP alinco_dr735t driver skips the OEM AL~ wake, accepts only DR735TN/TE, uses the bridge's 0.25 s timeout (OEM 500 ms) and calls exit(1) on a short block. Reverse engineering DR-735 Memory Editor 0.06 for a full override.
  Source: `forum` newchirp.net forum topic 56 post 194

## AnyTone

### 5888UV

- **#w-20261212-9e3e bug | fix_committed | normal:** 588UVN: 658 blank slots fail to decode (flag nibble 4, data all FF)
  Linux 1.0.94 /dev/ttyACM0: ident 588UVN; every flag nibble is 4, blank slots are 32 FF bytes; stock tune_step index fails. Image SHA-256 946c6ab08cfa6ec6ad663f39fc9cd3d4f31042487edbfc2ac32f757d2d472524.
  Source: `email` mailbox:UID 1429
- **#34 maintenance | experimental | normal:** Current driver status
  Transport: Stock AnyTone clone serial. Read: Stock CHIRP driver. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental compatibility override.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:58

### 778UV VOX

- **#w-20261120-9d64 bug | released | normal:** PROGRAM comes back echoed in terminal caret notation on /dev/ttyACM0
  1.0.63 Linux: reply to PROGRAM was 'T^@^@^@^@^@^@^_^ST^PROGRAM' (26 bytes) instead of QX 06. Caret notation is a Linux terminal echo, so ttyACM0 is not answering as the radio (wrong device, a getty/ModemManager on the port, or an echoing cable).
  Source: `email` INBOX:829
- **#w-20261204-1e3f bug | fix_committed | normal:** CSV with cToneFreq 0.0 on Tone channels stops every write
  Linux 1.0.86: 'Could not prepare channel 1 (VK4RSC): 0.0 is not a valid value for ctone'. Spreadsheet-edited CHIRP CSV; Tone channels with 91.5 uplink and 0.0 downlink. Bridge passed unused tones to CHIRP, which validates them.
  Source: `email` INBOX:1232,1233,1236
- **#w-20261205-886c bug | fix_committed | normal:** Linux: right-hand side of the window off screen
  Linux X11 1.0.87: layout cut off at the right. Window opened at 1280x720 without a screen clamp, and a restored size stayed as the view's minimum. Also asked how to set scan/skip (Scan column Include/Skip).
  Source: `email` mailbox:UID 1272
- **#w-20261206-3ad0 bug | hardware_tested | normal:** Channel marked in use with an erased (all FF) record cannot be decoded
  Linux 1.0.88: every read reports 'Some channels couldn't be decoded' for channel 200 (unknown ctcss tone value: ff); the whole record is 0xFF but its occupied bit is set, likely from a supply-voltage drop at the end of an earlier write. The bridge protects the slot, so it cannot be reprogrammed.
  Source: `email` mailbox UID 1289
- **#w-20261219-e157 bug | released | normal:** Linux ttyACM0: PROGRAM got noise + echo and no QX 06; radio hung mid-read
  1.0.97 Debian: caret noise + echoed PROGRAM, no QX 06 (1576); read stopped mid-way at block 0x3030 (1577); radio stuck in PC mode, echo only (1578). Trace mislabelled good 26-byte blocks (4 echo + 22) as incomplete.
  Source: `mail` mailbox UIDs 1576-1578

### AT-779

- **#w-20270102-a274 enhancement | awaiting_user | normal:** 4 m AT-779 is only reachable as Retevis RT98; owner picked 779UV and the read failed
  CHIRP retevis_rt98 accepts AT-779V/U/W (W = 66-88 MHz) at 9600 baud and handles command echo. After the owner confirms, list AT-779 under AnyTone in the picker and on the website.
  Source: `email` mailbox:UID 2014

### AT-779UV

- **#w-20261221-ef99 new_driver | closed | normal:** AnyTone AT-779UV support (owner tried the 778UV profile; PROGRAM unanswered)
  Source: `email` mailbox:UID 1606

### AT-D168UV

- **#w-20261205-b3b9 new_driver | fix_committed | normal:** Support the AT-D168UV (read-only first)
  Owner offered to test (UID 1266). Shared AnyTone session over STM32 USB serial; D878UV channel/zone map. Evidence: official D168UV CPS 1.07 (address constants), QDMR fb9c96af D168UVCodeplug/AnytoneSTM32Interface. Read-only until a physical read and write/read-back.
  Source: `email` mailbox:UID 1266

### AT-D578UVIII Plus

- **#w-20261123-60bd bug | fix_committed | high:** Channels 129+ used a 1000-per-bank layout; QDMR/CPS layout is 128 per bank
  Found while adding the D878UVII. Channel 129 was read/written at 0x00802000 (channel-extension area) instead of 0x00840000. Reads of channels 129+ wrong; a write could overwrite extension records. Desktop and Web Programmer fixed. No hardware reports affected.
  Source: `analysis` QDMR fb9c96af d868uv_codeplug.cc:1618
- **#w-20261128-7604 bug | awaiting_user | normal:** Linux 1.0.79: port reported denied/in use after the read was already transferring
  Ubuntu 24.04, /dev/ttyACM0: read started 17:43:38, transfer began ~17:46:07 (184 frames in 5 s), then a permission-denied/in-use error at 17:46:15. The port had opened, so dialout is unlikely; suspect the device dropping and re-enumerating or ModemManager grabbing the CDC-ACM port. The message wrongly says "could not open".
  Source: `email` mailbox:UID 1082
- **#35 maintenance | experimental | normal:** Current driver status
  Transport: D578UV CPS serial, 115200 8N1. Read: 4000 channels + zones. Write: Yes, offline-tested. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:59

### AT-D878UVII Plus

- **#w-20261124-24b4 bug | awaiting_user | normal:** No answer to PROGRAM on Windows COM9
  Windows 10 (19045), 1.0.71, COM9: read stopped at 'Radio returned 0 of 3 bytes while entering program mode'; trace shows PROGRAM and END with no response at all, so the radio never saw the command. Same session as QDMR (PROGRAM -> QX06 at 115200). Likely port/cable/GD virtual COM driver; first desktop read attempt of this experimental read-only driver.
  Source: `email triage 2026-11-24` INBOX:971
- **#w-20261219-7fa4 bug | released | normal:** D578UV read with the D878UVII model: error did not name the model to choose
  ID reply D578UV V111; message said only 'expected D878UVII family'.
  Source: `mail` mailbox UID 1572
- **#w-20261123-2772 new_driver | experimental | normal:** Support the AT-D878UVII Plus (read-only first)
  Forum feature request (topic 'Can you configure a connection to Anytone AT-D878UVII PLUS', 2026-11-21). Owner tried the AT-D578UVIII Plus profile: the radio rebooted harmlessly (driver refuses non-D578 model IDs and leaves PC mode). Same AnyTone serial protocol; different memory map. Plan: official D878UVII Plus CPS REA cross-checked with QDMR's D878UV2 codeplug; read-only driver, website catalog entry and Web Programmer profile.
  Source: `forum` forum:878UVII-feature-request-2026-11-21

### AT-D890UV

- **#w-20261230-d2d7 new_driver | open | normal:** AT-D890UV support request
  Identifies as D890UV, V100. The D878UVII driver refuses it and leaves PC mode; the restart afterwards is normal. CPS not analysed.
  Source: `email` mailbox:1913

## Arcshell

### AR-5

- **#w-20261207-504e bug | awaiting_user | normal:** AR-5 not found in the picker; BF-888 read on COM3 ended with port not available
  Windows 1.0.80: Retevis RT22 works; Arcshell AR-5 not listed (CHIRP alias of BF-888, listed in the picker since 57077570b). BF-888 reads on COM3 ran ~10 s then 'COM3 not available'.
  Source: `mailbox UID 1326` 

## Bajeton

### BJ-9000

- **#w-20261216-542f bug | awaiting_user | normal:** nicFW950 read on Linux: no answer (Serial timeout 0 of 2 bytes)
  Linux 1.0.96 /dev/ttyUSB0: two 7-byte requests, silence. Check port, cable seating and that nicFW 950 is installed.
  Source: `email` mailbox:UID 1490

## Baofeng

### 5RH Pro

- **#w-20261201-df5f bug | released | normal:** Read fails on a short block (4086 of 4100 bytes at block 6)
  Windows 1.0.80 COM5, 5RH Pro GPS: six good blocks then 14 bytes missing. CPS fails here too. Driver and Web Programmer now re-request a short read block up to twice (writes never retry).
  Source: `email` mailbox:UID 1166
- **#w-20261201-1d6c bug | awaiting_user | normal:** Settings write: Windows reports COM9 reserved after a completed channel write
  Windows 1.0.80: 63-channel write OK, settings write 6 min later failed opening COM9 (in use). Stale port after the radio restarts suspected; underscore in radio name is valid.
  Source: `email` mailbox:UID 1174
- **#w-20261206-f9ed bug | fix_committed | high:** Comment on a zone channel appears on the same channel in every zone
  Desktop 1.0.86, 5RH Pro (radio c2_0_09 / v1_0_4): adding a comment to a channel in one zone copies it to that channel number in all other zones. Also suggests in-row editing of power without opening the channel.
  Source: `email` mailbox UID 1290

### 5RH Pro / UV-5RH Pro / UV-5RH Plus / UV-5RM Plus v2

- **#84 bug | fix_committed | high:** Upload receives one-byte response after successful read
  NewChirp 1.0.57 read 21 channels from the radio, then the unchanged upload stopped on two 16-byte commands with incomplete one-byte responses.
  Source: `email` INBOX:718
- **#w-20261228-01c9 enhancement | released | normal:** Middle transmit power
  Forum request. The radio has Low, Middle and High; Baofeng's CPS shows two. NewChirp also turned a stored Middle into Low on edit.
  Source: `forum` forum:UV-5RH PRO Transmit Power 2026-12-27
- **#27 maintenance | experimental | normal:** Current driver status
  Transport: UV-5RH v2 encrypted clone serial, 115200 then 19200 8N1. Read: 640 channels + 10 zones, offline-tested. Write: Full image, offline-tested. Settings: Basic settings and zone names. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:51

### 5RM

- **#95 bug | released | high:** Upload fails on a slot with an out-of-range extra (PTT-ID 0xFF)
  macOS 1.0.58 CSV write: 'Failed to load pttid value 0: Value for 255 is out of range' then 'Could not prepare channel 7 (GMRS-21): None is not in list'. A programmed slot held PTT-ID 0xFF; the uninitialized extra made stock set_memory fail and blocked the whole upload.
  Source: `email` INBOX:783
- **#96 bug | awaiting_user | normal:** Every action fails instantly with 'Reported error: 1' on macOS 12
  NewChirp 1.0.54 on macOS 12.7.6: model-info (instructions) failed in ~50 ms with message '1' for read, write and settings. Not reproducible with the 1.0.54 bridge here; bundled Python minos is 10.15/11. Error text was an exception argument only.
  Source: `email` INBOX:785
- **#97 bug | closed | normal:** No response on both radios after writing a copied channel list
  Windows 1.0.57 COM7: PROGRAMBFNOR no response on radio 2 and then on the previously working radio 1, so the cable/port path rather than either radio. Reporter also asked how to select all channels (no Ctrl+A).
  Source: `email` INBOX:773,774
- **#w-20261122-ae46 bug | awaiting_user | normal:** First connection: PROGRAMBFNOR unanswered on COM3 (cable/port)
  Windows 1.0.66: three reads, each PROGRAMBFNOR with no response in 1.5 s; nothing reached the driver. Same pattern as closed #97 (cable/port). The 5RM now gets the UV-5R Mini port/cable checklist instead of bare 'No response from radio'.
  Source: `email` INBOX:891
- **#w-20261129-7f0b bug | awaiting_user | normal:** AR-5RM: COM3 read stalled at 1%, then COM4 not available
  Windows 1.0.79; notes 'program A BAOFENG AR-5RM' (catalog: use 5RM). COM3 read started and stalled ~50 s at 1% (no error logged); retry on COM4 failed because COM4 does not exist.
  Source: `email` mailbox:UID 1112
- **#w-20261209-0848 bug | awaiting_user | high:** Web Programmer UV-17 family: one tone written to both TX and RX; TX-only repeater tone lost on edit
  Web baofeng-web.ts read only rxtone (bytes 8-9) and wrote it to rxtone and txtone; split tones could not be set and a TX-only tone was erased when the channel was edited. Fixed: both tones decoded/written, independent TX/RX editor for the uv17 protocol (20 profiles). Desktop uses CHIRP's uv17Pro driver and is unaffected.
  Source: `github` github:ricktek954/newchirp#35
- **#w-20261221-edad bug | closed | normal:** AR-5RM: PROGRAMBFNOR unanswered on COM14 (cable/port)
  Source: `email` mailbox:UID 1605
- **#w-20261225-0b16 bug | awaiting_user | normal:** macOS: only the cable's echo (0x50) to PROGRAMBFNOR; radio silent
  macOS 1.0.101 (UID 1723), reply in 0.00 s = cable echo. Advised seating the plug fully, radio on, volume up.
  Source: `email` mailbox:UID 1723
- **#w-20261228-90d3 bug | awaiting_user | normal:** Windows error 31 opening COM3
  Windows 1.0.106: the USB serial driver reports a device failure; radio never contacted.
  Source: `email` mailbox:1817

### 5RX

- **#89 bug | awaiting_user | normal:** No response on macOS serial adapter
  NewChirp 1.0.56 received no response to its seven-byte identity command on a macOS usbserial adapter. Confirm the radio mode, cable voltage, adapter driver, and OEM CPS behavior.
  Source: `email` INBOX:736
- **#w-20261123-2763 bug | fix_committed | high:** Read fails: No attribute power in struct memory
  NewChirp 1.0.68 Windows read completed, then decode failed. Stock BaofengCommonHT.get_memory logs _mem.power (nonexistent) when lowpower is not 0/2 on tri-band radios, raising AttributeError. Affects 5RX, UV-S9X3, BF-A58S and any BaofengCommonHT radio with an out-of-range value; also unfixed upstream. Meaning of values 1/3 unknown (no image, CPS not obtainable from BTECH page without a browser).
  Source: `email` INBOX:922
- **#w-20261124-c2eb bug | awaiting_user | high:** Read decodes fail: invalid CTCSS word 6532.8 (rxtone 0xFF30)
  Windows 11 (build 26340), 1.0.71, COM3: read completed (power fix working) then decode failed: '`6532.8' is not a valid value for `ctone''. Stock BaofengCommonHT decodes any tone word >= 0x0258 as CTCSS value/10. Settings also logged 'Failed to load scode value 0: Value for 15 is out of range' (non-fatal). No .img attached.
  Source: `email triage 2026-11-24` INBOX:969

### BF-888HD

- **#w-20261228-141f new_driver | awaiting_user | low:** BF-888HD support request (digital radio)
  BF-888 driver gets no answer. Label: BF-888HD, 400-480 MHz, FCC ID 2AJGM-888HD; the FCC grant lists equipment class Digital Radio with 10K3G1D/10K3G1E and 9K94F3E. No programming software found online or in the CPS archive.
  Source: `email` mailbox:1746,1865

### BF-F8HP

- **#w-20261123-e801 bug | released | normal:** Write never completed, later attempts found the port reserved
  Windows 1.0.67: read and two writes worked; a write started 04:37 logged no completion; later attempts failed 'port reserved by another program', consistent with a hung bridge still holding COM3.
  Source: `email` INBOX:920
- **#w-20261124-c288 bug | closed | normal:** COM5 unavailable: Prolific PL2303TA driver refuses Windows 11
  Windows 11 (build 26300), 1.0.71: 'could not open COM5'; reporter notes Device Manager says the Prolific PL2303TA does not support Windows 11. User-side cable driver, FAQ #cable-driver.
  Source: `email triage 2026-11-24` INBOX:966
- **#w-20261211-e4f2 bug | closed | normal:** BF-F8+ read on COM1 (built-in port), works in CHIRP elsewhere
  Windows 1.0.92: COM1 selected; all idents unanswered. Same radio reads in CHIRP as BF-F8HP on another PC.
  Source: `email` mailbox:UID 1419

### BF-F8HP-PRO

- **#100 bug | fix_committed | normal:** Zones not shown; radio scans all channels as one zone
  Forum topic 95 (1.0.58): zones (fixed 100-channel blocks) could not be seen or chosen, and the radio scanned every channel together. Stock CHIRP StaticBankModel sized banks with '/', raising TypeError, so the bridge dropped the zone model for 13 fixed-zone radios. Scanning across zones is controlled by the radio's Scan Zone Linking / Scan Link Zone 1-10 settings, which NewChirp exposes.
  Source: `forum` newchirp.net forum topic 95
- **#w-20261201-97fd bug | awaiting_user | normal:** Second write right after a completed write: no answer to PROGRAMBF
  macOS 1.0.80: reads and a 34-channel write OK; 90-channel write ~2 min later got no reply to the start command. Likely radio not ready; asked to power-cycle and retry.
  Source: `email` mailbox:UID 1169
- **#w-20261225-c92d bug | awaiting_user | normal:** PROGRAMBF answered with single 0xAA; one read in six worked, write failed
  Windows 1.0.100 COM3 (UID 1716). Intermittent: five reads got 0xAA in 0.14 s, one read succeeded, both writes got 0xAA. Advised power-cycle before each session, reseat plug, close other programs.
  Source: `email` mailbox:UID 1716
- **#w-20261216-d04a enhancement | fix_committed | normal:** Import RadioReference.com frequency CSV
  Rejected as not CHIRP format: Frequency Output/Input, Alpha Tag, PL Output/Input Tone, Mode columns.
  Source: `email` mailbox:UID 1487

### BF-V12D

- **#25 maintenance | experimental | normal:** Current driver status
  Transport: CPS-derived P3107 clone serial, 9600 8N1. Read: Original-firmware sequence traced; hardware pending. Write: Stock image/upload path. Settings: Stock channel decoder. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:49

### DM-32UV

- **#72 bug | fix_committed | high:** Airband receive-only validation
  Accept 108-136 MHz only when duplex is Off.
  Source: `email triage` 2026-11-16
- **#w-20261121-ab4d bug | released | high:** Write after inserting/moving a channel: blank channel left above it, write froze mid-upload
  Linux (Manjaro, KDE Wayland) 1.0.64: inserting a channel, or moving a channel added at the end up, then writing leaves a blank slot above the inserted channel; the write froze partway and needed a force quit; the radio rebooted and recovered. CPS cleanup restored the radio.
  Source: `email triage 2026-11-21` INBOX:863
- **#w-20261121-6314 bug | pending_validation | normal:** Channel names show leftover text after the NUL terminator ('Channel 1<NUL>t Mode')
  Forum file drop 12 (CSV, 43 channels) shows 9 names with a NUL followed by old bytes, e.g. 'Channel 1\x00t Mode' and 'RPT 15\x00 23'. Stock CHIRP's get_memory only strips trailing NUL/FF/space, so the leftover text shows in NewChirp and in CSV exports; zone get_name and the settings channel-name choices had the same trailing-only strip. The reporter described it as 'adds test to first channel on read'.
  Source: `forum file drop 12, 2026-11-20` forum-file-drop:12 sha256:8b526f78bb13ce4cb7a7e5a05a0dbebce6fbe42ae79b68c51caad4fffa8e40fb
- **#w-20261122-f1fb bug | released | normal:** Frequencies off the tuning-step grid (145.16375 MHz) flagged as unprogrammable
  Linux 1.0.68: reading a codeplug built elsewhere flagged 30 channels, e.g. 145.163750 MHz -> nearest 145.165. The radio holds the frequency; the driver sets has_nostep_tuning (10 Hz storage), which CHIRP's validate_memory honors, but the bridge never exported it and the app's pre-write check applied the 2.5-100 kHz steps. Affects every has_nostep_tuning radio (22 driver files).
  Source: `email` INBOX:895 <84f2a5ed-80a4-2f1a-f7de-971c3e81b271@newchirp.net>
- **#w-20261123-9a28 bug | closed | normal:** Firmware DM32.00.01.048: tone 0x3E08 decoded as 3e8 Hz, whole read failed
  Read completed; decode failed with 30000000.0 not valid for rtone. 0x3E08 is not BCD; stock formats it as '3e08' and parses scientific notation. CPS v1.60 offers CHIRP's 50 tones; OEM data from another radio stores BCD. Image not attached.
  Source: `email` INBOX:907
- **#w-20261128-5455 bug | released | normal:** Write stops on one short 4 KiB flash read ("Bad reply reading flash at 020000")
  macOS 1.0.77, firmware DM32.NRF.01.049, CH340-style /dev/cu.usbserial: two full reads succeeded, then during the write one 0x1000-byte flash read returned 4007 of 4102 bytes after 5 s and the stock driver stopped. Reads are idempotent; the block read is now retried up to 3 times.
  Source: `email` mailbox:UID 1087
- **#w-20261128-569b bug | awaiting_user | normal:** Every PSEARCH answered with a single '-' (0x2D) on Linux 1.0.37
  Ubuntu, /dev/ttyUSB0, NewChirp 1.0.37 (very old). Radio answers each of 5 PSEARCH probes with one byte 0x2D. OEM CPS v1.60 (0x402aa2) sends PSEARCH, reads 8 bytes in 500 ms, requires byte 0 = 0x06, retries 5 times, so it would also fail: radio-side refusal, not a driver defect. Ask to update to Linux 1.0.81, power-cycle, and try the OEM CPS with the same cable.
  Source: `email` mailbox:UID 1104
- **#w-20261205-00bd bug | awaiting_user | normal:** macOS: Bluetooth port /dev/cu.BLTH selected instead of the cable
  macOS 15.8.3, 1.0.85: reads on /dev/cu.BLTH failed (no serial device at that path); owner suspected the Bluetooth port. Sent macos-port steps.
  Source: `email` mailbox:UID 1265
- **#w-20261206-c2a5 bug | awaiting_user | normal:** PSEARCH replies garbled on the first read (COM3), retry read 32 channels
  1.0.86, firmware DM32.01.L01.048. First read: PSEARCH answered with partial/garbled echoes (50 53 45 41 52 43 48, ff, 50 53 45 41 52 f3) and timed out; a read ~1 min later completed with 32 channels. Note: 'transfer from one radio to another'. Image attached, SHA-256 b94c9224463a3e0afc7d19a2fa5db5b6905d5e47162574f641504a7dcc6d069f.
  Source: `email` mailbox UID 1293
- **#w-20261210-755c bug | fix_committed | normal:** Analog channel carrying DMR TX admit 'Always' stops every write
  Windows 1.0.91, firmware DM36.NRFB.01.020, COM4: channel 1 (W4AC, FM) carried the DMR-only TX admit Always; prepare failed with 'Always is not valid for this setting'. Reproduced from the attached image (SHA-256 6a28b270aa0546b99aea7e2331f1b1c067bf4692a3d20416caa9e7b43c758410).
  Source: `email` mailbox:UID 1378
- **#w-20261211-6a23 bug | awaiting_user | normal:** Writes on COM5/COM9 get no PSEARCH reply (same owner wrote fine on COM4 on Dec 9)
  Windows 1.0.92, firmware DM36.NRFB.01.020: four writes of a RepeaterBook CSV, PSEARCH unanswered x5 each; owner calls it 'locks at 10%'. Same reporter as UID 1378, whose COM4 reads and writes completed. Image SHA-256 66206c6a8de4bf095bc6cff25d56a8c6717f8e0e8c203c9587cd15393dba9026.
  Source: `email` mailbox:UID 1421, 1422
- **#w-20261211-a94a bug | awaiting_user | normal:** Single 06 reply to PSEARCH, then silence (COM4, after PTT+SK2 power-on)
  Windows 1.0.92: one PSEARCH answered with 06 only after 5 s, the rest silent. Owner tried powering on with PTT+SK2 (bootloader keys) and mentions using 'Wavex' with this cable.
  Source: `email` mailbox:UID 1417
- **#w-20261217-4eff bug | fix_committed | normal:** Write stops: 'Bank 3 is no longer available' when the last zone's only channel is moved or deleted
  macOS 1.0.94, DM32.NRFB.01.050: image has zones HAM Repeaters and Repeaters (ch 19 only); clearing slot 19 removes the zone, then the unchanged spare 'New zone' entry 3 is missing in apply_mapping_payload.
  Source: `email` mailbox:UID 1525
- **#w-20261219-8d19 bug | released | normal:** NRF.01.049 on macOS: radio stops mid flash page, then silent; reported as CH340 corruption
  UIDs 1549/1550 (072000/073000, 4076-4085 of 4102 bytes) and 1558 (00b000 during write). Header intact, so not bit corruption; retries heard nothing.
  Source: `mail` mailbox UIDs 1549, 1550, 1558
- **#w-20261221-241f bug | awaiting_user | normal:** 1.0.81 Windows COM5: PSEARCH unanswered
  Source: `email` mailbox:UID 1608
- **#w-20261221-90ff bug | awaiting_user | normal:** 1.0.79 Windows COM3: every PSEARCH answered with one 0x2D byte
  Source: `email` mailbox:UID 1610
- **#w-20261221-68da bug | awaiting_user | normal:** 1.0.99 COM5/COM8 PSEARCH unanswered; open tab is 'Baofeng UV-32 (WaveX)' (possible wrong model)
  Source: `email` mailbox:UID 1616
- **#w-20261225-a656 bug | closed | normal:** Linux ttyUSB0 denied: user not in dialout group
  Linux 1.0.100 (UID 1706); reporter fixed it with usermod -aG dialout (UID 1709). Also asked whether baud must be set by hand (no: driver sets it).
  Source: `email` mailbox:UID 1706
- **#w-20261228-9d1c bug | awaiting_user | normal:** macOS 1.0.56, firmware DM36.NRFB.01.020: read stops on a short block at 010000
  Block 80 returned 4063 of 4102 bytes after 5 s; the rest of the read was clean. 1.0.56 predates the block retry (1.0.78) and the clearer handling (1.0.98).
  Source: `email` mailbox:1862
- **#w-20270102-7acc bug | released | normal:** Bank 3 is no longer available when an earlier zone is left empty
  Clearing unused slots empties zones 2 and 3 and the radio drops both; zone 3 then cannot be made while zone 2 stays empty. The bridge now recreates the empty zones first (also WaveX and OpenDMR). Reproduced with the owner's file.
  Source: `email` mailbox UID 1993
- **#24 maintenance | experimental | normal:** Current driver status
  Transport: CHIRP DM-32UV serial protocol, 115200 8N1 + DTR/RTS. Read: Stock CHIRP driver; receive-only airband accepted. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:48
- **#91 release | awaiting_user | normal:** Windows SmartScreen cancels update download
  A Windows 11 user reports that the new-version download is cancelled because the installer is not commonly downloaded. Collect the exact browser warning and downloaded filename; no radio driver defect is indicated.
  Source: `email` INBOX:739

### DM-32UV (N2UGS firmware)

- **#w-20261227-9d14 new_driver | awaiting_user | low:** N2UGS firmware support request
  WaveX profile gets no answer on N2UGS firmware. Need documentation of its cable protocol.
  Source: `email` mailbox UID 1790

### DM-32UV (OpenDMR firmware)

- **#w-20261226-e0cd new_driver | experimental | normal:** Baofeng DM-32UV (OpenDMR firmware)
  Asked about in a YouTube comment. Experimental channel and zone driver for OpenDMR 0.13.1, built from its source and web CPS 0.15.1; desktop, Web Programmer and Android. Offline-tested only.
  Source: `youtube` 

### DM-32UV (WaveX firmware)

- **#w-20261226-a806 new_driver | awaiting_user | normal:** Baofeng DM-32UV (WaveX firmware)
  Asked about in a YouTube comment. Experimental channel and zone driver for WaveX 1.7/1.8, built from the WaveX 1.8 source; offline-tested only.
  Source: `youtube` 

### GM-21

- **#80 bug | awaiting_user | normal:** No response to known handshakes
  Support diagnostics sent; waiting for cable, COM-port, and OEM programmer comparison.
  Source: `email` INBOX:701
- **#33 maintenance | experimental | normal:** Current driver status
  Transport: UV-17-family serial; GM-5RH and UV-17Pro GPS handshakes. Read: Stock CHIRP driver. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental compatibility override.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:57

### GM-32

- **#86 bug | hardware_tested | high:** GMRS repeater TX and RX tones decode blank
  NewChirp 1.0.57 read 33 channels but omitted TX and RX tones on a GMRS repeater channel. Capture raw NewChirp .img and CPS source data for the same unmodified channel.
  Source: `email` INBOX:725
- **#23 maintenance | experimental | normal:** Current driver status
  Transport: UV-32 clone serial, 115200 8N1. Read: Yes. Write: Yes. Settings: Yes, including bank names. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:47

### GT-3

- **#w-20261227-04fa bug | fix_committed | normal:** Web Programmer GT-3 backup does not open in the desktop app
  Image metadata names the model "GT-3, GT-3 MK II (use UV-5R)", which the desktop has no driver ID for. Save the CHIRP model (UV-5R) in the metadata and accept existing files.
  Source: `email` mailbox UID 1754

### GT-5R

- **#w-20261205-6ef8 bug | awaiting_user | normal:** Read on COM6 stalled (5RM model), then COM4/COM5 not available (GT-5R)
  Windows 1.0.85: tried Baofeng 5RM on COM6 (stalled at 1%), then GT-5R on COM4/COM5 (ports absent). Attached image is an older GT-5R file with FRS/MURS channels. Asked for the label model and the cable's COM port.
  Source: `email` mailbox:UID 1270

### K6

- **#w-20261227-46c0 hardware_validation | closed | normal:** K6 read and write work once the plug is fully seated
  No reply until the plug was pushed fully in; owner then reports channels and settings read and write well. FAQ radio-did-not-respond already covers it.
  Source: `mailbox` 1772, 1808

### K67 Pro

- **#26 maintenance | experimental | normal:** Current driver status
  Transport: Shared K6/K63 CPS serial, 115200 8N1 + DTR/RTS. Read: 1,000 channels + sparse full image, offline-tested. Write: Disabled. Settings: Hidden. Ledger status: Experimental read-only.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:50
- **#68 new_driver | experimental | high:** CPS-derived read-only driver and Web Programmer profile
  The shared K6/K63 CPS transport, sparse image, 1,000 channels, tones, and read-only browser profile are implemented. Physical validation is pending.
  Source: `email and official CPS` INBOX:692

### TP-5

- **#w-20261229-1c41 enhancement | awaiting_user | normal:** List the TP-5 as a UV-5R variant
  Owner programs TP-5 radios with CHIRP-next's UV-5R model; photo supplied. Not yet confirmed in NewChirp.
  Source: `email` mailbox:1893

### UV-17ProGPS

- **#30 maintenance | experimental | normal:** Current driver status
  Transport: UV-17-family serial, 115200 8N1. Read: Malformed CTCSS values no longer abort channel decode. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental compatibility override.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:54

### UV-21Pro GPS

- **#w-20261126-76d8 bug | awaiting_user | normal:** No response from radio (triage)
  Win 1.0.73 COM7: PROGRAMCOLOR no reply; notes say radio is a 'uv1'; same cable read a UV-82; exact model needed
  Source: `email` INBOX:993

### UV-21Pro V2

- **#w-20261125-1eff bug | awaiting_user | normal:** PROGRAMBFNOR unanswered on COM1
  Windows 10 (19045), 1.0.72, COM1: no reply to PROGRAMBFNOR. COM1 is normally a built-in or virtual serial port, not a USB programming cable.
  Source: `email triage 2026-11-25` INBOX:982

### UV-25 Plus

- **#w-20261218-7e5d new_driver | experimental | normal:** UV-25 Plus read as UV-25: PROGRAMBFNORMALU answered 00
  UV-25 Plus is a UV-17Pro GPS family radio (CPS model UV25PRO), not CHIRP's UV-25. New CPS-derived profile Baofeng_UV-25Plus.
  Source: `mail` mailbox UID 1564

### UV-29 Pro

- **#w-20261211-407a bug | awaiting_user | normal:** No reply to PROGRAMCOLOR on COM4
  Windows 1.0.92: first request unanswered; channel list named 'Baofeng K5-Plus'. Connection steps sent; asked which radio it is.
  Source: `email` mailbox:UID 1407
- **#31 maintenance | experimental | normal:** Current driver status
  Transport: UV-17-family serial through the UV-28 Plus profile, 115200 8N1. Read: UV-28 Plus profile, offline fixture round-trip. Write: Stock UV-28 Plus policy. Settings: Stock UV-28 Plus policy. Ledger status: Experimental vendor alias; hardware validation pending.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:55

### UV-32

- **#82 bug | hardware_tested | high:** Channels 52-54 lose stored CTCSS during decode
  NewChirp 1.0.56 decodes channels 52-54 with no tone, while RT Systems UV-32 Programmer 5.00.29 shows CTCSS 103.5, 103.5, and 206.5. The exported CSV alone does not contain the raw tone words.
  Source: `email` INBOX:744
- **#98 bug | investigating | normal:** CSV import fails: 'Failed to decode data using encoding utf-8'
  Windows 1.0.58: opening a CSV saved by other software failed before parsing; reporter concluded CSV import is impossible. App read CSV strictly as UTF-8.
  Source: `email` INBOX:787
- **#w-20261120-abf7 bug | fix_committed | normal:** Write stops on blank CSV CrossMode
  NewChirp 1.0.54 write of a CSV stopped at channel 111: cross_mode '' not in CHIRP's valid list. A blank CrossMode cell imported as '' and the bridge set it on every channel. Same report shows the 136.5/151.4/156.7 'malformed' tone warnings fixed in 27e3bf07.
  Source: `email` INBOX:828
- **#w-20261123-23e2 bug | released | normal:** PROGRAMCOLORPROU answered 0x40; stopped as 'Unexpected response'
  Windows 1.0.67. BF-UVs Pro CPS v1.4.7 discards non-ACK bytes and resends the handshake every 1 s up to 5 times.
  Source: `email` INBOX:915
- **#w-20261124-70d9 bug | released | normal:** Android Bluetooth: connects but cannot read
  Forum topic 59 posts 208-210: first device failed with UniversalBle unknown error 147; second device connected GATT (trace truncated by the forum after the 1800/1801 services); user reports it connected but cannot read. Need the full Bluetooth diagnostics.
  Source: `forum topic 59 (INBOX:942/944/945)` 
- **#w-20261124-91a3 bug | awaiting_user | normal:** COM13 replies do not look like a UV-32 (repeating pattern, then '-' bytes)
  Windows 1.0.70 COM13: PROGRAMCOLORPROU got '02 24 00 03 00 10 00 03' x2, then silence; a retry got repeated 0x2D. Likely a Bluetooth serial port or other device, not the programming cable.
  Source: `email INBOX:951/952` 
- **#w-20261202-dba0 bug | fix_committed | normal:** iOS Bluetooth: connects as 'walkie-talkie' but radio does not answer the read within 3 s
  iOS app connected to the UV-32 (firmware 0.29, hardware 1.00) Bluetooth module 'walkie-talkie'; Read radio failed: 'did not respond within 3 seconds'. Asked for app version and whether another app ever read it over Bluetooth.
  Source: `mailbox` UID 1194
- **#w-20261216-8dc3 bug | fix_committed | normal:** Handshake answered with status text '#st m=0 f=00dda248 rssi='
  Windows 1.0.94 COM15: four PROGRAMCOLOR tries without ACK, fifth got a text status line (145.250 MHz). Not stock UV-32 behaviour: other device or modified firmware.
  Source: `email` mailbox:UID 1481
- **#w-20261219-b9bf bug | released | normal:** PROGRAMCOLORPROU answered by 3 stray bytes (00 ff 02...) shown as 'Unexpected response'
  macOS 1.0.97, port had just read a DM-32UV; five attempts drew 3 varying bytes, never 0x06.
  Source: `mail` mailbox UID 1558

### UV-32 (WaveX firmware)

- **#w-20261217-1743 new_driver | pending_validation | normal:** Baofeng UV-32 (WaveX firmware)
  Source: `email` Sent:1023

### UV-32 (WaveX)

- **#w-20270102-ccc8 bug | fix_committed | normal:** iPhone: WaveX 9.4 over Bluetooth reported as not answering
  WaveX sends its own status lines on Bluetooth and hunts for the serial speed; it never accepts Baofeng's handshake there. The app now asks WaveX for its version after a failed handshake and explains to use a cable. Programming over its L link (docs/BLUETOOTH.md) is not built. Offline-tested, not committed or released.
  Source: `email` mailbox UID 2005

### UV-3R

- **#w-20261125-e5ec bug | released | normal:** Silent radio reports a Python 'cannot access local variable e' error
  Stock uv3r_prep re-raises e after the except block; Python 3 has cleared it. Seen in INBOX:985 while trying models.
  Source: `email` INBOX:985

### UV-5G Mini

- **#w-20261201-85b7 bug | awaiting_user | normal:** iOS: no reply to PROGRAMCOLORPROU with UV-5R Mini / Mini 5 profiles selected
  iOS app 1.0.18: BLE connected on FFE1 (module also offers AE30/AE3A), three PROGRAMCOLORPROU requests got nothing. The UV-5G Mini profile tries PROGRAMGMRS5RMIU first; asked to select it and enable Wireless CPS.
  Source: `email` mailbox:UID 1178
- **#w-20261203-c66e bug | closed | normal:** Second UV-5G Mini did not answer; cable plug molding stopped it seating
  Owner: same cable worked on one radio, not the second; trimming ~1.5 mm off the plug molding fixed it (jack slightly more recessed). User-side cause; FAQ updated
  Source: `email` mailbox:UID1220
- **#w-20261214-07d8 bug | awaiting_user | normal:** UV-5R Mini owner selected UV-5G Mini; PROGRAMGMRS/PROGRAMCOLOR unanswered
  Windows 1.0.93 COM3; notes say the radio is a UV-5R Mini; asks why only COM3 is listed.
  Source: `email` mailbox:UID 1447
- **#w-20261221-4d7d bug | closed | normal:** Asked for CW mode on 2 m; radio is FM-only GMRS (read and write worked on COM9)
  Source: `email` mailbox:UID 1602
- **#w-20261225-2142 bug | awaiting_user | normal:** First read: PROGRAMGMRS / PROGRAMCOLOR unanswered on COM8
  Windows 1.0.101 (UID 1728). Cable/port/plug checks advised.
  Source: `email` mailbox:UID 1728
- **#32 maintenance | experimental | normal:** Current driver status
  Transport: UV-17-family serial, 115200 8N1. Read: Fixed GMRS frequencies; channels 15-22 retain stored duplex. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental compatibility override.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:56

### UV-5G Pro

- **#81 bug | awaiting_user | normal:** No response from radio
  Support diagnostics sent; waiting for cable, COM-port, and OEM programmer comparison.
  Source: `email` INBOX:710

### UV-5R

- **#77 bug | awaiting_user | normal:** No response from radio
  Support diagnostics sent; waiting for cable, COM-port, and OEM programmer comparison.
  Source: `email` INBOX:691
- **#w-20261120-a8df bug | fix_committed | normal:** Settings write fails on out-of-range factory squelch calibration
  1.0.61: squelch_new.vhf.sql9 = 124 is outside uv5r.py's 0-123, CHIRP leaves it unset and set_settings raises int(None), so no setting can be written. Radio is labelled UV-5RH Pro GPS but reads 45 channels with the UV-5R profile.
  Source: `email` INBOX:833
- **#w-20261124-0d1e bug | awaiting_user | normal:** macOS 1.0.68: FTDI cable, no reply to any UV-5R magic
  All wake-up/ident commands got zero bytes back; cable seating or port. Sent plug/volume/port/update steps
  Source: `email` INBOX:959
- **#w-20261125-6f0d bug | awaiting_user | normal:** Read stops at settings block 0x1EC0 after the channels (radio refuses the jump back)
  1.0.73 macOS. 50 BB FF 20 12 07 25 handshake, ident AA 30 76 04 00 05 20 DD. Version reads and channels 0x0000-0x17C0 answered; 0x1EC0 after the channels got no reply. Same as UV-5R, BF-F8HP, UV-5RX3. UV-5RX CPS never reads the settings block after the channels. Fix: read the settings block before the channels.
  Source: `email` INBOX:985
- **#w-20261129-06c5 bug | awaiting_user | normal:** 'Mini 5' read as UV-5R: magic answered with 1 byte then nothing (likely wrong model)
  Windows 1.0.79 COM3; notes 'mini 5'. UV-5R ident got a one-byte answer each try, so the radio is alive; briefly selected UV-5G Mini. Likely a UV-5R Mini or other model; need label.
  Source: `email` mailbox:UID 1111
- **#w-20261129-b5d9 bug | awaiting_user | normal:** macOS read stops at 0x05C0 with [Errno 6] Device not configured (USB cable dropped)
  macOS 15.8.1, 1.0.79, /dev/cu.usbserial-14330: ident and blocks to 0x05C0 read, then the USB serial device disappeared. Cable/USB connection, not protocol.
  Source: `email` mailbox:UID 1109
- **#w-20261211-53b8 bug | awaiting_user | normal:** No reply on COM10 with a Wouxun cable
  Windows 1.0.92: every UV-5R ident unanswered. Owner uses a 'Wouxun win10 cable'.
  Source: `email` mailbox:UID 1418

### UV-5R Mini

- **#w-20261122-e807 bug | released | normal:** Read stops when the radio misses one block reply; stock aborts instead of re-requesting
  Windows 1.0.66 (two attempts): COM7 answered PROGRAMCOLOR with 'P' (echoed command, so not the programming cable); COM6 read ~75 68-byte blocks, then one R request got no reply and the read failed. OEM CPS v1.0.7 resends an unanswered block request every 1 s up to five more times; stock CHIRP aborts on the first timeout.
  Source: `email` INBOX:885/886 <2f9de842-1d9b-dc3d-5a27-e45a36374471@newchirp.net> <69ebea44-574d-fd41-9a84-077b4c1c2697@newchirp.net>
- **#w-20261124-87c9 bug | fix_committed | normal:** PROGRAMCOLORPROU answered 'P' (echoed command); stock stops as 'Unexpected response'
  Windows 1.0.70 COM5 (same cable/port read a UV-5RM fine) and macOS 1.0.70: the first handshake byte was 0x50, the start of the echoed PROGRAMCOLORPROU. CPS v1.0.7 HandShake reads byte by byte, ignores non-ACK bytes and resends every 1 s up to 5 times; stock CHIRP reads one byte and aborts. Likely plug not fully seated on the Mini.
  Source: `email INBOX:948/950` 
- **#w-20261218-00a3 bug | released | normal:** Fragment then all-00 handshake replies shown as 'Unexpected response'
  Firmware v0.05 / HW v1.7, FTDI cable, macOS 1.0.97: each PROGRAMCOLORPROU drew a 16-byte fragment then only 00 (line held low). Connection problem; message now explains plug/power. Mini CPS v1.0.7 unchanged.
  Source: `mail` mailbox UID 1563
- **#w-20261227-2eb5 bug | awaiting_user | high:** macOS: handshake answered 00 00 0e 06, then 13 of 16 bytes, after earlier writes worked
  Two owners (1.0.105, 1.0.106; CH340-style usbserial ports) got the identical reply. 3 extra bytes before the ack plus 13 after make 16, which suggests the last 3 bytes of an earlier reply stay queued; not confirmed. Asked for a power cycle and replug.
  Source: `email` mailbox UID 1782, 1787, 1788
- **#w-20261228-c14a bug | awaiting_user | normal:** One of two identical radios silent since a write
  PROGRAMCOLOR unanswered on COM6 on 1.0.99 and 1.0.113, after battery removal, resets and two cables; the owner's second radio worked.
  Source: `email` mailbox:1887

### UV-5R Mini (MEGA firmware)

- **#w-20270102-3f27 enhancement | awaiting_user | normal:** Allow receive frequencies outside the stock range on MEGA firmware
  NewChirp rejects frequencies the firmware can receive. Only for radios on that firmware, receive only.
  Source: `email` mailbox UID 2011

### UV-5R Mini (Open UV-5R Mini firmware)

- **#w-20261226-900f bug | released | normal:** iOS Bluetooth: 'does not expose a writable, notifying radio programming characteristic' on Open UV-5R Mini 1.0.26
  Forum report: NewChirp iOS finds the radio (BT CPS 1.5) but refuses it. The firmware's Bluetooth link is a Nordic UART service with separate write and notify characteristics and needs a paired phone; the app only accepted one FFE1-style characteristic.
  Source: `forum` 
- **#w-20261227-2414 bug | released | normal:** Zones missing after saving to a file and reopening it (desktop Save writes CSV only)
  Owner read the radio, added a zone and wrote it successfully; the saved file had no zones when reopened. Save writes CHIRP CSV, which has no field for banks or zones, and desktop had no way to save the .img. Affects every radio with banks/zones.
  Source: `forum` forum:open-uv5r-mini-thread 2026-12-27
- **#w-20270101-32a0 bug | released | high:** Open FW profile accepted a stock UV-5R Mini
  A stock NRF V0.27 radio answers M with 5RMINI  +L like the replacement firmware, so the profile would have written its zone sector to a stock radio.
  Source: `maintainer` 
- **#w-20261224-6b61 new_driver | released | normal:** Baofeng UV-5R Mini on Open UV-5R Mini firmware (channels + MMZ1 zones)
  User asked for support of the Open UV-5R Mini replacement firmware (github.com/MegaTheLEGEND/Open-UV5R-Mini, v1.0.26). Profile built from program.c/zones.c source: stock UV-5R Mini protocol plus the 0xC000 zone sector, gated on the M reply '5RMINI  +L'.
  Source: `user` 

### UV-5R Mini (WaveX firmware)

- **#w-20270101-8613 new_driver | experimental | normal:** UV-5R Mini WaveX Mini 1.0.7 profile
  Channels, settings, DTMF and zones for UV-5R Mini radios on WaveX firmware. WaveX 1.0.7 installs only on NRFB V0.05 hardware V1.7; the maintainer's radio is NRF V0.27, so no physical test yet.
  Source: `maintainer` 

### UV-5R Plus

- **#w-20261201-bf42 bug | awaiting_user | normal:** UV-5R Plus: NewChirp read stops (BT at block 0x00C0; USB desktop and Android) while legacy CHIRP reads it
  Android 1.0.29 via TD-BL-1: radio ACKs S 00C0 then sends nothing ('did not respond within 4 seconds'); USB on Android and desktop also fail; legacy CHIRP reads it over USB. Mobile sends the next request 8 ms after the ACK where CHIRP waits 50 ms. Need the CHIRP model used and a desktop report.
  Source: `email` mailbox:UIDs 1117/1124/1128

### UV-5R8W

- **#102 bug | pending_validation | normal:** Web Programmer read times out on UV-5R8W (BF-F8HP magic)
  Forum report (Chromebook/Chrome): AR-5RM works but two UV-5R8W radios fail with 'expected 1 bytes, received 0' under both the UV-5R and UV-5R8W (BF-F8HP) profiles. The web identity loop tried the next magic immediately; CHIRP waits 2 s after a failed magic, and the BF-F8HP magic is tried second.
  Source: `forum` newchirp.net forum: Web programmer from Chromebook/Chrome works for AR-5RM but not UV-5R8W

### UV-5RH

- **#w-20261217-eb68 bug | fix_committed | normal:** Handshake answered by a garbled echo of PROGRAMBFNORMALU ('Unexpected response')
  Windows 1.0.94 COM3: five tries each got 20 00 48 00 00 00 08 08 00 02 00 10 02 00 (14 bytes) - our own command smeared, no 06. Plug/power/cable; offline-built image, radio never read. Error now says so.
  Source: `email` mailbox:UID 1528,1535
- **#29 maintenance | experimental | normal:** Current driver status
  Transport: UV-17-family serial, 115200 8N1 + DTR/RTS. Read: OEM-style handshake retry; stock channel decode. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental compatibility override.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:53

### UV-5RM

- **#w-20261218-fbb8 bug | released | high:** iOS TD-BL-1 upload loses channels 3-4 of every block, stalls at block 259/265
  iOS 1.0.24 (35) via TIDRADIO TD-BL-1: each 132-byte write block sent as one BLE write; radio keeps only ~first 64 bytes (channels 1-2 of each 4), replies 06 + garbled echo, then desyncs (06 06) and stops at block 259. ODMaster uploads fine.
  Source: `mail` mailbox UID 1546, 1547

### UV-5RM Plus

- **#w-20261119-70d8 bug | fix_committed | normal:** v2-firmware radio selected as UV-5RM Plus reports only No response
  Linux 1.0.61 /dev/ttyUSB0: PROGRAMBFNORMALU answered 41, 03, 41, 03 then nothing. 0x41 ('A') is the v2 firmware announce reply (docs/BAOFENG_5RH_PRO_PROTOCOL.md), so the radio needs the UV-5RM Plus v2 model.
  Source: `email` INBOX:801
- **#w-20261126-978f bug | awaiting_user | normal:** Read sits at the start on COM4 (v2 and stock profiles), then COM3 not available
  1.0.75 Windows 10 (26100): reads with UV-5RM Plus v2 and UV-5RM Plus on COM4 stayed at 1% for ~30 s each; a later try on COM3 failed because that port does not exist. Report was from the COM3 error, so no trace of the stalled reads. Asked for setup checks and a report from the failing COM4 read.
  Source: `email` mailbox:UID 1040
- **#w-20261223-72a7 bug | closed | normal:** PMR446 6.25 kHz-offset channels (446.00625 ...) 'no longer show'
  UID 1664 (French): channels at 446.00625/446.01875/... disappear. Driver and app both accept them (6.25 kHz step valid; record stores 10 Hz units, no step). Asked whether they vanish in NewChirp or on the radio, and firmware
  Source: `email` mailbox:UID-1664
- **#w-20261225-ef90 bug | awaiting_user | normal:** PROGRAMBFNOR unanswered on COM1 (built-in port)
  Windows 1.0.100 (UID 1717): COM1 is usually the PC's built-in port, not the cable.
  Source: `email` mailbox:UID 1717
- **#28 maintenance | experimental | normal:** Current driver status
  Transport: UV-17-family serial, 115200 8N1 + DTR/RTS. Read: OEM-style handshake retry; stock channel decode. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental compatibility override.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:52

### UV-5RM Plus v2

- **#w-20261119-d555 bug | fix_committed | high:** Writes to zones 2-3 reported in zone 1
  Reporter (first v2 hardware read) says frequencies written in zone 2 or 3 land in zone 1, and edits cannot span zones before a write. Offline bridge replay places a zone 2 edit at channel 65 and CPS V1.17 uses the same zone*64+slot IDs. Added EnZone (0x73 bit 2) handling; need the reporter's image and what the radio shows.
  Source: `email` INBOX:807
- **#w-20261210-05b2 bug | awaiting_user | normal:** No response on COM11 with UV-5R Mini, UV-5R and UV-5RM Plus v2 models
  Windows 1.0.92 COM11: not one byte back to any handshake across three models. Cable/port suspected.
  Source: `email` mailbox:UID 1388

### UV-5RM Pro

- **#w-20261125-2905 new_driver | hardware_tested | normal:** Support the UV-5RM Pro (firmware 1.0.94)
  Windows 11 (26300), 1.0.72, COM5, model 5RH Pro selected: the 16-byte magic was answered e0 then 41, and the 8-byte command 4e ('N'), so the radio talks but refuses the 5RH Pro handshake. Owner reports UV-5RM PRO, firmware 1_0_94, hardware 1_0_0. Not in CHIRP. Next: OEM CPS REA.
  Source: `email triage 2026-11-25` INBOX:978

### UV-82

- **#w-20261123-17cf bug | awaiting_user | normal:** Radio stops answering after five successful writes
  Windows, 1.0.69, COM7: one read and five writes succeeded 14:40-16:24, then every ident attempt got no reply (write and read). Same port and session; points to plug seating, battery or the radio needing a power cycle.
  Source: `email:INBOX:928-930` <229ff3ec-97d4-953c-d854-ae317736d42b@newchirp.net>
- **#w-20261126-7f13 bug | awaiting_user | normal:** Writing an older saved image: 'Image not supported by radio' gives no way forward
  Win 1.0.73: read radio (21 ch), then opened a saved .img (86 ch) and wrote it; stock uv5r refuses because the image's aux area differs from this dropped-byte radio. Correct safety behavior; message now explains the CSV route. FAQ #image-from-another-radio.
  Source: `email` INBOX:991
- **#w-20261201-8ea2 bug | released | normal:** macOS: Prolific PL2303G cable (cu.PL2303G-USBtoUART*) missing from the port list
  macOS 27.3, 1.0.80, PL2303G (067B:23A3) with Prolific's DriverKit driver: the port list stayed empty because only cu.usb/cu.SLAB/cu.wch names were shown.
  Source: `forum` forum topic 56 post 220; mailbox:UID 1152
- **#w-20261225-824f bug | fix_committed | normal:** Saving a channel at slot 93 'did nothing'
  Windows 1.0.101. Attached image already has ch 93 = SEA 16 156.800, and slot 8 saved fine; no error logged. Asked whether SEA 16 is the channel they added and whether it was written to the radio.
  Source: `email` mailbox:UID 1729
- **#w-20261228-bf58 bug | awaiting_user | normal:** Second transfer gets no answer until the cable is reconnected
  Windows 1.0.111 COM3: port opens and commands go out, radio silent on the second transfer; reconnecting the cable clears it.
  Source: `email` mailbox:1831,1832

### UV-82HP

- **#w-20261201-a538 bug | released | normal:** Channel search/RX FREQUENCY filter ignores whole-MHz input; filter boxes vanish when nothing matches
  Owner filtered by RX frequency and only channel numbers matched. Whole numbers now match the whole MHz; table stays when a filter matches nothing.
  Source: `email` mailbox:UID 1153
- **#w-20261205-09e1 bug | awaiting_user | normal:** Windows COM7: no byte from the radio on any ident attempt
  Windows 1.0.85: uv5r ident on COM7 got nothing at all. Cable/plug seating or Prolific driver.
  Source: `email` mailbox:UID 1267

### UV-82WP

- **#78 bug | awaiting_user | normal:** COM port unavailable
  Support diagnostics sent; waiting for cable, COM-port, and OEM programmer comparison.
  Source: `email` INBOX:695

### UV-9G

- **#37 maintenance | experimental | normal:** Current driver status
  Transport: CHIRP WP970I clone serial, 9600 8N1. Read: Stock CHIRP driver. Write: Stock CHIRP driver. Settings: Invalid service calibration values are read-only and preserved. Ledger status: Experimental compatibility override.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:61

### UV-9R

- **#38 maintenance | experimental | normal:** Current driver status
  Transport: CHIRP WP970I clone serial, 9600 8N1. Read: Stock CHIRP driver. Write: Retry for missing write ACK. Settings: Stock CHIRP driver. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:62

### UV-9R Pro

- **#w-20261227-d0af bug | awaiting_user | normal:** V2 radios read but do not answer the first write block
  1.0.106: identity and reads fine, first 20-byte write frame unanswered. UV-9R Pro is a CHIRP BF-A58 alias and does not use the retry in newchirp_uv9r.py. Need the V2 CPS.
  Source: `email` mailbox UID 1785

## Binqi

### BQ-889 analog

- **#67 maintenance | experimental | normal:** Current driver status
  Transport: USB/AT probe, baud auto-detect. Read: Read-only transport probe; no channel decoder. Write: Disabled. Settings: Hidden. Ledger status: Experimental probe.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:91

## BTECH

### GMRS-V2

- **#w-20261210-02d5 bug | awaiting_user | normal:** macOS: read attempted on the built-in cu.BLTH Bluetooth port
  macOS 26.6.2, 1.0.92: three reads on /dev/cu.BLTH, each 'no serial device exists'. No programming cable was listed. Stock CHIRP GMRS-V2 driver; not a driver fault.
  Source: `email` mailbox:UID 1397

### UV-50X3

- **#w-20261227-f0f8 bug | awaiting_user | normal:** UV-50X3 image written to a port where a 5RH Pro had just been read
  macOS 1.0.108: a 5RH Pro was read and its settings written on this port, then a UV-50X3 .img was opened and written to it about 2.5 minutes later. V66LINK got 1 of 9 bytes, so the driver stopped before any memory block. Likely the wrong radio, not confirmed. 168 of the file's 170 channels validate for the 5RH Pro.
  Source: `email` mailbox UID 1800

### UV-PRO

- **#w-20261206-cdba bug | awaiting_user | normal:** Read fails at GET_DEV_INFO: reply starts FE 00 instead of a GAIA FF 01 frame (firmware 0.9.6)
  Windows 1.0.86, COM13 (Bluetooth SPP), stock BTECH firmware 0.9.6: the first GAIA request FF 01 00 01 00 02 00 04 03 got 'fe 00 00 00' in 0.11 s and the stock CHIRP btech_uvpro driver (tested soft_ver 147) stopped with 'Unexpected data from radio (cmd 4): fe 00'. Upstream CHIRP fails the same way. Plan: REA the OEM app (BTECH UV Programmer, com.benshikj.ht.btech.ham 2.9.2.1) and build a NewChirp driver.
  Source: `email` mailbox UID 1281
- **#w-20261209-2cd2 bug | fix_committed | high:** Writes refused on firmware 0.9.6: soft_ver 150 is not the tested 147
  Reporter (same owner as w-20261206-cdba) read the active group over Bluetooth SPP COM26 on Windows 1.0.91, added a GMRS repeater and wrote one channel; CHIRP's driver refused because only soft_ver 147 is allowed.
  Source: `email` mailbox:UID 1375
- **#w-20261209-afca bug | fix_committed | high:** Live radio snapshot: tab restore and Discard changes fail with Unknown file format
  A live radio's snapshot is CSV text in its .img file; read-image cannot identify it, so reopening the tab at start-up and Discard changes (also Undo last write) fail. Affects every live radio.
  Source: `email` mailbox:UID 1376
- **#w-20261210-55c4 bug | fix_committed | high:** 0.9.6 writes: erase of an empty slot fails read-back; live write refuses power '50W'
  Windows 1.0.92 COM26 (same owner as w-20261209-2cd2). Erasing empty memory 0 wrote zeros and read back bit 0x04 of byte 13 (restored and verified). Any channel at memory 0 stopped with Refused: power level '50W': the live adapter's CSV store renames power levels by watts.
  Source: `email` mailbox:UID 1390
- **#w-20261214-98ae bug | fix_committed | high:** 0.9.6 sets byte 13 bit 0x04 on every stored record; group rewrite stops half written
  Windows 1.0.93 COM26: erasing occupied slot 24 (sent 18 00..00, got ..04..) and writing memory 1 (byte 13 sent 80 got 84) both stopped as read-back mismatch; leftover channels looked duplicated.
  Source: `email` mailbox:UID 1450, 1451, 1452, 1453
- **#w-20261227-a1ed bug | investigating | normal:** Write refused: a deleted slot still holds a DMR record
  Group shows 4 channels, but slot 5 reads as DMR after the BTECH app deleted greyed-out channels. Same on 1.0.100 and 1.0.104.
  Source: `email` mailbox UID 1755, 1756
- **#w-20261214-36a3 enhancement | open | low:** Edit channel-group names; read/write every group in one operation
  Reporter requests (UID 1452). Current live driver works one channel group at a time.
  Source: `email` mailbox:UID 1452
- **#w-20261217-9a3f enhancement | fix_committed | normal:** Show UV-PRO channels as 1-30 to match the BTECH app
  Source: `email` Sent:929
- **#w-20261217-7026 enhancement | open | normal:** Copy channels from Frequency Reference lists into a channel group
  Source: `email` Sent:1000

## Connect Systems

### CS750

- **#76 bug | fix_committed | high:** Windows raw-disk access denied
  Use a read-only Windows physical-drive handle and explain the Administrator requirement on error 5.
  Source: `email triage` 2026-11-16
- **#22 maintenance | experimental | normal:** Current driver status
  Transport: NewChirp raw SCSI/RAP; CPS `.rdb` import. Read: Yes, untested hardware; Windows opens read-only. Write: Disabled. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:46

## Explorer

### QRZ-1

- **#w-20261206-b1e7 bug | awaiting_user | normal:** QRZ-1 read: no answer to the TYT handshake; same cable read/wrote as DM-32UV (DM32.00.01.048)
  1.0.77, macOS 12.7.6. On 2026-11-27 the same cable read and wrote the radio twice as Baofeng DM-32UV (firmware DM32.00.01.048). Choosing Explorer_QRZ-1 sends the TYT handshake, which the radio ignores. Model choice.
  Source: `email` mailbox UID 1299

## Hiroyasu

### CQ7373

- **#w-20261217-92f0 new_driver | fix_committed | normal:** Hiroyasu CQ7373 support (possible USB HID/mass-storage protocol)
  Source: `email` Sent:222

### IC-980Pro

- **#w-20261217-5d38 new_driver | fix_committed | normal:** Hiroyasu IC-980Pro (uses the Abbree AR-8118 software)
  Source: `email` Sent:781

### IC-980Pro MAX

- **#w-20270102-0588 new_driver | awaiting_user | normal:** IC-980Pro MAX support request
  Shows the same USB HID entry, but does not answer the AR-8118 program request. Owner says 100-600 MHz. Needs its CPS.
  Source: `email` mailbox UID 1991

## Icom

### IC-2300H

- **#w-20261228-e471 bug | open | normal:** CHIRP IC-2300H driver may scale frequencies and label tone mode 3 wrongly
  Unproven. CS-V3500 stores frequencies in 5/6.25 kHz units and uses tone mode 3 for transmit-only DTCS; CHIRP's IC-2300H driver multiplies by the tuning step and shows 3 as DTCS. Confirm with CS-2300H (Icom terms need the maintainer).
  Source: `analysis` docs/ICV3500_PROTOCOL.md

### IC-41S

- **#w-20261128-ac5c bug | fix_committed | normal:** First physical read: cable echoes the identify frame, radio silent
  Windows 1.0.77 COM3: "Icom identify (10 bytes) | echo only". The attached image is our CS-41S sample (SHA-256 eb3dd05b...), not the radio. CS-41S user manual: connect the cable to [SP] first, then power on with [VOL]; NewChirp prompts said the opposite order. Prompts fixed; ask the owner to retry in that order.
  Source: `email` mailbox:UID 1090
- **#w-20261230-80a9 bug | fix_committed | high:** Writing hides the names of simplex channels
  Windows 1.0.114: after a write the radio showed no channel names. Flag 0x20 is the show-name flag, not split; the driver cleared it on simplex channels. The name text stays in the radio.
  Source: `email` mailbox:1934
- **#w-20261216-037f enhancement | fix_committed | normal:** Scan skip, TX inhibit (ch 22/23) and narrowband from the CS-41S backup
  Owner compared CHIRP CSV with his ICF: skip blank, data channels 22/23 import as normal simplex, all channels FM. Backup: 0x10 = scan, TX bit 31 = inhibit; 0x08 tracks simplex, not bandwidth.
  Source: `email` mailbox:UID 1479
- **#w-20261217-0527 enhancement | fix_committed | normal:** Enable IC-41S write (CS-41S write capture analysed)
  Source: `email` Sent:973
- **#w-20261218-468f enhancement | released | high:** Never enable transmit on UHF CB 22/23 or 61-63
  Owner: 61-63 (476.9375/.9625/.9875) must be TX-inhibited like 22/23. Driver now writes any channel transmitting there as TX off and warns.
  Source: `mail` mailbox UID 1536
- **#w-20261218-d672 enhancement | open | normal:** Scan groups (Open/Group/Priority) and repeater bitmask
  Owner sent a proposed map: 0x0D60/0x0D72/0x0D84 18-byte bitmasks, 0x0D96 repeater bitmask, labels at 0x15E8. Source is Gemini output, unverified; needs CS-41S or backup evidence.
  Source: `mail` mailbox UID 1536
- **#w-20261221-63a0 enhancement | awaiting_user | normal:** Open/Group/Priority scan groups per channel; keep them with the channel on insert/move
  Owner test: three 16-byte MSB-first bitmaps at settings +0x20/+0x32/+0x44 (set = member). Inserting 61-63 shifted records but left the bitmaps on the old slots.
  Source: `email` mailbox:UID 1624
- **#58 maintenance | experimental | normal:** Current driver status
  Transport: Legacy Icom clone serial, 9600 8N1. Read: Yes, hardware pending. Write: Yes, experimental. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:82

### IC-705

- **#w-20261227-f6cb new_driver | experimental | normal:** Icom IC-705 support over CI-V
  Asked for in a YouTube comment. Experimental channel driver sharing the IC-7110 CI-V record at address A4h, desktop and Web Programmer. Simulator-tested only; cross-tone channels are not rewritten because the guide does not document their memory code.
  Source: `youtube` youtube:comment-2026-12-27

### IC-7100

- **#73 bug | fix_committed | high:** Unknown CI-V mode aborts download
  Display reserved modes as read-only and block upload before I/O.
  Source: `email triage` 2026-11-16
- **#w-20261210-75fa bug | awaiting_user | normal:** IC-7100 read with the IC-7000 model selected
  Windows 1.0.92 COM23: Icom IC-7000 selected (address 70), notes say IC-7100; no CI-V echo or reply. COM22 not present first. Asked to select IC-7100.
  Source: `email` mailbox:UID 1387
- **#w-20261217-8976 bug | awaiting_user | normal:** DV (D-STAR) channels: mode 0x17 unknown and short memory replies crash the read
  Owner research (manual p.20-11/20-16): mode byte BCD 17 = DV; stock icomciv puts DV at 0x18. Memory replies 90-121 bytes; stock layout assumes 114. Stock writes rebuild from template and lose D-STAR call signs.
  Source: `email` mailbox:UID 1534
- **#w-20261226-5ab4 bug | released | high:** Web Programmer: CI-V frequencies ten times too high, offsets byte-reversed
  All Icom CI-V web profiles used a 10 Hz BCD helper for 1 Hz fields: reads showed 10x, typed frequencies were written at 1/10. Offsets on IC-7100, IC-9700 and IC-910 were read in reverse byte order. Fixed in the website.
  Source: `internal` 
- **#53 maintenance | experimental | normal:** Current driver status
  Transport: Icom CI-V serial, auto-baud. Read: Opaque mode bytes decode read-only. Write: Disabled for opaque channels. Settings: Stock IC-7100 settings. Ledger status: Experimental compatibility override.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:77

### IC-7110

- **#w-20261226-4267 new_driver | experimental | normal:** Icom IC-7110 support over CI-V
  Requested in a YouTube comment. Experimental CI-V driver from Icom's CI-V guide; CS-7110 1.01 used as a static check. No physical radio tested.
  Source: `youtube` 

### IC-7200

- **#w-20261210-c390 bug | closed | normal:** Linux 1.0.93: interface echoes but the radio never answers 1A 00
  Debian 13, /dev/ttyUSB0: every echo probe returned the 6-byte echo; 1A 00 memory requests got the 9-byte echo plus one byte at 19200, 9600 and 4800, then Timeout. Points to the radio's CI-V address/baud settings; an earlier owner's radio answered 1A 00.
  Source: `email` mailbox:UID 1381
- **#w-20261214-6b5d bug | awaiting_user | normal:** Linux 1.0.95: write acknowledged but channels 196-199 not kept
  Built-in USB (CP210x) read 41 channels; write of 45 reported channels 196-199 not retained; write trace empty. Same owner: FTDI CI-V cable gives fragmented replies, PL2303 echo only (UIDs 1458, 1460).
  Source: `email` mailbox:UID 1463, 1458, 1460
- **#52 maintenance | experimental | normal:** Current driver status
  Transport: Icom CI-V serial, 19200 8N1. Read: Corrected memory grammar. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental compatibility override.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:76

### IC-7300

- **#w-20261223-e157 bug | released | high:** Write stops with KeyError 'skip' on a channel marked Skip
  IcomCIVRadio.set_memory sets memobj.skip for S without a guard; only IC-7000/IC-7410 layouts have it. New newchirp_icomciv_skip_compat wraps set_memory; bridge keeps the driver's skip when not in valid_skips. Covers IC-7610, IC-9700, IC-7200, IC-746, IC-7400, IC-910, IC-7100.
  Source: `mailbox:UID 1670` 

### IC-7400

- **#w-20261126-bfc0 bug | closed | normal:** Read times out: no CI-V echo, no radio reply
  1.0.75 Windows COM3 (same cable as the reporter's IC-910): one stray byte, then no echo and no reply to 1a/00 at 66h. A CI-V interface that does not echo is usually not on a powered bus (radio off or cable not seated) or the USB adapter needs replugging. Asked for setup checks.
  Source: `email` mailbox:UID 1031

### IC-7410

- **#w-20261209-fb3d bug | closed | normal:** Write stops with ord() expected a character: empty template memory 99
  Linux 1.0.92 /dev/ttyUSB0: read of 3 channels worked; every write stopped. icomciv set_memory edits memory 99 (the IC-7410 _template) into the channel; empty 99 answers 00 99 FF and the 42-byte layout over 3 bytes fails at the name.
  Source: `mailbox:UID 1371` 
- **#w-20261214-57de bug | awaiting_user | normal:** Linux 1.0.95 FTDI CI-V cable: fragmented replies, baud detect fails, Timeout
  Echo probes and 1A 00 replies arrive incomplete at 9600; owner asks for 19200. Same owner's IC-7200 reads over its built-in USB port.
  Source: `email` mailbox:UID 1462

### IC-746PRO

- **#w-20261201-df32 bug | awaiting_user | normal:** Echo only on COM6: radio silent at every CI-V baud
  Windows 1.0.82: frames to 66h (correct PRO address) echoed by the cable at 9600/19200/38400/57600/115200/4800; no radio reply or NG. Owner: address 66h, baud 9600 and Auto, Transceive ON, cable in the rear jack. Points to the radio not being on the CI-V line (jack/plug, cable type) rather than the driver
  Source: `email` mailbox:UID 1191
- **#55 maintenance | experimental | normal:** Current driver status
  Transport: Icom CI-V serial, 9600 8N1. Read: Stock IC-746 family logic. Write: Stock IC-746 family logic. Settings: Stock IC-746 family logic. Ledger status: Experimental model profile.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:79

### IC-7610

- **#w-20261221-5356 bug | closed | normal:** CI-V replies mixed up: echo-only probes, short/long 1A 00 replies, None mode and index errors
  Windows 1.0.99 COM6 (CP210x), firmware 1.45. Three reads failed three different ways within seconds; likely CI-V Transceive or another program on the bus. Stock CHIRP icomciv driver.
  Source: `email` mailbox:UID 1611

### IC-91/92AD

- **#w-20261228-b4f4 bug | awaiting_user | high:** Every read stops: Unknown attribute mode in arrayDataElement
  CHIRP's ic9x_ll.py memory format ends in 'mem[1]', which bitwise now returns as an array, so get_memory always fails; set_memory silently leaves its template frame unchanged. Reproduced offline on the pinned CHIRP; changing it to 'mem' makes FM and DV memories round trip in both bands. Fix not written into NewChirp yet. Upstream master has the same line.
  Source: `email` mailbox:1872

### IC-910

- **#w-20261119-c2a9 bug | closed | high:** Read stops on unset CTCSS tone (rtone 0.0)
  Live CI-V read aborted with '0.0' is not a valid value for 'rtone' (1.0.60, IC-910H; reporter also has an IC-740). CHIRP's GUI isolates the bad channel; NewChirp's single-pass read stopped. drivers/newchirp_icomciv_tone_compat.py makes non-standard tone values read as 88.5 Hz for every CI-V memory frame.
  Source: `email` INBOX:810

### IC-9700

- **#w-20261120-8a28 bug | fix_committed | normal:** Switching to the 430 band fails with Unknown file format
  1.0.61 read 28 channels from the radio, then choosing '430 band (99 channels)' re-read the one-band live CSV snapshot as a clone image and failed.
  Source: `email` INBOX:825
- **#w-20261226-f868 bug | released | high:** Channel edits reverted by the old snapshot on zoned live uploads
  chirp_bridge upload wrote edits to the radio, then sync_out wrote the pre-edit snapshot over them and reported success. Affects live radios with bands or zones. Found with a simulated radio; fixed in the bridge.
  Source: `internal` 
- **#51 maintenance | experimental | normal:** Current driver status
  Transport: Icom CI-V serial, auto-baud from 4800 to 115200. Read: Stock CHIRP driver. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:75

### IC-E90 / IC-T90A

- **#w-20261126-7766 bug | awaiting_user | normal:** Read succeeds but channel map decode fails: list index out of range
  1.0.74 Windows read the full image (28246 wire bytes) then the stock icx90 get_memory indexed a table with an out-of-range bitfield (mode 2 bits/3 values, tone mode 3/4, step 4/13, tones 6/50, DTCS 8/104). No image attached. Lookups are now bounded and logged so one channel cannot stop the list; the image is needed to identify the field.
  Source: `email` mailbox:UID 1017
- **#w-20261214-2c42 bug | awaiting_user | normal:** IC-T90A write of a CHIRP-saved image: radio answered E6 01 (rejected) after all 362 blocks
  Windows 1.0.93 COM5. Opened Icom_IC-T90_20261212.img saved by CHIRP after edits, wrote 167 channels; every data frame echoed, E5 end frame, radio replied E6 01 and showed an error. Wire format matches stock CHIRP icf. First write report on the current NewChirp transport (Tony's 1.0.45 write predates it). Need the .img, whether CHIRP writes the same file, the radio's message, and a NewChirp read-edit-write test.
  Source: `email` mailbox:UID1468
- **#54 maintenance | experimental | normal:** Current driver status
  Transport: NewChirp ICF clone transport, 9600 8N1. Read: Four identity attempts; checksum-validated contiguous full image; invisible-slot guard. Write: NewChirp clone-in boundary, 362 32-byte blocks, required `E6 00`. Settings: Stock ICX90 decoder. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:78

### IC-F60V

- **#w-20261119-dada new_driver | awaiting_user | normal:** IC-F60V commercial VHF handheld support
  Feature request from a 1.0.61 user. Not in CHIRP. Needs the Icom CS-F60 programming software and a radio image or capture.
  Source: `email` INBOX:816

### IC-V3500

- **#w-20261227-8b0f new_driver | awaiting_user | low:** IC-V3500 support request
  Requested through a bug report.
  Source: `email` mailbox UID 1767

### ID-50

- **#56 maintenance | experimental | normal:** Current driver status
  Transport: Icom `IcomCloneFormat3` serial, 9600 8N1. Read: Yes, physical image verified. Write: Disabled. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:80

### ID-5100

- **#w-20261123-6995 bug | fix_committed | normal:** Read fails: 'DTCS-T' is not in valid list
  Stock id5100.py decodes tone mode 8 as 'DTCS-T' (DTCS encode only) and 2/4 as '2??'/'4??' (pocket beep), none valid CHIRP tone modes, so one such channel aborts the whole channel decode. Override maps DTCS-T to Cross 'DTCS->', pocket-beep TSQL/DTCS to TSQL/DTCS (kept on unchanged write-back), undefined values to no tone, and offers TSQL-R/DTCS-R. Covers ID-4100 too. No image attached.
  Source: `email` INBOX:940 <64a8cf78-71ea-6553-ee6d-dbdeb1de4f93@newchirp.net>
- **#w-20261126-fdb2 bug | awaiting_user | normal:** No response from radio (triage)
  Win 1.0.73 COM5: Icom identify got no reply; cable/clone-mode details needed
  Source: `email` INBOX:1002

### ID-52

- **#57 maintenance | experimental | normal:** Current driver status
  Transport: Icom `IcomCloneFormat3` serial, 9600 8N1. Read: Yes, transport verified. Write: Disabled. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:81

### ID-5200

- **#w-20261217-1ae2 new_driver | fix_committed | normal:** Icom ID-5200 support (owner sent .icf clone file)
  Source: `email` Sent:224

## Kenwood

### TH-D7

- **#w-20261124-db43 bug | awaiting_user | normal:** TH-D7G read as TH-D7 stops at 'Radio reports TH-D7G' with no next step
  Windows 10, 1.0.62, COM9: model TH-D7 selected; kenwood_d7 ID check got TH-D7G and raised 'Radio reports TH-D7G (not TH-D7)'. CHIRP has a separate Kenwood_TH-D7G driver; the user needs that model, but the error did not say so.
  Source: `email triage 2026-11-24` INBOX:967

### TH-D75

- **#w-20261123-e0ef bug | awaiting_user | normal:** No reply to ID on macOS USB (notes say TH-75A)
  1.0.70 macOS /dev/cu.usbmodem: no reply to ID at 9600-57600. Notes say TH-75A (no PC programming) but the CDC port fits a TH-D75. Likely setup: KISS/TNC or GPS PC Output (Menu 405) on the USB port, another app holding the port, or a charge-only cable. Asked to confirm the model.
  Source: `email:INBOX:935` <1871f05d-91dc-1a87-21db-010a43348b40@newchirp.net>
- **#13 maintenance | experimental | normal:** Current driver status
  Transport: Kenwood clone CAT serial, 9600-57,600 baud. Read: Yes, echo-tolerant. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:37

### TH-F6

- **#w-20261121-f514 bug | awaiting_user | normal:** Read fails: ID handshake answered but 'Unexpected response from radio' (1.0.23)
  Windows 10, NewChirp 1.0.23, serial COM4. 12 CR/ID probe rounds; ID gets a reply but the driver rejects it. A second report shows 'FormatException: Missing extension byte', the non-UTF-8 radio reply crashing 1.0.23's output decoding (current releases decode with allowMalformed). Needs an update to the current release and a fresh report showing the radio's ID reply.
  Source: `email triage 2026-11-21` INBOX:860 INBOX:861

### TK-270G

- **#75 bug | fix_committed | high:** Transient block checksum rejection
  Retry the identical block up to three times, then close programming mode.
  Source: `email triage` 2026-11-16
- **#83 bug | fix_committed | high:** Upload rejects erased bank index sentinel
  A downloaded image containing bank index 128 on an active channel is rejected during unchanged upload before radio I/O. Normalize erased bank metadata before rebuilding bank tables.
  Source: `email` INBOX:723
- **#w-20261120-8af9 bug | released | high:** Last channel missing after write: 0-based bank positions collide with KPG 1-based positions
  1.0.63 writes without error but the last channel in the list (ch 25) is not usable on the radio (INBOX:855). Evidence: CHIRP's OEM-style TK-760G sample image stores each record's bnumb as the 1-based position within its bank, matching the 0x300 table (bank, pos, bank-1, slot). NewChirp (from stock tk760g) assigns new channels bnumb = slot-1 and normalizes the 0x80 sentinel (reporter's ch 24, INBOX:808) to slot-1, i.e. 0-based. With KPG-programmed channels at positions 1..N, the newcomer duplicates position N and position N+1 is empty, so the last channel drops. _prep_data rebuilds 0x300 by slot order and never updates record bnumb. Secondary suspect: 0x7000 per-channel flags filled by count, not slot. Plan: renumber each bank's records 1..n (existing valid order first, then new channels) and build 0x300 from that order; confirm with the reporter's image.
  Source: `email` INBOX:855
- **#60 maintenance | experimental | normal:** Current driver status
  Transport: Kenwood Series 60G clone serial, 9600 8E1. Read: NewChirp decode with raw-preserving invalid-index normalization. Write: NewChirp write path with bank-state validation and transient checksum retry; offline-tested. Settings: Stock driver. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:84

### TK-3101

- **#w-20261126-565d new_driver | awaiting_user | normal:** Support the Kenwood TK-3101
  Owner request; not in upstream CHIRP. Need the OEM programming software and a sample data file to REA.
  Source: `email` INBOX:999

### TK-3401D

- **#14 maintenance | experimental | normal:** Current driver status
  Transport: KPG-171D clone serial, 9600 then 19200 baud. Read: Yes, provisional record scan. Write: Disabled. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:38

### TK-350

- **#71 bug | released | high:** Identity request receives zero bytes
  Zero identity bytes were observed on COM3 and COM4. The driver now retries the bounded 0x02 identity request three times for late PC mode.
  Source: `email` INBOX:727-728
- **#w-20261126-dc72 bug | pending_validation | high:** Full read completes but shows 0 channels
  1.0.74 read the whole image from the owner's TK-350 but every slot showed empty. The driver hid channels outside 450-470 MHz. KPG-23D files saved in QEMU for 450-470 (sample.u1f) and 400-430 MHz (sample.u4f) prove the word encoding is band-independent; the band digit sits at 0x0D05 (P350n). Fix decodes all UHF bands; Web Programmer updated.
  Source: `email` mailbox:UID 1011
- **#w-20261127-edf2 bug | awaiting_user | high:** 5 kHz channels decoded and written as 6.25 kHz (edited ch114 will not transmit)
  Owner's 1.0.76 write of ch114 to 430.0125 left the radio on 353.020/344.010: record byte 13 bits 5 (RX) / 6 (TX) select 6.25 vs 5 kHz steps and ch114 is a 5 kHz channel (80). NewChirp ignored the bits. Channel 121 add refused as designed; CSV re-import refused (no tones).
  Source: `email` mailbox:UID 1055,1056
- **#w-20261127-eff6 bug | closed | high:** Edited ch1 (430.0875/433.0875/431.0875 simplex) has no RX or TX
  1.0.77 Windows: ch1 changed from 433.000/434.600 tone 77.0 to simplex 430.0875 + Tone 114.8, then 433.0875 no tone, then 431.0875 + 114.8; owner reports no RX/TX. Records (a6 40 ce 5c / 86 42 ae 5e / 46 41 6e 5d, byte13 E0) use the same encoding as the radio's own working simplex ch81-110; only ch1 and ch114 bytes differ from the original image; frequencies inside the radio's original 427.475-438.55 span. Cause not found offline; controlled test requested.
  Source: `email` mailbox:UID 1060
- **#w-20261127-dc5d enhancement | fix_committed | normal:** DQT (DCS) tone read/write
  Owner requests DCS/DQT tones. QT words with bits 15-14 != 11 are DQT and not decoded; needs KPG-23D trace of the DQT word encoding before writes.
  Source: `email` mailbox:UID 1067
- **#w-20261127-75b5 enhancement | fix_committed | normal:** Add channels to empty slots (ch121+, 15-channel radio ch16)
  Owner tried adding ch121/122 on the 120-channel radio and importing a 24-row CSV into a second TK-350 (P350S 00, 15 channels, 449 MHz); both refused by design. Needs the CPS channel/scan tables (0x0D40 bitmap, channel count) traced. Owner also asks for the CPS's 'Full 160ch UHF 327-550 MHz' range (driver allows 400-520).
  Source: `email` mailbox:UID 1066
- **#15 maintenance | experimental | normal:** Current driver status
  Transport: KPG-23D clone serial, 9600 8N1, 0xF000 addressed blocks. Read: Yes, offline-tested. Write: Disabled. Settings: Hidden. Ledger status: Experimental read-only.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:39

### TK-359

- **#79 bug | released | normal:** No identity response in PC mode
  Support diagnostics sent; waiting for cable, COM-port, and OEM programmer comparison.
  Source: `email` INBOX:699-700
- **#w-20261126-95c9 bug | awaiting_user | high:** Z fill reply rejected; channel records decoded from the wrong offset
  Real TK-359 answers uniform blocks with Z + echo + one fill byte (KPG32D.EXE 0x16468, Z at DS:0x32DF); 1.0.74 rejected it. Channel records are 32 bytes at 0x3400 with flag-byte frequencies (bit7 6.25 kHz, bit0 step bit 16), verified with uhf359.fdt saved by KPG-32D (460.0125/465.000, 455.500); the old decode read unused offset 0.
  Source: `email` mailbox:UID 1014
- **#w-20261220-5c02 bug | awaiting_user | normal:** Second radio: no reply to PROGRAM on write after first radio wrote fine (1.0.97)
  Source: `mail` mailbox UID 1594, 1595
- **#w-20261217-8241 enhancement | fix_committed | normal:** TK-359: rename channels, TX off, add and delete channels
  Source: `email` Sent:718
- **#w-20261220-7a27 enhancement | open | normal:** TK-359 scan list editing (KPG-32D scan list not traced)
  Source: `mail` mailbox UID 1593
- **#16 maintenance | experimental | normal:** Current driver status
  Transport: KPG-32D clone serial, 9600 8N1, 0xF000 addressed blocks. Read: Yes, offline-tested. Write: Disabled. Settings: Hidden. Ledger status: Experimental read-only.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:40

### TK-863G

- **#w-20261124-dbed bug | fix_committed | normal:** Read stops at 0x7C memory session: 0 of 2 bytes
  Linux 1.0.72: PROGRAM, M0863 identity and a valid NRK record, then no reply to 0x7C. KPG-76D 0x403110 sets a 3000 ms read timeout (SetCommTimeouts helper 0x401340, not a sleep), sends 0x7C immediately and reads 2 bytes; the driver slept 3 s and then allowed 1 s. CPS framing is 9600,N,8,2; the driver used even parity.
  Source: `email INBOX:943` 
- **#17 maintenance | experimental | normal:** Current driver status
  Transport: KPG-76D clone serial, 9600 8E2 with OEM baud fallback. Read: 128 channels + full 32 KiB image, offline-tested. Write: Disabled. Settings: Hidden. Ledger status: Experimental read-only.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:41

### TK-880

- **#w-20261220-1f2f bug | awaiting_user | normal:** 1.0.23: 'Replacing existing driver id Kenwood_TS-2000' on write (old build)
  Source: `mail` mailbox UID 1599

### TM-D700

- **#w-20261210-16f8 bug | awaiting_user | normal:** No reply to ID on COM1
  Windows 10 1.0.90, COM1 (French UI): CR and ID sent four times, no byte back. Likely port/cable or TNC mode.
  Source: `email` mailbox:UID 1384

### TM-D710P / TM-D710GP

- **#70 bug | pending_validation | high:** D710P identity compatibility and eight-character names
  Rear PC port reads on a TM-D710A; a RepeaterBook HMK file with names within the eight-character limit wrote successfully. Longer names are blocked before radio I/O.
  Source: `email` INBOX:717
- **#59 maintenance | open | normal:** Current driver status
  Transport: CHIRP TM-D710/TM-D710G clone serial. Read: Hardware-read via rear PC port on one TM-D710A. Write: Hardware write succeeded with 8-character names. Settings: Stock driver. Ledger status: Identity compatibility; read-back pending.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:83

### TM-V71

- **#w-20261206-7ade bug | released | high:** Live write ends 'did not retain' for channels whose readback timed out
  macOS 1.0.86, TM-V71 live mode (ME/MN), 410-channel write from CSV: write finished; the readback check logged five 'Timeout waiting for data / Giving up' and reported channels 2, 3, 4, 5 and 562 as not retained. Kenwood live commands give up after 1 s with a partial reply, and verify_live_write never re-read a mismatch (driver cache).
  Source: `email` mailbox UID 1282

### TS-2000

- **#12 maintenance | hardware_tested | normal:** Current driver status
  Transport: Kenwood live CAT serial, 9600 8N1 + RTS. Read: Yes. Write: Yes, longer write timeout. Settings: Standard. Ledger status: Hardware read verified; write retest pending.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:36

## KSUN

### UV-K60 Plus

- **#w-20261217-8038 enhancement | fix_committed | normal:** UV-K60 Plus write support (from KSUN MH-580 software)
  Source: `email` Sent:953
- **#21 maintenance | experimental | normal:** Current driver status
  Transport: MH-580 clone serial, 38400 8N1. Read: Sparse `0x2A00` image, offline-tested. Write: Disabled. Settings: Hidden. Ledger status: Experimental read-only.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:45

### UV-K60 rebrand

- **#20 maintenance | experimental | normal:** Current driver status
  Transport: UV-K5 framed serial, 38400 8N1. Read: Stock UV-K5-family profile. Write: Stock UV-K5-family policy. Settings: Stock UV-K5-family policy. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:44

### UV125D

- **#w-20261219-e766 new_driver | closed | low:** KSUN UV125D support question
  Source: `mail` mailbox UID 1567
- **#w-20261220-7e5e new_driver | awaiting_user | normal:** KSUN UV125D support ('UV TD' CPS, UV-10F Setup v1.01)
  Source: `mail` mailbox UID 1581

## Midland

### MXT295

- **#46 maintenance | hardware_tested | normal:** Current driver status
  Transport: CHIRP clone serial, 115200 8N1. Read: Yes, designed. Write: Yes, hardware-tested. Settings: Radio & Modes. Ledger status: Hardware-tested.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:70

## Moonraker

### Metis

- **#w-20261203-e693 new_driver | awaiting_user | normal:** Moonraker Metis support (forum request, Linux user; QYT KT5500 CPS)
  Forum post 2026-11-30: Moonraker and QYT CPS do not run on Linux (Wine). Moonraker's software is QYT KT5500_CPS V22.08.12; handshake = CHIRP MSTRING_KT5000. Read-only profile; needs an owner read.
  Source: `forum` forum:Programming Moonraker Metis (2026-11-30)

## Motorola

### GR1225

- **#w-20261219-86d4 new_driver | open | low:** Motorola GR1225 repeater support request
  Repeater programmed by Motorola's own software; likely out of scope.
  Source: `mail` mailbox UID 1562

### MOTOTRBO R7

- **#61 maintenance | experimental | normal:** Current driver status
  Transport: CPS 2.0 Zone XML import. Read: Conventional channels. Write: Disabled. Settings: Import-only extras. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:85

## NewChirp

### Android app

- **#w-20261205-101f bug | released | normal:** Prolific PL2303GC (067B:23A3) cable: Not a serial device on Android
  felHR85 UsbSerial 6.1.0 lacks HXN IDs and init; vendored usb_serial with PL2303HxnSerialDevice for 067B:23A3-23F3. Older PL2303 (067B:2303) worked. Untested on a cable.
  Source: `email` mailbox UID 1280
- **#w-20261206-0028 bug | released | normal:** + Channel opens the radio's last channel instead of a new one; Cancel still adds a channel
  Android 1.0.33, Explorer QRZ-1: + Channel opened channel 200 (in use), so editing would overwrite it; Cancel left a blank channel in the first empty slot. Reporter asks for the first empty channel or a choosable number.
  Source: `email` mailbox UID 1285
- **#w-20261210-0aed enhancement | open | normal:** Save and reopen full radio images (.img) on Android
  Forum topic 109 asks to save radio files on Android. The app already exports and imports CHIRP CSV via the Channels menu; the read image is only kept in a temp file and cannot be saved, so non-channel settings are lost. Requested: save/share the .img and reopen it.
  Source: `forum` newchirp.net/forum/topic/109
- **#w-20261217-7519 enhancement | open | normal:** Publish the Android app on Google Play
  Source: `email` Sent:452

### Android mobile

- **#w-20261202-1326 release | released | normal:** Android 1.0.30 published (iOS 1.0.19 build 29 built)
  NewChirp Mobile Android 1.0.30+29 (APK sha256 41408310...915dd5) on newchirp.net; /api/releases/mobile/latest reports 1.0.30. Same code signed as iOS 1.0.19 (29) IPA, uploaded to App Store Connect by the owner. Syncs desktop overrides through 2026-12-01 (5RH Pro, IC-41S, TK-359 writes, FTX-1, MD-UV380), lists the 39 CHIRP alias models (catalog 595), and adds the native UV-5R 50 ms post-ACK pause.
  Source: `release` mobile:fab1337
- **#w-20261202-cfe9 release | released | normal:** Android 1.0.31 published (iOS 1.0.20 build 30 built)
  NewChirp Mobile Android 1.0.31+30 (APK sha256 91347fc2...44e1fb, signer c141808d...) on newchirp.net; /api/releases/mobile/latest reports 1.0.31. Adds Ferrite RT-950 Pro reads and writes over the built-in Bluetooth (FFE0/FFE1). Same code as iOS 1.0.20 (30), uploaded by the owner.
  Source: `release` mobile:6e61481
- **#w-20261202-ffc8 release | released | normal:** Android 1.0.32 published (Ferrite Bluetooth PIN)
  NewChirp Mobile Android 1.0.32+31 (APK sha256 d2b46c33...baa8e8, signer c141808d...) on newchirp.net; /api/releases/mobile/latest reports 1.0.32. Ferrite over Bluetooth now sends the radio's PIN with AUTH when a PIN-locked radio asks. Android-only; no iOS build (iOS has no CHIRP engine).
  Source: `release` mobile:73319b1
- **#w-20261226-a2d8 release | released | normal:** Android 1.0.39 published (iOS 1.0.27 build 43 uploaded)
  NewChirp Mobile Android 1.0.39+43 (APK sha256 18715277fd17ee667d1404f272f7b403cdda4adf80af754b3b0956e282d6ff9b, same signer as 1.0.38) on newchirp.net; /api/releases/mobile/latest reports 1.0.39 and the public download matches. Desktop drivers through 2026-12-26 (111 overrides, 618 models, counted in the emulator), Open UV-5R Mini over Bluetooth, scan list fix, native UV-29 Pro, UV-25 Plus and read-only AR-152 Pro. iOS 1.0.27 build 43 from the same code uploaded to App Store Connect, not submitted for review.
  Source: `release` mobile:4ba4724
- **#w-20261227-b332 release | released | normal:** Android 1.0.40 published
  NewChirp Mobile Android 1.0.40+44 (APK sha256 38eaaf657b33e482d47892d6617b0f38d89e72d2bcfb55b62ec15da552a05789, same signer as 1.0.39) on newchirp.net; /api/releases/mobile/latest reports 1.0.40 and the public download matches. Shows the CHIRP driver's own steps before a read or write, adds DM-32UV OpenDMR (112 overrides, 619 models counted in the emulator). No iOS build of this code.
  Source: `release` mobile:e7d4ac2

### Desktop

- **#w-20261128-2bb1 bug | released | normal:** CSV with every line wrapped in quotes rejected as having no Frequency column
  Windows 1.0.66: a GMRS-provided CHIRP.csv failed with "no Frequency column (columns found: Location,Name,Frequency,...)". The columns are listed without spaces, so the whole header was one quoted cell: the file has each line wrapped in quotes (a spreadsheet that kept each line in column A). Decode now re-splits one-field rows.
  Source: `email` mailbox:UID 1084
- **#w-20261218-475f bug | released | normal:** Opening a Pages document shows '[Errno 21] Is a directory'
  macOS document packages (folders) chosen in Open reached the bridge. Now refused up front with a plain message. User-side file choice.
  Source: `mail` mailbox UID 1553
- **#w-20261219-b907 bug | released | normal:** Right-click Paste on a selected block pasted at the clicked row, not the block's first row
  RT97L owner selected 1-3, right-clicked 3, Paste put channels in 3-5.
  Source: `mail` mailbox UID 1562
- **#w-20261221-74ca bug | fix_committed | normal:** New channel defaults to FM on NFM-only radios (IC-41S) and is flagged until NFM is picked
  Source: `email` mailbox:UID 1624
- **#w-20270102-44b4 bug | released | normal:** Missing app file error after an update replaced a running NewChirp
  UID 2002 missing driver, UID 1976 missing PDF. Exact sequence not proven. Now says to quit, reopen or reinstall.
  Source: `email` mailbox UIDs 1976, 2002
- **#w-20261120-393e enhancement | fix_committed | normal:** Collapsible Channel Library summary cards
  UV-32 owner asked to collapse the Channels / Scan enabled / Needs attention cards to see more channels.
  Source: `email` INBOX:834
- **#w-20261123-d293 enhancement | fix_committed | normal:** Write settings to radio disabled after a write
  Owner programming several identical radios had to edit and revert a setting to re-enable the button. Button now stays enabled; with no edits it confirms writing the whole snapshot again.
  Source: `email:INBOX:931` <001f01dd7b6e$3f4d9150$bde8b3f0$@gmail.com>
- **#w-20261124-8c3d enhancement | released | normal:** Write greyed out for a channel file opened before reading the radio; status text did not explain
  Read-first rule kept (avoids writing an old stored image's settings); status text now says to read the radio first
  Source: `email` INBOX:958
- **#w-20261124-970b enhancement | released | normal:** PMR446 (Europe) table in the Frequency Reference
  16 analogue channels with ECC/DEC/(15)05 licence-free conditions and printable PDF
  Source: `email` INBOX:960
- **#w-20261125-b6b9 enhancement | fix_committed | normal:** Import CSV with No./Channel Name/Channel Type/RX Frequency[MHz] columns
  Windows 11 (26300), 1.0.72, model 5RM: CSV from an associate rejected as not CHIRP format; columns No., Channel Name, Channel Type, RX Frequency[MHz], TX Frequency[MHz], Power, Band Width, Scan List (a vendor CPS export, likely DMR-style 'Channel Type'). Needs the file to identify the CPS and add an importer.
  Source: `email triage 2026-11-25` INBOX:981
- **#w-20261205-7813 enhancement | fix_committed | normal:** Import CSV with Channel Name/RX Frequency/TX Frequency/RX Tone/TX Tone columns
  RT-950 Pro owner's CSV (Channel Name, RX Frequency, TX Frequency, Mode, Bandwidth, RX Tone, TX Tone, Color Code) rejected as not CHIRP format on 1.0.82. New RxTxCsv importer maps RX/TX-frequency layouts to CHIRP duplex/offset/tone modes. The CSV itself was not attached.
  Source: `email` mailbox UID 1273, 1274
- **#w-20261206-d2f3 enhancement | open | normal:** Edit a channel field (e.g. power) directly in the channel table row
  Suggested by the 5RH Pro zone-comment reporter: change values such as power from the row (right-click or cell edit) without opening the channel. Today: multi-select + Edit selected properties.
  Source: `email` mailbox UID 1290
- **#w-20261206-1ef0 enhancement | fix_committed | normal:** Reopen the last session's tabs at startup
  Owner of three radios asked for sticky tabs. Tabs reopen from their CSV/XML file or the radio image kept for them; unsaved edits are not restored; reopened tabs need a fresh read before writing; switch in the tab strip menu. Quit now asks when tabs have unsaved changes or a transfer is running.
  Source: `email` mailbox UID 1288
- **#w-20261217-122d enhancement | open | normal:** Screen-reader accessibility (NVDA/JAWS) for radio connection and channel editing
  Source: `email` Sent:57
- **#w-20261217-ccfa enhancement | open | normal:** Bluetooth programming on desktop (Windows/macOS/Linux)
  Source: `email` Sent:452
- **#w-20261219-9d0d enhancement | open | normal:** Save and reopen a full radio image (.img: channels + settings) from the main window
  Linux 1.0.97 user with two models wants to keep confirmed settings and roll back; Save writes CSV only; the image is only reachable from the bug report.
  Source: `mail` mailbox UID 1570
- **#w-20261221-17dc enhancement | released | normal:** Repeater search: names longer than the radio allows blocked the repeater; shorten them instead
  Source: `email` mailbox:UID 1620
- **#w-20261221-e7cd enhancement | fix_committed | normal:** Sort the Channel Library by name (renumbering slots)
  Source: `email` mailbox:UID 1625
- **#w-20261223-4184 enhancement | open | normal:** RepeaterBook copy: truncate long names with a warning instead of disabling the row
  UID 1675 (UV-5R Mini, macOS): names over the radio's limit gray out the RepeaterBook selection; owner prefers truncation plus a warning
  Source: `email` mailbox:UID-1675
- **#w-20261225-c357 enhancement | open | normal:** Repeater search: show distances and radius in miles (imperial option)
  Repeater search shows km only (UID 1732).
  Source: `email` mailbox:UID 1732
- **#w-20261225-1422 enhancement | open | normal:** Channel editor: fill the standard repeater offset when the frequency changes (2 m 600 kHz, 70 cm 5 MHz)
  Requested in UID 1731 so up/down offsets are foolproof.
  Source: `email` mailbox:UID 1731
- **#w-20261225-4c31 enhancement | awaiting_user | normal:** Import Italian repeater list CSV (ponti-italia, columns QRG;TX, QRG;RX, Call, QTH...)
  Windows 1.0.101: CSV not in CHIRP format. Asked for the file to add its format.
  Source: `email` mailbox:UID 1724
- **#w-20261227-b8a6 enhancement | fix_committed | normal:** Visible link to newchirp.net in the apps
  Forum request for a visible website link. Desktop: newchirp.net link in the left menu on every page. Mobile (Android and iOS): link card at the top of the About page.
  Source: `forum` forum:Link (2026-12-27)
- **#w-20261229-58e8 enhancement | open | normal:** Drag several selected channels up or down together
  macOS 1.0.114 request. The drag handle carries one channel and dragging resets the selection to it.
  Source: `email` mailbox:1897
- **#w-20261229-ab28 enhancement | open | normal:** Easier way to email radio files (Gmail blocks .img attachments)
  Owner had to rename the .img to .txt to attach it in Gmail
  Source: `email` mailbox:1896
- **#w-20270102-0a7e enhancement | fix_committed | normal:** Zones: shift-click to select a range of channels
  Forum topic 118 request. Not answered yet.
  Source: `forum` mailbox UID 1995
- **#w-20261217-9490 maintenance | open | normal:** Native C/C++ radio bridge without the Python runtime
  Source: `email` Sent:40

### Desktop app

- **#w-20261126-0c01 bug | released | normal:** Find Repeaters: results scroll bar does not scroll the list on Windows
  1.0.75 Windows 11: the visible vertical bar belonged to the dialog page and sat over the results list's edge, so dragging it did not move the results; only Tab reached more. Results list now has its own interactive bar inset from the page bar; Windows-platform widget test drags it.
  Source: `email` mailbox:UID 1036
- **#w-20261203-f109 bug | released | normal:** Zone count includes the empty spare entry
  The banks and zones toolbar counted the driver-provided empty New zone entry, so creating the first channel-bearing zone did not change the displayed count. The count now includes only mappings that contain channels.
  Source: `release` desktop:367bd580f
- **#w-20261214-f337 bug | fix_committed | normal:** Write-done banner with Undo never closes and covers buttons
  Flutter SnackBar persist defaults to true when it has an action; duration ignored (Windows 1.0.93 screenshot).
  Source: `email` mailbox:UID 1449
- **#w-20261227-fb49 bug | pending_validation | normal:** Update from inside Windows 1.0.22-1.0.25 always fails
  Those versions download the installer, then reject it because it is not signed; their download-page button also does nothing because they refuse an address containing #. Fix ready on the server side: the reply to old versions has no Windows installer link and gives /download, which redirects to /#download. scripts/test-release-manifest.mjs passes, and fails on the old server. Not deployed yet.
  Source: `forum` forum topic 113, post 253
- **#w-20261227-a679 bug | awaiting_user | low:** Automatic port choice picked COM2 when the cable was COM3
  K6 owner on Windows had to choose COM3 by hand; NewChirp preselected COM2. Port details not known.
  Source: `mailbox` 1808
- **#w-20261231-ad50 bug | released | normal:** In-app update looks frozen on a slow download
  macOS 1.0.100 to 1.0.101: the update window sat at 36.1 MB of about 80 MB with no total, no speed warning and no Cancel, and the reporter force quit. The installed app was not touched.
  Source: `forum` forum topic 113, post 273
- **#w-20261122-685e enhancement | released | low:** Print the channel list
  5RH Pro owner asked to print channels. The Print button only prints the GMRS/FRS reference; workaround: Save as... CSV and print from a spreadsheet.
  Source: `email` INBOX:889
- **#w-20261203-5784 enhancement | released | normal:** Document tabs: several radios or files open at once, copy/paste between them
  Requested by email (Please add tabs; Joe) and forum (Managing multiple radios and using tabs?), both 2026-11-30. Explicit tabs only (New > New tab, Cmd/Ctrl+T); per-tab state and image files; shared clipboard. Earlier auto-tab version (37989cb42) was removed in a67709205.
  Source: `email` mailbox:UID1141
- **#w-20261227-a6bc enhancement | open | normal:** Hint when the port name suggests the wrong programming cable
  An owner read an AnyTone with a Baofeng cable by mistake and suggested using the port name as a clue. We said we would look at a warning.
  Source: `mailbox` 1775, 1807
- **#w-20261231-c421 enhancement | released | normal:** Paste a column of text into consecutive channels
  Forum request: copy a list of names or frequencies from a text file or spreadsheet and paste it down one column from the chosen channel. Paste currently handles only whole channels copied inside NewChirp.
  Source: `forum` forum topic 118
- **#w-20261227-16db release | released | normal:** macOS 1.0.110 published
  Universal signed, notarized and stapled DMG from 0530a5a1a: different-radio warning, bank/zone write fix, OpenGD77 refusal, old web backups open, RA89 graduated. 328 Flutter tests and 129 Python files pass; bundle check ok on both runtimes; SHA-256 e12d42726b8d8cc70a5ba4c222c53ea22b33bfe7811605d053785aded9cffb3f
- **#w-20261227-aef9 release | released | normal:** macOS 1.0.111 published
  Universal signed, notarized and stapled DMG from a5c3e2924: save a radio file with zones and settings; CSV saves say zones are left out. SHA-256 0b034f8e2b91fec070e069c054c28420555448f57f7af19c00dd9954fbd8d038
  Source: `maintainer` 
- **#w-20261228-9390 release | released | normal:** macOS 1.0.112 published
  Universal signed, notarized and stapled DMG from 6ef48738e: UV-5R Mini recovers when reply bytes arrive late (not hardware-confirmed). SHA-256 39777f6b0d405ce14e675040eb33f4dbcee64b381193bb653b85dbc8de5f1e8f
  Source: `maintainer` 
- **#w-20261228-5cac release | released | normal:** macOS 1.0.113 published
  Universal signed, notarized and stapled DMG from 28aaa43b1. SHA-256 7dbc7146ccfcbac8735ddfd6a1db66173bde1c67ea7c21910cbdb49e9cacd5ed
  Source: `maintainer` 

### Linux arm64 (Raspberry Pi)

- **#w-20261209-5c8c enhancement | open | low:** Linux arm64 build for Raspberry Pi OS (Trixie)
  Request for a Raspberry Pi release. Linux packages are x64 only; needs linux-arm64 Flutter build and arm64 bundled Python on the Linux build host. Workaround: Web Programmer in Chromium.
  Source: `github` github:ricktek954/newchirp#36

### Linux desktop

- **#w-20261217-6a30 bug | fix_committed | normal:** KDE Wayland HiDPI: UI not scaled (forced XWayland at 1x)
  Kubuntu 26.04 Wayland, Framework 13, 1.0.96 .deb: runner forces GDK_BACKEND=x11 on every Wayland session (added for KWin+NVIDIA freeze, w-20261121-ab4d); KDE draws XWayland apps at 1x.
  Source: `email` mailbox:UID 1523
- **#101 release | released | normal:** Linux 1.0.61 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 50f17c3c. The release restores read-only fixed-zone display for BF-F8HP-PRO and related radios; public manifest reports 1.0.61; package SHA-256 values are b32b6dc5ea2edcf1a7f6f29e0cae249357dd0ebe462b76cfbcd16757eee8ac27, 74ba479102c025ff4b3f65d7337f57467428c3bbe7b3c9cc8d0d828c1e084e41, c4306b569fc9f551b4b74f217663f16ec664f481ddf59b81ba3b1678470bac61, and e839269b1d6421b31ebc445dc21da7cb6638019dbf0d4b97315bf02edfaa10e1.
  Source: `release` desktop:50f17c3c
- **#w-20261119-3094 release | released | normal:** Linux 1.0.62 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 0d09b292. The release adds the Wouxun KG-689E/KG-699E driver, Icom CI-V no-tone recovery, TK-270G and 5RH Pro fixes, UV-5RM Plus v2 reply handling, and F4HWN module image support. Public manifest reports 1.0.62. Package SHA-256 values: 34dfca976a39e621ae7797bdb4148f1e1ae2c753df18feb2046320d72206e7aa, 9e8a8be6dc45c6342d7a9c9cfd89b3d88193acbd736edd7d7885bffa0aebd240, 8d313037c55f62f07455d2a996fae07fb06fbcdf45399895465b6177fd87502e, and 44c1585e5113f0300681dd19c1e564dbbe09bc0a7a912cb323a46d1a609a273f.
  Source: `release` desktop:0d09b292
- **#w-20261119-250d release | released | normal:** Linux 1.0.63 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 5c2c607f. The release adds the read-only Icom IC-F50V/F60V memory-capture profile, fixes fixed-zone write blocking after channel moves, and preserves radio-mapping memberships across location remaps. Public manifest reports 1.0.63. Package SHA-256 values: 01b9ab23a869829a58024cb1c086e753f1a39cf870b546a1cc4f6c309aa78898, 70a5f484b2ac85112e50c1468b3bd3d10cbd063e79300868ddf9de117909dc0b, 99b578e21654e28859f5cdd15f270d1be5f3c9e46e5a9463c694f3f8507dc15b, and 8ed7d2c954dfd349affa9f8aae3a22cc27c32573e05eb17da35904dc58c7779a.
  Source: `release` desktop:5c2c607f
- **#w-20261120-4857 release | released | normal:** Linux 1.0.64 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 12c4633d. The release fixes blank cross modes, preserves unloadable CHIRP settings, restores live band switching, adds collapsible channel-summary metrics, and carries CSV and bridge compatibility fixes. Public manifest reports 1.0.64. Package SHA-256 values: c58f4ef279e260f131eb700d651d4063e289999cf4bc7083cfde2a6529bcd0be, d4e13e4a0cacf24cc90cd428cd4633544588a7d8b4e69be75888d493211720c4, 26048b9b36e63eefe3016811d5232f6b6acf399f0a39a603e93ea5092127132e, and 05e0c9c23db86200c80924bdbdf86804126365d817e5f655dfa27f3e1073cf9f.
  Source: `release` desktop:12c4633d
- **#w-20261120-f0fb release | released | normal:** Linux 1.0.65 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 014df59b. The release integrates the approved RepeaterBook API relay, expands read-only Icom IC-F50V/F60V channel support, handles echoing cables on the Wouxun KG-689E, and carries related UI and error-reporting fixes. Public manifest reports 1.0.65. Package SHA-256 values: f3cf598266edcd1c75944703cbb3e4699afb82cf6282c8054e797922d3e1df9e, fd1af91bc3a84bbcb267fb0a3e19ec35c8d3a7b92b5407e1fb6415c14102210e, c0849973a05f21de913201ff4c3de253b9020e52af0f55a8dc162253a9349f20, and f1aca0d1b313ce5db5145407ff811cfb3f4979dadb611d9382e1cec3f4ae9958.
  Source: `release` desktop:014df59b
- **#w-20261120-0fa6 release | released | normal:** Linux 1.0.66 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 268f70cd. The release re-enables Radtel RT-950 Pro writes after physical read/write validation and adds receive-only channel handling and UI safeguards for marine and protected channels. Public manifest reports 1.0.66. Package SHA-256 values: d7135ce5062bff886b418a42b8e8c6fe5f06ce00f85bea4fd1acd7235ef9948f, 8c409604d642e68a1c764062699008d936990c523f7e3ea53f10f3998419b200, 1d8a92db199f83e240203ce9f6dbbd14e1b0e730474961b0ddefc0d9c0f0b8d9, and 3a6c8d357568ccc7873efe7974cd6ed335a10d3edfad066a910eb13f8a7feb47.
  Source: `release` desktop:268f70cd
- **#w-20261121-41b6 release | released | normal:** Linux 1.0.67 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 99175783. The release preserves moved channel extras through insertions, numbers TK-270G bank positions from 1 like KPG-56D, and adds RT-950 Pro Bluetooth read diagnostics. Public manifest reports 1.0.67. Package SHA-256 values: d8e8be645be49740dd6cec9ff6e7c14f989c542683235495b0ec9573e3116f79, c8bbf9c8ef4d3acede49c3fcd636fe0c7c6b498d2be49f3bd88ab0f19a9a2ed8, 85ef5b9c0ca708ee8590b926737328097cea642316f863525ecf724bfcf84a8b, and 4906d358a09bfbe57d3177bcc58a49686e63a8e6bc549dbfa4e7f6eb22d0780b.
  Source: `release` desktop:99175783
- **#w-20261121-1690 release | released | normal:** Linux 1.0.68 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 360773be. The release ends DM-32UV channel and zone names at the first NUL so stale padding no longer leaks into edited names. Public manifest reports 1.0.68. Package SHA-256 values: a60af27ff15691a98a88057f2f9b6213ed026dc0c65fc410e4d2add9c18ee3e8, 0ea65c3d2163d403923df814d4276c96407275f24b589298abf824677a3c7419, 4e5c027498b788f4c1747a0fa5f06482d1e04bcac51ea9c1ddd9d8ed0a798d0f, and b56ba89d36e0f513f73b2014809e4ecff49a8e8e58d0bd809b9bad76497c625d.
  Source: `release` desktop:360773be
- **#w-20261122-0a10 release | released | normal:** Linux 1.0.69 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 5dd9aa67. The release adds the experimental Retevis RA87 driver; fixes Retevis RT22 identification and Web Programmer mapping; adds the UV-5R Mini driver and OEM-style block retry; decodes Yaesu VX-170/VX-177 split tones; adds channel-list PDF printing; hardens radio-key clone readiness and stale-input flushing; fixes TK-270G bank counts; and updates UV-K60 Plus and F4HWN 7.0 behavior. Verification: all 249 Flutter tests passed; 597 Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; package payloads include the four release drivers and omit GLVND/EGL/GLES loaders; the embedded version and public Linux 1.0.69 manifest were verified. Package SHA-256 values: 18890608dadda95a0b4601cb376acd983958dc0947a075b7daa823d77c4060e0, f47c61949b62b60b276e6462d433ffb7a172f81c27dc9ca1e97cc98feae6ada8, 15be796f559b3f184308e8dd74899f79b5e9a6c2cc527dc6dd9bf178792f20d8, and fd7164a91f42a7d0a45871512e826b28de5f4cb503757be9cac6facbba7e9abe.
  Source: `release` desktop:5dd9aa67
- **#w-20261123-9236 release | released | normal:** Linux 1.0.70 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 76de9782. The release adds a write watchdog that ends stalled radio operations, treats malformed or out-of-range tone fields as no tone without rewriting them on DM-32UV, RT-950, and UV-17ProGPS images, and retries the UV-32/UV-5RM Plus handshake. It carries the latest Android USB and proxy broken-pipe triage plus all intervening driver-work records. Verification: flutter analyze passed; all 249 Flutter tests passed with the bundled Python 3.13 runtime; 605 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; DEB, RPM, and Pacman metadata and embedded version 1.0.70 were verified; DEB and AppImage Xvfb smoke tests passed; the AppImage launched under host Wayland and X11; package payloads include the changed drivers and bridge code and omit GLVND/EGL/GLES loaders; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.70. Package SHA-256 values: 2bdae61e142ec25efc3199a71ec3a95e782b9342253c7c7c638186f23d12d66a, d2cd41886d279e467f7aefba08d03cea6f0ea09b4cd2e3b77f33bc80d2c15f7c, d7faf36fcabe83dd02b1d0df1c4cb0b5077b21f31bd26dc52d2c2ef62ea0fcbe, and 895ec1bb9cc2b7706c35c7b918ac5ae1eb8b1372c2390a69f6c39e5ed2e4a68f.
  Source: `release` desktop:76de9782
- **#w-20261123-6cd4 release | released | normal:** Linux 1.0.71 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 98309c23. The release adds the read-only AnyTone AT-D878UVII Plus driver, fixes AnyTone D578 channel-bank sizing, adds the read-only Quansheng UV-K5 Robzyl RO-KO 512K profile, encodes Baofeng 5RX/UV-S9X3 channel power as the CPS does, and keeps unknown Baofeng power values readable without rewriting them. Verification: flutter analyze passed; all 249 Flutter tests passed with the bundled Python 3.13 runtime; 618 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; DEB, RPM, and Pacman metadata and embedded version 1.0.71 were verified; DEB and AppImage Xvfb smoke tests passed; the AppImage launched under host Wayland and X11; package payloads include the new drivers and power handling and omit GLVND/EGL/GLES loaders; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.71. Package SHA-256 values: 61d3e9b6f5f2d9a013bfd7e963ce2ea808d1c104fd2c865bbe58cb58cfaaa6dc, 67059796d48aa5c4daef76db0fa69d178a65564d78ca8dc2893ccca8771c45a4, 9796efebdab17374cb56d99f0e41598a5ac5fd4859caaf7f0e852dd620e7f019, and dcd91cc86a283a4ca415007d033048954755c3bb7d5f3f54c1fd650274f1aeea.
  Source: `release` desktop:98309c23
- **#w-20261123-bf5e release | released | normal:** Linux 1.0.72 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 6704d9bb. The release preserves the selected radio zone when replacing the channel list and allows repeat radio-settings writes. It also carries the RT22 tone and deployment updates plus the UV-5RM Plus zone, UV-82, KG-689, and settings-button report and reply records. Verification: flutter analyze passed; all 249 Flutter tests passed with the bundled Python 3.13 runtime; 618 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; DEB, RPM, and Pacman metadata and embedded version 1.0.72 were verified; DEB and AppImage Xvfb smoke tests passed; the AppImage launched under host Wayland and X11; package payloads omit GLVND/EGL/GLES loaders; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.72. Package SHA-256 values: 6903bbc19dc4a0d8ebf826287451e96696220a4df08540ba2ee271f4373c6605, 60a74750fb66bacf1b2cc2d02c6ea9c27cca40d5fcea53fcdde216f4f86d5c89, eaf12f5fe21c997b87f29aca8c979e0db680d1cac73402fc4add9117a01b5049, and e34cc9ce28b344bf3f82fb7351631947eff5c1c14a0f7f708737b2f6a5fe7396.
  Source: `release` desktop:6704d9bb
- **#w-20261124-4419 release | released | normal:** Linux 1.0.73 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit b8dd8004. The release adds Spanish and French beta interface translations, offers channel-name shortening for radio limits, resynchronizes FT-70D clone reads on the AH51G identifier, decodes Icom ID-5100 DTCS-T and pocket-beep tones, adds the TIDRADIO TD-H9 Normal/HAM/GMRS driver on the TD-H8 G4 transport, matches OEM memory-session timing for TK-863G, updates UV-5R Mini handshakes, and reuses loaded bridge drivers across reloads. Verification: flutter analyze passed; all 253 Flutter tests passed with the bundled Python 3.13 runtime; 636 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; DEB, RPM, and Pacman metadata and embedded version 1.0.73 were verified; DEB and AppImage Xvfb smoke tests passed; the AppImage launched under host Wayland and X11; package payloads include the TD-H9, UV-5RM Plus, TK-863G, and bridge updates and omit GLVND/EGL/GLES loaders; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.73. Package SHA-256 values: 3f0b742e9fe3e0b188d1a574d3c9d9743d60c2855fcfb735930c6c6762f0a914, bea404982c8bec2ec63f107888f129dcf8eaa63997d06cf942ad3967402b5189, 49739a2e85308e9a6ea3273c72100d958753cb0c4f7fecf832505d122f7eaade, and 93b0f1e1225f6033e6d532561454473602872f87e48317ec71a37fa379b6b56e.
  Source: `release` desktop:b8dd8004
- **#w-20261124-a1bc release | released | normal:** Linux 1.0.74 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 76519b2d. The release adds the experimental Ferrite RT-950 Pro link-protocol driver and web profile; renders corrupt Baofeng tone words as no tone; names the refused channel and write progress for live-radio refusals; adds FT-60 clone/cable guidance, sibling-model selection, and AnyTone USB guidance; prefers XWayland on Linux; adds the PMR446 frequency reference; and includes TH-D7G, UV-5R Mini, AT-D878UVII Plus, 5RX, and Wayland follow-up fixes. Verification: flutter analyze passed; all 254 Flutter tests passed with the bundled Python 3.13 runtime; 653 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; DEB, RPM, and Pacman metadata and embedded version 1.0.74 were verified; DEB and AppImage Xvfb smoke tests passed; the AppImage launched under host Wayland and X11; package payloads include Ferrite, Baofeng tone handling, PMR446, and bridge updates and omit GLVND/EGL/GLES loaders; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.74. Package SHA-256 values: c07aade70cc9efb115336f5a09e78a4ed3b64bfa90feec8f2b5c07d986ddbe87, 06e3fa3c80c5ce7eb2fcde11dd5645cdfa53c1ebae087c85e3917597448008d5, 02658d6459f53b684bbe42f9b102980884e8cc1b99d64e4071c5a072f7c67978, and 294483a0c8f92ca825332cec669b6c21db239294b7f60e56ffadef931e2163a6.
  Source: `release` desktop:76519b2d
- **#w-20261125-d644 release | released | normal:** Linux 1.0.75 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 79b693a5. The release fixes RT-950 Pro Ferrite zone reads by ending READ_MANY cleanly when the radio returns an empty non-advancing answer, and preserves an undecodable Baofeng 5RX S-CODE value for the repair step instead of stopping the write. Verification: flutter analyze passed; all 254 Flutter tests passed with the bundled Python 3.13 runtime; 654 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; DEB, RPM, and Pacman metadata and embedded version 1.0.75 were verified; DEB and AppImage Xvfb smoke tests passed; the AppImage launched under host Wayland and X11; package payloads include both fixes and omit GLVND/EGL/GLES loaders; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.75. Package SHA-256 values: 05fb23dda2e7de0bee2c1166b2bea1c61590d0439ea714a9bf6628ac06d2b8b9, 7fa461d62bd8d4676a712abcf9ddb7a5933ba67258947c035bd8b96bbe66ee46, 31ea654a6247256626d95140cbdc22ddf5c9428a10fe5aeed7e7c08085b9029d, and 49b6a837b90cf2b33899d0db2ab866e9a6a672cfee3ea807d039eb6599c72495.
  Source: `release` desktop:79b693a5
- **#w-20261126-83e1 release | released | normal:** Linux 1.0.76 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit ab66c0d7. The release adds the KPG-23D TK-350 session and KPG-32D TK-359 session with OEM DTR/RTS behavior; reads UV-5R settings before channels for radios that reject the jump back; reports the real UV-3R handshake error; accepts a 32-byte MD-UV380 DFU identity while keeping memory reads strict; retries the TK-863G 0x7C memory session like KPG-76D and reports received bytes; and explains the safe CSV route when a full image belongs to a different UV-5R radio. Verification: flutter analyze passed; all 254 Flutter tests passed with the bundled Python 3.13 runtime; 672 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; DEB, RPM, and Pacman metadata and embedded version 1.0.76 were verified; DEB and AppImage Xvfb smoke tests passed; the AppImage launched under host Wayland and X11; package payloads include the new KPG, UV-5R, UV-3R, DFU, bridge, and TK-863G changes and omit GLVND/EGL/GLES loaders; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.76. Package SHA-256 values: 3170f5a782647293747f5a93a64b2a297deb5b03a8d17be0b1edd2ca73cf6f49, 1aca797940d07b5949a188fde408b89fc22791f888c91cc2314c55230b83f73c, 467a9aa3a7032934dbcf982269fc73733e39088abe136a8bde5e13afa5a6a059, and 275d66593a360bc2702856a17e4a7f4ddf3744c1182b89a2241e418f7369f957.
  Source: `release` desktop:ab66c0d7
- **#w-20261126-87b7 release | released | normal:** Linux 1.0.77 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 8a24cd2f. The release decodes TK-350 channels across all UHF bands instead of hiding them, handles the TK-359 uniform Z-plus-fill block and uses the KPG-32D 32-byte channel records with flag-byte frequencies, and bounds IC-E90 table lookups so one out-of-table channel value cannot stop the channel list. Verification: flutter analyze passed; all 254 Flutter tests passed with the bundled Python 3.13 runtime; 677 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; DEB, RPM, and Pacman metadata and embedded version 1.0.77 were verified; DEB and AppImage Xvfb smoke tests passed; the AppImage launched under host Wayland and X11; package payloads include the TK-350, TK-359, and IC-E90 decoder changes and omit GLVND/EGL/GLES loaders; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.77. Package SHA-256 values: aefe1289b33eeb5a9b998daa62dcfbef05c804855d1e908b1802e7a5b75cef5e, 5225239ab8b6a64065bafa629426dae4cee1b104d8cabe77143e20aac9c939d8, 1e5b76ee86a5582ecff4f9d49e0ce54830ff2b2bff35b23596a87cabffb3de7d, and 919db7e723e3f47231f7758483b5014a48154c727f9382bd3d834faa4a46f485.
  Source: `release` desktop:8a24cd2f
- **#w-20261126-c9a6 release | released | normal:** Linux 1.0.78 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 3d16733f. The release decodes channels one at a time and reports undecodable slots instead of failing the whole list, lets bug reports attach the radio image, enables the experimental TK-350 write path and decodes/preserves its CTCSS tones, adds the UV-5RM Pro plain-PROGRAM synchronization fallback, and gives the Find Repeaters results list its own scroll bar. Verification: flutter analyze passed; all 257 Flutter tests passed with the bundled Python 3.13 runtime; 693 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; DEB, RPM, and Pacman metadata and embedded version 1.0.78 were verified; DEB and AppImage Xvfb smoke tests passed; the AppImage launched under host Wayland and X11; package payloads include the per-channel decode, image-report, TK-350, UV-5RM Pro, and Repeater UI changes and omit GLVND/EGL/GLES loaders; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.78. Package SHA-256 values: 25bdf0a5781d8d773cc9404e84e2a890d8c11a543bf3b9557137224ffe13c60a, b6faf0562f8d81e9190868fae5d92ef1f7d231b3dc37ecac28ac1fae3e1ce569, 2ceb67a0294f180f582495d2c7c6db5d3c5529495a0aff47b81098159954756a, and 6d4f7c15b3e23b48f19033e354baa0c3c5c2e9c2e5d7cc1549af3f6fb3d6c013.
  Source: `release` desktop:3d16733f
- **#w-20261127-df60 release | released | normal:** Linux 1.0.79 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit d1665f13. The release adds the Quansheng TK11 OEM login/session flow before uploads, decodes and writes TK-350 5 kHz channels by their step bits and writes CTCSS tones, and makes UV-5RM Pro/5RH Pro announce at 19200 first while skipping stray bytes before the sync acknowledgement as the v1.12 CPS does. Verification: flutter analyze passed; all 257 Flutter tests passed with the bundled Python 3.13 runtime; 701 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; DEB, RPM, and Pacman metadata and embedded version 1.0.79 were verified; DEB and AppImage Xvfb smoke tests passed; the AppImage launched under host Wayland and X11; package payloads include the TK11, TK-350, and UV-5RM Pro changes and omit GLVND/EGL/GLES loaders; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.79. Package SHA-256 values: a6864bd263e2b32b15cc66dd76f164c86ee2bb7426a62fb069e65f8290a6f64f, 3e349d34dbcf5ccf185e6ac6baf201bdfde4f3f96e9da87cef4299c3bfd7e50f, 306aecb74cff4af8c3d4b3df2170a3928b9689fa8eeb68e35de0eecb729353a6, and 6190fa6a17e928b68b4de5b15f00fe44c30c24c782cf1bcbc46c64c8d9bd0804.
  Source: `release` desktop:d1665f13
- **#w-20261128-d9da release | released | normal:** Linux 1.0.80 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 35d6776a. The release adopts upstream CHIRP f28d9202 with 99 upstream commits, adds the upstream-review and pinned-catalog export tooling, keeps NewChirp driver precedence, fixes TK-359 6.25 kHz decoding/name order/TX display, aligns MD-UV380 DFU writes with dmrconfig/QDMR, retries short DM-32UV flash reads, and accepts CSV files whose rows are each wrapped as one quoted field. New upstream radios include BTECH UV-PRO, Kenwood TH-K20/TM-D750, Yaesu FTM-150E, and Zastone ZT-D9000. Verification: flutter analyze passed; all 258 Flutter tests passed with the bundled Python 3.13 runtime; 722 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; DEB, RPM, and Pacman metadata and embedded version 1.0.80 were verified; DEB and AppImage Xvfb smoke tests passed; the AppImage launched under host Wayland and X11; package payloads include the new CHIRP pin, TK-359, MD-UV380, DM-32UV, and CSV changes and omit GLVND/EGL/GLES loaders; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.80. Package SHA-256 values: 99f674f668593f80018e8b0ade7319e5b6dd4139909de0271672d2a137430c85, e84f7f06660edbcd060c2219d58eeb71e500d1b3a1df9349485c4e6282c71764, 08b83b009d6cef8e809f4940a45431c0f4927f65b4a32fbbda7462e9ffbe82eb, and cba2d247e5f505818554568d8a0410f3e36c9a5b7f18fc6e47f959cd11ae1c37.
  Source: `release` desktop:35d6776a
- **#w-20261128-88a4 release | released | normal:** Linux 1.0.81 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit c2a12382. The release keeps NewChirp drivers in a dedicated newchirp_drivers folder beside CHIRP and loads them after upstream drivers, so all 75 NewChirp driver IDs take precedence in packaged builds; it adds the driver-bundle verification gate to Linux packaging and carries the upstream CHIRP f28d9202 changes. Verification: flutter analyze passed; all 259 Flutter tests passed with the bundled Python 3.13 runtime; 726 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; the bundle-driver gate loaded 621 models across 64 vendors with zero problems and preserved all 75 NewChirp IDs; DEB, RPM, and Pacman metadata and embedded version 1.0.81 were verified; DEB and AppImage Xvfb smoke tests passed; the AppImage launched under host Wayland and X11; package payloads contain the dedicated driver folder, have no newchirp driver mixed into chirp/drivers, and omit GLVND/EGL/GLES loaders; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.81. Package SHA-256 values: bb1f8418f44788925b849a337b28a4858a06e3842158dedfe1b4447cb2be62f8, 588deec35d4aec9c0492bceb0c919efeb29bdc581a25ce64abef45d5869cedfa, c92a8c92ed1aa227f2cf1c3b05603c9d9fc4c9e9bbee833bdbfaf6984c06ae23, and 67b02634b02030d07fb0860a253b6e2418e097e736c94f7862a708d077a16e6a.
  Source: `release` desktop:c2a12382
- **#w-20261129-cc09 release | released | normal:** Linux 1.0.82 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 2b0aafd3. The release fixes FTX-1 writes by treating CAT set commands as silent, checking refusals, keeping the repeater offset out of MW P3, and verifying MW by MR read-back; fits unsupported tuning steps for MD-UV380 so GMRS and narrow channels upload; and gives the Wouxun KG-UV9D Plus family the OEM CPS identification timeout. It also carries the structural newchirp_drivers layout and driver-bundle release gate. Verification: flutter analyze passed; all 259 Flutter tests passed with the bundled Python 3.13 runtime; 734 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; the bundle-driver gate loaded 621 models across 64 vendors with zero problems and preserved all 75 NewChirp IDs; DEB, RPM, and Pacman metadata and embedded version 1.0.82 were verified; DEB and AppImage Xvfb smoke tests passed; the AppImage launched under host Wayland and X11; package payloads include the FTX-1, MD-UV380 tuning-step, and Wouxun timeout changes, keep NewChirp drivers in the dedicated folder, and omit GLVND/EGL/GLES loaders; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.82. Package SHA-256 values: 2b804222195ea0854d6b48e6f6e063e3853aa0d23419ace6a44b62912a030768, 702706c372eabe41ac9d2871239620cee8d69c55d99be2cf6954a5906987ebcd, f34674083077c2d488fdba962ed2188516ed77dca8015fc60e1d1cc48a250e60, and c9b541e78de47c03f4c5bd6b346cc165af9081095e2ecf936eaf07cf93b95d3a.
  Source: `release` desktop:2b0aafd3
- **#w-20261201-ee7d release | released | normal:** Linux 1.0.83 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 6e147539. The release lists CHIRP alias models such as Radioddity QB25 and Baofeng UV-82III in the picker, finds the MD-UV380 DFU radio after its USB address changes, preserves out-of-range list settings as their raw writable index, lists vendor-named macOS serial ports such as Prolific PL2303G, and updates the AR-8118 CPS session to jump from S to the ID block. The bundled catalog now exposes 660 models across 74 vendors while keeping all 75 NewChirp driver IDs. Verification: flutter analyze passed; all 262 Flutter tests passed with the bundled Python 3.13 runtime; 742 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; the bundle-driver gate loaded 660 models across 74 vendors with zero problems and preserved every NewChirp ID; DEB, RPM, and Pacman metadata and embedded version 1.0.83 were verified; DEB and AppImage Xvfb smoke tests passed; the AppImage launched under host Wayland and X11; package payloads include the alias, DFU, list-setting, serial-port, and AR-8118 changes, keep NewChirp drivers in the dedicated folder, and omit GLVND/EGL/GLES loaders; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.83. Package SHA-256 values: 3f59f343ff4b1a14c3f158d4b99996800d231a1f06754a1a232a59b95a62a0e3, d6953dd5e3de76bac483b17f0435abe8fc2cc5c70b189356e1d4af504c90f78d, db787f0c52c2c3a5ea3ed8f479b81d888701c81fc70b4f0e5eef668a4bb001dd, and eb3d70e4a5530ca781a3eafb3f07e5c1c7a8ddbc9a5412398810226b1a36698c.
  Source: `release` desktop:6e147539
- **#w-20261201-e0d1 release | released | normal:** Linux 1.0.84 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 793351d6. The release makes whole-number RX frequency filters match the entire MHz while decimal filters remain exact, and keeps the channel table and filter controls visible when no channels match. It carries the cumulative 1.0.83 improvements: CHIRP alias models in the picker, MD-UV380 DFU rediscovery, raw-index preservation for out-of-range list settings, vendor-named macOS serial ports, and the AR-8118 S-to-ID session flow. Verification: flutter analyze passed; all 266 Flutter tests passed with the bundled Python 3.13 runtime; 742 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; the bundle-driver gate loaded 660 models across 74 vendors with zero problems and preserved all 75 NewChirp IDs; DEB, RPM, and Pacman metadata and embedded version 1.0.84 were verified; DEB and AppImage Xvfb smoke tests passed; the AppImage launched under host Wayland and X11; package payloads include the filter fix and cumulative 1.0.83 changes, keep NewChirp drivers in the dedicated folder, and omit GLVND/EGL/GLES loaders; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.84. Package SHA-256 values: 0c8d1320c559d2107ce670c5bb2a515c160b4347cfd439088f78a9bacffd52ba, cc4f9f1f161979c3f881ef87a5178f7b052dd08bedfc3e5f8494a1a158bd82d2, 5dffbce3b08b7350ce1380c5dccf68974f1f998ded013c6fd5563ed5e3b0566b, and fd1e05940cb4d860696950d32b70c2c9b4eca181c7db6f7ce0a240934a86c622.
  Source: `release` desktop:793351d6
- **#w-20261201-85ea release | released | normal:** Linux 1.0.85 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 8da66a319. This build sends the CS-41S initialize/model identify sequence for the IC-41S, retries short 5RH Pro read blocks without requiring the echo prefix, enables TK-359 frequency-only writes for the controlled owner test, and explains the FT-60 [MONI] --RX-- sequence when a write gets only the cable echo. Verification: flutter analyze passed; all 266 Flutter tests passed; 747 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; the bundle-driver gate loaded 660 models across 74 vendors with zero problems and preserved all 75 NewChirp IDs; all four packages embed version 1.0.85 and CHIRP f28d9202, keep NewChirp drivers in the dedicated folder, and omit GLVND/EGL/GLES loaders; DEB and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; server SHA-256 values, all public downloads, and the Linux platform manifest reported HTTP 200/1.0.85. Package SHA-256 values: e46f6e44a4592b597f93a62d019d6b24b94996a5fbd36997b4fce4da11a180b9, adf144ec0da2a6449f84d4bf977776eb15af74fd9c4e7dea995827546a6cf841, 23f29ddc336d6c9d31587eb733cf647054329b9eab8bfda38e1c37620706bc56, and 3b75ff67b4f63aef26a80c2b2f4cb12e4e09051e08d29f381684cfdd22d04738.
  Source: `release` desktop:8da66a319
- **#w-20261203-5fc4 release | released | normal:** Linux 1.0.86 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit d5ef1d466. This build adds document tabs for opening several radios or files at once with shared channel copy/paste, fixes the Cmd/Ctrl+T shortcut and the zone count including the empty spare entry, and adds read-only profiles for Moonraker Metis, QYT KT-780 Plus, Quansheng UV-K10 Pro, and UV-K5 IJV VN3 firmware. It also enables automatic UV-5RM Plus v2 detection, reads Retevis RA79 without the optional calibration blocks, adds FTX-1 CN00/CN01 tone reads and correct MW tone codes, probes CAT baud rates for FT-991A/FTX-1 writes, and makes TK-359 no-op writes and 470.000 MHz test channels explicit. Verification: analyzer clean; all 271 Flutter tests passed; 774 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; the bundle-driver gate loaded 666 models across 75 vendors with zero problems and preserved all 80 NewChirp IDs; all four packages embed version 1.0.86 and CHIRP f28d9202, keep NewChirp drivers in the dedicated folder, and omit GLVND/EGL/GLES loaders; DEB and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; local and server SHA-256 values match; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.86. Package SHA-256 values: a091837a657a17b58bb92657f10cc556443dd80f5d2a66e6afb41c1fff0a03ef, b44783bc924681865e3c40b506df51d8074f39f2a753ff8869efbef10e6be27d, 843bbf3f524022cf3de1f917977a570de5131b03ec023068101920353dd305e2, and c63f1a5f314665efb362577d5524e64e343de8f9fd72f1c816738ebd52102ce9.
  Source: `release` desktop:d5ef1d466
- **#w-20261204-3892 release | released | normal:** Linux 1.0.87 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 9b42c7d8c. This build adds Quick write, which skips routine write summaries and repeat instructions while retaining safety stops, creates a write-backup image before every write, and offers Undo from the saved image. It also lists the Pxton PX-999S as a BF-T20FRS alias, reads a TH-350 00 00 receive tone as no tone, skips a UV-K5 programming cable echo, and allows spreadsheet CSVs whose unused tone is 0.0 to write. Verification: analyzer clean; all 275 Flutter tests passed; 783 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; the bundle-driver gate loaded 667 models across 76 vendors with zero problems and preserved all 80 NewChirp IDs; all four packages embed version 1.0.87 and CHIRP f28d9202, keep NewChirp drivers in the dedicated folder, and omit GLVND/EGL/GLES loaders; DEB and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; local and server SHA-256 values match; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.87. Package SHA-256 values: 7eee526a283dd8a71e77d2a841344df5cbc760473cc995d6194d13324c0992e9, bf472a46dfb4a60fcb2961f25a5a0946e5dfb8049366c191c30f5bb942a4343a, 3e76f1c86dfed4191108d0f51e4bd64602fc5a3ffe8c5a94892860b2debc3fb4, and d7225e72fc9592b80aeb4829d2b7fca069bda94a9682d82e7c0c78cf1587e8c4.
  Source: `release` desktop:9b42c7d8c
- **#w-20261205-bb2a release | released | normal:** Linux 1.0.88 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 3bfe09b81. This release carries the fixes and report follow-ups since 1.0.87, including Baofeng K67 Pro table writes, the experimental read-only AnyTone AT-D168UV driver, MA1 A9305B skip recovery, IC-41S serial lines, GA-510 V2 ordering, FT-857 US selection, and the Linux window-size clamp. Verification: flutter analyze passed; all 275 Flutter tests passed with the bundled Python 3.13 runtime; 797 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; the bundle-driver gate loaded 668 models across 76 vendors with zero problems and preserved all 81 NewChirp IDs; all four packages embed version 1.0.88 and CHIRP f28d9202, keep NewChirp drivers in the dedicated folder, and omit GLVND/EGL/GLES loaders; DEB and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; local and server SHA-256 values match; production environment secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.88. Package SHA-256 values: 6ef51a85a6be7a13e7156d23af2e8b25ac774ba8b2924711ffc15c30320b2ba4, a6789776648173ed834b30b0c3dca9da64d51e116d3002cc0d6c45a019de86fd, ca343382760e7afaf29f816b5ccfc88d74503a5ea966a6043fa472dd3ba9bd0e, and c72384bb5f3023c9cbade9cecc7923a1276672199713e27d6b102651c1b0c894.
  Source: `release` desktop:3bfe09b81
- **#w-20261206-b51a release | released | normal:** Linux 1.0.89 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 60c9e8b62. Since 1.0.88 this release adds the BTECH UV-PRO Bluetooth request retry, verifies live channel writes by reading them back, shows erased AnyTone 778UV in-use records as empty, reads the IC-41S 0x1980-byte clone safely as read-only, keeps channel comments in a separate zone, adds Yaesu FT-991 non-A CAT read/write support, and imports CSV files with separate RX/TX frequency and tone columns. Verification: flutter analyze passed; all 281 Flutter tests passed with the bundled Python 3.13 runtime; 820 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; the bundle-driver gate loaded 669 models across 76 vendors with zero problems and preserved all 82 NewChirp IDs; all four packages embed version 1.0.89 and CHIRP f28d9202, keep NewChirp drivers in the dedicated folder, and omit GLVND/EGL/GLES loaders; DEB and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; local, server, and public SHA-256 values match; production environment secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.89. Package SHA-256 values: 7bf726e9a91bf37c8a1258d40ba08a8f6949f2b3c12ca685fc1be72dc33df9f8, 5ef99ccbf9c67dda4547c69582542fabde17d7bc7ab51ee25d7b0e5cefcdf409, aa00317133bbc2fa000674dd83d25baf56000d14ac387f6175def6fb68cf33fc, and 84242bbc1837260f96474db04c0a10c90d0dcc0b779486c55aa3353ede420f80.
  Source: `release` desktop:60c9e8b62
- **#w-20261206-d1b8 release | released | normal:** Linux 1.0.90 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 4532eb7f7. Since 1.0.89 this release restores the last session tabs at startup, warns before quitting with unsaved tabs, and paces and retries the TH-9800 handshake and block ACK as TYT CPS does. It also carries the IC-41S write-capture implementation while keeping that write path disabled. Verification: flutter analyze passed; all 291 Flutter tests passed with the bundled Python 3.13 runtime; 831 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; the bundle-driver gate loaded 669 models across 76 vendors with zero problems and preserved all 82 NewChirp IDs; all four packages embed version 1.0.90 and CHIRP f28d9202, keep NewChirp drivers in the dedicated folder, and omit GLVND/EGL/GLES loaders; DEB and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; local, server, and public SHA-256 values match; production environment secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.90. Package SHA-256 values: ebe6515ff3f0f77edba87c43b0e295c0e54d40ff4c7e984ff353a68fff86df46, 993eff8344c1b6b28615c246088c73332f4898f70bebeab6b946170af0d0d3ee, 1f53849f5c3133e62a255a72d2113189a464c65ad9bac27ae4c8e2f698d7a6ce, and c67a037a6e1b693ee96119440b6ebfde47b6c305d2c0eaa73ad7207476d9a9aa.
  Source: `release` desktop:4532eb7f7
- **#w-20261206-313d release | released | normal:** Linux 1.0.91 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 06575bef1. Since 1.0.90 this release keeps an FTX-1 stored channel that the radio cannot erase, completes the write safely, and pins the Write settings bar below the radio-settings list. Verification: flutter analyze passed; all 291 Flutter tests passed with the bundled Python 3.13 runtime; 833 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; the bundle-driver gate loaded 669 models across 76 vendors with zero problems and preserved all 82 NewChirp IDs; all four packages embed version 1.0.91 and CHIRP f28d9202, keep NewChirp drivers in the dedicated folder, and omit GLVND/EGL/GLES loaders; DEB and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; local, server, and public SHA-256 values match; production environment secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.91. Package SHA-256 values: 664049df6869e4c82fafd79fd81160f1ac55494c213dc944aee4d2cf99c44257, af7613ee4f09a459fbf60a2d38779a068c11b1724e5bf52b1aad0e0aad19b15a, a94df013445854889786dcad9587bae254cdfd18bfdbe1412423e741b275d536, and d03dcc37e913618b7574b7bcc7a3b396a66b395fc4bdfb9e3ae659d8057b5225.
  Source: `release` desktop:06575bef1
- **#w-20261207-7dff release | released | normal:** Linux 1.0.92 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit f3510b59a. Since 1.0.91 this release fixes FT-991 receive ranges, decodes VX-3 channels across multiple banks, and handles stale input during the 778UV handshake. Verification: flutter analyze passed; all 291 Flutter tests passed with the bundled Python 3.13 runtime; 840 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; the bundle-driver gate loaded 669 models across 76 vendors with zero problems and preserved all 82 NewChirp IDs; all four packages embed version 1.0.92 and CHIRP f28d9202, keep NewChirp drivers in the dedicated folder, and omit GLVND/EGL/GLES loaders; DEB and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; local, server, and public SHA-256 values match; production environment secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.92. Package SHA-256 values: 60b832270cd4346f7dd1ff96b289a64fb383812fc03c9ce13d53a01d3983f9f3, a928feed27f99c94bbe0e2205d7cad69fe4f3f24b842d13756f7fdfafb7eb6bc, 06f7ebaf8468350f8e1c79a2894bb3924bfc41b74a2a15837d52d51e455b4d10, and 8b8be79480aa30a639dffab58d04299a33419300da608bb7a9b3750b48263875.
  Source: `release` desktop:f3510b59a
- **#w-20261209-dba4 release | released | normal:** Linux 1.0.93 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 573e9f723. Since 1.0.92 this release carries the IC-41S identify handling, Yaesu FT-991A mode fixes, Baofeng 5RH Pro handshake handling, and Kenwood TK-863G block retries, plus the related Web Programmer deployment. Verification: flutter analyze passed; a full serial Flutter run passed all 291 tests with the bundled Python 3.13 runtime after one confirmed parallel-only CPS2 timing flake passed in isolation; 849 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; the bundle-driver gate loaded 669 models across 76 vendors with zero problems and preserved all 82 NewChirp IDs; all four packages embed version 1.0.93 and CHIRP f28d9202, keep NewChirp drivers in the dedicated folder, and omit GLVND/EGL/GLES loaders; DEB and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; local, server, and public SHA-256 values match; production environment secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.93. Package SHA-256 values: 37888b3688ca76fa9ccf140c50fd246382de15d43e957ae4127ec720f8eca5c2, a3d8de94703277864bbf41f4db9fa5941cb25c0dd965a097b5517915a15094b9, 5d9bb6ef88f0d308de7d36d8da6c80dfdcebdec52c7a28540c38b1ecce8d61ad, and 1e525d808d72588e572c062c6d04509ca10ba12124f5d377891fa1932d0890df.
  Source: `release` desktop:573e9f723
- **#w-20261210-58df release | released | normal:** Linux 1.0.94 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 10315c1b9. Since 1.0.93 this release enables UV-PRO writes on firmware 0.9.6, permits reopening live-radio snapshots, preserves the DM-32UV TX-admit interpretation for mixed channel values, uses the KG-935G one-second read timeout, writes IC-7410 channels with an empty template memory, and adds the Baofeng 5RH Pro display-dark guidance plus the UV-17 Web Programmer split-tone fix. Verification: flutter analyze passed; all 291 Flutter tests passed in a full serial run with the bundled Python 3.13 runtime; 862 bundled Python tests passed with two fixture-dependent skips; the Ubuntu 20.04 ABI check passed with maximum GLIBC 2.18; the bundle-driver gate loaded 669 models across 76 vendors with zero problems and preserved all 82 NewChirp IDs; all four packages embed version 1.0.94 and CHIRP f28d9202, keep NewChirp drivers in the dedicated folder, and omit GLVND/EGL/GLES loaders; DEB and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; local, server, and public SHA-256 values match; production environment secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.94. Package SHA-256 values: aca12d0f64ee7021b4beb7bc651b844c4363f806681520cdb8442c4f81abfe5a, 36c4146522a137cef9b4dd2473eeb68b11733d3e7aef151631bed5e1db41b0ed, 4d7ffa0bd4b1388abe39d5cf612fa4934dda54e88220bf6c9818fbffe90c23b9, and e563afaae7bc087c5ee11086027cb2be12bd9b4140bb178fe0f3badb0b80618f.
  Source: `release` desktop:10315c1b9
- **#w-20261213-4102 release | released | normal:** Linux 1.0.95 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit f4e9153a8. Since 1.0.94 this release adds the experimental Retevis RA89R driver; UV-PRO firmware 0.9.6 writes and live-snapshot reopening; FTX-1 AM-stored tones; Wouxun KG-UV8D CPS tone storage; GA-510 V2 FF identity follow-up; RT-880G write ACK pacing; AnyTone 5888UV all-FF empty slots; IC-41S 12.5 kHz channels; TD-H9 variant messaging; hidden macOS Bluetooth ports; compatibility checks that exclude flagged channels from uploads while preserving unsaved edits; and website catalog coverage validation. Verification: analyzer clean; all 298 Flutter tests in a full serial run with the bundled Python 3.13 runtime; 909 bundled Python tests with four fixture-dependent skips; Ubuntu 20.04 ABI maximum GLIBC 2.18; the bundle-driver gate loaded 670 models across 76 vendors with zero problems and preserved all 84 NewChirp IDs; all four packages embed version 1.0.95 and CHIRP f28d9202, keep NewChirp drivers in the dedicated folder, and omit GLVND/EGL/GLES loaders; DEB and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; local, server, and public SHA-256 values match; production environment secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.95. Package SHA-256 values: 7e84c532e16e906e4b2c1122724122b350a0ce5b95c4826bd27da23249ccd886, 89fb43962f1ea1dce8997deae07f95614742f7c4d16026bc91bb9bace99f56fb, e2a1e8e83d75bc54421ace05ef03ed95699030d11bf7876ffd771a9439876052, and ce670dec96b03b2e3c5755c90656a998461142a9d39dde2a87475ac906eeb7ec.
  Source: `release` desktop:f4e9153a8
- **#w-20261214-5421 release | released | normal:** Linux 1.0.96 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 06206a534. Since 1.0.95 this release stops FTX-1 writes from copying the VFO into memories with AM, preserves every radio mode code and reports tone mismatches without stopping the write, masks the UV-PRO firmware 0.9.6 radio-set flag in read-back checks, auto-dismisses the write-done snack bar, and orders Quick write backup pruning by filename timestamp. Verification: analyzer clean; all 298 Flutter tests passed in a full serial run with the bundled Python 3.13 runtime; 914 bundled Python tests passed with four fixture-dependent skips; Ubuntu 20.04 ABI maximum GLIBC 2.18; the bundle-driver gate loaded 670 models across 76 vendors with zero problems and preserved all 84 NewChirp IDs; all four packages embed version 1.0.96 and CHIRP f28d9202, keep NewChirp drivers in the dedicated folder, and omit GLVND/EGL/GLES loaders; DEB and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; local, server, and public SHA-256 values match; production environment secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.96. Package SHA-256 values: daaf5c8cd1870da77ca84215e688840bb45ffc5661ab00637cefe7912f3fbe4c, 5df781abb4ac2c27b34a75115d39588b8fa11ea707500c02115f4cc93a27ecc8, 0d405d29784676d8c51e44847e1d1bc4096c5dfd7793c11dc743804961512870, and 3897e44f47e3389b69605adf89742f94aad802516e78d685bee9a04969c48936.
  Source: `release` desktop:06206a534
- **#w-20261217-895c release | released | normal:** Linux 1.0.97 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 8afa979b9 (version commit 43b869475 plus the RPM packaging fix). Since 1.0.96 this release adds experimental writes for Abbree AR-8118, Baofeng UV-32 WaveX 9.0, Quansheng UV-K5 F4HWN v4.x, UV-K10 Pro, KSUN UV-K60 Plus, Moonraker Metis, AnyTone AT-D168UV, RT-950, IC-41S, and RT97L GMRS; read-only drivers for Ailunce HD2, Icom ID-5200, and Retevis NR40; Kenwood TK-350/TK-359 DQT tones, add/delete, rename, and TX-off; IC-7200 named-channel verification and split-mode TX matching; FTX-1 undefined-mode handling; TK-863G KPG-76D block reads and CSV power matching; TH-9800, TD-H3, UV-32, and CSV fixes; Linux display-backend selection; bundled Ubuntu 20.04 libusb-1.0; and an RPM fix that preserves the pre-stripped bundled Python runtime. Verification: analyzer clean; all 300 Flutter tests passed in a full serial run with the bundled Python 3.13 runtime; 1107 bundled Python tests passed with five fixture-dependent skips; Ubuntu 20.04 ABI maximum GLIBC 2.18.0; the bundle-driver gate loaded 679 models across 77 vendors with zero problems and preserved all 91 NewChirp IDs; all four packages embed version 1.0.97 and CHIRP f28d9202, contain Python 3.13.15, libusb-1.0.so.0, 100 driver modules in the dedicated folder, no NewChirp modules under chirp/drivers, and no GLVND/EGL/GLES loaders; DEB, RPM, and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; local, server, and public SHA-256 values match; production environment secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.97. Package SHA-256 values: 8333e5834f39922e02812ce6f83b5d45baedf5a9fff2b127df12955c8fc4015d, 0e1cf705aaeef04192127bf74e7cbe3bd32cb6e3fecd48a925e4d164d59cccd3, b58098e76f2f0f63eac391b325647c76e2c949d135b0b3124b4b00652018c618, and 65114110dfbb52a0e997ec3af7ffea75763c6ccb1f79fda44c561f5ef99efcc2.
  Source: `release` desktop:8afa979b9
- **#w-20261219-30cb release | released | normal:** Linux 1.0.98 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 47efc2bb4. Since 1.0.97 this release adds the experimental Hiroyasu CQ-7373 read/write driver, inline channel-field editing from the channel table, Retevis MA1 A9305B scan-list editing, BTECH UV-PRO channel numbering 1-30, and the Baofeng UV-25 Plus profile; prevents IC-41S transmit on UHF CB 22/23 and 61-63; names reported TD-H8/TD-H9 G4 variants; explains UV-17 family held-low handshakes; refuses folders and document packages when opening channel files; starts Paste at the first row of a selected block; improves DM-32UV, AnyTone 778UV, nicFW950, and wrong-model error messages; and graduates RT97L GMRS out of Experimental. Verification: analyzer clean; all 308 Flutter tests passed in a full serial run with the bundled Python 3.13 runtime; 1155 bundled Python tests passed with five fixture-dependent skips; Ubuntu 20.04 ABI maximum GLIBC 2.18.0; the bundle-driver gate loaded 681 models across 77 vendors with zero problems and preserved all 93 NewChirp IDs; all four packages embed version 1.0.98 and CHIRP f28d9202, contain Python 3.13.15, libusb-1.0.so.0, 102 driver modules in the dedicated folder, no NewChirp modules under chirp/drivers, and no GLVND/EGL/GLES loaders; DEB, RPM, and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; local, server, and public SHA-256 values match; production environment secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.98. Package SHA-256 values: 3d31dadb10c21cbff40993f2b336671b65399d6e5657b69bfdfa77b3e06ea102, 1ae8bd230cf64139a532e6d85dfeb6291062f2ffaedf2f5c599567d2d53770c2, 665eaf682c8ce1b3c089dc5206037de5afa0d465d2cc4aa5676932646e39f8b4, and 97e1bb114de13eeca574aa659e72f5cec22b475e828d83ad2c297782075aa6d3.
  Source: `release` desktop:47efc2bb4
- **#w-20261220-a9fa release | released | normal:** Linux 1.0.99 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 17d49a380. Since 1.0.98 this release re-reads IC-7100 cut-off memory records instead of using them for writes, reads RT-950 Pro channels back after a stock write, and handles Moonraker Metis first write blocks that begin with 06, accepting 05 then 06. Verification: analyzer clean; all 308 Flutter tests passed in a full serial run with the bundled Python 3.13 runtime; 1161 bundled Python tests passed with five fixture-dependent skips; Ubuntu 20.04 ABI maximum GLIBC 2.18.0; the bundle-driver gate loaded 681 models across 77 vendors with zero problems and preserved all 93 NewChirp IDs; all four packages embed version 1.0.99 and CHIRP f28d9202, contain Python 3.13.15, libusb-1.0.so.0, 102 driver modules in the dedicated folder, no NewChirp modules under chirp/drivers, and no GLVND/EGL/GLES loaders; DEB, RPM, and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; local, server, and public SHA-256 values match; production environment secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.99. Package SHA-256 values: 3fd6bce827ed2685ec9e72f0e07630f19b00b594ab02ff54ddf2b6e2336cc9f5, 7035e586c76c305550a2d07ad078448b381c0998d36352130a56912c20d49447, 676b5c5f627fdb3ce94a8b05ff34c7cfc9ca50d6d22c1047015a0b439a0f929f, and 8aa4200cff6657e8d00e39cf46c83ce3f23a1a12d53b906f3963dab6a7a38627.
  Source: `release` desktop:17d49a380
- **#w-20261223-14ea release | released | normal:** Linux 1.0.100 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit f5699c728. Since 1.0.99 this release adds the experimental TYT TH-8600 driver; channel sorting by name or frequency; IC-41S scan groups, UV-K10 Pro 6.25 kHz, and NFM defaults for new channels; TK-x80 invalid-table write refusal; repeater-name shortening; official AnyTone AT-778UV/AT-779UV variant names; and the shared 1.0.100 version bump. Verification: analyzer clean; all 318 Flutter tests passed serially with the bundled Python 3.13 runtime; 1232 bundled Python tests passed with five fixture-dependent skips; Ubuntu 20.04 ABI maximum GLIBC 2.18.0; the bundle-driver gate loaded 685 models across 77 vendors with zero problems and preserved all 96 NewChirp IDs; all four packages embed version 1.0.100 and CHIRP f28d9202, contain Python 3.13.15, libusb-1.0.so.0, 106 driver modules in the dedicated folder, no NewChirp modules under chirp/drivers, no bytecode caches, and no GLVND/EGL/GLES loaders; DEB, RPM, and AppImage Xvfb smoke tests and AppImage host Wayland/X11 launches passed; local, server, and public SHA-256 values match; production environment secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.100. Package SHA-256 values: 1d046be63cf15b048afd4c4fbcdb5cbfeb3f047a7c441ae832fa6687233ed3b9, abe05d7f9f405f3b5f204b3459dff8fcc801f0ec2d40b5b74456bc2de62562b4, 40dc7774c74e579ee541ace3cef7fae4b042875ba376c63cb95cb0febaeda825, and dd752e5d35faff931b8b0349af1ca743d14f7c1ccc9b090250b191b93c1e18f6.
  Source: `release` desktop:f5699c728
- **#w-20261225-6454 release | released | normal:** Linux 1.0.101 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 46487997e. Since 1.0.100 this release adds the Open UV-5R Mini firmware profile (hardware-confirmed on the maintainer's radio); graduates the Abbree AR-8118 after owner hardware confirmation (UID 1688); adds the experimental Retevis H777D / H777D PMR; drops trailing spaces from Ferrite names; makes GA-510 V2 scan the page range the radio reports and relocate a missing block on write; and adds the read-only Zastone D500. Verification: analyzer clean; all 322 Flutter tests passed in a full serial run with the bundled Python 3.13 runtime; 1269 bundled Python tests passed with six fixture-dependent skips; Ubuntu 20.04 ABI maximum GLIBC 2.18; the bundle-driver gate loaded 689 models across 77 vendors with zero problems and preserved all 100 NewChirp IDs; all four packages embed version 1.0.101 and CHIRP f28d9202, contain Python 3.13.15, libusb-1.0.so.0, 108 driver modules in the dedicated folder, no NewChirp modules under chirp/drivers, no bytecode caches, and no GLVND/EGL/GLES loaders; DEB, RPM, Pacman, and AppImage Xvfb smoke tests passed; local, server, and public SHA-256 values matched; production secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.101. Package SHA-256 values: 6566877e05d058dd30844d16fb99a5c4821710cb23a20557abee75c0c25a0311, 07ad7bc079d7c7614709576a34fd343ed3c2ee189778c83ca331fdc4ca0a5b7b, c2a31d79c32592e0424a559ebfac8a5e04a4cba08fc9ec5a47692b825ee4c95d, and 6ba0481b65f0b6b36a3c79c10674eb6aa2c7f8caf6b48013d901e1aee779f72c.
  Source: `release` desktop:46487997e
- **#w-20261225-5c95 release | released | normal:** Linux 1.0.102 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 70baaf599. Since 1.0.101 this release adds the read-only Radtel RT-1000 Pro driver from CPS V1.09; explicit 2.5/6.25/12.5 kHz steps for Retevis H777D and ten other NewChirp drivers that fell back to CHIRP's 5 kHz+ default (K67 Pro: 12.5 kHz only); GA-510 V2 names up to 10 characters; and an MD-UV380 DFU message that explains the USB cable when a COM port was chosen. Verification: analyzer clean; all 322 Flutter tests passed in a full serial run with the bundled Python 3.13 runtime; 1282 bundled Python tests passed with six fixture-dependent skips; Ubuntu 20.04 ABI maximum GLIBC 2.18; the bundle-driver gate loaded 690 models across 77 vendors with zero problems and preserved all 101 NewChirp IDs; all four packages embed version 1.0.102 and CHIRP f28d9202, contain Python 3.13.15, libusb-1.0.so.0, 109 driver modules in the dedicated folder, no NewChirp modules under chirp/drivers, no bytecode caches, and no GLVND/EGL/GLES loaders; DEB, RPM, Pacman, and AppImage Xvfb smoke tests passed; local, server, and public SHA-256 values matched; production secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.102. Package SHA-256 values: 4d59bda357493f9d4546a7b658757790ad67ae3251f168f7e672f494c6056c1b, c2d3ada5ef4f50b612e8b86190ad761039364eea924a7a3715fbcbf3499d4448, 92cc60bf0cbf2b590d2dc36311e34c3f42b749b813b4342b43d8f760c220cf37, and 0555fdea34f923fc9fb4c7952cc7e92ab140ebcd92ac18da937adb2e26fa3e27.
  Source: `release` desktop:70baaf599
- **#w-20261226-964f release | released | normal:** Linux 1.0.103 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit 6af2de61a. Since 1.0.102, saving a channel into a deleted slot no longer leaves a blank or randomly shown duplicate row (UV-82, UIDs 1729/1739); the fixed banks/zones footer names the selected zone's channel range (GM-30 Plus, UID 1740). Verification: analyzer clean; all 325 Flutter tests passed in a full serial run with the bundled Python 3.13 runtime; 1282 bundled Python tests passed with six fixture-dependent skips; Ubuntu 20.04 ABI maximum GLIBC 2.18; the bundle-driver gate loaded 690 models across 77 vendors with zero problems and preserved all 101 NewChirp IDs; all four packages embed version 1.0.103 and CHIRP f28d9202, contain Python 3.13.15, libusb-1.0.so.0, 109 driver modules in the dedicated folder, no NewChirp modules under chirp/drivers, no bytecode caches, and no GLVND/EGL/GLES loaders; DEB, RPM, Pacman, and AppImage Xvfb smoke tests passed; local, server, and public SHA-256 values matched; production secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.103. Package SHA-256 values: 32ab6640e0819f907c78f9f42bada8b1a3078f7fb8d201251779cf391eafe9bc, c7d6ed3ecf1b547809420a2fb8e2c0fca73a4b6c1d3bf289cf72087ed158c64d, 19627cae263919b93039dbc5ad5caf47a28bde94fde77b3b3d91441aea04bc18, and 8b4233e70d361c86047a6e36216b04d1406277f3c919aa6961d55dbb60f7b000.
  Source: `release` desktop:6af2de61a
- **#w-20261226-b709 release | released | normal:** Linux 1.0.104 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit cb2dadc22. Since 1.0.103, writes to live radios with zones (IC-9700 bands) no longer put the old channels back while reporting success (w-20261226-f868); new experimental Icom IC-7110 CI-V driver, simulator-tested only (w-20261226-4267). Verification: analyzer clean; all 325 Flutter tests passed in a full serial run with the bundled Python 3.13 runtime; 1300 bundled Python tests passed with six fixture-dependent skips; Ubuntu 20.04 ABI maximum GLIBC 2.18; the bundle-driver gate loaded 691 models across 77 vendors with zero problems and preserved all 102 NewChirp IDs; all four packages embed version 1.0.104 and CHIRP f28d9202, contain Python 3.13.15, libusb-1.0.so.0, 110 driver modules in the dedicated folder, no NewChirp modules under chirp/drivers, no bytecode caches, and no GLVND/EGL/GLES loaders; DEB, RPM, Pacman, and AppImage Xvfb smoke tests passed; local, server, and public SHA-256 values matched; production secrets passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.104. Package SHA-256 values: f6b9749657266f1a8787c14b71028b94a741debf470de1f9393ba2f708672f49, 7e1919a98d4a1b253302ae63a1e1abccaa80eec66ba5d1f794c36b20a2995017, 42a23b7035c45373bba28504074de127a95e2c60d6f779c6fd3360f12f434f82, and 7c35f4d3b137762ba9b9997bf53a3e92b9026fabab2bfc9fd9d5956a46b66827.
  Source: `release` desktop:cb2dadc22
- **#w-20261226-1a98 release | released | normal:** Linux 1.0.105 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit f7f35085b. Since 1.0.104, adds the experimental Baofeng DM-32UV (WaveX 1.7/1.8) channel and zone driver (w-20261226-a806), offline-tested only, with bridge, model-picker, and stock DM-32UV no-answer guidance updates. Verification: analyzer clean; all 325 Flutter tests passed in a full serial run in the Ubuntu 20.04 release environment with the bundled Python 3.13 runtime; 1324 bundled Python tests passed with six fixture-dependent skips; Ubuntu 20.04 ABI maximum GLIBC 2.18; the bundle-driver gate loaded 692 models across 77 vendors with zero problems and preserved all 103 NewChirp IDs; all four packages embed version 1.0.105 and build 105, CHIRP f28d9202, Python 3.13.15, libusb-1.0.so.0, and 111 driver modules in the dedicated folder, with no NewChirp modules under chirp/drivers, no bytecode caches, and no GLVND/EGL/GLES loaders; DEB, RPM, Pacman, and AppImage Xvfb smoke tests passed; local, server, and public SHA-256 values matched; production secrets checks passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.105. Package SHA-256 values: 05cc54693fbd069cba1d36dadaa455dbc244f34a32835a4a5b4487cc3cc5b670, 0ddad953ead3a76d5bb7a503273b3fac35dfdf5a69355256b07e41e427ae333d, adb2ce792b0e24ed3a4f2162ffdecff97daa9a565511dc3302b1bc262779f490, and e5b7265aebd69b19fa51a4ca8ab4ab409961fef2413f486f1c9ef2055a7be065.
  Source: `release` desktop:f7f35085b
- **#w-20261227-5ecf release | released | normal:** Linux 1.0.106 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit ff2486d60. Since 1.0.105, adds the experimental Baofeng DM-32UV (OpenDMR 0.13.1) channel and zone driver (w-20261226-e0cd), offline-tested only, with stock DM-32UV no-answer guidance; CHIRP driver prompts show key names instead of raw HTML entities, fixing FT-817ND Clone mode instructions on desktop (w-20261226-a1f8). Verification: analyzer clean; all 326 Flutter tests passed in a full serial run in the Ubuntu 20.04 release environment with the bundled Python 3.13 runtime; 1347 bundled Python tests passed with six fixture-dependent skips; Ubuntu 20.04 ABI maximum GLIBC 2.18; the bundle-driver gate loaded 693 models across 77 vendors with zero problems and preserved all 104 NewChirp IDs; all four packages embed version 1.0.106 and build 106, CHIRP f28d9202, Python 3.13.15, focal libusb-1.0.so.0, and 112 driver modules in the dedicated folder, with no NewChirp modules under chirp/drivers, no bytecode caches, and no GLVND/EGL/GLES loaders; DEB, RPM, Pacman, and AppImage Xvfb smoke tests passed; local, server, and public SHA-256 values matched; production secrets checks passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.106. Package SHA-256 values: 60e27da4156672407d7130d13c3aaf70476cd2f0a50810e3876bf4bccdd8c05c, c13f294711119ba627f5d5968903330c8331993857d2828ea58740383fc0917e, 5274d78c13df19883d16e29ba5af8448a6d15ff717b6383460348d31defa2f6d, and 895d68be32d4b03b907bdf16cd6ed730b32f58f12ba5a1bc4b20f4fbfa7d5ed7.
  Source: `release` desktop:ff2486d60
- **#w-20261227-4a25 release | released | normal:** Linux 1.0.107 published
  Published DEB, RPM, AppImage, and Pacman packages from source commit b95275c52. Since 1.0.106, adds the experimental Icom IC-705 CI-V driver sharing the IC-7110 record (w-20261227-f6cb), simulator-tested only, and the experimental original Wouxun KG-905G driver (w-20261227-4930), offline-tested from CPS V3.0.4. Verification: analyzer clean; all 326 Flutter tests passed in a full serial run in the Ubuntu 20.04 release environment with the bundled Python 3.13 runtime; 1373 bundled Python tests passed with six fixture-dependent skips; Ubuntu 20.04 ABI maximum GLIBC 2.18; the bundle-driver gate loaded 695 models across 77 vendors with zero problems and preserved all 106 NewChirp IDs; all four packages embed version 1.0.107 and build 107, CHIRP f28d9202, Python 3.13.15, focal libusb-1.0.so.0, and 113 driver modules in the dedicated folder, with no NewChirp modules under chirp/drivers, no bytecode caches, and no GLVND/EGL/GLES loaders; DEB, RPM, Pacman, and AppImage Xvfb smoke tests passed; local, server, and public SHA-256 values matched; production secrets checks passed before and after upload; all public downloads returned HTTP 200; and the Linux platform manifest reports 1.0.107. Package SHA-256 values: face4b65c8529f9724fb166cbfe41925dbb248915d4fadfdb3ccd4abeb8eadd2, 132f85afb1f26db7b96d309c77c306575eb43743380418ee486a6a98fda367c5, d1950e3427b23871c967b554a7463bffaf5bf253d7df318236be7414085b8fa3, and 1025881d9b9fc4825dd2c6a017768022bf0c8b172f3c066d05c7e545e02e1961.
  Source: `release` desktop:b95275c52

### macOS desktop

- **#w-20261120-696e release | released | normal:** macOS 1.0.63 published
  Published a universal signed, notarized, stapled DMG from source commit 847db298. It adds approved RepeaterBook API search through the server relay, IC-F50V/F60V capture support, KG-689E/699E fixes, and cumulative 1.0.63/1.0.64/1.0.65 compatibility changes. Artifact SHA-256: 0496ad47204d606a09555d4c27fcc5fc88f1bd6a101b14d6865cbe00f692477a. Notarization: baac68f6-92f7-4154-b680-3b3a6c57adc1. Live manifest reports macOS 1.0.63.
  Source: `release` desktop:847db298
- **#w-20261120-2135 release | released | normal:** macOS 1.0.64 published
  Published a universal signed, notarized, stapled DMG from source commit 2fc54348. It includes the RT-950 Pro write/transmit correction, approved RepeaterBook API search through the server relay, IC-F50V/F60V capture support, KG-689E/699E fixes, and cumulative driver/UI/bridge compatibility changes. Artifact SHA-256: 05ccb46548ff27de481610d6b41c0a5cc0515504eb9617c5c9763e1bf2c0a8cb. Notarization: dbd06c9d-66de-4d3f-a19b-5e2c1117dca5. Live manifest reports macOS 1.0.64.
  Source: `release` desktop:2fc54348
- **#w-20261121-e47b release | released | normal:** macOS 1.0.65 published
  Published a universal signed, notarized, stapled DMG from source commit 8f56c3da. It includes the DM-32UV shifted-insert extras fix, TK-270G one-based bank positions, current RT-950 Pro work, approved RepeaterBook API search through the server relay, and cumulative driver/UI/bridge compatibility changes. Artifact SHA-256: 6dedceb731cc6bebfa76de76aaaea62cc8e4e4729fc9d5fe4064afce27404bd5. Notarization: b9931c3b-064a-4b8b-b22d-8508e72bdf2f. Live manifest reports macOS 1.0.65.
  Source: `release` desktop:8f56c3da
- **#w-20261121-5acc release | released | normal:** macOS 1.0.66 published
  Published a universal signed, notarized, stapled DMG from source commit ee72c09e. It includes the DM-32UV channel/zone NUL-termination fix, current RT-950 Pro behavior, approved RepeaterBook API search, and cumulative driver/UI/bridge compatibility changes. Artifact SHA-256: 0087cb989e126669d63be4f5eaa94ca80dbc41ecd03b2d81b1091359723893b9. Notarization: a48065c5-5e65-488c-aa7a-0c19fe5c3755. Live manifest reports macOS 1.0.66.
  Source: `release` desktop:ee72c09e
- **#w-20261122-cd4e release | released | normal:** macOS 1.0.67 published
  Published a universal signed and notarized DMG from source commit 8e03e24b. It includes the cumulative driver, UI, bridge, trace, printing, and write-progress fixes after 1.0.66, including FTM-300DR and F4HWN 7.0, RT22, DM-32UV progress/cancel, UV-K60 Plus, RA87, UV-5R Mini, VX-170, TH-350, and no-step tuning work. Artifact SHA-256: 250f68ae8fe5d2be54e0e73956277e5ba114c5f6dd4258eb35763e41722b7f22. Apple notarization: 653b46a8-5cd8-43e5-bea0-da202daa2832. The DMG launched from the mounted image; local/server/public hashes matched and the live manifest reports macOS 1.0.67.
  Source: `release` desktop:8e03e24b
- **#w-20261123-22e6 release | released | normal:** macOS 1.0.68 published
  Published a universal signed and notarized DMG from source commit 48f56627. It includes stalled-write watchdog termination with diagnostic details, safe decoding of unreadable DM-32UV and RT-950 tone values, UV-32 handshake retries, Android USB broken-pipe handling, and the cumulative 1.0.67 driver, UI, bridge, trace, printing, and write-progress changes. Artifact SHA-256: 3fd6068c5750adcb1d3a53928e41cddaab789394989d60ee9b76f321e334c47d. Apple notarization: ad8c3d81-e2f2-493a-a972-cb34f65952ea. The DMG launched from the mounted image; local/server/public hashes matched and the live manifest reports macOS 1.0.68.
  Source: `release` desktop:48f56627
- **#w-20261123-218b release | released | normal:** macOS 1.0.69 published
  Published a universal signed and notarized DMG from source commit 0f7f9048. It adds the read-only UV-K5 Robzyl RO-KO 512K profile, AT-D878UVII Plus support with the D578 second-bank mapping fix, Baofeng 5RX OEM power encoding, safe handling of unknown Baofeng power values, and the cumulative 1.0.68 watchdog, tone, UV-32, Android USB, driver, trace, printing, and write-progress changes. Artifact SHA-256: 38aae79413d8775d704a5b9197f828f11f982ebc354f9ec702560f71cdf298ab. Apple notarization: baa15c49-30d7-4b03-986b-a30fc5dbe577. The DMG launched from the mounted image; local/server/public hashes matched and the live manifest reports macOS 1.0.69.
  Source: `release` desktop:0f7f9048
- **#w-20261123-8e17 release | released | normal:** macOS 1.0.70 published
  Published a universal signed and notarized DMG from source commit b6fbc544. It preserves the active radio zone when replacing the channel list, allows repeated radio-settings writes, adds RT22 tone and UV-5RM Plus zone fixes, applies UV-82 and KG-689 settings-button corrections, and carries the cumulative 1.0.69 drivers, watchdog, tone handling, Android USB, UI, bridge, trace, printing, and write-progress changes. Artifact SHA-256: 93c57aea40bf5d03f6fa65007a7d0a4af14f41b1b9a11f1b5423cc801a9d2202. Apple notarization: c763ad92-b1db-4a94-9110-757a471ab3f0. The DMG launched from the mounted image; local/server/public hashes matched and the live manifest reports macOS 1.0.70.
  Source: `release` desktop:b6fbc544
- **#w-20261124-7616 release | released | normal:** macOS 1.0.71 published
  Published a universal signed and notarized DMG from source commit 876c765b. It adds TIDRADIO TD-H9 Normal, HAM, and GMRS profiles on the TD-H8 G4 transport, matches TK-863G OEM memory-session timing, improves UV-5R Mini echo and handshake recovery, preserves the selected zone during list replacement, and includes the cumulative 1.0.70 UI, driver, bridge, Android USB, trace, printing, and write-progress changes. The bridge now reuses loaded NewChirp driver modules for the same file path instead of re-registering duplicate classes. Artifact SHA-256: cb0bc91f4c1268cd13859170ca329e08c8ba65c606840d68c6541538e8b2ae8b. Apple notarization: 11a7e4f4-f0b4-4bec-bffa-e89561f2a606. The DMG launched from the mounted image; local/server/public hashes matched and the live manifest reports macOS 1.0.71.
  Source: `release` desktop:876c765b
- **#w-20261124-fc58 release | released | normal:** macOS 1.0.72 published
  Published a universal signed and notarized DMG from source commit d502504e. It adds the experimental Ferrite protocol driver for the RT-950 Pro, a PMR446 frequency reference, FT-60 clone-entry guidance, sibling-model selection guidance, safe reading of corrupt Baofeng tone words, 5RX tone handling, AnyTone USB-port guidance, and refused-channel plus live-write progress diagnostics. Verification: analyzer clean; 254 Flutter tests passed; 653 Python tests passed with 2 fixture-dependent skips; embedded version 1.0.72 / 72; arm64 and x86_64 Python 3.13.15; CHIRP 21e42e4518c167548af90ed7f9edf75e516c491a; 274 driver modules; 608 selectable models across 62 vendors; strict codesigning and Gatekeeper accepted; mounted-app launch passed; local/server/public SHA-256 matched. Artifact SHA-256: e3fb1bff88d84731222a4e54506bcf470bf1da48bd5324e6f06e1e246cbe812e. Apple notarization: 1fd6915b-24e2-40c2-927e-104e67879ff8. The live manifest reports macOS 1.0.72.
  Source: `release` desktop:d502504e
- **#w-20261125-ff23 release | released | normal:** macOS 1.0.73 published
  Published a universal signed and notarized DMG from source commit 5e734229. It adds the experimental Ferrite RT-950 Pro link-protocol driver and web profile, completes Ferrite empty-read and zone ranges, preserves driver extras it cannot decode for safe repair, and carries the corrupt Baofeng tone, 5RX S-CODE, refused-channel progress, FT-60, sibling-model, AnyTone USB, XWayland, PMR446, TH-D7G, and UV-5R Mini work. Verification: analyzer clean; 254 Flutter tests passed; 654 Python tests passed with 2 fixture-dependent skips; embedded version 1.0.73 / 73; arm64 and x86_64 Python 3.13.15; CHIRP 21e42e4518c167548af90ed7f9edf75e516c491a; 274 driver modules; 608 selectable models across 62 vendors; strict codesigning and Gatekeeper accepted; mounted-app launch passed; local/server/public SHA-256 matched. Artifact SHA-256: cca9e2081060d0c389ed40e0c400a696bb7f76b13037929422d733321aa1659f. Apple notarization: 83014a33-40e8-4065-abba-40cf4b8585f6. The live manifest reports macOS 1.0.73.
  Source: `release` desktop:5e734229
- **#w-20261126-9868 release | released | normal:** macOS 1.0.74 published
  Published a universal signed and notarized DMG from source commit e7a0fc5e. It adds the OEM-traced KPG-23D TK-350 and KPG-32D TK-359 sessions with BIOS DTR/RTS behavior, the UV-5R/UV-3R aux-first download and UV-3R error reporting, the MD-UV380 short DFU identity read, the TK-863G memory-session retry, and the image-mismatch CSV guidance. Verification: analyzer clean; 254 Flutter tests passed; 672 Python tests passed; bridge upload tests passed; embedded version 1.0.74 / 74; arm64 and x86_64 Python 3.13.15; CHIRP 21e42e4518c167548af90ed7f9edf75e516c491a; 277 driver modules; 608 selectable models across 62 vendors; strict codesigning and Gatekeeper (Notarized Developer ID) accepted for the DMG and mounted app; local/server/public SHA-256 matched. Artifact SHA-256: 631e58676db11984579fc0587417fde00cb366444127e8367aee99833141aa7d. Apple notarization: e999d8f9-3def-43fc-8596-cec6e8e91115. The live manifest reports macOS 1.0.74.
  Source: `release` desktop:e7a0fc5e
- **#w-20261126-6e6d release | released | normal:** macOS 1.0.75 published
  Published a universal signed and notarized DMG from source commit 0407d809. It adds the TK-350 all-UHF-band channel decode, TK-359 Z fill-block handling and KPG-32D channel records, and the IC-E90 bounded decode (one out-of-table value no longer stops the channel list). Verification: analyzer clean; 254 Flutter tests passed; 677 Python tests passed (2 fixture skips); bridge upload tests passed; embedded version 1.0.75 / 75; arm64 and x86_64; 277 driver modules; bundled kpg23, icx90 and bridge hashes match source; strict codesigning and Gatekeeper (Notarized Developer ID) accepted for the DMG and mounted app; local/server/public SHA-256 matched. Artifact SHA-256: 45c4bb356db503ad51d77727e0202acaec093f94b904d05c8c6da8b274c34337. Apple notarization: 83493bc5-6950-4b58-8f57-0fb76d591fd8. The live manifest reports macOS 1.0.75.
  Source: `release` desktop:0407d809
- **#w-20261126-0e54 release | released | normal:** macOS 1.0.76 published
  Published a universal signed and notarized DMG from source commit 026cd8fc7. Since 1.0.75: UV-5RM Pro plain-sync fallback and model entry; TK-350 experimental write (traced KPG-23D session, existing-channel edits, identity check, waits for identity ACK) and CTCSS tone decode; TK-359 read baseline for future writes (write still disabled); per-channel decode with an undecodable-channel notice; bug reports can attach the radio image; Find Repeaters results get their own working scroll bar. Verification: analyzer clean; 257 Flutter tests; full Python suite passed (2 fixture skips); bridge upload tests passed; embedded version 1.0.76 / 76; arm64 and x86_64; 277 driver modules; bundled kpg23, icx90, 5rh_pro and bridge hashes match source; strict codesigning and Gatekeeper (Notarized Developer ID) accepted for the DMG and mounted app; local/server/public SHA-256 matched. Artifact SHA-256: a5f4841b88a874c81d0b9bd22fde2c43e1805b8a576529b0ec955af51c7869bf. Apple notarization: a4f926ae-93ba-4438-ad7c-1e034f1c2c2c. The live manifest reports macOS 1.0.76.
  Source: `release` desktop:026cd8fc7
- **#w-20261127-a334 release | released | normal:** macOS 1.0.77 published
  Published a universal signed and notarized DMG from source commit 0e9a4242b. Since 1.0.76: TK-350 5 kHz channels decoded and written by their byte-13 step bits, CTCSS tone writes, and frequency edits no longer refused by the tone check; UV-5RM Pro handshake follows CPS v1.12 (19200 announce first, stray bytes before the ACK skipped); Quansheng TK11 upload opens its own session and checks every block; every lib/ function documented. Verification: analyzer clean; 257 Flutter tests; 701 Python tests passed (2 fixture skips); embedded version 1.0.77 / 77; arm64 and x86_64; 278 driver modules; bundled kpg23, 5rh_pro, tk11_upload and bridge match source; strict codesigning and Gatekeeper (Notarized Developer ID) accepted for the DMG and mounted app; local/server/public SHA-256 matched. Artifact SHA-256: 1feead825b8d8a9e2fc5c3ec5181139babc2d17008007ed908a2718cad7d879c. Apple notarization: 8e4766d8-b1ba-48ba-b9db-81f3fdab5206. The live manifest reports macOS 1.0.77.
  Source: `release` desktop:0e9a4242b
- **#w-20261128-5f92 release | released | normal:** macOS 1.0.78 published
  Published a universal signed, notarized and stapled DMG from source commit 11391df2f. Since 1.0.77: CHIRP pin f28d9202 (99 upstream commits, new radios incl. BTECH UV-PRO, Kenwood TH-K20/TM-D750, Zastone ZT-D9000); NewChirp drivers keep precedence in packaged builds (FTX-1, FTM-150E, RA89 had resolved to upstream in the built app); UV-5RM Pro graduated; TK-359 6.25 kHz decode and name order; MD-UV380 DFU write aligned with dmrconfig/QDMR; DM-32UV short-read retry; quoted-line CSV import; IC-41S prompts; FTM-150E entry. Verification: analyzer clean; 258 Flutter tests; 87/87 Python test files; embedded 1.0.78 / 78; arm64 and x86_64 runtimes load 621 models / 64 vendors with no NewChirp ID lost; bundled drivers and bridge match source; Gatekeeper (Notarized Developer ID) accepted DMG and mounted app; mounted-app launch passed; local/server/public SHA-256 matched. Artifact SHA-256: fdc039f4223b1b1cfe664d16f24ea5ddcc02f38502ebf89a4310594e50482055. Apple notarization: 007ae547-cc4a-4b30-8f31-960b866f2ac1. The live manifest reports macOS 1.0.78.
  Source: `release` desktop:11391df2f
- **#w-20261128-6ebc release | released | normal:** macOS 1.0.79 published
  Published a universal signed, notarized and stapled DMG from source commit e568a752b. Since 1.0.78: NewChirp drivers bundled in their own newchirp_drivers/ folder and loaded after CHIRP's (structural precedence; chirp/drivers holds no NewChirp files), the app finds that folder, the bridge skips stale newchirp files in chirp/drivers, and user modules load last. Verification: analyzer clean; 259 Flutter tests; 87/87 Python test files; embedded 1.0.79 / 79; arm64 and x86_64; CHIRP f28d9202; release gate check_bundle_drivers.py ok on both runtimes (75 NewChirp driver IDs, none lost; 621 models / 64 vendors); Gatekeeper (Notarized Developer ID) accepted DMG and mounted app; mounted-app launch passed; local/server/public SHA-256 matched. Artifact SHA-256: 6170206440c3c8cf765136fe62188ed659e921e60236b58d8649642a01913d6b. Apple notarization: 1d52c383-e5b5-46c5-b73a-5eb3cb966644. The live manifest reports macOS 1.0.79.
  Source: `release` desktop:e568a752b
- **#w-20261129-efdb release | released | normal:** macOS 1.0.80 published
  Published a universal signed, notarized and stapled DMG from source commit 0244c3e33. Since 1.0.79: Yaesu FTX-1 writes send CAT set commands without waiting, keep the repeater offset out of the MW clarifier field and verify by MR read-back (ce657f579); TYT MD-UV380 accepts GMRS and narrow channels and fits unsupported tuning steps (d9819f0fe); Wouxun KG-UV9D Plus family gets the OEM CPS read timeout (3c73503ed). Verification: analyzer clean; 259 Flutter tests; 734 Python tests (2 skipped); embedded 1.0.80 / 80; arm64 and x86_64; CHIRP f28d9202; release gate check_bundle_drivers.py ok on both runtimes (75 NewChirp driver IDs; 621 models / 64 vendors); Gatekeeper (Notarized Developer ID) accepted DMG and mounted app; mounted-app launch passed; local/server/public SHA-256 matched. Artifact SHA-256: ae8b32b89764c05478b9888e03e977e7ca7037588c51e6bbf9bfc5e122b10aa9. Apple notarization: d8970e86-7313-4491-9fae-f49ce6607c80. The live manifest reports macOS 1.0.80.
  Source: `release` desktop:0244c3e33
- **#w-20261201-6d03 release | released | normal:** macOS 1.0.81 published
  Universal signed, notarized and stapled DMG from source commit c7656ffb8. Since 1.0.80: PL2303G/vendor-named macOS ports (91c29ae8b), out-of-range list settings keep raw index (51fc0d763), MD-UV380 DFU rediscovery (2aacad924), CHIRP alias models in picker (57077570b), whole-MHz frequency filters and table kept visible (a6881862b). Verification: analyzer clean; 266 Flutter tests; 742 Python tests (2 skipped); embedded 1.0.81/81; arm64+x86_64; CHIRP f28d9202; check_bundle_drivers ok both runtimes (75 IDs; 660 models/74 vendors); Gatekeeper accepted; launch passed; SHA-256 8900f781bb72b83439779b8d8e4900c59fc3957ab1700276f3a38881b54552f1 matched local/server/public. Notarization bec79927-549e-4075-856e-6de10745a49c.
  Source: `release` desktop:c7656ffb8
- **#w-20261201-9bf6 release | released | normal:** macOS 1.0.82 published
  Published a universal signed, notarized and stapled DMG from source commit ba3cd52cb. Since 1.0.81: TK-359 frequency-only writes for the controlled owner test (7379b7f49); FT-60 echo-only write explains the [MONI] --RX-- step (3d27a8444); 5RH Pro re-requests short or misaligned read blocks (aae1ca8ba, d10a700db); IC-41S sends the CS-41S identify bytes and FE fill (62cf82ebc). Verification: analyzer clean; 266 Flutter tests; 747 Python tests (2 skipped); embedded 1.0.82/82; arm64+x86_64; CHIRP f28d9202; check_bundle_drivers ok on both runtimes (75 NewChirp IDs, 660 models/74 vendors); notarization b0b31df0-090b-48e0-ad6e-8bc1dbf4931b; Gatekeeper accepted DMG and mounted app; mounted-app launch passed; local/server SHA-256 43d3dd7fddb9a96e460c93cb2231e4a543f0f22a0b54eaa7a9f3ebda3cf410e9. Public download currently truncated because the server disk is full (all downloads affected).
  Source: `release` desktop:ba3cd52cb
- **#w-20261203-ecec release | released | normal:** macOS 1.0.83 published
  Universal signed, notarized and stapled DMG from source commit adc74b885. Since 1.0.82: document tabs with Cmd/Ctrl+T (4e90cbf0f, c84faf1d5); FT-991A/FTX-1 probe the CAT baud on writes (a405d5bfe); FTX-1 tone read/write fix (222c843b1); RA79 calibration-optional read (7f55f9a66); read-only Moonraker Metis (53a7f5c2d), Quansheng UV-K10 Pro (79a023d6d), QYT KT-780 Plus VHF/UHF (4176217cf), UV-K5 IJV N3 (612f11140); UV-5RM Plus v2 auto-switch (c648cd2e1); TK-359 no-op write reporting (d2990abcc); zones count ignores the empty spare zone (367bd580f). Verification: analyzer clean; 271 Flutter tests; 774 Python tests (2 skipped); embedded 1.0.83/83; arm64+x86_64; CHIRP f28d9202; check_bundle_drivers ok on both runtimes (80 NewChirp IDs, 666 models/75 vendors); notarization 9521a4e6-9239-4c8f-8333-73c395c2e60b; Gatekeeper accepted DMG and mounted app; local/server/public SHA-256 adb25ef0662ce9324f31d866920243bbb96ef07672b059f240d3281d2c91adef; /api/releases/latest?platform=macos reports 1.0.83
  Source: `release` desktop:adc74b885
- **#w-20261203-9801 release | released | normal:** macOS 1.0.84 published
  Universal signed, notarized and stapled DMG from source commit 9709c1b95. No app code changes since 1.0.83 (rebuild at the requested version). Verification: analyzer clean; 271 Flutter tests; 774 Python tests (2 skipped); embedded 1.0.84/84; arm64+x86_64; CHIRP f28d9202; check_bundle_drivers ok on both runtimes (80 NewChirp IDs, 666 models/75 vendors); notarization 017e542d-4fdc-4819-a41c-6030805c2110; Gatekeeper accepted DMG and mounted app; local/server/public SHA-256 b6e89ce5f7533077e44b5263c4623b5f58d338666a37251038678e604a718936; /api/releases/latest?platform=macos reports 1.0.84
  Source: `release` desktop:9709c1b95
- **#w-20261204-dc0a release | released | normal:** macOS 1.0.85 published
  Universal signed, notarized and stapled DMG from source commit 05d63b303 (on top of Linux 1.0.87's version commit; shared lines restored to 1.0.87 in 1c0460ce9). Since 1.0.84: Quick write with pre-write backups and Undo (79709d5ef); UV-K5 family skips a cable's echo (93045fbc8); Pxton PX-999S listed as a BF-T20FRS alias (a7021b592); an unused 0.0 tone in a CSV no longer stops a write (43cde81e0); TH-350 00 00 tone read as none (6d414d38e). Verification: analyzer clean; 275 Flutter tests; 783 Python tests (2 skipped); embedded 1.0.85/85; arm64+x86_64; CHIRP f28d9202; check_bundle_drivers ok on both runtimes (667 models/76 vendors); notarization 98ea79c1-930e-4229-8ac6-9bd4ad8c6507; Gatekeeper accepted DMG and mounted app; local/server/public SHA-256 1cdf4ac6177cad7eed8d1150b869644ba5cf8608673789eb24294ddfc04248aa.
  Source: `release` desktop:05d63b303
- **#w-20261205-f2b4 release | released | normal:** macOS 1.0.86 published
  Universal signed, notarized and stapled DMG from source commit fd04e646f (shared lines restored to Linux 1.0.87 in 22370095c). Since 1.0.85: Baofeng K67 Pro channel-table write (fde41e433); AnyTone AT-D168UV read-only driver (fc982bc59); MA1 A9305B skip polarity and scan lists, IC-41S DTR/RTS and 1 s wait, GA-510 V2 handshake order, FT-857/817 US-model hint (1c5b9b0b2). Verification: analyzer clean; 275 Flutter tests; 797 Python tests (2 skipped); embedded 1.0.86/86; arm64+x86_64; CHIRP f28d9202; check_bundle_drivers ok on both runtimes (668 models/76 vendors); notarization c1074a68-c2ed-4c95-803d-9d54b6732469; Gatekeeper accepted DMG and mounted app; local/server/public SHA-256 e08796b7907ee3e155777f49c9e987824567d98356831ccd1d0190d4c6a1f22d.
  Source: `release` desktop:fd04e646f
- **#w-20261206-4981 release | released | normal:** macOS 1.0.88 published (sticky tabs, TH-9800 ACK retry, IC-41S write path disabled)
  Universal DMG, notarization a733cfd0-a7b0-405d-9e51-049681636567, SHA-256 980765ffb4957b58e7f8e4789b2cb607314ae54ef14f06ae9b8563200672ae76; API reports 1.0.88.
  Source: `release` desktop:83479f9f6
- **#w-20261206-157b release | released | normal:** macOS 1.0.89 published (FTX-1 keeps un-erasable channels, pinned settings write bar)
  Universal DMG, notarization 3ff3b0af-0474-4da5-b62d-eca6ad6f6e78, SHA-256 8ec957fc9d0c9230988b5e358bf7fca35d4156284cfaf67c9a25c614b31fdd92; API reports 1.0.89.
  Source: `release` desktop:8946cee13
- **#w-20261207-d584 release | released | normal:** macOS 1.0.90 published
  Source 7db5dc7f8; FT-991 receive ranges, VX-3 multi-bank, 778UV handshake
- **#w-20261209-ffad release | released | normal:** macOS 1.0.91 published (IC-41S read, FT-991A modes, 5RH Pro retry, TK-863G NAK retry)
  Universal DMG, notarization 284c17ba-5dd9-4689-9edd-81e7aad488b0, SHA-256 fa75d65ef36aa2458b667591fa9eade5a47e8004daaa4a3ba36e109ba1ab94e8; API reports 1.0.91.
  Source: `release` desktop:5f713ead8
- **#w-20261210-45dc release | released | normal:** macOS 1.0.92 published (IC-7410 write, UV-PRO 0.9.6 writes, live snapshot reopen, DM-32UV TX admit, KG-935G timeout)
  Universal DMG, notarization 5f6ff35e-03d6-4f24-a6d9-ed2e0b40c9aa, SHA-256 d8d65763f5fd9b5886e8730b9f2466b875635c01cd8087ea0ea92ba6f2c14b3d; API reports 1.0.92.
  Source: `release` desktop:e145c910d
- **#w-20261217-7bb8 release | released | normal:** macOS 1.0.95 published (KT-8900D power, TD-H9 AM, IC-7100 DV, DM-32UV zones, FTX-1 post-write, VX-5 early key, TK-863G, RadioReference CSV)
  Universal signed, notarized and stapled DMG from source commit 18fd6d349. Notarization 13ec490e-d9b6-476c-b78a-6a5684f0aa55; SHA-256 8efb276fd3820b3a66a1b6836f80c08168b004f2b080455690bd95f42977b1c1, 84009879 bytes; local, server and public hashes match; API reports 1.0.95. check_bundle_drivers -B ok on arm64 and x64 (76 vendors); Gatekeeper accepted DMG and mounted app; 299 Flutter tests, 972 Python tests.
  Source: `release` desktop:18fd6d349
- **#w-20261217-5fb0 release | released | normal:** macOS 1.0.96 published (roadmap drivers: UV-K10 Pro write/.dat, F4HWN 4.x, UV-K60 Plus, Metis, RT97L GMRS, D168UV, RT-950, HD2, ID-5200, NR40, UV-32 WaveX, IC-41S write, AR-8118/IC-980Pro, TK-350/359)
  Universal signed, notarized and stapled DMG from source commit e985c164b. Notarization 593bc195-a9a1-4fe9-a7c3-e4c228c8b340; SHA-256 3114598c50228a789bd463abb9ac4b65b82b759b2fdd69bbc6eda63bd6457078, 84116193 bytes; local, server and public hashes match; API reports 1.0.96. check_bundle_drivers -B ok on arm64 and x64 (77 vendors, 679 models); Gatekeeper accepted DMG and mounted app; 1093+ Python tests and the Flutter suite passed on the merged tree.
  Source: `release` desktop:e985c164b
- **#w-20261217-3882 release | released | normal:** macOS 1.0.97 published (UV-PRO 1-30 numbering, in-row channel editing, MA1 scan-list editing, Hiroyasu CQ-7373)
  Universal signed, notarized and stapled DMG from source commit 3d2dfcda0. Notarization 7a3c4c25-1a2f-4e8c-9be9-c887499f0f00; SHA-256 2bc2228fadb913200c700bfb6832527eec088b37fc82e4cf61bf935a8364b8a6, 84146371 bytes; local and server hashes match; API reports 1.0.97. check_bundle_drivers -B ok on arm64 and x64 (77 vendors, 680 models); Gatekeeper accepted the DMG; Flutter suite and merged Python tests passed.
  Source: `release` desktop:3d2dfcda0
- **#w-20261219-9988 release | released | normal:** macOS 1.0.98 published (IC-41S UHF CB transmit block, UV-25 Plus, paste fix, RT97L GMRS supported, clearer DM-32UV/778UV/UV-32/nicFW950/AnyTone messages)
  Source: `build` desktop:b9d26e738
- **#w-20261225-14cb release | released | normal:** macOS 1.0.102 published (RT-1000 Pro read-only driver, 6.25/12.5 kHz steps for H777D and 10 drivers, GA-510 V2 10-char names, MD-UV380 cable hint)
  Source 5e998f83d; universal DMG notarized b385efd5-8c2b-429d-948d-038fe048f994, stapled; SHA-256 7bac7261e3ba0fdb85f5bcd5cded2308f8e479ecfc390e8e35781d8e6147523b
  Source: `build` downloads/NewChirp-1.0.102.dmg
- **#w-20261226-4b46 release | released | normal:** macOS 1.0.103 published (deleted-slot blank row fix, fixed-zone channel ranges)
  Source 40f884b29; universal DMG notarized 2a2a02d7-5b03-42a9-b359-377f5ffbb82d, stapled; SHA-256 da6ff7d6471fd147182f801c931574cce5644e4449e8e4ac77cd3882c010dc3f
  Source: `build` downloads/NewChirp-1.0.103.dmg

### Port detection

- **#w-20261228-660b enhancement | open | normal:** Prefer USB-serial ports over COM ports named 'Communications Port'
  Owner's Windows names: COM2 'Communications Port', COM3 'USB-SERIAL CH340' (the radio)
  Source: `email` mailbox:1828

### Repeater search

- **#w-20261228-d7af enhancement | open | normal:** Insert search results into blank slots and show how many are left
  Third choice beside Replace and Insert starting at channel, with a count of free slots
  Source: `email` mailbox:1831

### Upstream CHIRP

- **#w-20261128-d1f0 maintenance | released | normal:** Adopt upstream CHIRP f28d9202 (99 commits past pin 21e42e45)
  First upstream review (docs/upstream_reviews/2026-11-28-f28d9202f.md): all NewChirp source patches apply; 84/86 Python and 12/12 Dart test files pass. Blockers: DM-32UV _Link.xfer signature changed upstream (our PASSSTA/SYSINFO retry wrapper breaks); upstream added its own Yaesu FTX-1 driver (ours collides; static_bank_zones test fails) and FTM-150E (next to our FTM-150R). 16 changed upstream drivers that our code extends need review; 14 radios would be added.
  Source: `review` docs/upstream_reviews/2026-11-28-f28d9202f.md

### Web Programmer

- **#w-20261205-62a7 bug | released | normal:** Open image leaves Upload & verify disabled when cloning to a second radio
  Opening a saved .img set the change baseline to the file itself, so Upload stayed disabled until a channel was edited. Now compared with the last radio read; no read in session counts as pending with a no-backup warning.
  Source: `forum` forum topic 'How to Save to Multiple Radios (Web Programmer)?' 2026-12-04

### Web Programmer and desktop

- **#w-20261204-8025 enhancement | fix_committed | normal:** Expert mode: skip write confirmations, with a visible indicator
  Joe (tabs requester) asks for an expert mode that writes immediately without the 'Write these channels' and 'Radio is ready' prompts, shown in a different colour
  Source: `email` INBOX:1252

### Website

- **#w-20261125-daa3 bug | fix_committed | high:** myGMRS sign-in returns 503: server credentials missing
  Desktop 1.0.72 report: Sign in to myGMRS shows 503 'not configured'. Live /api/mygmrs/oauth/start answers 503. /opt/newchirp/.env.mygmrs is missing and the running process (restarted 2026-11-20 15:29 EST) has empty MYGMRS_CLIENT_ID/SECRET. Newest backup holding the file: /root/newchirp-before-shirt-20261112111101.tgz.
  Source: `email triage 2026-11-25` INBOX:983
- **#w-20261217-dad3 enhancement | closed | normal:** Public change log / release notes page
  Source: `email` Sent:868

### Website forum

- **#w-20261228-ddc9 bug | released | high:** Forum refuses .img radio files, including our own backups
  server.mjs parseForumFile requires the file to START with 'CHIRP', but CHIRP and NewChirp images start with radio memory and carry the 'chirp..img' marker in a trailer. Owner could not attach a KT-780 Plus backup.
  Source: `forum` forum:topic-104 post 259; mailbox UID 1823

### Windows desktop

- **#w-20261225-79d2 bug | investigating | high:** Windows module sandbox self-test fails before Python starts
  During Windows 1.0.101 release verification, scripts/newchirp_win_sandbox.py --self-test failed with both the bundled build Python and the installed Program Files Python. The sandboxed child exits 0xC0000142 (STATUS_DLL_INIT_FAILED) and writes no result.json. A minimal launch probe also exited 3221225794 without creating its output file. The work directory is created under the user profile Temp while only that leaf directory is granted to the AppContainer. CHIRP module loading on Windows is therefore not validated in 1.0.101 and needs a fix and follow-up release.
  Source: `release` desktop:18878cdf2
- **#w-20261223-3931 enhancement | awaiting_user | normal:** Load CHIRP modules on Windows inside an AppContainer sandbox
  Windows hides Load driver (3e0f661da) because modules cannot be sandboxed there. Design: launch the module helper Python with CreateAppContainerProfile + CreateProcessW/SECURITY_CAPABILITIES and no capabilities (no network, no user files); Job object (no child processes, kill on close); grant the container SID read on bundled Python/CHIRP/module and read-write on a per-session work folder used as TEMP; trusted parent opens the COM port and passes the handle via PROC_THREAD_ATTRIBUTE_HANDLE_LIST with a pyserial shim (or pipe relay). Rejected: low-IL/restricted tokens alone, Windows Sandbox VM, Python audit hooks. Must be built and verified on the Windows host: tests proving no network/user-file/process access plus a physical-radio read with a module. Requested on forum by an RT-1000 Pro owner.
  Source: `forum` forum:Deveoper mode/load driver on Windows (auroran403, 2026-12-23)
- **#w-20261206-a7b9 release | released | normal:** Windows 1.0.89 published (FTX-1 un-erasable channel preservation, pinned settings write bar)
  Unsigned Inno Setup installer, SHA-256 3f79ba1411def2a0e3aa8461558d5fb4cb43f39ae53faffb747e0a7d917c5037, size 51466561 bytes; public HTTP 200; API reports 1.0.89.
  Source: `release` desktop:74b70368a
- **#w-20261207-25fa release | released | normal:** Windows 1.0.90 published (FT-991 receive ranges, VX-3 multi-bank channels, 778UV stale-input handshake)
  Unsigned Inno Setup installer, SHA-256 c567b14cb214864de5d3ee51b598adf9ccca4652a37fb0bbf95faaa3a69094e7, size 51465278 bytes; public HTTP 200; API reports 1.0.90.
  Source: `release` desktop:64634fd9c
- **#w-20261209-38be release | released | normal:** Windows 1.0.91 published (IC-41S identify, FT-991A modes, 5RH Pro handshake, TK-863G block retry)
  Unsigned Inno Setup installer built from origin/main fcd1207d5 plus the retained Quick write backup-pruning and Windows Python-bytecode-cleanup fixes. Artifact SHA-256 049fcf6d7cc00e8f129ed1e6ea1251d8b29d845bef836f83f5697c1fb554835e, size 51465873 bytes; server and public hashes matched; public HTTP 200; API reports Windows 1.0.91. Bundled Python 3.13.15; 89 NewChirp drivers; driver gate ok with 82 IDs, 669 models across 76 vendors; five PDFs; no bytecode caches. Flutter analyze clean; Quick write suite 3/3; full Flutter suite 285 passed with the established Windows-only module-sandbox, Help-menu, and temp-cleanup failures; full Python suite ran 849 tests with 2 fixture skips, 4 Windows temp-file permission errors, and 2 Windows path-separator assertions; app launch smoke passed.
  Source: `release` desktop:fcd1207d5
- **#w-20261213-0a3a release | released | normal:** Windows 1.0.93 published (RA89R, channel compatibility, driver fixes)
  Unsigned Inno Setup installer built from desktop commit 28b5a1d28 plus the retained Quick write backup-pruning and Windows Python-bytecode-cleanup fixes. Artifact SHA-256 928c54144bcdf17ba1ffdf061fc930794203af7b35b8d3363e53f467b496a951, size 51482836 bytes; server and public hashes matched; public HTTP 200; API reports Windows 1.0.93. Since Windows 1.0.92: Retevis RA89R CPS driver; radio/channel compatibility review for CSV and repeater imports; KG-UV8D tone writes; FTX-1 tones stored with AM; AnyTone 5888UV blank-slot handling; RT-880G OEM write-ACK pacing; GA-510 V2 identity handling; UV-PRO 0.9.6 writes and snapshot reopen; IC-41S 12.5 kHz channels; IC-7410 empty-template writes; DM-32UV TX-admit preservation; TD-H9 GMRS graduation. Bundled Python 3.13.15; CHIRP f28d9202; 92 NewChirp driver files; driver gate ok with 84 IDs, 670 models across 76 vendors; five PDFs; no bytecode caches. Flutter analyze clean; Quick write suite 3/3; full Flutter suite 293 passed with five established Windows-only harness failures; full Python suite ran 909 tests with five Windows temp-file permission errors, two Windows path-separator assertions, and four fixture skips; app launch smoke passed.
  Source: `release` desktop:28b5a1d28
- **#w-20261214-4d21 release | released | normal:** Windows 1.0.94 published (FTX-1, UV-PRO, write banner)
  Unsigned Inno Setup installer built from desktop commit 6c3f2d1c2. Artifact SHA-256 d0a9f4eef9c9278089ec5a0fd7be6977441a216cc3057ddf4b6f6a9b95064e9c, size 51488127 bytes; server and public hashes matched; public HTTP 200; API reports Windows 1.0.94. Since Windows 1.0.93: FTX-1 stops copying the VFO into memories with AM and keeps every radio mode code; UV-PRO ignores the radio-set flag on read-back; the write banner closes. Bundled Python 3.13.15; CHIRP f28d9202; 92 NewChirp driver files; driver gate ok with 84 IDs, 670 models across 76 vendors; five PDFs; no bytecode caches. Flutter analyze clean; Quick write suite 3/3; full Flutter suite 293 passed with five established Windows-only harness failures; full Python suite ran 914 tests with five Windows temp-file permission errors, two Windows path-separator assertions, and four fixture skips; app launch smoke passed.
  Source: `release` desktop:6c3f2d1c2
- **#w-20261217-172b release | released | normal:** Windows 1.0.96 published (expanded driver support and fixes)
  Unsigned Inno Setup installer built from desktop commit 7b01ce6de. Artifact SHA-256 3d6096b5cb5e10b02a8e455ab51349185725171e63e395081d8ab0aa6f8fae48, size 51536087 bytes; server and public hashes matched; public HTTP 200; API reports Windows 1.0.96. Since Windows 1.0.94: expanded experimental driver support and fixes including Icom ID-5200, Ailunce HD2, Retevis NR40, Abbree AR-8118/IC-980Pro, Baofeng UV-32 WaveX, Quansheng UV-K5 F4HWN 4, IC-41S write, TK-350/TK-359 tone and add/delete/rename TX-off support, RT-950 write, QYT KT-8900D power levels, and TYT UVF8D ACK handling. Bundled Python 3.13.15; CHIRP f28d9202; 100 NewChirp driver files; driver gate ok with 91 IDs, 679 models across 77 vendors; five PDFs; no bytecode caches. Flutter analyze clean; Quick write suite 3/3; full Flutter suite 295 passed with five established Windows-only harness failures; full Python suite ran 1107 tests with the five established Windows temp-file permission errors, two Windows path-separator assertions, one confirmed Windows CRLF test-fixture error in the Icom ID-5200 test, and eight platform/fixture skips; app launch smoke passed.
  Source: `release` desktop:7b01ce6de
- **#w-20261219-65c0 release | released | normal:** Windows 1.0.97 published (CQ-7373, inline editing, UV-PRO numbering)
  Unsigned Inno Setup installer built from desktop commit d48d178fd. Artifact SHA-256 8cdd5d24ceef15ee4354ac3f727e593565b83c8c862e73b210c204bd2c5e54b5, size 51557138 bytes; server and public hashes matched; public HTTP 200; API reports Windows 1.0.97. Since Windows 1.0.96: new Hiroyasu CQ-7373 experimental driver; inline channel-field editing from the channel table; BTECH UV-PRO channel numbering 1-30; and Retevis MA1-A9305B scan-list editing. Bundled Python 3.13.15; CHIRP f28d9202; 101 NewChirp driver files; driver gate ok with 92 IDs, 680 models across 77 vendors; five PDFs; no bytecode caches. Flutter analyze clean; Quick write suite 3/3; full Flutter suite 298 passed with five established Windows-only harness failures (the one CS750 timeout passed in isolation); full Python suite ran 1131 tests with the five established Windows temp-file permission errors, two Windows path-separator assertions, one confirmed Windows CRLF test-fixture error in the Icom ID-5200 test, and eight platform/fixture skips; app launch smoke passed.
  Source: `release` desktop:d48d178fd
- **#w-20261219-2a6d release | released | normal:** Windows 1.0.98 published (UV-25 Plus, RT97L graduation, IC-41S UHF CB TX block)
  Unsigned Inno Setup installer built from desktop commit fea29a3ec. Artifact SHA-256 6c7cf3e2976ac8cfd58199e96a80b5248ed9a9066a61aff71643833b524aecfc, size 51562602 bytes; server and public hashes matched; public HTTP 200; API reports Windows 1.0.98. Since Windows 1.0.97: Baofeng UV-25 Plus profile; IC-41S transmit blocked on UHF CB 22/23 and 61-63; TD-H8/TD-H9 reported variant names; channel-file folders and document packages refused; paste onto a selected block starts at its first row; Retevis RT97L GMRS graduated to supported; clearer messages for UV-17 held-low and line-noise handshakes, DM-32UV mid-page drops, AnyTone 778UV echo-only PROGRAM (now retried), nicFW950 silence, and AnyTone wrong-model identities; binary replies labeled in traces. Bundled Python 3.13.15; CHIRP f28d9202; 102 NewChirp driver files; driver gate ok with 93 IDs, 681 models across 77 vendors; five PDFs; no bytecode caches. Flutter analyze clean; Quick write suite 3/3; full Flutter suite 303 passed with five established Windows-only harness failures; full Python suite ran 1155 tests with five Windows temp-file permission errors, two Windows path-separator assertions, one confirmed Windows CRLF test-fixture error in the Icom ID-5200 test, and eight platform/fixture skips; app launch smoke passed.
  Source: `release` desktop:fea29a3ec
- **#w-20261220-1eb7 release | released | normal:** Windows 1.0.99 published (Moonraker Metis, RT-950 Pro, IC-7100)
  Unsigned Inno Setup installer built from desktop commit b53ab1ee2. Artifact SHA-256 d040d08e483ae196b82e810dbe5e8eb19b28df5f279c97a5aa6c4a3095e01eb9, size 51561653 bytes; server and public hashes matched; public HTTP 200; API reports Windows 1.0.99. Since Windows 1.0.98: Moonraker Metis writes send the leading 06 on the first block and accept 05 then 06; RT-950 Pro stock writes read the 990-channel area back; IC-7100 re-reads cut-off memory records and never writes from one. Bundled Python 3.13.15; CHIRP f28d9202; 102 NewChirp driver files; driver gate ok with 93 IDs, 681 models across 77 vendors; five PDFs; no bytecode caches. Flutter analyze clean; Quick write suite 3/3; full Flutter suite 303 passed with five established Windows-only harness failures; full Python suite ran 1161 tests with five Windows temp-file permission errors, two Windows path-separator assertions, one confirmed Windows CRLF test-fixture error in the Icom ID-5200 test, and eight platform/fixture skips; app launch smoke passed.
  Source: `release` desktop:b53ab1ee2
- **#w-20261223-abde release | released | normal:** Windows 1.0.100 published (K10 Pro, RA89, IC-7300, GA-510 V2, FT-70D, TRIVOX, AR-152 Pro)
  Unsigned Inno Setup installer built from desktop commit de11a74f4 (source version e0ddcf97a). Artifact SHA-256 7e944ca1836434b1ea55335edd9516aa649c091695beaab573016aae31f6177f, size 51635327 bytes; server and public hashes matched; public HTTP 200; API reports Windows 1.0.100. Since Windows 1.0.99: Quansheng UV-K10 Pro graduates to supported; RA89 skips the unanswered V1.08 E6 frame and retries identify; Icom CI-V (IC-7300 and siblings) no longer aborts on Skip channels; GA-510 V2 accepts 0x57-framed read replies; FT-70D squelch/step tables; new Radioddity TRIVOX model; new read-only Baofeng/Abbree AR-152 Pro; and the Windows bundle now includes libusb 1.0.30 instead of failing the bundle without it. Bundled Python 3.13.15; CHIRP f28d9202; 106 NewChirp driver files; driver gate ok with 96 IDs, 685 models across 77 vendors; five PDFs; no mixed or bytecode-cached driver files. App launch smoke passed. Existing source verification records 318 Flutter and 1232 Python tests passing.
  Source: `release` desktop:de11a74f4
- **#w-20261225-49c7 release | released | normal:** Windows 1.0.101 published (Open UV-5R Mini, AR-8118, H777D, Ferrite, GA-510 V2, Zastone D500)
  Unsigned Inno Setup installer built from desktop commit 18878cdf2 (code version cfc44eb2c). Artifact SHA-256 454e0b78074911a8a780380b7ebf5e46fc3305950c492d261d857dd0b068c3f5, size 51662538 bytes; server and public hashes matched; public HTTP 200; API reports Windows 1.0.101. Since Windows 1.0.100: Open UV-5R Mini firmware profile; Abbree AR-8118 graduates to supported; new experimental Retevis H777D/H777D PMR; Ferrite names drop trailing spaces; GA-510 V2 scans the page range the radio reports and relocates a missing block on write; new read-only Zastone D500; and Windows CHIRP module loading uses an AppContainer launcher. Bundled Python 3.13.15; CHIRP f28d9202; 108 NewChirp driver files; driver gate ok with 100 IDs, 689 models across 77 vendors; five PDFs; libusb 1.0.30; no mixed or bytecode-cached driver files. App launch smoke passed. Existing source verification records 322 Flutter and 1269 Python tests passing. Known release issue: the required Windows AppContainer self-test failed with child exit 0xC0000142 (STATUS_DLL_INIT_FAILED) and no result.json; Windows CHIRP module loading is not validated and is tracked by w-20261225-79d2.
  Source: `release` desktop:18878cdf2
- **#w-20261225-b473 release | released | normal:** Windows 1.0.102 published (Radtel RT-1000 Pro, tuning steps, GA-510 V2 names, MD-UV380 cable hint)
  Unsigned Inno Setup installer built from desktop commit 5e998f83d. Artifact SHA-256 987dfc02e5279c36c6554b09477273fc42fdf6a7bfcf258839c74f5224c43dea, size 51665019 bytes; server and public hashes matched; public HTTP 200; API reports Windows 1.0.102. Since Windows 1.0.101: new read-only Radtel RT-1000 Pro driver from Radtel CPS V1.09; 6.25/12.5 kHz tuning steps across multiple drivers; GA-510 V2 accepts 10-character names; MD-UV380 explains that its TYT programming cable appears as STM32 DFU rather than a COM port; and USB DFU selection/error handling was tightened. The 1.0.102 commit itself is a version bump. Bundled Python 3.13.15; CHIRP f28d9202; 109 NewChirp driver files; driver gate ok with 101 IDs, 690 models across 77 vendors; five PDFs; libusb 1.0.30; no mixed or bytecode-cached driver files. App launch smoke passed. Known release issue remains: Windows CHIRP module loading still carries the AppContainer self-test failure from 1.0.101 because the sandbox code is unchanged; tracked by w-20261225-79d2.
  Source: `release` desktop:5e998f83d
- **#w-20261226-0c49 release | released | normal:** Windows 1.0.103 published (version bump)
  Unsigned Inno Setup installer built from desktop commit ddd1c3fe4 (code version 40f884b29). Artifact SHA-256 1da55805d67c95be515a4d398df67ce04ecacf7954f923d3305e36a638c69471, size 51667151 bytes; server and public hashes matched; public HTTP 200; API reports Windows 1.0.103. Windows code is otherwise unchanged from 1.0.102; the 1.0.103 commit is a version bump. Bundled Python 3.13.15; CHIRP f28d9202; 109 NewChirp driver files; driver gate ok with 101 IDs, 690 models across 77 vendors; five PDFs; libusb 1.0.30; no mixed or bytecode-cached driver files. App launch smoke passed. Known release issue remains: Windows CHIRP module loading still carries the AppContainer self-test failure from 1.0.101 because the sandbox code is unchanged; tracked by w-20261225-79d2.
  Source: `release` desktop:ddd1c3fe4
- **#w-20261226-bed8 release | released | normal:** Windows 1.0.104 published (IC-7110, IC-9700 zone write fix, web CI-V fix)
  Unsigned Inno Setup installer built locally with a 1.0.104 version bump on top of desktop commit d3a1eb506; no upstream 1.0.104 version-bump commit existed. Artifact SHA-256 16a27aa4caec5585f1417c900582334702f18b327b9817c1e89fb32dce069aeb, size 51672936 bytes; server and public hashes matched; public HTTP 200; API reports Windows 1.0.104. Since Windows 1.0.103: new experimental Icom IC-7110 CI-V driver; reverted-zone live writes fixed for IC-9700; web CI-V fix deployed. Bundled Python 3.13.15; CHIRP f28d9202; 110 NewChirp driver files; driver gate ok with 102 IDs, 691 models across 77 vendors; five PDFs; libusb 1.0.30; no mixed or bytecode-cached driver files. App launch smoke passed. Known release issue remains: Windows CHIRP module loading still carries the AppContainer self-test failure because the sandbox code is unchanged; tracked by w-20261225-79d2.
  Source: `release` desktop:d3a1eb506
- **#w-20261227-2434 release | released | normal:** Windows 1.0.105 published (DM-32UV WaveX, version bump)
  Unsigned Inno Setup installer built from official desktop commit f9873de06. Artifact SHA-256 88edf500df1a872eac921938e322002f9d5151453688225a1bc3d62a7882a1f0, size 51675701 bytes; server and public hashes matched; public HTTP 200; API reports Windows 1.0.105. Since Windows 1.0.104: new experimental Baofeng DM-32UV WaveX 1.7/1.8 channel and zone driver; the 1.0.105 commit is a version bump. Bundled Python 3.13.15; CHIRP f28d9202; 111 NewChirp driver files; driver gate ok with 103 IDs, 692 models across 77 vendors; five PDFs; libusb 1.0.30; no mixed or bytecode-cached driver files. App launch smoke passed. Known release issue remains: Windows CHIRP module loading still carries the AppContainer self-test failure because the sandbox code is unchanged; tracked by w-20261225-79d2.
  Source: `release` desktop:f9873de06
- **#w-20261227-b5a6 release | released | normal:** Windows 1.0.106 published (DM-32UV OpenDMR, MODE key names)
  Unsigned Inno Setup installer built from desktop commit f73d2753a (code version 65cbd2fbe). Artifact SHA-256 4e3c44c18887cfdf7cd1ce2afc9274cf075be473cda80970d2729c897dc11ae6, size 51679756 bytes; server and public hashes matched; public HTTP 200; API reports Windows 1.0.106. Since Windows 1.0.105: new experimental Baofeng DM-32UV OpenDMR 0.13.1 firmware channel and zone driver; CHIRP prompts now show MODE key names; and 1.0.106 is a version bump. Bundled Python 3.13.15; CHIRP f28d9202; 112 NewChirp driver files; driver gate ok with 104 IDs, 693 models across 77 vendors; five PDFs; libusb 1.0.30; no mixed or bytecode-cached driver files. App launch smoke passed. Known release issue remains: Windows CHIRP module loading still carries the AppContainer self-test failure because the sandbox code is unchanged; tracked by w-20261225-79d2.
  Source: `release` desktop:f73d2753a
- **#w-20261227-a405 release | released | normal:** Windows 1.0.107 published (IC-705, Wouxun KG-905G original)
  Unsigned Inno Setup installer built from desktop commit b95275c52 (version bump e30fb798e). Artifact SHA-256 e98cbe8b8228a0a8c3128fde004b908bdcea0d49ee78f79cc70bd57b300b63ed, size 51688605 bytes; server and public hashes matched; public HTTP 200; API reports Windows 1.0.107. Since Windows 1.0.106: new experimental Icom IC-705 CI-V driver sharing the IC-7110 record; new experimental driver for the original Wouxun KG-905G; and 1.0.107 is a version bump. Bundled Python 3.13.15; CHIRP f28d9202; 113 NewChirp driver files; driver gate ok with 106 IDs, 695 models across 77 vendors; five PDFs; libusb 1.0.30; no mixed or bytecode-cached driver files. App launch smoke passed. Known release issue remains: Windows CHIRP module loading still carries the AppContainer self-test failure because the sandbox code is unchanged; tracked by w-20261225-79d2.
  Source: `release` desktop:b95275c52

### Windows installer

- **#w-20261228-9188 enhancement | open | normal:** Installer is unsigned; Defender/SmartScreen blocks it by default
  NewChirp-Installer-1.0.113.exe has no signature. Owner suggests SignPath Foundation and Microsoft's false-positive form. The build script already supports signing once a certificate exists.
  Source: `email` mailbox:1867

## Puxing

### PX-888

- **#w-20261227-f026 new_driver | open | normal:** Puxing PX-888 (not PX-888K) support
  Author offers CHIRP pull request 1825 (400-480 MHz X888A, tested by the author on a real radio). Security and correctness review needed before use.
  Source: `email` mailbox UID 1748

## Pxton

### PX-999S

- **#w-20261201-7003 enhancement | experimental | normal:** Pxton PX-999S reads as Baofeng BF-T20FRS (P3107 F7 00 00); list as alias once a write is confirmed
  Owner tried W31D/W31E and ~45 other models (no response). BF-T20FRS and BTECH FRS-B1 reads completed with 22 channels; full fingerprint matches BF-T20FRS. No write tried yet.
  Source: `email` mailbox:UID 1155

## Quansheng

### TK11

- **#w-20261126-bb70 bug | awaiting_user | normal:** No response from radio (triage)
  Read on COM1 (likely the PC's built-in serial port, not the cable): UV-K5 hello got 0 bytes
  Source: `email` INBOX:995
- **#w-20261126-0461 bug | fix_committed | normal:** Read works, write fails: upload never opens a session
  1.0.75 Windows 10 (26100), TK11(8) firmware 5.00.18, COM3: read 16 channels, write's first 536-byte frame got no reply, retry got 16 unframed bytes. Stock do_upload skips the 0x1F4 connect; OEM CPS 2.19 connects before every write.
  Source: `email` mailbox:UID 1044

### UV-K1 & UV-K5 V3 (F4HWN)

- **#w-20261119-7381 enhancement | released | normal:** F4HWN 7.0.0 firmware profile
  F4HWN 7.0.0 released 2026-11-19. Built-in profile supports v6.3.x only and refuses other F4HWN versions before I/O. Needs analysis of the 7.0 CHIRP module memory map.
  Source: `email` INBOX:809

### UV-K1 (F4HWN 6.3)

- **#w-20261119-8c78 bug | fix_committed | normal:** Image from F4HWN's CHIRP module refused as unsupported model
  Linux 1.0.61: the F4HWN module (imports wx) cannot load, and an image saved by it ('UV-K1 & UV-K5 V3 (F4HWN)', 0xB190 bytes, f4hwn.chirp.v6.3.0.py sha256 a307886d...) was rejected as 'Unsupported model'. Same layout as the built-in profile, which was built from that module.
  Source: `email` INBOX:798

### UV-K1 (F4HWN)

- **#w-20261125-79f9 bug | awaiting_user | normal:** UV-K5 hello unanswered (0 bytes) on Windows COM4
  Windows 11 (26300), 1.0.72, COM4: five UV-K5 hellos got 0 bytes, so no firmware version. Cable/port/seating.
  Source: `email triage 2026-11-25` INBOX:977

### UV-K1 / UV-K5 V3 (F4HWN 6.3)

- **#19 maintenance | experimental | normal:** Current driver status
  Transport: UV-K5 framed serial, 38400 8N1. Read: 1,024 channels + 14 VFOs, offline-tested. Write: Program/configuration region only, offline-tested. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:43

### UV-K1 / UV-K5 V3 (F4HWN 8.0)

- **#w-20261228-3e45 enhancement | open | normal:** F4HWN 8.0.0 profile for the UV-K1 / UV-K5 V3
  Built-in profile accepts 6.3.x and 7.0.x only. An owner sent the K1/K5 V3 v8.0.0 CHIRP module earlier (mailbox UID 1682).
  Source: `email` mailbox:1885

### UV-K10 Pro

- **#w-20261221-794e bug | fix_committed | normal:** PMR 446.05625 MHz refused: 'Unable to find a supported tuning step'
  Driver kept CHIRP's default step list (no 6.25/12.5 kHz); the record stores 10 Hz units with no step rule. Channel 16 skipped on write; the other 18 wrote and CPS read them back.
  Source: `email` mailbox:UID 1629, 1631
- **#w-20261217-1158 enhancement | fix_committed | normal:** Import/export Quansheng CPS .dat backups
  Source: `email` Sent:799
- **#w-20261223-023b enhancement | open | normal:** F4HWN v8.0.0 custom firmware for the UV-K10 Pro
  Owner (UID 1671) runs an F4HWN v8.0.0 preview on a UV-K10 Pro; the UV-K1 F4HWN 6.3 profile refuses it by version (correct). Upstream repo armel/uv-k10pro-firmware-custom; owner will send a channel list when the Python module is released
  Source: `email` mailbox:UID-1671
- **#w-20261202-d1b5 new_driver | hardware_tested | normal:** UV-K10 Pro support request; owner sent CPS 0.57, .dat backup and CSV export
  Zip: UV-K10 Pro 0.57.exe, UV-K10 Pro.dat (880640 bytes), channel CSV export, Bluetooth app doc (CN). Not yet analysed; CPS runs only in a VM.
  Source: `email` mailbox:UID 1202

### UV-K5

- **#w-20261206-6ac1 bug | fix_committed | normal:** Settings page: no way to save the radio settings (stock firmware 2.01.35)
  1.0.87 Windows COM3, read 15 channels. Reporter: no option to save radio settings. Write settings button is disabled when a setting value is invalid; image attached, SHA-256 6b6ae78c8ec38aa32f44adae205e909fd87b24ab5c7d36b096ee92f30fcc99be.
  Source: `email` mailbox UID 1309
- **#w-20261214-9b34 bug | awaiting_user | normal:** Linux 1.0.95: /dev/ttyUSB0 permission denied or in use
  Ubuntu 20.04 kernel 5.4; model Quansheng_UV-K5_unsupported; dialout/ModemManager/brltty.
  Source: `email` mailbox:UID 1464
- **#w-20261228-ba8e bug | fix_committed | normal:** F4HWN profile points stock 7.00.x firmware to the UV-K1 model
  Radio reports 7.00.16. Stock UV-K1 accepts only 7.03.x; stock UV-K5 accepts 7.00.x. The hint should name the UV-K5 for firmware it accepts.
  Source: `email` mailbox:1882
- **#w-20270102-e7ad bug | released | normal:** Linux read ends with [Errno 32] Broken pipe
  USB adapter stopped taking requests. Now explained as a cable/USB port problem; cause on this computer not confirmed.
  Source: `email` mailbox UID 1983

### UV-K5 (egzumer)

- **#w-20261228-7d4f bug | awaiting_user | normal:** No reply on COM3; COM5 and COM6 could not be opened
  Windows 1.0.113, first connection. Five hellos got 0 bytes on COM3, each taking about 21 s; probably not the cable's port.
  Source: `email` mailbox:1875

### UV-K5 (F4HWN 4.x)

- **#w-20261201-726a enhancement | fix_committed | normal:** F4HWN v4.3 on UV-K5 is read-only (no profile); egzumer profile refuses it
  Windows 1.0.80: firmware F4HWN v4.3; stock and unsupported profiles make the image read-only, egzumer refuses the firmware. Needs an F4HWN 4.x profile from F4HWN's own CHIRP module (static REA).
  Source: `email` mailbox:UID 1145

### UV-K5 family

- **#w-20261128-260c bug | awaiting_user | normal:** Firmware V-N3.40 not recognized; unsupported fallback decode fails (list index out of range)
  Windows 1.0.70: hello reports firmware V-N3.40; stock, OSFW and egzumer profiles refuse it; the read-only unsupported profile downloaded the image but decoding failed with "list index out of range". Need the saved .img and where the firmware came from.
  Source: `email` mailbox:UID 1081
- **#18 maintenance | experimental | normal:** Current driver status
  Transport: UV-K5 framed serial, 38400 8N1. Read: Yes, firmware-ID retry. Write: Stock CHIRP policy. Settings: Stock CHIRP policy. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:42

### UV-K5 V1 (Robzyl RO-KO 512K)

- **#w-20261123-211e new_driver | experimental | normal:** Read-only profile for Robzyl RO-KO firmware on a 512K-EEPROM UV-K5 V1
  Forum file drop (2026-11-22, '512k_CHIRP_UV-K5_V1_ROBZYL-KO.py', SHA-256 06df9e84441162d9e65e044f7cecb3b6308c69c3d6a1cef6c3d09de5fd2086ef): community CHIRP module for Robzyl RO-KO firmware on a UV-K5 V1 with an upgraded 512 Kbit EEPROM. 0xA100-byte map, 999 channels at 0x2000, attributes 0x5E80, 16-char names 0x6280. Module reviewed: no exec/network/file/obfuscation; non-ASCII is Cyrillic. It writes without checking firmware, which would overrun a stock 8 KB EEPROM. Plan: verify against Robzyl firmware source; read-only profile gated on firmware identity.
  Source: `forum` file-drop:512k_CHIRP_UV-K5_V1_ROBZYL-KO.py

## QYT

### KT-780 Plus

- **#w-20261227-8e57 bug | investigating | normal:** Names cut at a space
  Owner read both VHF and UHF radios with the Web Programmer (first hardware reads). Names stop at a space, so the space is probably stored as 00 or FF; needs the backup file.
  Source: `email` mailbox UID 1765 (forum topic 104)
- **#w-20261228-c30f bug | released | normal:** Web Programmer cuts names at a space
  lib/btech-mobile-web.ts decodeName stops at the first FF; this family stores a space inside a name as FF (upstream btech get_memory strips trailing FF and turns the rest into spaces). Desktop reads it correctly. Owner: 'MURS 1' shown short. Affects every model on that web module. Frequencies and tones on both radios match (owner).
  Source: `forum` forum:topic-104 post 259 screenshot
- **#w-20261202-fece new_driver | awaiting_user | normal:** New driver for QYT KT-780 Plus (VHF 256ch / UHF 200ch)
  Forum request (KT-780 Plus VHF and UHF). OEM CPS downloaded from qytradio.com and statically analysed: Wouxun-built VB6, 9600 8N1, handshake 55 20 18 04 08 FF DC 02, 'S' AH AL 40 reads of 0x0000-0x103F plus 0x3DF0. Channel layout not yet recovered. See docs/QYT_KT780PLUS_PROTOCOL.md.
  Source: `forum` QYT KT-780 Plus VHF and UHF topic (2026-12-01)

### KT-8900D

- **#w-20261217-41c0 bug | fix_committed | normal:** Low-power channels fail to decode: 'list index out of range' (3-level radio, stock 2-level table)
  macOS 1.0.94 USB read OK; channels 2,4-7 store power 2 (Low) on a High/Mid/Low KT-8900D; stock btech.KT8900D knows High/Low only. BT port cu.PL70e-BT gave no reply.
  Source: `email` mailbox:UID 1524

### KT7900D

- **#w-20261122-7972 bug | awaiting_user | normal:** Programming command came back as 8 bytes (likely cable echo, radio silent), shown as 'Bad ack'
  Windows 1.0.66: the 8-byte MSTRING_KT8900D magic returned exactly 8 bytes within the 1.5 s timeout instead of the 50-byte ACK+ident, so btech._do_ident reported 'Bad ack from radio'. Same length as the command, so most likely the cable echo with no radio reply (radio off, cable not fully seated, or wrong port/cable). Bytes not logged in 1.0.66. Trace now labels echo-only replies and the error explains them.
  Source: `email` INBOX:881 <89c3682f-beb1-0f59-885f-48fc9ea7afcb@newchirp.net>

### KT8900

- **#w-20261124-a24a bug | awaiting_user | normal:** No response on COM1 (built-in port, not the CH340 cable)
  Windows 1.0.66: user installed CH340 driver but selected COM1; one 8-byte magic, no reply. Setup issue.
  Source: `email INBOX:946` 
- **#w-20261216-e267 bug | closed | normal:** No response on COM7; reporter address undeliverable
  Windows 1.0.94: one 8-byte command, no answer. Reply-To domain has no mail server, so no reply possible.
  Source: `email` mailbox:UID 1484
- **#w-20261228-3bfd bug | closed | normal:** macOS: usbserial port vanished before the read
  macOS 1.0.111: no serial device at the chosen path.
  Source: `email` mailbox:1824

### KT8900D

- **#w-20261228-6512 bug | fix_committed | normal:** Blocked cable shows only 'Error sending data to radio'
  Windows 1.0.110 COM4: 8-byte handshake did not leave the PC in 20 s. The btech driver hides the bridge's cable message.
  Source: `email` mailbox:1835

## Radioddity

### DB20-G

- **#w-20261220-3cee bug | closed | normal:** Windows 1.0.98 COM5: only the cable's echo (0x50) to PROGRAM; radio silent
  Source: `mail` mailbox UID 1589

### DB25-G

- **#42 maintenance | experimental | normal:** Current driver status
  Transport: OEM DB25-G CPS clone serial, 9600 8N1, no DTR/RTS. Read: CPS retry handshake; block framing. Write: 16-byte blocks through 0x30FF; hardware pending. Settings: Stock decoder cross-check. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:66

### DB35-G

- **#74 hardware_validation | awaiting_user | high:** Physical write validation
  Writes remain disabled until an OEM backup, physical read, and controlled inactive-channel write/read-back are supplied.
  Source: `email triage` 2026-11-16
- **#43 maintenance | experimental | normal:** Current driver status
  Transport: OEM clone serial, 115200 8N1. Read: 80 channels + settings. Write: Disabled pending hardware validation. Settings: Basic radio settings. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:67

### DB40-G

- **#w-20270102-a203 bug | released | normal:** Channel with a stored tone of 0 cannot be decoded
  Channel 36: rxtone FFFF, txtone 0000. Zero now means no tone. Owner's file decodes offline.
  Source: `email` mailbox UID 1974

### GA-510

- **#w-20261205-c2c1 bug | released | normal:** V2 handshake: radio silent to DMR1702 sent right after SYSINFO
  Windows 1.0.85 COM4: PSEARCH -> 06 DMR1702, PASSSTA -> 50 00 00, SYSINFO -> 06, then DMR1702 unanswered (and legacy fallback probes). Stock CHIRP V2 sequence sends memory-info after SYSINFO and DMR1702 only after the FF FF FF FF 0C unlock.
  Source: `email` mailbox:UID 1264
- **#w-20261211-2dc1 bug | fix_committed | normal:** V2 identity follow-up answered FF x8; legacy fallback hid the error
  Windows 1.0.92 COM4: after the reordered handshake the radio answered PSEARCH, PASSSTA, SYSINFO, memory-info, unlock and DMR1702, then FF FF FF FF FF FF FF FF to 02. Driver required 06; generic selector fell back to legacy and reported No response.
  Source: `email` mailbox:UID 1400

### GA-510 V2

- **#w-20261224-dfc4 bug | hardware_tested | high:** Read stops: memory map missing block 4 (descriptors 02 24 06 00 00 16)
  UID 1694, Windows 1.0.100. Driver scanned only pages 1-6 and dropped undecodable descriptors (page shift hazard). CPS v1.00.36 REA: range from memory-size reply, raw markers, 0x00 free, missing block relocated on write.
  Source: `email` INBOX:1694
- **#w-20261225-c99b bug | fix_committed | normal:** Names capped at 8 characters; radio stores 10 (11-byte field)
  Windows 1.0.101: read and write worked, but 10-character names (Col. Hghts, Moundsview) were refused. Stock CHIRP GA510v2 LENGTH_NAME=8; image shows 10 chars + NUL. NewChirp V2 class now allows 10.
  Source: `email` mailbox:UID 1726
- **#41 maintenance | experimental | normal:** Current driver status
  Transport: OEM CPS v1.00.36, 57,600 8N1, DTR/RTS. Read: Dynamic five-block `0x5000` image, offline-tested. Write: Mapped 64-byte blocks, offline-tested. Settings: Stock V2 decoder. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:65

### GM-30

- **#88 bug | awaiting_user | normal:** Programming mode returns empty response
  Two GM-30 radios program successfully, but the third returns an empty response to PSEARCH and programming entry on COM7. Compare the same cable and OEM CPS against the failing radio.
  Source: `email` INBOX:734
- **#w-20261214-c1cd bug | awaiting_user | normal:** Windows 1.0.93 COM3: no answer to PSEARCH
  Enter programming failed Resp b''; radio silent from the first command. Cable/port/seating.
  Source: `email` mailbox:UID 1456

### GM-30 Plus

- **#w-20261201-329d bug | awaiting_user | normal:** GM-30 Plus over TD-BL-1 Bluetooth: no reply to PROGRAMCOLORPROU
  Android 1.0.29: TD-BL-1 handshake OK, notifications on FF01, three program requests got no reply. Adapter may not carry this family's baud rate; asked for a USB-cable test.
  Source: `email` mailbox:UID 1124
- **#w-20261212-a644 bug | awaiting_user | normal:** PROGRAMCOLOR answered with a single 0x25 on COM3
  Windows 1.0.92: first ident answered 25 immediately; 'Unexpected response from radio'. Asked to confirm model (GM-30 vs GM-30 Plus) and retry after power cycle.
  Source: `email` mailbox:UID 1428
- **#w-20261213-bdda bug | awaiting_user | normal:** Linux 1.0.88 ttyUSB0: no response to PROGRAMCOLOR
  Linux 1.0.88: PROGRAMCOLOR unanswered after 1.5 s. Old version; latest Linux is 1.0.94.
  Source: `email` mailbox:UID 1443
- **#w-20261226-e04f enhancement | fix_committed | normal:** Fixed zones read as 'not writable'; dialog now names each zone's channel range
  Zones are fixed 100-channel blocks (zone 2 = 101-200); owner thought zones 2-10 could not be written
  Source: `email` mailbox:UID 1740

### GM-30 Pro

- **#w-20261228-b9c7 bug | fix_committed | normal:** Cable echo shown as 'Unexpected response from radio'
  Windows 1.0.110 COM7: PROGRAMCOLOR answered 50 in 0.00 s, the echoed 'P'; radio silent. Earlier write had worked. Message should name the plug/cable.
  Source: `email` mailbox:1833

### GS-10B

- **#w-20261121-c071 bug | awaiting_user | normal:** No response from radio on first read (Windows 1.0.65)
  New GS-10B; five PROGRAMBT80U handshakes on COM5 (earlier COM6) got no reply. Stock CHIRP beta driver radtel_rt900.RadioddityGS10B. Likely cable/seating/port; awaiting OEM-software comparison.
  Source: `mailbox` INBOX:868 <c62a9252-214b-ed41-09c3-a171cfe39eec@newchirp.net>

### GS-5B 1.XX

- **#45 maintenance | experimental | normal:** Current driver status
  Transport: OEM GS-5B Pro CPS v1.1.3 serial, 115200 8N1, DTR/RTS on. Read: 512 channels, offline-tested. Write: All mapped pages, offline-tested. Settings: Preserved, hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:69

### QB25

- **#w-20261201-aa0f bug | released | normal:** CHIRP alias models (QB25 and 38 others) missing from the desktop picker
  Linux 1.0.82: QB25 owner could not find the radio and chose DB25-G. Desktop listed only DRV_TO_RADIO; CHIRP ALIASES (39) were not selectable.
  Source: `email` mailbox:UID 1139

### TRIVOX

- **#w-20261228-bcd2 bug | awaiting_user | normal:** COM4 accepted no data for 20 s
  Windows 1.0.110: 14-byte command never left the PC; Bluetooth port or stuck cable driver suspected.
  Source: `email` mailbox:1822
- **#w-20261221-7638 new_driver | hardware_tested | normal:** Radioddity TRIVOX support (reads as RT-950; 800 MHz channels flagged out of band)
  Owner read it with an RT-950 profile; 8 channels at 800 MHz flagged out of band (RT-950 Pro bands stop at 580 MHz; base RT-950 allows 18-1000). Zone starts in CPS All Channel Mode: 1, 100, 199, 397, 496. Asked which profile and for the TRIVOX CPS name/source
  Source: `email` mailbox:UID-1635

### UV-5G Plus

- **#w-20261125-38b3 bug | awaiting_user | normal:** PROGRAMBFGMR unanswered on Windows COM3
  Windows 11 (26300), 1.0.71, COM3: read got no reply at all to PROGRAMBFGMR within 1.5 s (no echo). Cable/port/seating.
  Source: `email triage 2026-11-25` INBOX:976
- **#w-20261206-16d4 bug | awaiting_user | normal:** Every handshake answered by a single 00 byte within 10 ms (macOS)
  macOS 27.2.1, 1.0.86, /dev/cu and /dev/tty.usbserial-110. Three reads (two as UV-5G Mini, one as UV-5G Plus): PROGRAMGMRS got '00 c0 80 00 00 00 00' / '00 80 00', PROGRAMCOLOR '00', PROGRAMBFGMRS05U '00', all within 0.01 s. Zero bytes and framing junk at once, for two different magics, look like the cable's receive line held low (plug not fully seated or radio off), not a radio reply (ack is 06). Setup cause suspected; same family as UV-5G Mini molding case w-20261203-c66e.
  Source: `email` mailbox UID 1284

### X1 Pro GMRS

- **#44 maintenance | experimental | normal:** Current driver status
  Transport: OEM X1 Pro CPS serial, 115200 8N1, no DTR/RTS. Read: Settings + 30 channel pages, offline-tested. Write: Settings + all 30 channel pages, offline-tested. Settings: Full exposed settings page. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:68

## Radtel

### RT-1000 Pro

- **#w-20261225-2d84 new_driver | awaiting_user | normal:** Radtel RT-1000 Pro driver from the Radtel CPS
  Forum user loads a third-party GPL CHIRP module (github RevEngOps/CHIRP-Radtel-RT-1000-Pro-Plugin @d8787d3e, 2026-07-03, lightly tested). Build a NewChirp driver with the Radtel CPS as the oracle; use the GPL module only as a cross-check.
  Source: `forum` forum:topic/111

### RT-730

- **#w-20261213-8f9d bug | awaiting_user | normal:** Windows write hung 150 s inside WriteFile on the first 7-byte command
  Windows 1.0.92 COM4: read completed, write stalled in serial write (cable/driver not accepting data) until the 150 s watchdog.
  Source: `email` mailbox:UID 1439

### RT-860

- **#9 maintenance | experimental | normal:** Current driver status
  Transport: iRadio/Iradio clone serial, 115200 8N1 + DTR. Read: 1,024 channels + 256 zones, offline-tested. Write: Disabled. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:33

### RT-880G

- **#87 bug | awaiting_user | normal:** No response from radio
  Six five-byte read commands received no response from NewChirp 1.0.56 on COM3. Confirm the cable appears as a USB serial device, test the OEM CPS, and report the adapter driver/provider.
  Source: `email` INBOX:733
- **#w-20261212-f8a7 bug | fix_committed | normal:** Write stops at the first zone block: no ACK within stock's 1 s
  Windows 1.0.92 COM9: read 151 channels; write sent 4 settings + 48 channel blocks, first zone block (0x92/0) unacknowledged, 'Failed to send block to radio at 0000'; next read got no response (UID 1426). Same owner as the DM-32UV UIDs 1378/1421/1422. Image SHA-256 93df7b7fedc9d3b340a3e2499dc2c0375ed73a2d188b2a3e81dd51de93693a2f.
  Source: `email` mailbox:UID 1424, 1426
- **#w-20261216-363d bug | awaiting_user | normal:** Wrong model: a 5RH Pro read with the RT-880G profile
  Windows 1.0.94 COM4: two 5-byte commands, no answer; notes say the radio is a 5RH Pro.
  Source: `email` mailbox:UID 1489

### RT-950

- **#w-20261217-8b67 enhancement | fix_committed | normal:** Enable writes on the stock-firmware RT-950 after a validated write/read-back sequence
  Source: `email` Sent:282
- **#7 maintenance | experimental | normal:** Current driver status
  Transport: CHIRP-compatible serial, 115200 8N1 + RTS/XON. Read: Yes, designed. Write: Disabled. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:31

### RT-950 Pro

- **#85 bug | awaiting_user | high:** Stock firmware image aborts on invalid packed frequency
  The read completed and produced an image, but channel decoding stopped at a packed-frequency byte 0xFF. A raw image is required to distinguish empty records from a Pro layout mismatch.
  Source: `email` INBOX:720
- **#w-20261120-43e0 bug | awaiting_user | normal:** RT-950 Pro owner selected RT-950; PROGRAMBT got no response
  1.0.62 Windows COM6, model Radtel_RT-950, three PROGRAMBT tries silent. Notes say 'radtel rt 950 pro', so the RT-950 model was likely the wrong choice.
  Source: `email` INBOX:845
- **#w-20261120-8265 bug | awaiting_user | normal:** macOS read fails at port open with (22, 'Invalid argument')
  1.0.62 on macOS 26.6.2, /dev/cu.usbserial-1420 and /dev/tty.usbserial-1420. EINVAL before any radio traffic (no trace), so pyserial open/termios/RTS-DTR ioctl was rejected by the adapter driver at 115200. Same owner's IC-F60V capture worked in the Web Programmer, possibly with a different cable. App shows the raw errno instead of a cable/driver explanation.
  Source: `email` INBOX:846
- **#w-20261120-9877 bug | fix_committed | high:** After a write, radio beeps on PTT and will not transmit
  Owner of two RT-950 Pros: the one programmed today (likely Web Programmer; desktop failed at port open, w-20261120-8265) beeps on PTT and does not transmit; the unprogrammed one is fine. Experimental write sends the full CPS block set, settings included. Candidates: TX off on the channel, TX outside the radio's TX range (owner's IC-F60V channels are 450-469 MHz commercial), busy lock, or a settings block changed by the write. Need: tool used, channel/frequency, whether any channel transmits, the pre-write backup and a fresh read.
  Source: `email` INBOX:849
- **#w-20261123-f57b bug | released | normal:** Channel 26 tone 0x5750 (2235.2) stopped the read
  Windows 1.0.67: channel 26 TX frequency byte 0x6f and tone 0x5750; the CPS GetCTCSS_HexToStr shows '2235.2' for it too, so the radio holds those values. Also 0x0800-style words decoded as tones where the CPS shows OFF.
  Source: `email` INBOX:919
- **#w-20261123-a8d2 bug | fix_committed | normal:** Android USB read: 'SocketException: Broken pipe' on the local proxy hides the real error
  NewChirp Android (newchirpmobile) over a USB-C adapter, profile 'Radtel RT-950' (owner's radio is an RT-950 Pro): Read radio shows SocketException Broken pipe errno 32 on 127.0.0.1. The Dart USB proxy (usb_radio_service.dart) wrote after the Python side (chirp_mobile.py) closed, so the underlying Python error is not shown. Also the wrong profile (RT-950 vs RT-950 Pro) may be selected.
  Source: `email` INBOX:913
- **#w-20261126-8d5d bug | awaiting_user | normal:** Ferrite read: no answer to wake bytes or HELLO
  1.0.75 Windows 10 (19045), COM15, Radtel_RT-950_Pro_Ferrite: 03, 00 and the 23-byte HELLO all unanswered. Ferrite answers HELLO, so likely stock Radtel firmware, Ferrite Console holding the port, or wrong port.
  Source: `email` mailbox:UID 1045
- **#w-20261203-d96b bug | awaiting_user | normal:** nicFW950: COM3 reserved; UK CB CSV not in CHIRP format
  Windows 10, 1.0.82: COM3 held by another program; UK_CB_FM_.csv has no Frequency column (other CSVs opened)
  Source: `email` mailbox:UID1214
- **#w-20261216-d0d7 bug | fix_committed | normal:** Ferrite: power always shows/writes Low
  Windows 1.0.94. Image stores 85 High / 60 Low; label-only PowerLevels are 0 dBm and test false: bridge blanked power, driver skipped power changes.
  Source: `email` mailbox:UID 1476
- **#w-20261219-3b8f bug | awaiting_user | high:** Stock write reported completed but the radio kept none of the channels; no read-back
  Source: `mailbox` UID 1579
- **#w-20261224-bb81 bug | released | normal:** Ferrite write stops: name: no trailing space
  Ferrite (LINK-41.4) refuses a channel name ending in a space; a write stopped at channel 13 after 7 of 21 changes. clean_name did not strip trailing spaces.
  Source: `email` INBOX:1700
- **#w-20261224-26e3 bug | awaiting_user | normal:** Ferrite 0.9.17: no answer to wake bytes or HELLO (1.0.99, COM3)
  UID 1686: 03, 00 and HELLO unanswered. Ferrite docs: Cable port must be Auto/Link (MENU 0 9 2 3), KISS on cable or a speaker mic silences the cable.
  Source: `email` INBOX:1686
- **#w-20261228-ea45 bug | awaiting_user | normal:** File from another program refused as 'saved by an older NewChirp'
  Windows 1.0.112: 0x8180-byte CHIRP-format file, never a NewChirp layout, opened as the stock model on a radio reported earlier (UID 1784) to run Ferrite. Settings bytes at 0x7800 shown as channels above 960.
  Source: `email` mailbox:1851,1853
- **#w-20261120-36d6 enhancement | released | normal:** Stock-firmware RT-950 Pro over Bluetooth
  Add experimental read-only Android Bluetooth support for the stock RT-950 Pro. The stock CPS 1.3.3 exposes a BT Write switch at function-settings byte 29; iOS/Android programming is advertised but the exact BLE wire behavior still requires app or hardware evidence. Bluetooth writes remain disabled.
  Source: `email` INBOX:854
- **#8 maintenance | experimental | normal:** Current driver status
  Transport: RT-950/BT-9000 clone serial, 115200 8N1 + RTS/DTR. Read: 960 channels + Pro map, offline-tested. Write: Disabled. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:32
- **#w-20261124-4400 new_driver | experimental | low:** Ferrite firmware (FerriteFW 0.9.x) support
  Open-source RT-950 Pro firmware, PolyForm Noncommercial; programmed only by Ferrite Console over the cable; protocol spec in github.com/FerriteFW/docs. Channel layout differs from nicFW950.
  Source: `forum` topic86-post211

### RT-950 Pro (Ferrite)

- **#w-20270102-d04e bug | open | normal:** Write without a read says 'changed on the radio since it was read'
  Owner opened a CSV and wrote without reading first. The message should say to read the radio first.
  Source: `email` mailbox UID 2008

### RT-950 Pro, Bajeton BJ-9000 with nicFW950

- **#w-20261120-0a9e bug | awaiting_user | normal:** Android Bluetooth read: no reply to nicFW950 block read
  Android app, nicFW950 profile over BLE (FFE1, MTU 23, write-without-response session). Driver sends nicFW read aa 30 00 02 05 00 00 (block 0x50200); radio returns 0 of 135 bytes after 15 s; unchanged-block probe fails the same way. BLE link itself is healthy. Most likely the radio runs stock Radtel firmware (nicFW-only command; same pattern as INBOX:781). The mobile app offers Bluetooth only for nicFW950; stock RT-950 Pro is USB cable only. Over BLE the first exchange is the block read, so the friendly 'not running nicFW950' message from the serial baud handshake never appears.
  Source: `email` INBOX:854
- **#10 maintenance | hardware_tested | normal:** Current driver status
  Transport: nicFW serial, 38400 → 460800 8N1. Read: Yes. Write: Changed blocks. Settings: Global settings and group names. Ledger status: Hardware-tested on one 6.00.16c unit; other versions/aliases experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:34

## Retevis

### H777D

- **#w-20261225-789c bug | fix_committed | normal:** PMR446 446.00625 refused: 'Unable to find a supported tuning step' (driver used CHIRP default 5 kHz+ steps)
  Windows 1.0.101: enabling TSQL on PMR ch 7 refused the write. Driver left valid_tuning_steps at CHIRP's default (5,10,15... kHz). Same gap in 10 other NewChirp drivers storing 10 Hz/1 Hz units; all given 2.5/6.25/12.5 kHz steps (K67 Pro: 12.5 only, 100 Hz BCD).
  Source: `email` mailbox:UID 1721
- **#w-20261230-5e74 bug | fix_committed | normal:** Write stopped at 0x0010: radio answered 00
  Windows 1.0.114, PMR radio: row 0 answered 06, row 1 answered 00. The CPS accepts 06 or 00 and pauses about 35 ms per row.
  Source: `email` mailbox:1918
- **#w-20261224-ba01 new_driver | released | normal:** Retevis H777D support request
  Requested in a YouTube comment on the NewChirp channel. Not in the pinned CHIRP catalog (H777, H777 Plus, H777S, H777H are). Need the radio's label/frequency range and Retevis's H777D CPS to check whether it matches an existing H777-family protocol.
  Source: `youtube` 

### HA1G

- **#w-20261224-bc02 bug | awaiting_user | normal:** 4th radio: no answer to the write handshake
  Same image written to three HA1G radios (firmware v01.01.14.002); the fourth never answered the 15 handshake tries, so nothing was written. Cable seating / radio state suspected.
  Source: `email` INBOX:1699
- **#w-20270102-d446 bug | released | normal:** Channel 68 can be in only one banks
  The radio keeps a channel list per zone; the owner's read had channels 66 and 67 in three. HA1G and HA2 now allow it. Reproduced with the owner's file.
  Source: `email` mailbox UID 1973

### MA1

- **#62 maintenance | experimental | normal:** Current driver status
  Transport: TYT clone serial, 38400 8N1. Read: Stock CHIRP driver. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:86

### MA1 model A9305B

- **#w-20261205-f0e0 bug | released | normal:** Every channel shown as Skip; radio scans by OEM scan lists
  Owner compared NewChirp 1.0.84 with the CPS: all channels Skip, CPS ScanList1 holds ch40-45. CPS clears the 0x11A0/0xB680 bit for used channels (set = empty/skip); driver read it inverted. Scan lists at 0xAC00, per-channel u16 mask at 0xB700. CSV showed High power on ch1-22 (likely pre-fix export). Image offered only via Drive link.
  Source: `email` mailbox:UID 1260
- **#w-20261217-1d9d enhancement | fix_committed | normal:** Edit scan-list membership (ScanList1..n)
  Source: `email` Sent:838
- **#63 maintenance | experimental | normal:** Current driver status
  Transport: TYT addressed blocks, 9600 then 57600 8N1. Read: 1,000 channels. Write: Yes, offline-tested. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:87

### NR40

- **#w-20261217-d31c new_driver | fix_committed | normal:** Retevis NR40 support (owner sent codeplug and CPS link)
  Source: `email` Sent:279

### RA25

- **#w-20261208-92ce bug | investigating | normal:** Channels show ERROR! after a write; settings write refused (Radio Mode mismatch)
  Windows 1.0.90: radio identifies in US GMRS mode (ident byte 0x10), the tab image is wide-band mode 0; MURS and 2 m channels written to a GMRS-mode radio. User-side radio mode.
  Source: `mailbox:UID 1357` 

### RA79

- **#w-20261203-d857 bug | awaiting_user | normal:** Memory download incomplete after UV-K5 hello (Windows 1.0.82)
  Stock CHIRP uvk5 RA79Radio: hello answered, first read block wrong length. Firmware not captured. Retevis CPS is email-gated (download link sent by email), not fetched.
  Source: `email` mailbox:UID1204

### RA87

- **#w-20261122-8452 bug | released | normal:** Download refuses an RA87 whose 8-byte ident differs from the two captured fingerprints
  Windows 1.0.66: PROGRAM echoed+ACK, 0x02 returned 1-byte echo + 8-byte ident, then 'Radio identification failed'. The ident bytes are not in the trace (pre-1.0.68). OEM CPS read handshake accepts any 8 bytes (RX VA x8) and identifies the model by byte 0x1F05 (5A/79/A5 per band version); the ident is the image's 0x1F00-0x1F07 block, so byte 5 is that model byte.
  Source: `email` INBOX:888 <47d79ef8-296c-98ac-64fd-6d375374a1f8@newchirp.net>

### RA89

- **#90 bug | awaiting_user | normal:** No response to handshake
  NewChirp 1.0.57 received no response to the TYT handshake on Linux /dev/ttyUSB0. Confirm the cable model and whether the OEM CPS can read the radio.
  Source: `email` INBOX:738
- **#w-20261210-8b8c bug | awaiting_user | normal:** macOS 1.0.91: no reply to the first UV99 frame (PL2303G cable)
  macOS 13.4, /dev/cu.PL2303G-USBtoUART10: newchirp_ra89 got 0 of 36 bytes to the identify frame. Same symptom as #90, different owner. Needs OEM CPS confirmation and cable details.
  Source: `email` mailbox:UID 1380
- **#w-20261223-434a bug | released | high:** Session stops at the V1.08 E6 baud frame; single-shot identify
  UIDs 1668/1669/1674. RA89 never answers E6 (Retevis CPS V1.4.7, CHIRP and Web Programmer skip it). Driver drops E6, retries identify 6x like the CPS, aligns replies on FE FE EF EE, always sends E5 on failure, retries unanswered reads; writes never resent.
  Source: `mailbox:UID 1669` 
- **#w-20261227-9d9c bug | released | critical:** Tones, power and most settings decoded from the wrong bits
  1.0.107 read the radio but 46 of 70 channels were refused on write (Tone 205.1, DTCS 004). Tone words were read big-endian and packed fields mirrored. The Web Programmer's TH-UV88 family had the same fault and a 32-byte channel stride instead of 21.
  Source: `email` mailbox UID 1768
- **#64 maintenance | hardware_tested | normal:** Current driver status
  Transport: OEM addressed blocks, 57,600 8N1, DTR/RTS on. Read: 200 channels + core settings. Write: Yes, offline-tested. Settings: Core settings and startup text. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:88

### RA89R

- **#w-20261211-3c14 enhancement | pending_validation | normal:** RA89R not in the model list
  Owner programmed two GM-30 Plus; RA89R not found (RA89 is). Asked to try RA89 and send a report. Also asked whether RepeaterBook channels carry offsets/tones.
  Source: `email` mailbox:UID 1416

### RB38V

- **#w-20261219-783c new_driver | open | normal:** Retevis RB38V support request
  Source: `mail` mailbox UID 1562

### RT22

- **#w-20261121-badb bug | pending_validation | normal:** Newer (2025+) RT22 units fail identification
  Older RT22s read; newer units ACK PROGRGS and return an 8-byte ID that matches none of RT22Radio._fileid (P32073, P3\0\0\03, P3207!, 00..F8FF). Trace hid the bytes. Same pattern as upstream CHIRP #6747 (open since 2019). Do not accept an unknown ID blindly: newer units may differ internally. Need the ID bytes and an OEM-software file from a newer unit.
  Source: `mailbox` INBOX:871 <c77a8516-ea89-dc83-e8ac-f177629e63c3@newchirp.net>

### RT85

- **#w-20261126-8c7c bug | awaiting_user | normal:** No response from radio (triage)
  Owner selected RA85 (GA-510 family, PROGROMWLTU) for an RT85; CHIRP supports Retevis RT85 (th_uv88)
  Source: `email` INBOX:996

### RT95

- **#w-20261202-f10d bug | awaiting_user | normal:** macOS: no serial port selected; cable not seen
  macOS 1.0.82 report with no serial port selected ('it can't read the cable'). Replied with FAQ macos-port and cable-driver links; asked for cable type and a report after plugging it in.
  Source: `mailbox` UID 1195
- **#w-20261220-7100 bug | awaiting_user | normal:** Windows 1.0.98 COM5: cable echoes PROGRAM, radio silent
  Source: `mail` mailbox UID 1596

### RT97L

- **#11 maintenance | experimental | normal:** Current driver status
  Transport: Stock USB serial, 9600 8N1 + DTR/RTS. Read: Yes, hardware pending. Write: Disabled. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:35

### RT97L GMRS

- **#w-20261219-b9fe enhancement | open | low:** Edit RT97L GMRS repeater menu settings like the OEM software
  Source: `mail` mailbox UID 1562
- **#99 new_driver | hardware_tested | high:** RT97L GMRS needs its own programming protocol
  Windows 1.0.58: RT97L driver gets no ACK even after STX wake-up. Reporter says the GMRS RT97L uses different OEM software and the standard RT97L Custom software cannot connect either. Reporter uploaded the GMRS programming software and a 2048-byte data file through the site file drop.
  Source: `email` INBOX:786; file drops 9-11

## TID

### TD-M8

- **#w-20261202-309d bug | awaiting_user | normal:** TD-M8 read: no response to PROGRGS handshake (Windows 1.0.82, COM5)
  CHIRP retevis_rt22 TD-M8 profile; every handshake byte unanswered. Same cable/port read the owner's TD-UV68, so the cable works. Need radio label/photo and whether CHIRP reads it.
  Source: `email` mailbox:UID 1199

### TD-UV68

- **#w-20261202-19fd bug | awaiting_user | normal:** TD-UV68 settings page fails ('Setting Failed!') after a good 114-channel read
  Windows 1.0.82: channel read completed; tdh8 get_settings wraps a decode exception as 'Setting Failed!' (underlying error not in report). Need the saved .img to reproduce offline.
  Source: `email` mailbox:UID 1200

## TIDRADIO

### TD-BL-1

- **#w-20261221-9c04 enhancement | awaiting_user | normal:** iOS TD-BL-1: set the adapter UART to 9600 for original UV-5R (ODMaster old-firmware option)
  Source: `email` mailbox:UID 1612

### TD-BL1 adapter

- **#w-20261127-31d2 bug | awaiting_user | normal:** Android app does not list the adapter after it was paired in Android settings
  UV-5R owner: Android Bluetooth sees and pairs the Tidradio adapter, but NewChirp's scan never shows it. The app only lists advertising devices (service filter, then unfiltered after 4 s); an adapter already connected by the system usually stops advertising. Workaround: forget it in Android settings and connect from the app. Possible fix: also list system-connected devices (UniversalBle.getSystemDevices).
  Source: `email` mailbox:UID 1053
- **#w-20261128-ad06 bug | awaiting_user | normal:** Mobile connect fails "Operation Not Supported" on Android 8.1, Android 16 and iPadOS 17.7
  Adapter is found by scan; connect fails with universal_ble operationNotSupported (GATT 0x06 request not supported) on three devices, while ODMaster connects. Which step (subscribe ff21, handshake write ff22, MTU) is unknown; need the Bluetooth diagnostics report.
  Source: `email` mailbox:UID 1078

### TD-H3

- **#w-20261216-255f bug | fix_committed | normal:** Read stops on channel 90: '476.5' is not a valid rtone (damaged record)
  TD-H3-HAM, Windows 1.0.94. Channel 90 record lost a byte after RX: TX freq 002526FF, TX tone FF46.
  Source: `email` mailbox:UID 1485
- **#w-20261225-9bc2 bug | awaiting_user | normal:** Windows COM6: 7-byte write never left the PC in 20 s (Bluetooth or cable driver)
  Windows 1.0.101 (UID 1725). Write blocked at the OS: likely an outgoing Bluetooth COM port or a stalled cable driver. Advised the cable's own COM port and driver check.
  Source: `email` mailbox:UID 1725

### TD-H3 (nicFW, user module)

- **#w-20261225-6602 bug | awaiting_user | normal:** User-loaded TH3NicFw module: channels 188-198 'index out of range' (image 0x1780 bytes)
  Linux 1.0.100. Model comes from a third-party CHIRP module (rclass TH3NicFw), not a NewChirp driver. Saved image is 6016 bytes = VFO + 187 channels; higher channels lie past the end. Asked for the module file.
  Source: `email` mailbox:UID 1712

### TD-H3 family

- **#39 maintenance | experimental | normal:** Current driver status
  Transport: OEM-verified TD-H3 clone serial, 38400 8N1. Read: Invalid brightness normalized; five-attempt identity probe. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental compatibility override.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:63

### TD-H3 Plus

- **#w-20261128-0ea3 new_driver | awaiting_user | normal:** Support request: TIDRADIO TD-H3 Plus
  Windows 1.0.77 general report: "please add support for tidradio td h3 plus". Upstream CHIRP lists TD-H3 / TD-H3-HAM / TD-H3-GMRS only. Ask for a read attempt with the TD-H3 profile (read-only) and the label/firmware.
  Source: `email` mailbox:UID 1088

### TD-H8

- **#w-20261221-f4bc bug | blocked | normal:** Opening a saved CSV: 'No channel rows were found'
  Source: `email` mailbox:UID 1614

### TD-H8 family (HID cable, Web Programmer)

- **#w-20261217-1857 bug | open | normal:** Web tid-hid-web.ts may read byte 13/14 bits reversed (power 0x0c, narrow 0x10)
  Found while porting the TD-H9 AM fix: the USB-serial web path had power/narrow masks reversed vs CHIRP (fixed there); lib/tid-hid-web.ts uses the same reversed masks and byte-13 PTT-ID/hop/busy-lock order. Needs checking against the 2026 TIDRADIO CPS before changing.
  Source: `analysis` web:lib/tid-hid-web.ts

### TD-H8 fourth-generation

- **#w-20261221-db1a bug | awaiting_user | normal:** Write worked once, then every write: first handshake unanswered (UIDs 1618, 1619)
  Source: `email` mailbox:UID 1619
- **#40 maintenance | experimental | normal:** Current driver status
  Transport: ODMaster-verified TD-H8 G4 clone serial, 38,400 8N1. Read: Normal, HAM, and GMRS G4 identities; 151-channel physical read. Write: Official 170-page map, offline-tested. Settings: Stock CHIRP driver. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:64

### TD-H8-HAM

- **#w-20261216-569e bug | awaiting_user | normal:** 1.0.22: G4 radio (TDH84GEH) read with the G3 profile, 'Unsupported model'
  Windows 1.0.22. Ident TDH84GEH is the TD-H8-HAM G4, supported since; update and choose TD-H8-HAM G4.
  Source: `email` mailbox:UID 1480

### TD-H9

- **#w-20261206-8502 bug | awaiting_user | normal:** macOS Bluetooth: no response on cu.TD-H9-4545 (worked before)
  1.0.87, macOS 26.7.1. One 7-byte request, no reply after 1 s. No TD-H8/TD-H9 transport change between 1.0.86 and 1.0.87; likely a Bluetooth link/pairing issue.
  Source: `email` mailbox UID 1306
- **#w-20261210-e989 bug | closed | normal:** TD-H9 GMRS selected as TD-H9: write stops with raw identity mismatch
  macOS 1.0.92 FTDI cable: radio answered TDH9...G (GMRS); plain TD-H9 selected. Read worked (no variant check); write refused before any page. Message now names the reported model.
  Source: `email` mailbox:UID 1389
- **#w-20261217-9ad5 bug | fix_committed | normal:** Airband channels set to AM receive FM: per-channel RX modulation byte not written
  Windows 1.0.94: OEM CPS RxModel = byte 15 & 3 (FM/AM); stock tdh8 shows 108-136 MHz as AM and writes narrow FM. Image: ch 49-50 have the AM bit, ch 51-59 written by NewChirp do not.
  Source: `email` mailbox:UID 1533
- **#w-20261218-e9e7 bug | released | normal:** Plain TD-H9 read as TD-H9-HAM: bare 'Unsupported model'
  Radio answered TDH9 ff ff ff 'N' (plain TD-H9, firmware ver 32) with TD-H9-HAM selected. User-side model choice; message now names the right model.
  Source: `mail` mailbox UID 1556
- **#w-20261220-f9c5 enhancement | open | normal:** TD-H9 settings: PF2 short/long, GNSS switch, APRS
  Source: `mail` mailbox UID 1600
- **#w-20261124-dfcb new_driver | hardware_tested | normal:** TD-H9 identity TDH9 is unsupported
  macOS 1.0.70 with TD-H8 G4 selected: PVOJH\x1c\x14 -> 06, 02 -> 'TDH9\xff\xff\xffN', then 'Unsupported model'. ODMaster 2.6.4 IndexFragment reads TD-H9 with H8ReadUtil (same as TD-H8/TD-H3); its per-model map comes from the public readProtocol service (not bundled). Next: fetch the TD-H9 read/write templates and compare with the G4 map.
  Source: `email INBOX:949` 

### TD-H9-GMRS

- **#w-20261221-f4a2 bug | awaiting_user | normal:** COM12: first handshake unanswered (cable/port)
  Source: `email` mailbox:UID 1617

### TD-H9-HAM

- **#w-20261226-224f bug | awaiting_user | normal:** Windows 1.0.102 COM3: 7-byte G4 handshake unanswered; BF-888 read fine on the same cable
  HW 1.0.2 FW 1.0.38 (FW 1.0.38 read fine before, UID 1210); same port read a BF-888 minutes earlier, so the cable works; radio silent to the PVOJH magic
  Source: `email` mailbox:UID 1741

## Trivox

### Trivox (RT-950 Pro rebrand)

- **#w-20261217-c552 new_driver | closed | normal:** List the Trivox as an RT-950 Pro alias once a read is confirmed
  Source: `email` Sent:1016

## TYT

### MD-UV380

- **#w-20261126-8502 bug | hardware_tested | normal:** USB DFU identity reply of 32 bytes stops the read
  macOS 1.0.73: 'USB DFU transfer returned 32 of 64 bytes' on the 0xA2 identity upload. dmrconfig requests 64 and accepts any length; model name is in the first 32 bytes. Identity now accepts a short reply; memory reads stay strict.
  Source: `email` INBOX:986
- **#w-20261128-e650 bug | released | high:** Write stops with libusb "Pipe error" (USB stall) before any erase
  macOS 1.0.77: two writes (23 channels, then 1 channel) failed with "Pipe error" ~6 s after the write started (channel preparation), before the erase changed anything; the following read matched the earlier image except the edit. Transport diverged from dmrconfig/QDMR: download/upload-idle treated as ready instead of aborted to dfuIDLE, no programming-mode re-entry before erase, 2 s timeouts, and any status stall after an erase was fatal (QDMR ignores those errors).
  Source: `email` mailbox:UID 1083
- **#w-20261128-82fa bug | released | high:** GMRS starter refused: 'Tuning step 2.50 not supported'; all 6.25/12.5 kHz channels refused
  macOS 1.0.79: writing the 22-channel GMRS Starter Library failed twice. The driver kept CHIRP's default step list, so the template's 2.5 kHz step and then every 6.25/12.5 kHz frequency failed validation. Later write: DFU interface not found (radio left DFU mode / re-enumerated).
  Source: `email` mailbox:UID 1105
- **#w-20261201-58ae bug | released | normal:** Write: 'TYT USB DFU interface (0483:df11) was not found' after the radio re-enumerated
  macOS 1.0.80: read on usb-dfu:2:21 worked; a write minutes later could not find the saved bus:address. Same owner as UIDs 1083/1105.
  Source: `email` mailbox:UID 1122
- **#w-20261223-6500 bug | fix_committed | high:** Windows: 'libusb 1.0 runtime was not found' (build shipped without libusb-1.0.dll)
  Windows 1.0.99 MD-UV380 read fails before USB access (UID 1658). bundle_windows_runtime.sh copied libusb-1.0.dll only if present; now it stops the build without it, and the Windows error names the missing DLL. Open question: Windows may also need a WinUSB driver bound to 0483:DF11 (TYT CPS installs the ST DFU driver)
  Source: `email` mailbox:UID-1658
- **#w-20261225-e22f bug | fix_committed | normal:** Windows 1.0.101 COM4 chosen: 'DFU interface (0483:df11) was not found'
  Same reporter as UID 1658; libusb now loads. Port COM4 means a serial K-plug cable; the MD-UV380 programs only over TYT's USB cable (STM32 DFU device). Not-found message now says so when a COM port was chosen.
  Source: `email` mailbox:UID 1722
- **#w-20261227-4cd1 bug | fix_committed | high:** OpenGD77 radio read as TYT firmware shows garbage
  The attached image holds the OpenGD77 marker at 0x1E000 and ASCII names. Detect it, name OpenGD77 and block writes.
  Source: `email` mailbox UID 1773
- **#36 maintenance | experimental | normal:** Current driver status
  Transport: ST DfuSe USB 0483:DF11 + libusb. Read: 3000 channels + zones. Write: Yes, offline-tested. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:60

### MD-UV390

- **#w-20270102-d620 bug | awaiting_user | normal:** Windows: USB DFU interface cannot be opened (WinUSB driver not bound)
  1.0.114 on Windows: libusb 'Operation not supported' opening 0483:DF11. Windows has another driver on the device. NewChirp needs WinUSB, and the message should say so.
  Source: `email` mailbox UID 1982

### TH-350

- **#w-20261122-ad5b bug | awaiting_user | normal:** Channel names shifted across channels: likely TH-350 US radio read as base TH-350
  Linux 1.0.68 read of 40 channels: frequencies correct, names start in one channel and continue in the next, some blank. Base TYT_TH-350 reads 5-byte names at 0x0A30; TYT_TH-350_US reads 8-byte names at 0x0930. Layouts are otherwise identical and match_model cannot tell them apart, so a US radio read as base gives exactly this. Reporter is in the US and used RT Systems. Ask them to read with TH-350 US and send the .img.
  Source: `email` INBOX:894 <42a19195-c6bb-739c-d71e-2dba89860053@newchirp.net>

### TH-350 US

- **#w-20261203-7767 bug | fix_committed | normal:** Channel 1 fails to load (00 00 RX tone); PTT-ID refuses callsign letters
  macOS 1.0.82 read of a TH-350 US: channel 1 (438.525, TX 123.0) has RX tone bytes 00 00, which stock th350.py decodes as 0.0 Hz -> '0.0 is not a valid ctone'. PTT-ID code is DTMF (0-9 A-D * #), so 'WH6FPR' is correctly refused
  Source: `email` mailbox:UID1225

### TH-8600

- **#w-20261222-074d new_driver | awaiting_user | normal:** TYT TH-8600 support (YouTube request)
  Requested in a YouTube comment on the intro video. Not in pinned CHIRP or CHIRP master; upstream beta th8600.py and factory images on chirpmyradio.com issue 4851 (latest v2025_01_05b)
  Source: `youtube` youtube:PwY4xQ17188

### TH-9800

- **#w-20261123-8b91 bug | awaiting_user | normal:** COM3 not available on first read (Windows 11)
  Brand-new radio, first connection, 1.0.69 on Windows 11: Windows could not open COM3 before any radio traffic. Likely the cable driver (TH-9800 cables are usually Prolific PL2303, refused by current Windows drivers) or a wrong/stale port. User-side; FAQ #cable-driver and #which-port.
  Source: `email:INBOX:934` <503cda7b-824d-8942-b8fe-f0aa878fc509@newchirp.net>
- **#w-20261126-f3d3 bug | awaiting_user | normal:** No response from radio (triage)
  macOS 1.0.73: no reply on usbserial-RTADM13B after a BF-F8HP read on another cable; cable and clone setup needed
  Source: `email` INBOX:1005
- **#w-20261201-f73b bug | awaiting_user | normal:** No response on COM12 with a handheld K-plug cable
  Windows 1.0.82: one 7-byte command, no reply; same COM12 cable the owner uses for a UV-K5, so it cannot reach the TH-9800's programming jack
  Source: `email` mailbox:UID 1189
- **#w-20261206-1b3e bug | fix_committed | normal:** Windows: read stops with 'Radio NAKed block' after several good 128-byte blocks (firmware V14x)
  1.0.87, COM6. Ident TH9800 V14x; blocks 0x0100-0x0500 read and ACKed, then the radio NAKed a later block (trace truncated at 21 entries). Stock CHIRP th9800 _download. Reporter wants to bulk-change WFM to FM.
  Source: `email` mailbox UID 1302
- **#w-20261206-d465 bug | closed | normal:** macOS: read attempted on a Bluetooth earbuds port (cu.soundcoreLiberty4Pro)
  1.0.87, macOS 27.2.1. No response on /dev/cu.soundcoreLiberty4Pro; setup (wrong port). Reporter says it worked before the update.
  Source: `email` mailbox UID 1303
- **#w-20261216-c6fd bug | fix_committed | high:** Write stops at block 0x2500: radio answered C1 (A with bit 7 set)
  Windows 1.0.94 COM10: 72 W blocks ACKed, then C1 at 0x2500. CHIRP upload stops on any non-A and sends no ENDW.
  Source: `email` mailbox:UID 1474
- **#65 maintenance | experimental | normal:** Current driver status
  Transport: TYT clone serial, 38400 8N1. Read: Reserved tone values no longer abort the read. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental compatibility override.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:89

### TH-UVF8D

- **#w-20261203-8962 bug | awaiting_user | normal:** COM5 not available / no response on Windows 8.1
  Windows 8.1, 1.0.82: earlier reads got no response to the 8-byte hello; later COM5 not available. Likely cable driver/port setup
  Source: `email` mailbox:UID1211
- **#w-20261217-89bf bug | fix_committed | normal:** Read: 'Ack failed' after PG and 32-byte identity
  macOS 1.0.94 cu.usbserial-1140: PROGRAM answered PG, identity 32 bytes, final A not acknowledged; tty port got 30 00. Attached image is a valid earlier TYT-F10 download. Likely connection; stock CHIRP same.
  Source: `email` mailbox:UID 1519

### TH9000_220

- **#w-20261220-750b bug | awaiting_user | normal:** 1.0.30: GMRS Starter Library channels rejected on the 220 MHz TH-9000 (wrong band / model choice)
  Source: `mail` mailbox UID 1590

## Unidentified

### boroad70 (BLT-12)

- **#w-20261211-aff0 bug | awaiting_user | normal:** Unidentified handheld: no reply to BF-T1, BF-888, H777, VV-898, BF-F8HP probes
  Windows 1.0.92 COM10 (one read on COM3): no byte back for any model. Owner calls it boroad70, FCC 'BLT-12'. Asked for label photo and full FCC ID.
  Source: `email` mailbox:UID 1404, 1406

## WLN

### KD-C1

- **#w-20261228-352d hardware_validation | hardware_tested | low:** KD-C1 confirmed working by an owner
  Owner tested the KD-C1 in 1.0.113 and says it works fine; read/write not described separately.
  Source: `email` mailbox:1867

## Wouxun

### KG-1000G

- **#w-20261201-5d19 bug | released | normal:** Settings write fails: 'Failed to load KeyC value 0: Value for 13 is out of range / 13 is not in list'
  macOS 1.0.80: radio stores Key C = 13 against CHIRP's 12-entry KEY_LIST; preserved value broke int(value) in set_settings, so the roger-beep change could not be written.
  Source: `email` mailbox:UID 1131

### KG-689

- **#93 new_driver | awaiting_user | normal:** Legacy KG-689E programming support
  Forum requester has a 2m KG-689 absent from CHIRP and NewChirp. Wouxun Download Center groups KG-689E and KG-699E under a 2010 programming package. Need exact label, cable/port details, and a saved OEM codeplug or radio image.
  Source: `forum` TOPIC:93

### KG-805G

- **#w-20261208-d92f bug | awaiting_user | normal:** Read: Failed to read full block (67!=68)
  Windows 1.0.90 COM7, upstream CHIRP wouxun.py: identify and transfer mode OK, then one block came a byte short. Speaker-line cable; volume/quiet channel advice as for the KG-UV9D Plus.
  Source: `mailbox:UID 1361` 

### KG-905G

- **#w-20261227-4930 new_driver | experimental | normal:** Original KG-905G support (not the Plus)
  YouTube viewer asked for the Wouxun KG-905G. Only the Plus was supported; the original uses an unrelated protocol, so it needs its own driver.
  Source: `youtube` youtube:comment-2026-12-27

### KG-905G Plus

- **#w-20261228-782b bug | awaiting_user | normal:** No answer on COM3 or COM4
  Windows 1.0.111: three 8-byte commands unanswered on both ports.
  Source: `email` mailbox:1826,1827
- **#49 maintenance | experimental | normal:** Current driver status
  Transport: Wouxun clone serial, 19200 8N1, DTR on, RTS on. Read: Yes, offline-tested. Write: Yes, offline-tested. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:73

### KG-935G

- **#w-20261210-4039 bug | fix_committed | normal:** Read stops with 'index out of range': page arrived 2 bytes short after 0.55 s
  Windows 1.0.91 COM3: after a 249-channel CSV write, two reads stopped near 0x0F00 with a 69/71-byte page; the bridge's 0.25 s read timeout cut off a radio pause. Image SHA-256 30bde5c45517cae75878ec2631cbc9685b1aa230032313070aebf7bf064422cc.
  Source: `email` mailbox:UID 1379

### KG-935G Plus

- **#w-20261214-8d70 bug | fix_committed | normal:** CSV power in watts ignored: new channels written Low, existing kept old power
  macOS 1.0.93. Bridge apply_json matched power only by exact level label (L/M/H); numeric watts never matched, so mem.power stayed as the slot had it and the KG-935G driver defaults None to Low. Now matches label, case-insensitive word/prefix, and watts to the nearest level (in dBm); an unknown value is listed as an adjusted channel with the radio's levels.
  Source: `email` mailbox:UID1471
- **#w-20261225-c1d4 bug | closed | normal:** Windows update download flagged as suspicious in Edge
  1.0.96 (UID 1714); reporter downloaded with Chrome instead (UID 1715). FAQ windows-smartscreen covers it.
  Source: `email` mailbox:UID 1714

### KG-945G

- **#w-20261225-0bee new_driver | awaiting_user | normal:** KG-945G not supported; read attempted as KG-935G Plus (no response)
  macOS 1.0.100. No CHIRP or NewChirp KG-945G driver. Asked them to confirm the model and share the Wouxun software version they use.
  Source: `email` mailbox:UID 1713

### KG-Q10G

- **#w-20261227-2fdc new_driver | hardware_tested | normal:** KG-Q10G support
  Owner offers to test. The KG-Q10H driver accepts the KG-Q10G identity but limits transmit to amateur bands. Ask for a read image first.
  Source: `email` mailbox UID 1749

### KG-Q10H

- **#50 maintenance | experimental | normal:** Current driver status
  Transport: Wouxun encrypted clone serial, 115200 8N1, DTR on, RTS on. Read: Yes, offline-tested. Write: Yes, offline-tested. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:74

### KG-UV8D

- **#w-20261213-3b97 bug | awaiting_user | normal:** CPS-written DCS words (0x40xx) decoded as CTCSS: read stops at '1649.4 is not a valid rtone'
  macOS 1.0.92: KG-UV8D Commander stores DCS as 0x4000|octal, 0x6000 inverted, CTCSS 0x8000|Hz*10, none 0. Stock model assumed 0x2800/0x8000/0xFFFF.
  Source: `email` mailbox:UID 1430
- **#48 maintenance | experimental | normal:** Current driver status
  Transport: Wouxun clone serial, 19200 8N1, 64-byte blocks. Read: Reserved DCS words no longer abort channel decode; raw bytes preserved. Write: Stock CHIRP driver, offline round-trip. Settings: Stock CHIRP settings. Ledger status: Experimental compatibility override.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:72

### KG-UV920P-A

- **#w-20261220-25e3 bug | awaiting_user | normal:** Windows 1.0.94 COM9: no response to first read command
  Source: `mail` mailbox UID 1592

### KG-UV9D Plus

- **#w-20261123-4b54 bug | closed | low:** No response until the volume was set to about halfway
  Owner found the radio only talks to the cable with volume around 50%. User-side cause; FAQ #wouxun-volume and a KG-UV9 'no response' hint added.
  Source: `email` INBOX:909

### KG-UV9GX Plus

- **#w-20261128-6456 bug | fix_committed | high:** Ident reply cut short: Wanted 75, got 27/26
  KG-UV9GX+ on Windows (1.0.79, COM3) fails every read at identification. CHIRP kguv9dplus waits 250 ms total for the 75-byte ident tail; the radio delivered 26-27 bytes. OEM KG-UV9D(Plus) CPS allows ReadInterval 388 ms, 100 ms/byte + 1000 ms, and sleeps 150 ms after the request.
  Source: `email` mailbox:UID 1100
- **#w-20261122-cac2 enhancement | released | low:** Owner could not find the KG-UV9GX Plus; it uses the KG-UV9GX profile
  Request to add the KG-UV9GX+ (cable, not Bluetooth). Already supported: CHIRP Wouxun_KG-UV9GX on desktop and the Web Programmer KG-UV9GX serial profile; the website catalog says 'KG-UV9GX Plus (use KG-UV9GX)'. The desktop picker search 'KG-UV9GX Plus' found nothing; a search hint now covers it.
  Source: `email` INBOX:896

### KG-UV9PX

- **#w-20261128-a7f2 enhancement | awaiting_user | normal:** Import CSV with columns Name, RX Freq., TX Freq., Offset, Shift Dir., Op. Mode, Tone Mode, CTCSS
  Windows 1.0.79: radio read OK (KG-UV9PX image attached); CSV from an unknown program rejected as not CHIRP format. Need the file and its source program to map values.
  Source: `email` mailbox:UID 1103

### KG-UVD1P / KG-UV2D

- **#47 maintenance | experimental | normal:** Current driver status
  Transport: CHIRP clone serial, 9600 8N1. Read: One-second block timeout. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental timing override.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:71

## Yaesu

### FT-1500M

- **#w-20261201-534d bug | awaiting_user | normal:** Clone read falls out of step after the first bytes; radio shows error
  Linux 1.0.84 /dev/ttyUSB0: ~80 of 3979 bytes trickle in, then 06 gets 00 after 15 s and the radio shows error. Asked for exact key timing, cable details and a CHIRP comparison.
  Source: `email` mailbox:UID 1171

### FT-1900R

- **#w-20261121-fd47 bug | awaiting_user | normal:** Read fails: 'Failed to read header' (macOS 1.0.61)
  macOS 13.7.8, NewChirp 1.0.61, FTDI cable /dev/cu.usbserial-AE9NJ8YH, Yaesu_FT-2900R_1900R driver. Two reads 14-23 s each ended with 'Failed to read header': the radio sent no clone header. That is the usual sign it was not put into clone mode or not told to send (hold MHz(PRI) at power-on, then press LOW(ACC) after clicking Read). Setup is suspected; not a confirmed driver defect.
  Source: `email triage 2026-11-21` INBOX:862

### FT-1D

- **#w-20261122-ddc6 bug | released | normal:** [BAND] pressed before the port is open: ID block lost, then 'No response from radio'
  Windows 1.0.66, two attempts: the only exchange is the ACK CHIRP writes after _safe_read, which it sends even when nothing arrived. Old CHIRP worked. NewChirp shows the prompt ('After clicking OK, press [BAND]') and only then starts the bridge, which loads all drivers before opening the port; the bridge's ready cue covered only [PTT]/[Send], so an immediate [BAND] press sends the image to a closed port and the radio waits for an ACK. Affects every 'After clicking OK, press [KEY]' Yaesu clone radio (FT-1D, VX-3/6/7/8, FT-817, FT-857, FT-7800, FT-8800, FT-90, FT-1802, FT-1500M, FT-70D, FTM-3200D, FTM-7250D, FT-450).
  Source: `email` INBOX:880 <1dccdb08-b5b6-c3ec-6e24-d7acc8d754c4@newchirp.net>

### FT-1D/2D/3D/5D clone family

- **#5 maintenance | experimental | normal:** Current driver status
  Transport: CHIRP Yaesu clone serial, 38400 8N1. Read: Completion-safe timeout; multi-bank mappings. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:29

### FT-2900R

- **#w-20261127-b76c bug | awaiting_user | normal:** Read stops after 'press MHz' with a header error
  Forum topic 56 post 218: FT-2900 read reaches the 'press SET MHz' step then fails with a header error. Stock ft2900 requires the 10-byte ID to equal one IDBLOCK; FT-2900E (41 02) and TX-modified (C7 01) radios send others, and CHIRP keeps the E class unregistered. Need the received header (in-app report) and the radio's label variant.
  Source: `forum` forum:topic/56#post-218

### FT-4XR

- **#w-20261201-50d3 bug | closed | normal:** Read: cable echoes PROGRAM, radio never answers
  Windows 1.0.81 COM13, Amazon cable: 7-byte echo only (normal for the two-wire FT-4 cable). Plug seating or a non-FT-4 cable suspected; asked for cable name and ADMS/CHIRP comparison.
  Source: `email` mailbox:UID 1170

### FT-50

- **#69 bug | hardware_tested | high:** Two-stop-bit transport and odd-split write
  The OEM ADMS-1E uses 9600 8N2. A 1.0.56 name-only write and restore committed correctly and preserved all other channels.
  Source: `email` INBOX:722
- **#6 maintenance | hardware_tested | normal:** Current driver status
  Transport: Yaesu clone serial, 9600 8N2. Read: Odd-split channels decode; reporter image verified. Write: Hardware-tested name write and restore; odd-split field write pending. Settings: Stock FT-50 settings. Ledger status: Experimental; partial hardware validation.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:30

### FT-60

- **#w-20261124-55e8 bug | awaiting_user | normal:** Read gets no response from radio (zero bytes) on Windows COM4
  Windows 11 (build 26200), 1.0.67, COM4: five reads 20-110 s each all end in RadioNoResponse; CHIRP ft60 _download received zero bytes every time, so the radio never sent its header. Points to clone mode not entered (F8 CLONE selected without pressing F/W), the cable, or the port rather than timing.
  Source: `email triage 2026-11-24` INBOX:962
- **#w-20261201-68e9 bug | released | normal:** Write gets only the cable echo; radio not in clone receive (--RX--)
  macOS 1.0.81: reads OK; four writes of a 246-channel RT-950 Pro CSV got only the echo of the 8-byte header. FT-60 needs [MONI] (--RX--) before each write; the error now says so.
  Source: `email` mailbox:UIDs 1176/1179

### FT-70D

- **#w-20261123-00d7 bug | fix_committed | normal:** Checksum Failed [0000-FEC9 (@FECA)] on read
  1.0.70 Windows COM4: first read got no response (BAND pressed early), the next read completed but failed the checksum. ADMS-10 1.0.1.0 REA: protocol is 10-byte AH51G ID, ACK, 65216 data + 1 checksum byte (sum of ID+data), identical to CHIRP's layout; ADMS validates the AH51G ID, CHIRP does not, so a stray byte ahead of the ID shifts the image and fails the checksum. Override flushes input, resyncs on AH51G, and explains the checksum failure.
  Source: `email` INBOX:937, INBOX:938 <c86ed89e-048b-0454-48f6-ce6ff79ee70f@newchirp.net>
- **#w-20261223-2f6c bug | fix_committed | normal:** Squelch type and tuning step tables wrong for FT-70D
  Owner report: tone modes and steps mismatched the radio. 12-entry TMODES with Cross/TSQL-R; STEPS from CHIRP master (8.33, 9 kHz); unknown raw values preserved.
  Source: `mailbox:UID 1657` 
- **#w-20261227-9b98 bug | fix_committed | high:** Write stops: a skipped channel in a bank gives "Channel N is empty and cannot be placed in a bank"
  Reproduced offline in scripts/chirp_bridge.py with the attached FT-70D and DM-32UV images: prepare_upload_channels skips an incompatible channel (FT-70D: Duplex off not supported; DM-32UV: airband not receive-only), then apply_mapping_payload stops the whole write on the empty slot and hides the reason. Fix: drop skipped locations from the bank payload and report the skip reason.
  Source: `email` mailbox UID 1757, 1763, 1774
- **#w-20261123-2df0 enhancement | fix_committed | normal:** Offer to shorten names longer than the radio allows
  VX-7 channels (8-char names) imported into an FT-70D (6-char) block writing until ~100 names are edited by hand. Added a 'Shorten N names to X' action on the attention banner with a preview, duplicate warning and one-step undo.
  Source: `email` INBOX:939

### FT-817ND

- **#w-20261226-a1f8 bug | fix_committed | normal:** FT-817ND instructions leave out Clone mode
  Reads work, but the instructions are incomplete: the radio needs Clone mode (both MODE keys at power-on, then [A]). Desktop showed the steps with raw &lt; and &gt;; the Web Programmer and Android showed none, and the web page waited only 4 s for [A] and read back automatically after a write, which needs Clone mode again.
  Source: `youtube` 

### FT-857/897

- **#w-20261205-1b93 bug | released | normal:** Non-US FT-897 read with the US model: 'No response' after the last block
  Windows 1.0.85 COM3, model Yaesu_FT-857_897_US: all blocks of the 7341-byte non-US image arrived, then the US-only 60 m block timed out. Stock CHIRP only explains a short last block, not silence.
  Source: `email` mailbox:UID 1268

### FT-991

- **#w-20261207-e642 bug | released | normal:** Live write stops at a receive-only (462.6625 MHz) or 60 m (5.3465 MHz) channel
  1.0.89 macOS: write stopped with 'Frequency 462.662500 is out of supported ranges 1.8-54MHz, 144-148MHz, 430-450MHz', then after a memory clear and full reset with 'Unable to find a supported tuning step for 5.346500'. The driver allowed only transmit bands and CHIRP's step check; one bad channel stopped the whole write.
  Source: `mailbox UIDs 1316, 1317, 1319` 
- **#w-20261210-c528 bug | awaiting_user | normal:** Writes report complete but owner sees nothing on the radio; tab reopen fails
  macOS 1.0.92: three 21-channel writes completed and verified; the next read returned them at memories 2-22. Tab reopen failed ('NoneType' object has no attribute 'timeout'); snapshot held CSVRadio's sample channel 0.
  Source: `email` mailbox:UID 1395
- **#w-20261205-0adf new_driver | experimental | normal:** FT-991 (non-A, CAT ID 0570) live CAT driver
  Subclass of the FT-991A driver with CAT ID 0570; same SPR/SPW transport and channel records per the CHIRP 2531 FT-991 capture. Offline-tested only.
  Source: `email` mailbox UID 1276, 1278

### FT-991A

- **#w-20261203-3f74 bug | released | normal:** Write fails: ID; answered with 4 garbled bytes (write session opened at 38400)
  Windows 1.0.82 COM9: read completed (auto-baud detected), write failed 'Incomplete FT-991A CAT response to ID;' with reply 00 fe 78 7e after 1.09 s. Bridge skips detection on writes, driver used BAUD_RATE 38400; radio's CAT rate differs
  Source: `email` mailbox:UID1219
- **#w-20261205-3a96 bug | released | normal:** macOS: ID; answered with garbled bytes at every CAT baud (RT Systems cable)
  macOS 1.0.85, /dev/cu.usbserial-006BE7F50: ID replies f8 80 f8 f8 80 / f8 / none / df ff at 38400/19200/9600/4800. Wrong port of the radio's dual USB port, CAT RTS, or CAT RATE suspected.
  Source: `email` mailbox:UID 1262
- **#w-20261208-362f bug | fix_committed | normal:** Read stops on a DATA-USB channel: mode not in CHIRP's list
  Windows 1.0.90 COM9: get_memory set Memory.mode to 'DATA-USB', which CHIRP rejects; any CW/RTTY/DATA/C4FM channel did the same.
  Source: `mailbox:UID 1355` 
- **#w-20261210-ad2b bug | awaiting_user | normal:** Write stops after 3-7 memories
  Same owner as UID 1355: a write of all memories stops after the third to seventh memory. No error text or trace yet; asked for the error report to see whether an SPR read, SPW ack or bitmap update times out.
  Source: `email` mailbox:UID 1377
- **#4 maintenance | experimental | normal:** Current driver status
  Transport: Yaesu CAT serial, 4800-38400 auto-baud. Read: 117 live memories. Write: Known channel fields, offline-tested. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:28

### FT5D

- **#w-20261230-b5b7 bug | fix_committed | normal:** Channel with squelch type 8: list index out of range
  Windows 1.0.114: one channel did not decode. The radio stores a 4-bit squelch type; the pinned CHIRP driver knows four values. FT2D and FT3D share the code.
  Source: `email` mailbox:1927

### FTM-150R/E/ASP

- **#2 maintenance | experimental | normal:** Current driver status
  Transport: CHIRP clone serial, 38400 8N1. Read: Yes. Write: Yes. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:26

### FTM-300DR

- **#w-20261122-1af9 bug | awaiting_user | normal:** First clone frame failed checksum after repeated read attempts
  Linux 1.0.68: reads started on ttyUSB2, ttyUSB3, then ttyUSB2 again; the last failed 'Block failed checksum' about 20 s in. Radio-initiated clone of 131-byte frames; a misaligned or stale first frame fails its checksum. The FTM-300 prompt ('press the DIAL knob') got no 'press now' cue.
  Source: `email` INBOX:899

### FTM-7250D

- **#92 bug | fix_committed | high:** Power controls disappear after CSV import and stale channels remain
  After a CSV library replacement, radio capabilities were discarded, hiding transmit power across every band. Full-image upload also relied on an incomplete cleared-location set, so removed channels could remain in the radio image.
  Source: `email` INBOX:746
- **#w-20261217-9fe8 enhancement | open | normal:** FM-broadcast station names and frequencies
  Source: `email` Sent:372
- **#1 maintenance | experimental | normal:** Current driver status
  Transport: CHIRP Yaesu clone serial, 38400 8N1. Read: Stock CHIRP driver. Write: Corrected Low/Mid/High encoding. Settings: Not exposed by stock driver. Ledger status: Experimental compatibility override.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:25

### FTX-1

- **#w-20261129-c92a bug | released | high:** Write fails: 'No response to FTX-1 CAT command MW...' (set commands are silent)
  macOS 1.0.79: read OK (1 memory); 96-channel write stopped at the first MW. Trace: ID answered 0840, AI0 silent, MW silent. Driver waited for answers to set-only commands; MW P3 also carried the repeater offset.
  Source: `email` mailbox:UID 1107
- **#w-20261206-80e3 bug | fix_committed | normal:** Write stops: radio refuses MW with frequency 0 when a CSV slot is empty (erase over CAT)
  1.0.87 Windows COM4, radio ID 0840. Read 62 ch, then wrote a 25-channel CSV: channels 1-4 written, channel 5 (empty in the CSV) sent MW00005000000000+000000410000; and the radio answered ?;. No documented CAT erase; upstream CHIRP ftx1.py erases by clearing in-use bits via USB block commands.
  Source: `email` mailbox UID 1308
- **#w-20261213-3e6e bug | investigating | normal:** Memory tones read back as 100.0: CN changes only the working state
  macOS 1.0.92: TSQL 88.5/100.0/192.8 written; after a power cycle mode, names, shifts OK but all tones 100.0 (radio display agrees). One-channel write failed the post-write check for the same reason.
  Source: `email` mailbox:UID 1440, 1441, 1442
- **#w-20261214-4118 bug | fix_committed | critical:** 1.0.93 AM tone step copied the VFO into memory 1; DATA-U read as FM
  macOS 1.0.93: radio on VFO 3.573 DATA-U; write of 102 channels sent MC0 00001, CT, CN, AM; AM stored the VFO into memory 1 (3.573, DATA-U, no tone); tone check stopped the write. Read mapped unknown mode codes (DATA-U etc.) to FM. Same code in Windows 1.0.93, Linux 1.0.95 and the Web Programmer.
  Source: `email` mailbox:UID 1459, 1461
- **#w-20261216-20e2 bug | fix_committed | high:** Windows 1.0.94: read stops at memory 53 with mode code '0'
  MR P6 '0' (CAT reference: '-', no mode) aborted the whole read. Now reads as Auto; unedited memory left as is; edited Auto channel skipped and reported. Web Programmer shows band's usual mode.
  Source: `email` mailbox:UID 1500
- **#w-20261217-e1b6 bug | fix_committed | normal:** 'Unknown file format' after a successful write with skipped channels
  Windows 1.0.94 COM8: 91- and 148-channel RepeaterBook writes completed and verified; post-write readImage of the CSV snapshot had no model and live_snapshot_radio could not build a port-less FTX-1.
  Source: `email` mailbox:UID 1529
- **#w-20261229-b7f3 bug | fix_committed | high:** CAT detection gives up on '?;' at the correct baud rate
  Windows 1.0.114, COM3: ID; at 38400 answered ?; in 0.01 s, all other rates silent. The 115200 probe leaves garbage in the radio's command buffer, so the first ID; at the right rate is refused and detection moves on without a retry. Reproduced on a simulated radio at 38400 and 9600.
  Source: `email` mailbox:1900
- **#3 maintenance | experimental | normal:** Current driver status
  Transport: Yaesu CAT serial, 4800-115200 auto-baud. Read: 999 live memories. Write: Yes, offline-tested. Settings: Hidden. Ledger status: Experimental.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:27

### VX-170

- **#w-20261122-28ff bug | released | normal:** Read of a 193-channel codeplug from another tool fails to decode: list index out of range
  Linux 1.0.68: clone download completed and saved /tmp/newchirp-5h4w6vr4.img, then channel decoding failed with IndexError. FT-7800-family get_memory indexes TONES (6-bit field, 50 tones), DTCS_CODES (7-bit, 104), TMODES (3-bit, 5), DUPLEX (3-bit, 5) and power levels (2-bit, 3) without bounds checks; a value written by the other tool probably overflows one. The image was not attached (reports cannot carry files) and /tmp may be cleared on reboot. Need the .img to identify the field.
  Source: `email` INBOX:893 <1d1f2c4e-65b8-b971-2ae4-7cb3b6ce4c66@newchirp.net>

### VX-3

- **#w-20261207-9f6f bug | released | normal:** Write stops: 'Channel 53 can be in only one banks'
  1.0.89 macOS, write of a saved image (615 channels, banks changed). The image read from the radio has 27 channels in a band bank and a favourites bank (TRIAD); CHIRP's VX3BankModel is single-bank, so the bridge refused the radio's own layout. Image SHA-256 6e5d9c4a8aacfbbc9e0ef600344754af164d716a270ad5a94274507f8629e570.
  Source: `mailbox UID 1321` 

### VX-5

- **#w-20261203-1734 bug | awaiting_user | normal:** (22, 'Invalid argument') on macOS write and settings read
  macOS 26.7.3, 1.0.82, /dev/cu.usbserial-1130 and tty.: every write and settings read fails with errno 22; first write ran 7 h (04:07-11:28) before failing. Likely USB-serial driver/cable; needs cable chip and a read attempt.
  Source: `email` mailbox:UID1216
- **#w-20261217-4181 bug | fix_committed | normal:** Read never starts: key pressed before NewChirp opens the port leaves the radio waiting for an ACK
  Windows 1.0.94 COM1, upstream CHIRP next-20261211 reads the same radio. Serial settings identical; NewChirp opens COM1 ~5 s after the click. Upstream ACKs once and closes, radio stays stuck. Clone-in now drains/ACKs and re-cues.
  Source: `email` mailbox:UID 1477,1517

### VX-6

- **#w-20261213-b07c bug | awaiting_user | normal:** Read on /dev/cu.S66 (a Bluetooth device), no response
  macOS 1.0.92: port cu.S66 selected instead of the cable's usbserial port.
  Source: `email` mailbox:UID 1438
- **#66 maintenance | experimental | normal:** Current driver status
  Transport: Yaesu clone serial, 19200 8N1. Read: Unprogrammable stored slots are treated as empty. Write: Stock CHIRP driver. Settings: Stock CHIRP driver. Ledger status: Experimental compatibility override.
  Source: `docs/DRIVER_STATUS.md` docs/DRIVER_STATUS.md:90

### VX-8R

- **#w-20261227-cf93 bug | awaiting_user | normal:** Clone read stops with no response on Windows
  Windows 10, NewChirp 1.0.104: read stops about 40 s in. The trace shows only one 06 byte sent and 06 received. Not analysed yet.
  Source: `email` mailbox UID 1770

## Zastone

### D500

- **#w-20261224-f8b1 new_driver | hardware_tested | normal:** Zastone D500 support (KT-5000 identification refused)
  UID 1679: D500 answered the KT-5000 magic; CHIRP needs WP9114. Zastone D500 CPS V1 = QYT KT5500 rebuild accepting any ident ending 0x55. Read-only ZastoneD500 (Metis subclass) + Web Programmer profile.
  Source: `email` INBOX:1679
