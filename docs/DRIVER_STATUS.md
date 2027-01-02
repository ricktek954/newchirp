# NewChirp driver status

This is the authoritative local ledger for radios whose support is maintained
by NewChirp rather than upstream CHIRP. Update it whenever a driver is added,
changes transport, gains or loses write support, or completes hardware testing.
For bugs, commits, evidence, email follow-ups, and dated work history by
manufacturer/model, use the driver ledger (`database/driver_work/`, queried
through `scripts/driver_work.py`) as described in
`database/README.md`. The generated readable timeline is `docs/DRIVER_WORK.md`.

Last updated: 2026-12-27

## Status definitions

| Status | Meaning |
| --- | --- |
| Experimental | Code exists and has offline tests, but no complete physical-radio validation |
| Hardware-tested | A complete operation was performed on the named model and the result was recorded |
| Released | The supporting NewChirp build has been published |
| Blocked | Work cannot continue without a specific external dependency |

## Driver inventory

| Radio | Driver | Transport | Read | Write | Settings | Status |
| --- | --- | --- | --- | --- | --- | --- |
| Yaesu FTM-7250D | `drivers/newchirp_ftm7250.py` | CHIRP Yaesu clone serial, 38400 8N1 | Stock CHIRP driver | Corrected Low/Mid/High encoding | Not exposed by stock driver | Experimental compatibility override |
| Yaesu FTM-150R/E/ASP | `drivers/newchirp_ftm150.py` | CHIRP clone serial, 38400 8N1 | Yes | Yes | Hidden | Experimental |
| Yaesu FTX-1 | `drivers/newchirp_yaesu_ftx1.py` | Yaesu CAT serial, 4800-115200 auto-baud | 999 live memories | Yes, offline-tested | Hidden | Experimental |
| Yaesu FT-991 | `drivers/newchirp_yaesu_ft991a.py` | Yaesu CAT serial, 4800-38400 auto-baud, ID 0570 | 117 live memories | Known channel fields, offline-tested | Hidden | Experimental |
| Yaesu FT-991A | `drivers/newchirp_yaesu_ft991a.py` | Yaesu CAT serial, 4800-38400 auto-baud | 117 live memories | Known channel fields, offline-tested | Hidden | Experimental |
| Yaesu VX-170 / VX-177 | `drivers/newchirp_yaesu_vx170.py` | Stock CHIRP Yaesu clone serial (FT-7800 family) | Split-tone squelch modes decoded as Cross | Stock path; split modes encoded to raw 5-7, offline-tested | Not exposed by stock driver | Experimental compatibility override |
| Retevis RT22 | `drivers/newchirp_retevis_rt22.py` | Stock CHIRP clone serial, 9600 | Any complete 8-byte ID accepted for the plain RT22, as Retevis's software does | Stock CHIRP driver | Stock CHIRP driver | Experimental compatibility override |
| Retevis H777D (FRS) / H777D PMR | `drivers/newchirp_retevis_h777d.py` | UV-5R-style serial, 9600 8N1 with DTR/RTS, magic `50 BB FF 20 12 07 25` (Retevis CPS 0509) | 16 channels: tones, power, scan, BCL, PTT-ID, scramble, hop, 12-character names, 6.25 kHz steps; read hardware-confirmed (UID 1721) | The CPS frame list only (channel, settings and name rows, then `11 00`/`18 00` FF); offline-tested | Hidden (preserved) | Experimental; read hardware-confirmed; the first write stopped at row 2 (UID 1918), fixed offline, retest pending |
| Retevis RA87 | `drivers/newchirp_retevis_ra87.py` | Stock CHIRP clone serial, 9600, echoing cable | Download identifies by model byte 0x1F05 = A5 (OEM CPS rule) instead of two fixed 8-byte fingerprints | Stock CHIRP driver (already checks 0x1F05) | Stock CHIRP driver | Experimental compatibility override |
| Baofeng UV-5R Mini | `drivers/newchirp_uv5r_mini.py`, `drivers/newchirp_uv5rm_plus.py` | Stock CHIRP UV-17Pro-family serial | CPS handshake (skip non-ACK bytes, resend up to five times); short `F` replies and unanswered or shifted blocks requested again up to five times (OEM CPS rules) | Stock CHIRP driver | Stock CHIRP driver | Experimental compatibility override |
| Baofeng UV-5R family (`uv5r.py` radios with the settings block: UV-5R, BF-F8HP, UV-82, UV-5RX3 and others) | `drivers/newchirp_uv5r_aux_first.py` | Stock CHIRP UV-5R serial | Download reads the settings block 0x1EC0-0x1FFF right after the firmware-version read, then channels 0x0000-0x17FF; same blocks, block sizes and image layout as stock (a radio on the 50 BB FF 20 12 07 25 handshake refused the jump back to 0x1EC0 after the channels, INBOX:985; the UV-5RX CPS never makes that jump) | Stock CHIRP driver | Stock CHIRP driver | Experimental compatibility override; offline-tested, not hardware-confirmed |
| Baofeng UV-3R | `drivers/newchirp_uv3r_compat.py` | Stock CHIRP serial | Stock | Stock | Stock | Compatibility fix: after ten failed handshakes the real error is reported (stock raised a Python "cannot access local variable 'e'" error) |
| Baofeng 5RX, UV-S9X3, BF-A58S and other `BaofengCommonHT` radios | `drivers/newchirp_baofeng_common_power.py` | Stock CHIRP serial | 5RX/UV-S9X3: power read from byte 14 bit 0 (set = Low), as the official Baofeng UV-5RX CPS 20231124 does (ZIP SHA-256 `4848128a68dcb0d2ddfa54c65ad43591718d8e9e3b62112691ff6cd60926590a`); other radios: an unrecognised value shows as High instead of failing the read (stock crashed logging a nonexistent `_mem.power`); a corrupt tone word (CTCSS not in the standard list, or a DCS index past the table, e.g. 5RX rxtone `0xFF30`) shows as no tone instead of failing the read | 5RX/UV-S9X3 write Low as 1 and High as 0 like the CPS (stock wrote Low as 2, which the CPS reads as High); a channel whose power or tones are not edited keeps its raw power and tone words | Stock CHIRP driver | Experimental compatibility override; CPS-derived, not hardware-confirmed |
| QYT KT-8900D (and OTGSTUFF OTG Radio V1 alias) | `drivers/newchirp_qyt_kt8900d_power.py` | Stock CHIRP btech serial | Newer three-level radios store Low power as 2; stock offered only High/Low and failed each such channel with "list index out of range" (2026-12-16 report, mailbox UID 1524, MCU VC8192). When any used channel holds 2 the levels are High (0) / Mid (1) / Low (2), the DB25-G encoding and CHIRP issue #9960; otherwise stock High (0) / Low (1). An unknown raw 3 shows as High | Stock path with the chosen list; a channel whose power is not edited keeps its raw value | Stock CHIRP driver | Experimental compatibility override; not hardware-confirmed. Known limitations: a three-level radio with no Low channel still shows Mid as "Low" (stock behaviour); VFO A-D power settings still offer High/Low only |
| TYT TH-UVF8D | `drivers/newchirp_tyt_uvf8d_ack.py` | Stock CHIRP serial, 9600 | Stock handshake (02 "PROGRAM" -> "PG", 02 -> 32-byte identity, "A" -> "A"); "Ack failed" now names the byte received (or no reply) and the start of the identity, and flags an identity that does not start "TYT-F10" (2026-12-16 report, mailbox UID 1519) | Stock CHIRP driver | Stock CHIRP driver | Diagnostic-only compatibility override; the exchange is unchanged |
| Ailunce HD2 (V3 firmware) | `drivers/newchirp_ailunce_hd2.py` | Retevis RDTP frames (CRC-16/ARC) over the USB programming cable, 115200 8N1 | Channels, zones, DMR contact/RX group/radio ID/scan list names, offline-tested | Disabled | Information only (model, firmware, zone layout) | Experimental read-only |
| AnyTone AT-D168UV | `drivers/newchirp_anytone_d168uv.py` | AnyTone D578UV/D878UV serial protocol over STM32 USB serial, 115200 8N1 | Conventional channels and zones; physical read matched CPS v1.07 (8 channels) | Controlled: existing channel records only, CPS write frame recovered statically, offline-tested | Hidden | Experimental; write awaiting owner test |
| AnyTone AT-D878UVII Plus | `drivers/newchirp_anytone_d878uvii.py` | AnyTone D578UV/D878UV serial protocol, 115200 8N1 | Conventional channels and zones, offline-tested | Disabled | Hidden | Experimental read-only |
| Quansheng UV-K5 with IJV firmware VN3.x | `drivers/newchirp_uvk5_ijv.py` | Stock UV-K5 serial (0x0514 hello, 0x051B read), 38400 8N1 | 200 channels from IJV's own CHIRP module layout, offline-tested and decoded from an owner's V-N3.60 read; refuses VX3/VS3 and other firmware | Disabled | Hidden | Experimental read-only |
| QYT KT-780 Plus VHF / UHF | `drivers/newchirp_qyt_kt780plus.py` | BTECH/QYT family serial from the QYT CPS: 9600 8N1, handshake 55 20 18 04 08 FF DC 02 (VHF) / 55 20 17 05 19 FF DC 02 (UHF), 50-byte ident, `06 53 AH AL 40` reads of 0x0000-0x3FFF | btech GMRS-50X1 channel layout (16-byte BCD records, names at 0x1000, High/Mid/Low), offline-tested only | Disabled | Hidden | Experimental read-only; layout unconfirmed |
| Quansheng UV-K10 Pro | `drivers/newchirp_quansheng_uvk10pro.py` | Quansheng CPS 0.57 (.NET): 38400 8N1, XOR-masked `AB CD`/`DC BA` frames with CRC-16/X-25, connect 700/701, reads 707/708 of up to 128 bytes, writes 709/710 (128-byte data field), reboot 1501 | 999 x 64-byte channels at 0x0000 and in-use table at 0x11000; reads checked on two radios (UIDs 1212, 1401); CPS .dat backups open as images | Channels and the in-use table only, as the CPS's WriteChannel(); write read back identically after a power cycle (UID 1660) | Hidden | Supported; core read/write hardware-confirmed 2026-12-22. Limitations: radio settings, scan lists, VFOs and APRS are not edited; F4HWN v8 firmware not supported |
| Quansheng UV-K5 (V1) with Robzyl RO-KO 512K firmware | `drivers/newchirp_uvk5_roko512k.py` | Stock UV-K5 serial (0x0514 hello, 0x051B read), 38400 8N1 | 999 channels from the firmware layout, offline-tested; refuses other firmware and 8 KB EEPROMs | Disabled | Hidden | Experimental read-only |
| Yaesu FT-1D/2D/3D/5D clone family | `drivers/newchirp_yaesu_clone.py` | CHIRP Yaesu clone serial, 38400 8N1 | Completion-safe timeout; multi-bank mappings | Stock CHIRP driver | Stock CHIRP driver | Experimental |
| Yaesu FT2D/FT3D/FT5D squelch types | `drivers/newchirp_ft5d_compat.py` | Stock CHIRP | Channels with a squelch type CHIRP cannot show now read, as no tone; offline-tested | The stored type is kept unless the tone mode is changed; offline-tested | Stock CHIRP driver | Experimental |
| Yaesu FT-50 | Pinned CHIRP `ft50.py` with `drivers/newchirp_ft50_compat.py` | Yaesu clone serial, 9600 8N2 | Odd-split channels decode; reporter image verified | Hardware-tested name write and restore; channel clear fixed in both flag tables; odd-split channel write (all hardware-confirmed 2026-11-19) | Stock FT-50 settings | Supported; read and write hardware-confirmed 2026-11-19 |
| Radtel RT-950 | `drivers/newchirp_rt950.py` | RT-950 CPS 1.3.0 clone serial, 115200 8N1 + RTS/DTR, no flow control | 960 channels + CPS map (249 blocks incl. APRS); read owner-confirmed (INBOX:423) | CPS 1.3.0 write path + channel read-back; model `BT-9000` only; physical write unconfirmed | Hidden | Experimental; write awaiting owner write/read-back test |
| Radtel RT-950 Pro | `drivers/newchirp_rt950pro.py` | USB: RT-950 Pro CPS 1.3.3 clone serial, 115200 8N1 + RTS/DTR; Bluetooth: experimental raw FFE1 stream | 990 channels + full CPS map (272 blocks); USB old-map read hardware-confirmed; Bluetooth read unvalidated | USB: CPS write path, owner write confirmed; Bluetooth: refused | Hidden | Experimental; stock-firmware Bluetooth read pending hardware validation; Bluetooth write not implemented |
| Radioddity TRIVOX | `drivers/newchirp_rt950pro.py` (`RadioddityTrivoxRadio`) | RT-950 Pro CPS 1.3.3 transport (TRIVOX CPS 1.3.3 is the same build), 115200 8N1 + RTS/DTR | 990 channels + Pro map (272 blocks); owner read with the RT-950 Pro profile (mailbox UIDs 1644/1645) | Pro CPS write path + channel read-back; channel write hardware-confirmed after a power cycle (mailbox UID 1903) | Hidden | Supported; core read/write hardware-confirmed 2026-12-29. Limitations: Bluetooth read-only and untested; bands 18-64, 64-136 (RX), 136-580, 760-1000 MHz from the TRIVOX manual |
| Radtel RT-880G | `drivers/newchirp_radtel_rt880g.py` | Stock CHIRP clone serial, 115200 8N1; write ACK wait from RT-880 CPS V1.10 | Stock CHIRP driver | Stock block order and bytes; waits up to 10 s per block ACK, never resends | Stock CHIRP driver | Experimental compatibility override |
| Radtel RT-1000 Pro | `drivers/newchirp_radtel_rt1000pro.py` | Iradio clone serial (RT-880G family), 115200 8N1 + DTR, connect `34 52 05 10 9B` (Radtel CPS V1.09/V1.06) | 187 CPS blocks; 1024 channels (tones, mode, power, skip, RX/TX, TOT, tail tone, busy lock, scrambler, 16-character names) and 250 zones as banks; offline-tested | Disabled (CPS write sequence implemented and tested offline: settings merged with the radio's password and bytes 960-1023) | Hidden (preserved) | Experimental, read-only; no hardware validation |
| Radtel RT-860 | `drivers/newchirp_rt860.py` | iRadio/Iradio clone serial, 115200 8N1 + DTR | 1,024 channels + 256 zones, offline-tested | Disabled | Hidden | Experimental |
| Radtel RT-950 Pro, Bajeton BJ-9000 with nicFW950 | `drivers/newchirp_nicfw950.py` | nicFW serial, 38400 → 460800 8N1 | Yes | Changed blocks | Global settings and group names | Hardware-tested on one 6.00.16c unit; other versions/aliases experimental |
| Radtel RT-950 Pro with Ferrite | `drivers/newchirp_ferrite.py` | Ferrite link protocol 1, COBS frames, 115200 8N1 | Yes (channels, zones) | Changed channels through the radio's own checks | Not exposed | Experimental; offline-tested only |
| Retevis RT97L GMRS | `drivers/newchirp_rt97l.py` | Stock USB serial, 9600 8N1 + DTR/RTS; "PHOGR" request, `P3` identity, 8 x 32-byte reads (GMRS CPS 2025-04-21) | Yes, 16 channels | Yes: OEM sequence, 16 x 16-byte records 0x00-0xFF, no retries, password kept from radio | Hidden (preserved) | Supported; core read/write hardware-confirmed 2026-12-19 (owner, mailbox UID 1562). Known limitations: repeater menu settings not editable |
| Retevis RT97L | `drivers/newchirp_rt97l.py` | Same transport (Custom CPS 2025-06-13); Custom settings layout | Yes, 16 channels; hardware pending | Disabled | Hidden (preserved) | Experimental |
| Kenwood TS-2000 | `drivers/newchirp_ts2000.py` | Kenwood live CAT serial, 9600 8N1 + RTS | Yes | Yes, longer write timeout | Standard | Hardware read verified; write retest pending |
| Kenwood TH-D75 | `drivers/newchirp_thd75.py` | Kenwood clone CAT serial, 9600-57,600 baud | Yes, echo-tolerant | Stock CHIRP driver | Stock CHIRP driver | Experimental |
| Kenwood TK-3401D | `drivers/newchirp_kenwood_tk3401d.py` | KPG-171D clone serial, 9600 then 19200 baud | Yes, provisional record scan | Disabled | Hidden | Experimental |
| Kenwood TK-350 | `drivers/newchirp_kenwood_kpg23.py` | KPG-23D clone serial, 4800 8N2, DTR on and RTS only while sending (BIOS INT 14h), 6-byte identity, 28 × 128-byte blocks from 0xF000, no exit command (KPG-23D 1.01 QEMU trace 2026-11-26) | Yes; owner's TK-350 reads 120 channels, 116 matching his UK 70 cm plan exactly (2026-11-26) | Experimental: traced KPG-23D write; since 2026-12-17 add/delete channels (Basic 32 / Full 160), QT/DQT tones, Scan Del, from KPG-23D-saved files (not yet on a radio); owner's 1.0.76 writes completed on the radio (2026-11-27), 5 kHz channel encoding fixed after, awaiting a read-back of the fix | Hidden | Experimental |
| Kenwood TK-359 | `drivers/newchirp_kenwood_kpg23.py` | KPG-32D clone serial, 9600 8N2, BIOS INT 14h lines, `PROGRAM`, 8-byte identity checked like the CPS, `S`/`X` blocks at 0x03AC00+offset with sum8 and NAK retry, `Z` + one fill byte for uniform blocks, `E` exit (KPG-32D 1.00 QEMU trace 2026-11-26) | Owner's TK-359s read on hardware (two radios, 20-22 channels, names and frequencies match; TX flags 0x00 and 0x80 both transmit, UIDs 1162/1163); write not yet confirmed on hardware | Experimental (changed blocks only; since 2026-12-17 rename, TX off, QT/DQT, add/delete channels and the 0x050C/0x050D in-use range, from KPG-32D-saved files, not yet on a radio) | Hidden | Experimental; first owner write pending |
| Kenwood TK-863G | `drivers/newchirp_kenwood_tk863g.py` | KPG-76D clone serial, 9600 8N2 with OEM baud fallback | 128 channels + full 32 KiB image, offline-tested | Disabled | Hidden | Experimental read-only |
| Quansheng TK11 / TK11(8) | Pinned CHIRP `tk11.py` with `drivers/newchirp_tk11_upload.py` | Quansheng framed serial, 38400 8N1 | Stock CHIRP decode; owner read on firmware 5.00.18 | Upload opens its own session like the CPS, checks each block, reboots | Stock CHIRP policy | Stock driver with NewChirp upload fix; write not yet confirmed |
| Zastone D500 | `drivers/newchirp_qyt_kt780plus.py` (`ZastoneD500`, a Metis subclass) | Zastone D500 CPS V1 (QYT KT5500 rebuild): KT-5000 magic, 9600 8N1, any 50-byte identification ending 0x55 | 200 channels, KT-5000 color-mobile layout; owner's reads matched a photo of the CPS (2026-12-28) | Channels, 0x0000-0x30FF, the Metis write; `WP4214` required in the image and the identification; offline-tested | Hidden | Supported; core read/write hardware-confirmed 2026-12-28. Settings hidden; Mid power unconfirmed; V2 all-band model not covered |
| Moonraker Metis | `drivers/newchirp_qyt_kt780plus.py` | QYT/btech mobile serial, 9600 8N1, KT-5000 handshake; KT5500 CPS write sequence | 200 channels via QYT KT-5000 layout; owner read matched the radio | Channels only, 0x0000-0x30FF in CPS 16-byte blocks, each with the leading 06 as CHIRP's KT-5000 upload (an owner's Metis answered 05 to the CPS's bare first block, UID 1583; 05 then 06 accepted), offline-tested | Hidden | Experimental (first hardware write stopped at block 0x0000; fix awaiting retest) |
| Quansheng UV-K5 family | `drivers/newchirp_uvk5.py` | UV-K5 framed serial, 38400 8N1 | Yes, firmware-ID retry | Stock CHIRP policy | Stock CHIRP policy | Experimental |
| Quansheng UV-K5 with F4HWN firmware v4.x (also the UV-K1 / UV-K5 V3 v4.3.x port) | `drivers/newchirp_uvk5_f4hwn4.py` | Stock UV-K5 serial (0x0514 hello, 0x051B read, 0x051D write), 38400 8N1 | 200 channels + 14 VFOs from F4HWN's own 4.x CHIRP module layout, offline-tested; two owners' F4HWN v4.3 reads decode cleanly | `0x0000-0x1CFF` only (never calibration or `0x1FF2` F4HWN settings), offline-tested | Hidden | Experimental; not hardware-confirmed |
| Quansheng UV-K1 / UV-K5 V3 (F4HWN 6.3) | `drivers/newchirp_uvk5.py` | UV-K5 framed serial, 38400 8N1 | 1,024 channels + 14 VFOs, offline-tested | Program/configuration region only, offline-tested | Hidden | Experimental |
| KSUN UV-K60 rebrand | `drivers/newchirp_uvk5.py` | UV-K5 framed serial, 38400 8N1 | Stock UV-K5-family profile | Stock UV-K5-family policy | Stock UV-K5-family policy | Experimental |
| Icom IC-V3500 | `drivers/newchirp_icom_icv3500.py` | Icom clone frames, model `32510001` (shared with the IC-2300H), 9600 8N1 | 6304 bytes: 200 channels, scan edges, call channel; offline-tested | Whole image after identity and layout checks, offline-tested | Basic, display, keys, scan, DTMF, bank names; offline-tested | Experimental; no physical radio yet |
| KSUN UV125D | `drivers/newchirp_ksun_uv125d.py` | UV-17 family serial with `PROGRUV` identity, 57,600 8N1 | Up to 1000 channels, mapped 4 KiB pages, fewer when the radio lacks its last pages; offline-tested | Every mapped page except tuning data, offline-tested | Basic, display, keys, zone names; offline-tested | Experimental; no physical radio yet |
| KSUN UV-K60 Plus | `drivers/newchirp_uvk60plus.py` | MH-580 clone serial, 38400 8N1 | Sparse `0x2A00` image, 199 channels | Full-image MH-580 write, offline-tested only | Hidden | Experimental; write not yet hardware-tested |
| Connect Systems CS750 | `drivers/newchirp_cs750.py` | NewChirp raw SCSI/RAP; CPS `.rdb` import | Yes, untested hardware; Windows opens read-only | Disabled | Hidden | Experimental |
| Baofeng DM-32UV (WaveX 1.7/1.8 firmware) | `drivers/newchirp_dm32_wavex.py` | WaveX PC link: `AB CD` frames with 8-bit sum, 115200 8N1, CRC-32 per sector | 4000 channels (FM, AM, SSB, DMR, P25, NXDN, dPMR, YSF, D-STAR, M17) + 128 zones, offline-tested; refuses other WaveX versions | Changed channel sectors only, zone list last, checked by CRC-32; receive lists kept; offline-tested | Hidden | Experimental; no physical radio yet |
| Baofeng DM-32UV (OpenDMR firmware) | `drivers/newchirp_dm32_opendmr.py` | OpenDMR cable protocol: `R`/`X`/`D` requests, 115200 8N1, CRC-32 per sector | 1024 channels (FM, AM, SSB, DMR, P25, NXDN, YSF, D-STAR, M17, TETRA receive) + 68 zones; contact and TG list names shown; offline-tested | Changed channel and zone bytes only, checked by CRC-32, radio restarted at the end; offline-tested | Hidden (contacts read only) | Experimental; no physical radio yet |
| Baofeng UV-32 (WaveX 9 firmware) | `drivers/newchirp_uv32_wavex.py` | WaveX cable link: FF knock, `5A A5` frames with CRC-16/XMODEM, 115200 8N1 | Channel list (1000) + built-in list fallback + zone names, offline-tested; accepts WaveX 9.0, 9.2, 9.3 and 9.4 only | Channel list `0x1F0000` and zone names `0x1F8000` only, head last, offline-tested | Zone names | Experimental |
| Baofeng UV-5R Mini (Open UV-5R Mini firmware) | `drivers/newchirp_uv5r_mini_open.py` | Stock UV-5R Mini serial (`PROGRAMCOLORPROU`, `CO 7` scramble), 115200 8N1; requires the `M` reply `5RMINI  +L`, an answered read before `SEND!` and no WaveX | 999 channels, VFO, settings and DTMF (stock layout) + 24 MMZ1 zones, hardware-confirmed | Same blocks plus the zone sector 0xC000-0xCFFF (written whole, last), hardware-confirmed | Zone names and multi-zone membership | Supported; core read/write hardware-confirmed 2026-12-24 (16-character names and firmware-only settings not edited) |
| Baofeng UV-5R Mini (WaveX firmware) | `drivers/newchirp_uv5r_mini_wavex.py` | Stock UV-5R Mini serial for channels, VFO, settings and DTMF; WaveX `X` commands (CRC-16/XMODEM) for zones, 115200 8N1; requires the `WXM2` info reply | 999 channels, VFO, settings, DTMF + 24 MMZ1 zones, tested against WaveX 1.0.7's compiled cable code | Same blocks, then the zone table through its checked, journaled commit, only when changed; read back | Zone names and multi-zone membership | Experimental; no physical radio yet |
| Baofeng GM-32 | `drivers/newchirp_gm32.py` | UV-32 clone serial, 115200 8N1 | Yes | Yes | Yes, including bank names | Experimental |
| Baofeng DM-32UV | `drivers/newchirp_dm32uv.py` | CHIRP DM-32UV serial protocol, 115200 8N1 + DTR/RTS | Stock CHIRP driver; receive-only airband accepted | Stock CHIRP driver | Stock CHIRP driver | Experimental |
| Baofeng BF-V12D | `drivers/newchirp_baofeng_bfv12d.py` | CPS-derived P3107 clone serial, 9600 8N1 | Original-firmware sequence traced; hardware pending | Stock image/upload path | Stock channel decoder | Experimental |
| Baofeng K67 Pro | `drivers/newchirp_baofeng_k67pro.py` | Shared K6/K63 CPS serial, 115200 8N1 + DTR/RTS | 1,000 channels + sparse full image, offline-tested | Channel table only (`0x0000-0x7CFF`), offline-tested | Hidden | Experimental |
| Baofeng 5RH Pro / UV-5RH Pro / UV-5RH Plus / UV-5RM Plus v2 / UV-5RM Pro | `drivers/newchirp_baofeng_5rh_pro.py` | UV-5RH v2 encrypted clone serial, 115200 then 19200 8N1; XORed (V1.17) then plain (v1.12) `PROGRAM` sync | 640 channels + 10 zones | Full image | Basic settings and zone names | UV-5RM Pro: Supported; core read/write hardware-confirmed 2026-11-27. UV-5RM Plus v2: Supported; core read/write hardware-confirmed 2026-12-28 on a UV-5RM Plus GPS (Known limitations: Mid power, settings and zone writes not yet confirmed by an owner). Others: Experimental |
| Baofeng UV-5RM Plus | Pinned CHIRP `baofeng_uv17Pro.py` with `drivers/newchirp_uv5rm_plus.py` | UV-17-family serial, 115200 8N1 + DTR/RTS | OEM-style handshake retry; stock channel decode | Stock CHIRP driver | Stock CHIRP driver | Experimental compatibility override |
| Baofeng UV-5RH | Pinned CHIRP `baofeng_uv17Pro.py` with `drivers/newchirp_uv5rm_plus.py` | UV-17-family serial, 115200 8N1 + DTR/RTS | OEM-style handshake retry; stock channel decode | Stock CHIRP driver | Stock CHIRP driver | Experimental compatibility override |
| Baofeng UV-17ProGPS | Pinned CHIRP `baofeng_uv17Pro.py` with `drivers/newchirp_uv17progps_compat.py` | UV-17-family serial, 115200 8N1 | Malformed CTCSS values no longer abort channel decode | Stock CHIRP driver | Stock CHIRP driver | Experimental compatibility override |
| Baofeng UV-25 Plus | Pinned CHIRP `baofeng_uv17Pro.py` with `drivers/newchirp_baofeng_uv25plus.py` | UV-17Pro GPS serial (`PROGRAMCOLORPROU`), 115200 8N1 | CPS-derived profile, offline fixture round-trip | Stock UV-17Pro GPS policy | Stock UV-17Pro GPS policy | Experimental; hardware validation pending |
| Baofeng AR-152 Pro (Abbree AR-152 Pro) | Pinned CHIRP `baofeng_uv17Pro.py` with `drivers/newchirp_baofeng_ar152pro.py` | UV-17Pro GPS serial (`PROGRAMCOLORPROU`), 115200 8N1; `M` -> 5-byte `AR152` | CPS-derived profile, offline fake-serial read | Disabled until a read is confirmed | Stock UV-17Pro GPS policy | Experimental; read-only; hardware validation pending |
| Baofeng UV-29 Pro | Pinned CHIRP `baofeng_uv17Pro.py` with `drivers/newchirp_baofeng_uv29pro.py` | UV-17-family serial through the UV-28 Plus profile, 115200 8N1 | UV-28 Plus profile, offline fixture round-trip | Stock UV-28 Plus policy | Stock UV-28 Plus policy | Experimental vendor alias; hardware validation pending |
| Baofeng UV-5G Mini | Pinned CHIRP `baofeng_uv17Pro.py` with `drivers/newchirp_uv5g_mini.py` | UV-17-family serial, 115200 8N1 | Fixed GMRS frequencies; channels 15-22 retain stored duplex | Stock CHIRP driver | Stock CHIRP driver | Experimental compatibility override |
| Baofeng GM-21 | Pinned CHIRP `baofeng_uv17Pro.py` with `drivers/newchirp_baofeng_gm21.py` | UV-17-family serial; GM-5RH and UV-17Pro GPS handshakes | Stock CHIRP driver | Stock CHIRP driver | Stock CHIRP driver | Experimental compatibility override |
| AnyTone 5888UV | `drivers/newchirp_anytone.py` | Stock AnyTone clone serial | Stock CHIRP driver | Stock CHIRP driver | Stock CHIRP driver | Experimental compatibility override |
| AnyTone 778UV family (778UV, 778UV VOX, RT95, Micron UV, DBR2500, YCM04vus and VOX models) | `drivers/newchirp_anytone778uv_compat.py` | Stock AnyTone 778UV clone serial | Stock CHIRP driver | Stock CHIRP driver | Stock CHIRP driver | Experimental compatibility override |
| BTECH UV-PRO | `drivers/newchirp_btech_uvpro_compat.py` | Stock GAIA over Bluetooth SPP | Stock CHIRP driver | Stock CHIRP driver | Stock CHIRP write path, allowed on firmware 0.9.3 and 0.9.6 with read-back verification; channels shown 1-30 like the BTECH app (radio index N - 1) | Experimental compatibility override |
| AnyTone AT-D578UVIII Plus | `drivers/newchirp_anytone_d578uviii.py` | D578UV CPS serial, 115200 8N1 | 4000 channels + zones | Yes, offline-tested | Hidden | Experimental |
| TYT MD-UV380 | `drivers/newchirp_tyt_mduv380.py` | ST DfuSe USB 0483:DF11 + libusb | 3000 channels + zones | Yes, offline-tested | Hidden | Experimental |
| Abbree AR-8118 (alias Hiroyasu IC-980Pro) | `drivers/newchirp_abbree_ar8118.py` | USB HID raw reports, product `ASER-471` (`scripts/newchirp_usb_hid.py`) | 240 channels, radio settings page | Channel write from static CPS analysis, hardware-confirmed | Hidden | Supported; core read/write hardware-confirmed 2026-12-23 (settings page not confirmed on a radio; IC-980Pro not confirmed) |
| Hiroyasu CQ-7373 | `drivers/newchirp_hiroyasu_cq7373.py` | USB-C, USB device 0483:5770 opened by the CPS like a serial port (inferred USB CDC virtual serial port); 32-byte block read/write, no checksum | 1000 channels; settings kept as read | Whole-image write from static CPS analysis, offline-tested | Hidden | Experimental; not tried on a radio |
| Baofeng UV-9G | Pinned CHIRP `baofeng_wp970i.py` with `drivers/newchirp_uv9g.py` | CHIRP WP970I clone serial, 9600 8N1 | Stock CHIRP driver | Stock CHIRP driver | Invalid service calibration values are read-only and preserved | Experimental compatibility override |
| Baofeng UV-9R, UV-9R Pro (BF-A58, Rugged RH5X) | `drivers/newchirp_uv9r.py` | CHIRP WP970I clone serial, 9600 8N1 | Stock CHIRP driver | Stock; when the first block gets no answer, a new session with the OEM CPS channel write (channels and names only, offline-tested). UV-9R also retries a missing ACK | Stock CHIRP driver; not written to V2 radios | Experimental; a UV-9R Pro V2 write stopped at block 0x0010 (UIDs 1935, 1996), write order changed offline, retest pending |
| TIDRADIO TD-H3 family | `drivers/newchirp_tdh3.py` | OEM-verified TD-H3 clone serial, 38400 8N1 | Invalid brightness normalized; five-attempt identity probe | Stock CHIRP driver | Stock CHIRP driver | Experimental compatibility override |
| TIDRADIO TD-H8 fourth-generation | `drivers/newchirp_tdh8_serial.py` | ODMaster-verified TD-H8 G4 clone serial, 38,400 8N1 | Normal, HAM, and GMRS G4 identities; 151-channel physical read | Official 170-page map, offline-tested | Stock CHIRP driver | Experimental |
| TIDRADIO TD-H9 (Normal, HAM, GMRS) | `drivers/newchirp_tdh8_serial.py` | TD-H8 G4 clone serial, 38,400 8N1 (TIDRADIO templates identical apart from the identity) | Full `0x1FEF` image, G4 channel decode; per-channel RX modulation (AM/FM) from byte 15 bits 0-1 as the OEM CPS does | Official 170-page G4 map; AM writes the RX modulation bits on any band | Stock CHIRP TD-H8 settings | TD-H9-GMRS: Supported; core read/write hardware-confirmed 2026-12-12 (settings untested). Normal and HAM: Experimental |
| Radioddity GA-510 V2 | `drivers/newchirp_ga510_v2.py` | OEM CPS v1.00.36, 57,600 8N1, DTR/RTS | Dynamic five-block `0x5000` image, offline-tested | Mapped 64-byte blocks, offline-tested | Stock V2 decoder | Experimental |
| Radioddity DB25-G | `drivers/newchirp_db25g.py` | OEM DB25-G CPS clone serial, 9600 8N1, no DTR/RTS | CPS retry handshake; block framing | 16-byte blocks through 0x30FF; hardware pending | Stock decoder cross-check | Experimental |
| Radioddity DB35-G | `drivers/newchirp_db35g.py` | OEM clone serial, 115200 8N1 | 80 channels + settings | Disabled pending hardware validation | Basic radio settings | Experimental |
| Radioddity X1 Pro GMRS | `drivers/newchirp_x1pro.py` | OEM X1 Pro CPS serial, 115200 8N1, no DTR/RTS | Settings + 30 channel pages, offline-tested | Settings + all 30 channel pages, offline-tested | Full exposed settings page | Experimental |
| Radioddity GS-5B 1.XX | `drivers/newchirp_gs5b.py` | OEM GS-5B Pro CPS v1.1.3 serial, 115200 8N1, DTR/RTS on | 512 channels, offline-tested | All mapped pages, offline-tested | Preserved, hidden | Experimental |
| Midland MXT295 | `drivers/newchirp_mxt295.py` | CHIRP clone serial, 115200 8N1 | Yes, designed | Yes, hardware-tested | Radio & Modes | Hardware-tested |
| Wouxun KG-UV9D Plus / 9PX / 9GX / 9K / 9G Pro | Pinned CHIRP `kguv9dplus.py` with NewChirp bridge timing | CHIRP KG-UV9D Plus clone serial, 19200 8N1 | Two-second read timeout (OEM CPS timing) | Stock CHIRP driver | Stock CHIRP driver | Experimental timing override |
| Wouxun KG-UVD1P / KG-UV2D | Pinned CHIRP `wouxun.py` with NewChirp bridge timing | CHIRP clone serial, 9600 8N1 | One-second block timeout | Stock CHIRP driver | Stock CHIRP driver | Experimental timing override |
| TYT TH-350 / TH-350 US | Pinned CHIRP `th350.py` with `drivers/newchirp_th350_compat.py` | UV-B5-family serial, 9600 8N1 | A tone stored as 00 00 reads as no tone instead of failing the channel (mailbox UID 1225); Web Programmer `tyt-th-350` and new `tyt-th-350-us` profiles now use the TH-350 BCD tone and flag layout and transport | Stock CHIRP driver | Stock CHIRP settings | Experimental compatibility override; offline-tested |
| Pxton PX-999S | Pinned CHIRP `radtel_t18.BFT20FRSRadio` listed as an alias by `drivers/newchirp_bft20frs_alias_compat.py` | BF-T20FRS serial (PROGRAM, fingerprint `P3107 F7 00 00`) | Same 22 channels and settings as the BF-T20FRS; the radio's R1-R8 GMRS repeater channels are not decoded. CHIRP's separate `999S (use Baofeng MP31)` entry is another variant and stays listed. Web Programmer `pxton-px-999s` matches the BF-T20FRS profile | Stock CHIRP driver | Stock CHIRP settings | Experimental. Owner read OK and changed settings stayed in the radio (mailbox UIDs 1155, 1203, 1238); a channel write read back after a power cycle is not yet confirmed |
| Wouxun KG-UV8D | Pinned CHIRP `kguv8d.py` with `drivers/newchirp_kg_uv8d_compat.py` | Wouxun clone serial, 19200 8N1, 64-byte blocks | Reserved DCS words no longer abort channel decode; raw bytes preserved | Stock CHIRP driver, offline round-trip | Stock CHIRP settings | Experimental compatibility override |
| Wouxun KG-689E / KG-699E | `drivers/newchirp_wouxun_kg689e.py` | Wouxun KG669V clone serial, 9600 8N1, DTR on (OEM CPS) | 128 channels + names, CPS block plan, replay-tested | CPS write spans with radio-limit check, replay-tested | Preserved, not decoded | Experimental; no hardware |
| Wouxun KG-905G | `drivers/newchirp_kg905g_original.py` | Wouxun challenge/rolling-key serial, 9600 8N1, DTR on, RTS on | Yes, offline-tested | Yes, offline-tested | Hidden | Experimental |
| Wouxun KG-905G Plus | `drivers/newchirp_kg905g.py` | Wouxun clone serial, 19200 8N1, DTR on, RTS on | Yes, offline-tested | Yes, offline-tested | Hidden | Experimental |
| Wouxun KG-Q10H | `drivers/newchirp_kgq10h.py` | Wouxun encrypted clone serial, 115200 8N1, DTR on, RTS on | Yes, offline-tested | Yes, offline-tested | System settings and keys, offline-tested | Experimental |
| Wouxun KG-Q10G | `drivers/newchirp_kgq10h.py` (`KGQ10GRadio`) | Same as the KG-Q10H | 999 channels, hardware-confirmed | Nine CPS ranges; GMRS transmit only; channel write hardware-confirmed after a power cycle | System settings and keys, offline-tested | Supported; core read/write hardware-confirmed 2026-12-28 (Web Programmer). Limitations: settings and keys not tried on a radio; the desktop driver has not itself been used on one |
| Icom IC-F50V / IC-F60V | `drivers/newchirp_icom_f50v_capture.py` | Icom clone serial, 9600, model ID learned from the radio | Channel names and RX/TX from the image's section directory; tones and options not shown | Never | None | Experimental; read-only; one owner capture (Web Programmer) |
| Icom IC-F50V / IC-F60V (capture) | `drivers/newchirp_icom_f50v_capture.py` | Icom clone serial, 9600, model ID learned from the radio | Raw memory capture only, no channels decoded | Never | None | Experimental capture tool |
| Icom IC-9700 | `drivers/newchirp_icom9700.py` | Icom CI-V serial, auto-baud from 4800 to 115200 | Stock CHIRP driver | Stock CHIRP driver | Stock CHIRP driver | Experimental |
| Kenwood TK-280 / TK-380 / TK-780 / TK-880 | Pinned CHIRP `tk280.py` with `drivers/newchirp_tk280_mapping_compat.py` | Kenwood KPG-49D clone serial | Stock CHIRP driver | Refused with a clear message when the channel table at 0x0300 is not valid | Stock CHIRP driver | Compatibility override; offline-tested |
| Icom CI-V live radios (IC-910, IC-7410, IC-7300, IC-7610, IC-9700 and others) | Pinned CHIRP `icomciv.py` with `drivers/newchirp_icomciv_tone_compat.py`, `drivers/newchirp_icomciv_template_compat.py` and `drivers/newchirp_icomciv_skip_compat.py` | Icom CI-V serial | Unset CTCSS tones read as 88.5 Hz instead of stopping the read | Writes no longer stop when the template memory (IC-7410: 99) is empty, or when a channel is marked Skip on a radio with no scan-skip field (IC-7300 `KeyError: 'skip'`) | Stock CHIRP driver | Compatibility override; offline-tested |
| Icom IC-91/92AD | Pinned CHIRP `ic9x.py` with `drivers/newchirp_ic9x_compat.py` | Icom IC-9x serial, 4800 baud wake-up then 38400 | Bands A and B; simulator-tested. Every read failed before 2026-12-28 | Channels; simulator-tested | None | Compatibility override; simulator-tested; awaiting an owner. Bank names and call-sign lists not checked |
| Icom IC-7200 | `drivers/newchirp_icom_ic7200.py` | Icom CI-V serial, 19200 8N1 | Corrected memory grammar | Stock CHIRP driver | Stock CHIRP driver | Experimental compatibility override |
| Icom IC-7100 | `drivers/newchirp_icom_ic7100.py` | Icom CI-V serial, auto-baud | DV is mode 0x17 (manual p.20-11); memory replies of any length up to FD (90-121 bytes); reserved mode bytes read-only | DV and short records edited in place (call signs, DSQL, TX block kept); unknown modes blocked before I/O; CI-V NG reported | Stock IC-7100 settings | Experimental compatibility override |
| Icom IC-705 | `drivers/newchirp_icom_ic7110.py` | Icom CI-V over USB (Serial Port A), address A4h | One of 100 groups or the Call channels per read; split, Tone/TSQL/DTCS, DTCS polarity, filter, data mode, Select, D-STAR call signs and squelch | Changed channels only; needs the radio's OK reply and a matching read-back; cross-tone channels are never rewritten | None | Experimental; simulator-tested only, no physical radio yet |
| Icom IC-7110 | `drivers/newchirp_icom_ic7110.py` | Icom CI-V over USB (port A) or [REMOTE], address BAh, auto-baud | One of 100 groups or the Call channels per read; split, cross tones, DTCS polarity, filter, data mode, Select, D-STAR call signs and squelch | Changed channels only; needs the radio's OK reply and a matching read-back | None | Experimental; simulator-tested only, no physical radio yet |
| Icom IC-E90 / IC-T90A | `drivers/newchirp_icx90.py` | NewChirp ICF clone transport, 9600 8N1 | Four identity attempts; checksum-validated contiguous full image; invisible-slot guard | NewChirp clone-in boundary, 362 32-byte blocks, required `E6 00` | Stock ICX90 decoder | Experimental |
| Icom IC-746PRO | `drivers/newchirp_icom_ic746pro.py` | Icom CI-V serial, 9600 8N1 | Stock IC-746 family logic | Stock IC-746 family logic | Stock IC-746 family logic | Experimental model profile |
| Icom ID-50 | `drivers/newchirp_icom_id50_id52.py` | Icom `IcomCloneFormat3` serial, 9600 8N1 | Yes, physical image verified | Disabled | Hidden | Experimental |
| Icom ID-52 | `drivers/newchirp_icom_id50_id52.py` | Icom `IcomCloneFormat3` serial, 9600 8N1 | Yes, transport verified | Disabled | Hidden | Experimental |
| Icom ID-5200 | `drivers/newchirp_icom_id5200.py` | Icom `IcomCloneFormat3` clone over USB, 9600 8N1, raw frames, 32-bit addresses, high-bit transform | 1000 memories + 4 call channels, groups as read-only banks; CS-5200 1.02 map, offline-tested | Disabled | Hidden | Experimental read-only |
| Icom IC-41S | `drivers/newchirp_ic41s.py` | Legacy Icom clone serial, 9600 8N1 | Yes, hardware-confirmed (matches CS-41S) | Experimental, enabled 2026-12-17: CS-41S normal-speed clone-in (E8 preamble, E3, 0x0100-0x197F, FB every 8 records, E5 with frame count); a 1.0.114 write reached the radio but hid simplex channel names (UID 1934), fixed offline | Hidden | Experimental |
| Kenwood TM-D710P / TM-D710GP | `drivers/newchirp_tmd710.py` | CHIRP TM-D710/TM-D710G clone serial | Hardware-read via rear PC port on one TM-D710A | Hardware write succeeded with 8-character names | Stock driver | Identity compatibility; read-back pending |
| Kenwood TM-V71A/E (clone mode) | `drivers/newchirp_tmv71.py` | MCP-2A clone serial, 8N1 RTS/CTS, probed baud, `0M PROGRAM` + 256-byte `R` blocks to 0x7EFF | Yes, replay-tested | Disabled | Body settings, Sky Command removed | Experimental read-only |
| Alinco DR-735 (T/E/R/J) | Pinned CHIRP `alinco_dr735t.py` with `drivers/newchirp_alinco_dr735.py` | DR-735 Memory Editor serial, 38400 8N1, echoed `AL~` lines on the rear LEFT speaker jack | 1000 common + 414 extended channels, VFO/settings/DTMF blocks kept; replay-tested | 1000 common channels with per-model band check; extended channels read-only | Not exposed yet | Experimental; hardware pending |
| Kenwood TM-D710/V71/TH-D72/TH-D74 (live mode) | `drivers/newchirp_kenwood_live_cache.py` | CHIRP Kenwood live CAT | Stock driver | Fresh-connection write and erase fixed | Stock driver | Write fix offline-tested |
| Kenwood TK-270G | `drivers/newchirp_kenwood_tk270g.py` (`NewChirpTK270G`) | Kenwood Series 60G clone serial, 9600 8E1 | NewChirp decode with raw-preserving invalid-index normalization | NewChirp write path with bank-state validation, bank-count block upload and transient checksum retry; offline-tested | Stock driver | Experimental |
| Motorola MOTOTRBO R7 | `lib/services/mototrbo_cps2_xml.dart` | CPS 2.0 Zone XML import | Conventional channels | Disabled | Import-only extras | Experimental |
| Retevis MA1 | Pinned CHIRP `th9800.py` | TYT clone serial, 38400 8N1 | Stock CHIRP driver | Stock CHIRP driver | Stock CHIRP driver | Experimental |
| Retevis MA1 model A9305B | `drivers/newchirp_retevis_ma1_a9305b.py` | TYT addressed blocks, 9600 then 57600 8N1 | 1,000 channels | Yes, offline-tested | Hidden | Experimental |
| Retevis RA89 | `drivers/newchirp_ra89.py` | OEM addressed blocks, 57,600 8N1, DTR/RTS on | 200 channels + core settings | Yes, hardware-confirmed | Core settings and startup text | Supported; core read/write hardware-confirmed 2026-12-27. Settings writes, cross tones and the V1.08 programming code are not yet confirmed |
| Retevis RA89R | `drivers/newchirp_ra89r.py` | OEM encoded frames with LRC, 57,600 8N1, DTR/RTS on, 512-byte blocks | 200 channels | Yes, offline-tested; whole 0x2F80 image like the CPS | None yet | Experimental |
| Retevis NR40 | `drivers/newchirp_retevis_nr40.py` | RDTP frames (CHIRP HA1G family) from RetevisCps Client V1.3.8, 115200 8N1, CRC-16/ARC; handshake with blank model + empty read password, 17 region reads, exit type 0x6F | 128 channels (analog FM/NFM with CTCSS/DCS; DMR shown with color code, slot, contact, RX group as read-only extras), offline-tested only | Disabled | Hidden | Experimental read-only |
| TYT TH-9800 | Pinned CHIRP `th9800.py` with `drivers/newchirp_th9800_compat.py` | TYT clone serial, 38400 8N1 | Reserved tone values no longer abort the read; handshake and block ACK paced and retried as TYT's CPS does | Stock CHIRP block format, CPS retry policy | Stock CHIRP driver (handshake retried) | Experimental compatibility override |
| TYT TH-8600 | `drivers/newchirp_tyt_th8600.py` | TYT CPS Ver1.0 session, 9600 8N1, DTR/RTS on, ASCII-hex 32-byte blocks | 200 channels (16-char names) + basic settings, power-on text, band table read-only; offline and community-image tested | CPS ranges only (0x0000-0x167F, 0x1940-0x229F), CPS checksum; offline-tested | Basic settings | Experimental |
| Icom ID-4100 / ID-5100 | Pinned CHIRP `id5100.py` with `drivers/newchirp_icom_id5100_tone_compat.py` | Icom clone serial | DTCS(T), pocket-beep TSQL/DTCS and undefined tone values no longer abort the read | Stock CHIRP driver | Stock CHIRP driver | Experimental compatibility override |
| Yaesu FT-70D | Pinned CHIRP `ft70.py` with `drivers/newchirp_ft70_compat.py` | Yaesu clone serial, 38400 8N1 | Read resyncs on the `AH51G` ID block; checksum failures explain recovery; all 12 squelch types and every stored tuning step decode, unrepresented values kept on write | Stock CHIRP driver | Stock CHIRP driver | Experimental compatibility override |
| Yaesu VX-6 | Pinned CHIRP `vx6.py` with `drivers/newchirp_vx6_compat.py` | Yaesu clone serial, 19200 8N1 | Unprogrammable stored slots are treated as empty | Stock CHIRP driver | Stock CHIRP driver | Experimental compatibility override |
| Binqi BQ-889 analog | `drivers/newchirp_bq889_probe.py` | USB/AT probe, baud auto-detect | Read-only transport probe; no channel decoder | Disabled | Hidden | Experimental probe |

## Radio details

### Baofeng 5RH Pro v2 family

- Maintained driver: `drivers/newchirp_baofeng_5rh_pro.py`
- Protocol notes: `docs/BAOFENG_5RH_PRO_PROTOCOL.md`
- Official CPS: `Baofeng_UV-5RM_Plus_GPS_CPS_V1.17.zip`, SHA-256
  `12dbcbce64381d03e1922e481ddc7455da04755244efa5090bcdd372528318cb`
- Extracted CPS executable SHA-256:
  `0a455577b791204c42f538b04e23bfd83fef4d509f8826d753a5379d92981300`
- Driver SHA-256:
  `a327f00d16181e78bc29a9f42d4ce2e3a87f3d58cedfca171e8da8be35cc192f`
- Transport: 115200 then 19200 baud, 8N1, DTR and RTS asserted
- Implemented: `A` announce, seeded `PROGRAM` handshake,
  `INFORMATION` model stage, read/write direction, twelve encrypted
  4,100-byte image blocks, 640 channels, ten zones, basic settings, and
  the separate boot-image write path
- Read/write policy: full-image read and write; existing channels preserve
  firmware fields without established semantics
- Evidence: official CPS V1.17 CIL/PDB analysis plus public CHIRP PR 1625
  hardware testing on firmware `v2_0_09`
- NewChirp hardware validation: full read confirmed on a physical UV-5RM
  Plus v2 (Linux, NewChirp 1.0.61, 2026-11-19) after the radio was
  power-cycled; it first answered with a stray byte following failed
  attempts with the older UV-5RM Plus profile. Writes are not yet
  hardware-tested.
- Zones (2026-11-19 CPS V1.17 trace): zone channel IDs are big-endian
  `zone * 64 + slot` (`Frm_ZoneChn` line 583, `DataProtocol.ZoneConvert`),
  exactly what `_rebuild_zones()` writes. The device feature byte `0x73`
  bit 2 is `EnZone`; with it clear the CPS offers only zone 1, so the driver
  now exposes only zone 1 then. A reporter saw zone 2/3 edits appear in
  zone 1 after a write (mailbox INBOX:807); an offline bridge replay puts a
  zone 2 edit at channel 65 correctly, so the radio's image and what it
  shows are needed to find the cause. The desktop app still discards edits
  when switching zones before a write.
- Zone comments (2026-12-06, mailbox UID 1290, ledger `w-20261206-f9ed`):
  comments live in the image metadata, keyed by channel number, and zone
  channels were stored by their zone-local number, so a comment on channel
  n showed on channel n of every zone. Zone sub-devices now key comments by
  the radio's own number (`zone * 64 + n`); the bridge gives any other
  driver's zones separate keys. Offline tests only.
- UV-5RM Pro (2026-11-26, ledger `w-20261125-2905`): the seller's CPS
  "5RH Pro v1.12" sends `PROGRAM` in plain text before the seed; the radio
  answers the V1.17 XORed form with `N`. The driver falls back to the plain
  sync, and a "UV-5RM Pro" entry was added. Web Programmer profiles for the
  whole family (5RH Pro, UV-5RH Pro, UV-5RH Plus, UV-5RM Pro) were added the
  same day with the same read/write policy and zone rebuild.
- UV-5RM Pro: Supported; core read/write hardware-confirmed 2026-11-27.
  The owner read the radio in the Web Programmer (19200-first announce and
  stray-byte-tolerant sync ACK), edited and wrote one channel, and found the
  change on the radio and in a fresh read (mailbox UID 1080); the Windows
  desktop build 1.0.77 also connects. The desktop experimental prompt is
  removed for this model only. Known limitations: no desktop write yet
  confirmed on this model; zone edits and the settings page untested on it.
  The other family models stay experimental.
- Short read blocks (2026-12-01, mailbox UID 1166): a 5RH Pro GPS on
  Windows 1.0.80 returned 4,086 of 4,100 bytes for block 6 after six good
  blocks. The CPS fails on a short block (4 s, no retry); NewChirp now asks
  for a short read block up to two more times after flushing
  input. Writes never retry. Offline-tested only.
- Next milestone: the 2026-11-06 UV-5RH Pro reporter completes a read,
  compares channels with the radio, edits one unused channel, uploads it,
  reads it back, and verifies it on the radio.
- 2026-12-28: Middle power added for the whole family (stored value 1, from
  the CPS V1.17 code, which hides it). Before this, NewChirp showed a Middle
  channel as Low and saved it as Low when edited. Not tried on a radio.
- 2026-12-08 (mailbox UIDs 1254, 1334, 1352): three 5RH Pro owners got
  `0xE0` to the 115200 announce, `A` at 19200, then `N` to both sync forms,
  exactly as the UV-5RM Pro did before it announced at 19200 first. When
  the answering rate follows a stray byte and both syncs are refused, the
  handshake now pauses 1 s and repeats both sync forms announcing only at
  that rate, and keeps that rate for the rest of the run. The final error
  points to the UV-5RM Pro model (same layout, 19200 first). Web
  Programmer matched. Offline-tested; driver SHA-256
  `cec5e958837ccce002ad14f450d48bfde53f71ecd6e6f784edf70ad8fe2e4c4f`.
- 2026-12-09 (mailbox UID 1370): the UID 1352 owner found the radio
  refuses programming mode while its display is dark (power save) and
  programs fine once any key lights it. The refusal error now says to press
  a key so the display lights, then retry at once, before the power-cycle
  and UV-5RM Pro advice; the Web Programmer error and the
  `radio-did-not-respond` FAQ entry match. Whether the radio can be woken
  over the cable is not known. Driver SHA-256
  `40f181099ea31a0fdfc4f2e2fa8bdacb4d8d82311bfa2d0363fbc463746aa72f`.

### Baofeng UV-5R Mini with Open UV-5R Mini firmware

- Maintained driver: `drivers/newchirp_uv5r_mini_open.py`
  (`Baofeng_UV-5R_Mini_Open_FW`), shown as "Baofeng UV-5R Mini (Open FW)".
  Protocol: `docs/BAOFENG_UV5R_MINI_OPEN_PROTOCOL.md`. Web Programmer
  profile `baofeng-uv-5r-mini-open-fw` (same ranges and identity check).
- Source: Open UV-5R Mini (github.com/MegaTheLEGEND/Open-UV5R-Mini, MIT
  with Commons Clause) release v1.0.26 (2026-12-17, built at `9637753`):
  `src/app/program.c`, `src/store/zones.{h,c}`, `src/store/channels.{h,c}`,
  `tests/chirp_host.py`. Static reading only; no firmware was downloaded.
- Transport: the stock UV-5R Mini protocol at 115200 8N1. CHIRP's
  `UV5RMini` handshake, encryption and channel format are used unchanged.
- Implemented: everything the stock UV-5R Mini profile edits, plus the 24
  firmware zones (MMZ1 v1: names of 12 characters, a channel may be in
  several zones) as banks.
- Read/write policy: refuses any radio whose `M` reply does not start
  with `5RMINI  +L`, that does not answer a read before `SEND!`, or that
  answers WaveX's info command, so the zone sector is never written to a
  radio on Baofeng's firmware. Versions up to 1.0.116 checked only the
  `M` text, which a stock NRF V0.27 radio also sends, so they accept a
  stock radio (`w-20270101-32a0`). The fix refused that stock radio
  2027-01-01. Reads 0x0000-0x803F,
  0x9000-0x903F, 0xA000-0xA1BF and 0xC000-0xCFFF; writes the same blocks
  in order, the zone sector last and whole. The zone table is rebuilt
  only after a zone edit. Every read and write ends with `E`, so the
  firmware flushes at once and the next operation can start right away;
  an unanswered hello waits 3.5 s for a previous session to end and
  retries once. No experimental prompt (graduated 2026-12-24).
- Known limitations: 16-character channel names (`CHANNEL_NAMES16`
  builds) and any firmware-only settings are not edited.
- Driver SHA-256: `50227319ce1d614f96bb67b30734784df87cf125cb97783da4d116f2379b5bb8`
  (the 2027-01-01 checks have not run on a radio with Open UV-5R Mini)
- Evidence: offline emulation of `program.c` with an independent
  CRC-16/XMODEM (`test/uv5r_mini_open_driver_test.py`) and Web Programmer
  tests (`scripts/test-web-programmer.mjs`).
- Hardware validation: 2026-12-24, maintainer's UV-5R Mini on Open UV-5R
  Mini firmware, USB cable on macOS. Full read (52 channels, 14 s), then
  channel 1 renamed and a new zone with channels 1-3 uploaded (10 s);
  read-back identical to the upload, and after a power cycle the channel
  and zone were unchanged (only VFO B and one settings byte differed,
  written by the radio itself). The first attempt, started right after a
  read, got no hello ACK because the read session was still open; fixed
  by sending `E`. Supported; core read/write hardware-confirmed
  2026-12-24.
- Known limitations: Bluetooth programming and the Web Programmer
  profile are untested on hardware.
- Next milestone: a read and write with the 2027-01-01 checks on a radio
  running Open UV-5R Mini, then Bluetooth.

### Baofeng UV-5R Mini with WaveX firmware

- Maintained driver: `drivers/newchirp_uv5r_mini_wavex.py`
  (`Baofeng_UV-5R_Mini_WaveX`), shown as "Baofeng UV-5R Mini (WaveX)".
  Protocol and hashes: `docs/BAOFENG_UV5R_MINI_WAVEX_PROTOCOL.md`. Web
  Programmer profile `baofeng-uv-5r-mini-wavex`.
- Source: WaveX Mini 1.0.7 (github.com/uv32-wavex/wavex-uv5r-mini,
  `c7329e57`). It installs only on 5RMINI NRFB, firmware V0.05, hardware
  V1.7.
- Implemented: everything the Open FW profile edits. Codeplug Studio scan
  sets in the zone table are rebuilt after a zone edit.
- Read/write policy: refuses stock and Open UV-5R Mini radios before any
  write. Checks battery (10%), memory chip and zone data first. Zones are
  written only when changed; a file without zone data keeps the radio's.
  Zones and the last stock block are read back. Calibration is out of
  reach.
- Driver SHA-256: `738472e749e4f4876b7ffeec02d400058e2edcb3a3c7f921506ac9a282b90c1f`
- Evidence: `test/uv5r_mini_wavex_driver_test.py`, also run against
  WaveX's own `prog.c`/`proglink.c` compiled for the Mac
  (`NEWCHIRP_WAVEX_HOST`), and 150 random zone tables checked by its
  `zone.c`. On 2027-01-01 the profile refused a physical stock NRF V0.27
  radio without a write. No radio with WaveX has been tested.
- Known limitations: WaveX's own settings, pictures, texts and APRS are
  not edited; Bluetooth is untested.
- Next milestone: an owner's full read, and a channel and zone write that
  reads back after a power cycle.

### Baofeng UV-32 with WaveX firmware

- Maintained driver: `drivers/newchirp_uv32_wavex.py`
  (`Baofeng_UV-32_WaveX`), shown as "Baofeng UV-32 (WaveX)". Protocol:
  `docs/UV32_WAVEX_PROTOCOL.md`.
- Source: WaveX 9.0 (GPL-3.0) at github.com/uv32-wavex/wavex-uv32 `678ec87f`
  (`src/main.c` SHA-256
  `7b61388070691d193400f272c14f50ad44cc9f31ba6da9266055599d313f488f`,
  `src/chans.h` `f8030320b6a07cf7af02f603ed606d9ea63c73bec14a025ddfeb1b37c26a9ffe`)
  and the project's web programmer (`radio.js`
  `3577498ba16f98d6537d6cbbfd8285f3ff278517b372e875ae743cc57ac10f83`,
  `channels.js` `29d92e838e142541594afe79ddab24c594af857b9c2cd0b80eae49b0a7e305cf`,
  `myradio.js` `8546ed3901bed317e76b2fde54017665f20cc8d1dd859191916bc6380d77c0ff`).
  Static reading only.
- Transport: programming cable, 115200 8N1. 2048 `FF` bytes open the
  radio's link from the home screen; frames `5A A5 cmd addr(3) len(2) data
  crc16` with `H`, `V`, `R`, `E`, `W`, `Q`. Never sends the loader's
  `AA 42` update frame, Bluetooth commands or `T` (theme).
- Implemented: 1000 channels (frequency, offset/split, listen-only, name of
  11 characters, Tone/TSQL/DTCS/Cross with DTCS polarity both ways, Auto/FM/
  NFM/AM/USB, power Radio setting/Low/Mid/High, skip, zone 1-15, receive
  tone from channel or the radio's Ch squelch setting) and the 15 zone
  names. A radio still on the list built into its firmware is read from
  the program (`CHTB`); an upload turns it into a sent list.
- Read/write policy: WaveX 9.0, 9.2, 9.3 and 9.4 (`V` reply); 8.4, 8.5,
  9.1 (never released) and later versions are refused before any write. Upload refuses a pending `JRNL`
  journal and foreign data in the list or zone area, erases and writes only
  `0x1F0000-0x1F6D6F` and `0x1F8000` (zone names only when changed), head
  last, then `Q` restarts the radio. Experimental prompt.
- Stock UV-32 handshake: when the port answers with `#st ` text, the error
  now names this profile (`drivers/newchirp_uv5rm_plus.py`).
- 2026-12-28: WaveX 9.4 owner refused (mailbox UID 1830). Tags v9.2, v9.3
  and v9.4 (`0463390`) have the same `Chan` record, flags, `CHXB`/`WXZN`
  addresses, 1000-channel limit and `H`/`V`/`R`/`E`/`W`/`Q` handling as 9.0.
  9.4 adds `P` (progress on the radio's screen), which is not sent.
- Driver SHA-256: `83d846adbbe0fd9edf1e24add0b4fd8874d248e87bec7fb4877a4d430b9da391`
- Evidence: offline fake of the radio's `lk_run` (`test/uv32_wavex_driver_test.py`).
  Owner reports mailbox UIDs 1481, 1498, 1507 (WaveX 9.0 status text on
  the cable). Ledger `w-20261217-1743`, `w-20261216-8dc3`.
- Hardware validation: none. UID 1830 shows the link, `H` and `V` answered by
  a real radio on 9.4; no channel data read yet.
- Next milestone: an owner on WaveX 9.0 to 9.4 reads, compares channels with the
  radio, then changes one channel name, uploads, power-cycles and reads
  back.

### Baofeng UV-5RM Plus and UV-5RH

- Maintained compatibility: `drivers/newchirp_uv5rm_plus.py`
- 2026-12-28: the handshake retry also covers the Radioddity GM-30 Pro and
  GM-30 Plus, which use the UV-32's `PROGRAMCOLORPROU` handshake. A cable's
  echo (first byte 0x50, mailbox UID 1833) is skipped, a later 0x06 is
  accepted, and an echo with no answer explains the plug. Offline-tested;
  Radioddity's own CPS was not checked for its retry policy.
- 2026-11-23: the handshake retry also covers the UV-32. Baofeng "BF-UVs Pro"
  CPS v1.4.7 (UV-17/18/19/21/25/28/29/32 Pro, 5RH Pro, AR-152; ZIP SHA-256
  `d2635bde922a66a182efd00a9c6aae9e79c057648429d3f937fc28051f73fbb2`)
  discards a reply byte other than `06` and resends `PROGRAMCOLORPROU` on a
  1 s timer up to five times; a UV-32 answered `40` first (INBOX:915). The
  v2-firmware hint stays limited to models with a v2 profile.
- 2026-12-16: when the port answers the handshake with readable text, the
  error now quotes it and explains that the port belongs to another device
  or the radio runs firmware that prints status on the cable. A UV-32 port
  sent `#st m=0 f=00dda248 rssi=` (145.250 MHz status) to all five tries
  (mailbox UID 1481). No protocol change; diagnosis only.
- 2026-12-17: when every handshake reply looks like a garbled copy of
  NewChirp's own command (length about the command's, mostly 0x00, no byte
  with more than two bits set), the error says the radio never answered and
  points to the plug, power and model instead of "Unexpected response". A
  UV-5RH on COM3 returned `20 00 48 00 00 00 08 08 00 02 00 10 02 00` to all
  five `PROGRAMBFNORMALU` tries (mailbox UIDs 1528, 1535). No protocol
  change. Driver SHA-256 `60c9f8b7234dc07416135cedac49c29caae81fb8f8338889008ac85f53a6d701`.
- 2026-12-18: a second "cable hears itself" pattern gets the same message:
  a command-sized fragment followed only by 0x00 (a receive line held low).
  A UV-5R Mini (firmware v0.05, hardware v1.7, FTDI cable, macOS 1.0.97)
  answered every `PROGRAMCOLORPROU` with e.g. `25 15 2a 4a 55 54 54 80 28
  41 50 09 a8 02 41 55` then zeros (mailbox UID 1563). Baofeng's Mini CPS
  v1.0.7 on its site is unchanged (SHA-256 `f96977b1...f607`, S3
  Last-Modified 2025-08-15), so the handshake is right. Attempts that heard
  nothing no longer block the message. No protocol change. Driver SHA-256
  `6e3c55fa7f9730a35a9c56f26c94bb0357869b68044515551af402490b6ef8ba`.
- Protocol notes: `docs/BAOFENG_UV5RM_PLUS_PROTOCOL.md`
- Official CPS:
  `BAOFENG_UV-5RM_Plus_CPS_20240327.zip`, SHA-256
  `63fcd01605238017040647c4fe3a8d2cccf544d76440027511c1953255d2b13f`
- Extracted CPS executable SHA-256:
  `5fb0880f45602a56a55dfba6e9a20a7972ac9f75e4286fd8f406372e0343ae1d`
- Transport: 115200 8N1 with RTS and DTR asserted
- Implemented: the OEM retries `PROGRAMBFNORMALU` every second, up to five
  times, when a stray byte is returned instead of `0x06`
- Unprogrammed PTT-ID bytes (`0xFF`) are exposed as `Off` instead of aborting
  channel decode; a subsequent upload replaces the invalid byte with the
  valid Off value
- Read/write policy: keep the pinned CHIRP channel, settings, and upload logic
- Evidence: REA 6.5.0/Ghidra 12.1.4 static analysis of `Communication` and
  `FormProgress`, plus the 2026-11-02 NewChirp Linux report that returned one
  unexpected byte at the first handshake
- Additional evidence: the 2026-11-03 macOS report UID 388 opened an edited
  image and failed during upload because channel memory 0 stored `pttid=0xFF`
- Additional evidence: the 2026-11-06 Windows 10 report from
  `[redacted-email]` selected `Baofeng_UV-5RH`, opened `COM5`, and received
  the single stray byte `0xE0` instead of `0x06` from
  `PROGRAMBFNORMALU`. Official CHIRP completed the same read, showing that
  the radio and cable support the protocol.
- Hardware validation: none for the retry override
- Next milestone: reporters retest the next normal build; the UV-5RH reporter
  should confirm that settings and channels download successfully, while the
  macOS reporter should confirm the edited channel library uploads and reads
  back correctly
- 2026-12-19: three or more handshake attempts that each draw only 1-4
  stray bytes without the ACK get a message naming the model, power and
  plug, instead of "Unexpected response from radio" (UV-32 on macOS right
  after reading a DM-32UV on the same port: `00 ff 02`, `00 fe 12`,
  `00 ff 9a`; mailbox UID 1558). No protocol change. Ledger
  `w-20261219-b9bf`.

### Baofeng UV-17ProGPS

- Maintained compatibility: `drivers/newchirp_uv17progps_compat.py`
- Driver SHA-256:
  `079a2c975ba08857a2f99f2e3ce0be7dcc1b56a2fdc03759a6b6edac36007126`
- Transport: pinned CHIRP `baofeng_uv17Pro.py`, UV-17-family serial at
  115200 8N1
- Decode policy: a stored CTCSS word outside CHIRP's supported tone table is
  exposed as no tone instead of aborting the entire channel map. The original
  image bytes remain unchanged.
- Write policy: stock CHIRP channel, settings, and upload logic. When an
  affected channel is edited without changing its tone settings, its malformed
  tone bytes are preserved rather than silently replaced.
- Evidence: upstream CHIRP fixture `Baofeng_UV-17ProGPS.img`, SHA-256
  `0a9966909fd2acde913f50370bf114d7bd02b60d785468764f611f623575cd68`,
  plus the 2026-11-06 report in email UID 468 where the downloaded image
  decoded as invalid `rtone=1717.0` (raw CTCSS word `0x4312`).
- Offline validation: channel decode succeeds with the malformed word, the
  image bytes remain unchanged, and editing another field preserves the
  malformed tone bytes.
- Hardware validation: pending for this compatibility override.
- Next milestone: the reporter retests Download From Radio in the next normal
  build, confirms the affected channel appears with no tone, and compares one
  edited non-tone field against the radio display before upload.

### Baofeng UV-25 Plus

- Maintained driver: `drivers/newchirp_baofeng_uv25plus.py` (`Baofeng_UV-25Plus`,
  shown as "Baofeng UV-25 Plus"; also sold as UV-25 Pro)
- Trigger (2026-12-18, Windows 1.0.96, mailbox UID 1564, ledger
  `w-20261218-7e5d`): the owner chose CHIRP's `Baofeng_UV-25`, whose
  `PROGRAMBFNORMALU` the UV-25 Plus answered with `00` ("Unexpected
  response from radio"). CHIRP's UV-25 is the older non-GPS radio.
- Evidence: Baofeng's UV-25 Plus CPS
  `Baofeng_UV_25_Plus_CPS_20250227.zip` (SHA-256
  `1ec564a12910a14aee8e7d8706cfe0f7d774a69bd5ec8d6c961cbad199cb50fd`),
  `BF-UVs CPS.exe` (SHA-256
  `9bd0a5eaa01d2cdda2ffe5b65d6cc7b7e71008f8fef99739794e5f02556ed06a`),
  decompiled with ILSpy 11.2 (static evidence only). One program covers
  UV18/17/19/21/28/25/32/29 PRO, 5RH PRO and AR152.
- Transport (`Communication.HandShake`, `FormProgress`): 115200 baud;
  `PROGRAMCOLORPROU` -> `06`; `F` -> 16 BCD band-limit bytes; `M` -> model
  text (`UV25PRO`, checked by the CPS); 25-byte `SEND` with the random
  encryption-table index -> `06`. Same sequence as CHIRP's UV-17Pro GPS.
- Write map (`Communication.Write`): 64-byte encrypted `W` blocks at
  0x0000-0x803F (1,000 channels, then VFO A/B at 0x8000), 0x9000,
  0xA000-0xA2BF, 0xD000; ACK `06` per block. Matches CHIRP's
  `MEM_STARTS`/`MEM_SIZES` for the GPS family.
- Fields: three power levels (`tblPwrLevel` = 3), stored 0 = High,
  1 = Low, 2 = Medium (CPS remap `{0, 2, 1}`); no Bluetooth setting.
  Bands follow CHIRP's UV-21ProV2/UV-28Plus list; the radio's `F` reply
  holds its own limits. Wattage labels are nominal (10/2/5 W).
- Not checked: the `M` model text is not compared by CHIRP's ident;
  GPS settings come from CHIRP's UV-17Pro GPS code, not re-derived.
- Driver SHA-256: `4bad167b8e0c94249c6a3f1ace06a0f7b074a0e9d6c8771c1243d515484afe2e`
- Website: `UV-25Plus (experimental)` catalog entry and a UV-17Pro GPS
  family Web Serial profile.
- Offline validation: `test/baofeng_uv25plus_test.py` (handshake, ranges,
  power byte order, no Bluetooth setting, fixture decode, image reopen)
  against the upstream `Baofeng_UV-28Plus.img` fixture.
- Hardware validation: none
- Next milestone: the owner reads with `Baofeng UV-25 Plus`, saves the
  image, then writes one channel change and checks it after a power cycle.

### Baofeng AR-152 Pro

- Maintained driver: `drivers/newchirp_baofeng_ar152pro.py`
  (`Baofeng_AR-152Pro`, shown as "Baofeng AR-152 Pro"; alias
  `Abbree_AR-152_Pro`). Not the original AR-152, which reads as a UV-5R.
- Trigger: ledger `w-20261209-2bdd`. UV-5R handshakes got no reply
  (mailbox UID 1364). On 2026-12-21 (Windows 1.0.99, COM4) CHIRP's
  `Baofeng_UV-28Plus` got `PROGRAMCOLORPROU` -> `06`, `F` -> 16 bytes,
  `M` -> 5 bytes after a 1.5 s timeout, and stopped with "not the amount
  of data we want" because it waits for 7 (mailbox UIDs 1642, 1643). The
  attached `Baofeng_UV-28Plus.img` is a blank default image with no radio
  data. BF-F8HP-PRO, 5RM, UV-17Pro, UV-17, DM-32UV, WaveX, 5RH Pro, 5RX and
  BF-F8HP got no reply (UIDs 1646-1652).
- Evidence: Baofeng "BF-UVs Pro" CPS v1.4.7
  (`Baofeng_UV-32_CPS_v1.4.7.zip`, SHA-256
  `d2635bde922a66a182efd00a9c6aae9e79c057648429d3f937fc28051f73fbb2`;
  `setup.exe` SHA-256
  `435f2ca868bc323775d717fa8ee46b80987a419078faadc116b216e5d5fef218`;
  `BF-UVs CPS.exe` SHA-256
  `9bd0a5eaa01d2cdda2ffe5b65d6cc7b7e71008f8fef99739794e5f02556ed06a`),
  ILSpy 11.2, static evidence only. `FormMain` lists `AR152` with handshake
  `PROGRAMCOLORPROU` and `tblPwrLevel` = 3. `Communication.HandShake`
  reads all bytes waiting after `M` and requires them to equal the model
  text, so the reply is 5 bytes for `AR152` and 7 for `UV25PRO`/`UV32PRO`.
  One read/write routine serves all ten models with no per-model branch
  (UV-17Pro GPS map: 0x0000-0x803F, 0x9000, 0xA000-0xA2BF, 0xD000).
  No AR-152 Pro programming software was found on Abbree's site.
- Transport: 115200 8N1; `PROGRAMCOLORPROU` -> `06`; `F` -> 16 BCD
  band-limit bytes; `M` -> `AR152` (5 bytes); CHIRP's 25-byte `SEND` ->
  `06`; encrypted 64-byte `R` reads.
- Fields: UV-17Pro GPS decode; three power levels stored 0 = High,
  1 = Low, 2 = Medium (labels nominal); UV-21ProV2/UV-28Plus band list
  plus AM; no Bluetooth setting.
- Write policy: `NEWCHIRP_WRITE_DISABLED`; `sync_out` refuses before
  sending anything.
- Known limitations: the `M` text is not compared (a 5-byte reply is
  accepted); settings come from CHIRP's UV-17Pro GPS code, not re-derived;
  real band limits come from the radio's `F` reply, not checked.
- Driver SHA-256: `7b0170930fef7f2f45d3db073f27d77f1056570a1d70af1f72d19982ddd4faec`
- Offline validation: `test/baofeng_ar152pro_test.py` (fake radio
  following the CPS sequence: stock UV-28Plus reproduces the report, the
  AR-152 Pro profile completes a full read, write refused with no bytes
  sent, image reopens) using the upstream `Baofeng_UV-28Plus.img` fixture.
- Website (2026-12-23): `AR-152Pro (experimental)` (Baofeng) and
  `AR-152 Pro (experimental)` (Abbree) in `newChirpExperimentalModels`;
  read-only Web Programmer profiles `baofeng-ar-152pro` and
  `abbree-ar-152-pro` (UV-17Pro GPS session, `M` reply 5 bytes; writes
  refused before any byte is sent); display name `AR-152 Pro`.
- Hardware validation: none
- Next milestone: the owner reads with `Baofeng AR-152 Pro`, saves the
  image and checks several channels against the radio; then enable writes
  and confirm one channel change after a power cycle.

### Baofeng UV-29 Pro

- Maintained compatibility alias: `drivers/newchirp_baofeng_uv29pro.py`
- Vendor mapping: Baofeng's official UV-29 Pro product page instructs CHIRP
  users to select the UV-28 Plus model
- Model mapping: `Baofeng_UV-29Pro` subclasses the pinned CHIRP `UV28Plus`
  class and intentionally does not redefine the transport, channel decoder,
  settings, or upload path
- Transport: pinned CHIRP UV-17-family serial at 115200 8N1
- Read/write policy: exactly the pinned UV-28 Plus profile
- Driver SHA-256:
  `3eec557a98efcdac6f25a2e15a68e047ac01fa8802a42a0db65b3982f25053fe`
- Website: `UV-29Pro (experimental)` catalog entry and matching UV-28 Plus
  Web Serial profile
- Evidence: official Baofeng product metadata and the 2026-11-14 Windows report
  in email UID 670 where `Baofeng_UV-21ProV2` received no response to the
  `PROGRAMBFNOR` identity probe
- Offline validation: the upstream `Baofeng_UV-28Plus.img` fixture decodes
  identically through both model identifiers, and an image saved as
  `Baofeng_UV-29Pro` reopens under the alias. Fixture SHA-256:
  `04c5de4c2fcb556190ddafbd9bab512326da1bf8895b8eae1d41a480c8514617`
- Hardware validation: none
- Next milestone: the reporter selects `Baofeng_UV-29Pro`, completes a read,
  saves the image, and compares the decoded channels with the radio before
  attempting any upload

### Yaesu FT-50 odd split

- Maintained compatibility: `drivers/newchirp_ft50_compat.py`
- Transport: pinned CHIRP Yaesu clone serial at 9600 8N2. ADMS-1E builds a
  Win16 DCB from the literal `9600,n,8,2` before opening communication.
- Decode policy: duplex code `3` represents an odd-split channel. Expose it as
  CHIRP's `split` duplex with the stored offset as the transmit frequency.
- Write policy: the stock FT-50 encoder now accepts `split`; channel fields
  continue to use the established 16-byte record layout
- Hardware (2026-11-19): the reporter programmed an odd-split channel,
  wrote it, and read it back correctly (mailbox INBOX:815).
- Evidence: email UID 672 from `[redacted-email]` supplied NewChirp image
  `newchirp-1tmrlsdr.img`, SHA-256
  `db87e5dd14f0333f1f7fe72e35cfb984054d96c30c543c33c7ef092cfbccca32`
- OEM evidence: ADMS-1E `Wft50.exe` SHA-256
  `06f0be506b59153059d130e4fb5948049f0a40dd44f6df051097b9272f17945b`;
  static call path at `1040:0a0d` uses `BuildCommDCB`, `SetCommState`,
  `READCOMM`, and `WRITECOMM`. See `docs/YAESU_FT-50_PROTOCOL.md`.
- Reporter image: 57 active channels, including ten odd-split channels
  (`6, 7, 60, 77, 81, 83, 85, 86, 87, 89`); channel 6 receives on
  155.700 MHz and transmits on 154.755 MHz
- Erase policy (2026-11-18): the FT-50 stores each channel's flag byte twice,
  at `0x001A` and `0x079C`. Both physical-radio images (the reporter image
  and CHIRP `tests/images/Yaesu_FT-50.img`) keep the tables identical, with
  empty slots at `0x00`. Stock `set_memory` cleared only the first table's
  `used` bit and returned before its copy to `flag_repeat`, so a cleared
  channel was uploaded as `0x02`/`0x03` and stayed on the radio (reporter
  confirmed: blanked channels survived a write). The override clears `used`,
  `mask`, and `skip` in both tables. Upstream CHIRP master has the same code.
  ADMS-1E references neither table by literal offset; its delete path is not
  yet traced (E1 pending). Evidence: E2 (`test/ft50_erase_test.py`).
  Hardware (2026-11-19): the reporter cleared the stale channels, wrote,
  read back, and confirmed they are gone (mailbox INBOX:805).
- Driver SHA-256:
  `68457dacb8d164c1eff28a51b605a4baeb3651fa894cfe4deacd3184a80db73a`
- Offline validation: all active channels decode, editing a split channel
  round-trips through the stock encoder, and the bridge opens the FT-50
  transport with two stop bits.
- Hardware validation: partial. On 2026-11-17, Mark reported that NewChirp
  1.0.56 changed one character in channel 1's name and committed that write.
  Every other channel remained identical to the original image. Changing the
  character back and writing again changed only channel 1's name. This
  verifies the 9600 8N2 upload transport, targeted channel write, radio
  commit, and preservation of unchanged channels.
- Next milestone: write one unused odd-split channel with RX frequency, split
  TX frequency, tone, name, and power; power-cycle the radio, read it back,
  and verify every field. Do not promote the entire driver to hardware-tested
  until that field-level round-trip succeeds.

### Baofeng UV-5G Mini

- Maintained compatibility: `drivers/newchirp_uv5g_mini.py`
- Transport: pinned CHIRP `baofeng_uv17Pro.py`, UV-17-family serial at
  115200 8N1
- Implemented: factory GMRS frequencies remain fixed for channels 1-30.
  Channels 15-22 retain their stored simplex or +5 MHz repeater assignment
  instead of being forced to repeater operation. Channels 23-30 remain fixed
  repeater slots.
- Read/write policy: the compatibility override changes only CHIRP's decoded
  field mutability for channels 15-22. It does not change the serial protocol
  or the stock channel encoder.
- Evidence: upstream CHIRP fixture `Baofeng_UV-5G_Mini.img`, SHA-256
  `14c43f7aec329913b2734be669d4667c5d70805163e253062063c6b817656156`,
  plus the 2026-11-05 report that NewChirp forced channels 15-22 to repeater
  operation.
- Offline validation: the fixture round-trips channels 15-22 through simplex
  and +5 MHz repeater assignments while channels 23-30 remain immutable.
- Driver SHA-256:
  `4d7f0051a5d7e7f5960cb76fb6b6c4fd4df14711cdbd033f7fd3fddd4488bc29`
- Hardware validation: none for this compatibility override
- Next milestone: the reporter should use the next normal build to confirm a
  simplex edit on one of channels 15-22 transmits simplex, then confirm a
  +5 MHz assignment still transmits through a repeater.

### Baofeng UV-9G service settings

- Maintained compatibility: `drivers/newchirp_uv9g.py`
- Transport: pinned CHIRP WP970I clone serial at 9600 8N1
- Read policy: unchanged. Service squelch calibration values above the upstream
  display maximum of 123 are shown read-only instead of aborting settings load.
- Write policy: unchanged for all normal settings. The invalid calibration
  values remain in the image and are skipped during a settings upload.
- Evidence: the 2026-11-03 Windows report UID 393 completed a 66-channel read,
  then failed while loading `squelch.vhf.sql4` through `sql9` with stored values
  124 through 129. The upstream `RadioSettingValueInteger(0, 123, value)`
  rejected the stored bytes.
- Offline validation: the upstream `Baofeng_UV-9G.img` fixture covers settings
  load, read-only invalid calibration entries, and preservation through
  `set_settings`.
- Hardware validation: none for this override
- Next milestone: the reporter retests settings upload in the next normal build
  and confirms the radio's ordinary settings remain intact

### TYT TH-9800

- Maintained compatibility: `drivers/newchirp_th9800_compat.py`
- Driver SHA-256:
  `14fdf1a983e3a39ad67530b8743a7acbec39e60fdde0aa9bb5281658fa5cfe1d`
- Transport: TYT clone serial at 38400 8N1. Reads follow TYT's programming
  software v2.0.8 (Radioddity `TYT_TH-9800_Software_20220829.zip`, SHA-256
  `c2612848652ad73b1f49e4f34b6cff7f42c9ef1c2170d4c4646a86cc89e23b8a`;
  `Program.exe` SHA-256
  `89a82e3311a04d85e246a59a3200daaa729457746002afd8a313c6a833d68b30`;
  Ghidra `FUN_0043c0d2`): the seven handshake bytes go out 2 ms apart with
  up to eight attempts of 500 ms each; after each 128-byte block it waits
  10 ms, clears the input and re-sends `A` up to four times before failing.
  CHIRP sent `A` once and stopped with "Radio NAKed block" (2026-12-06,
  mailbox UID 1302, firmware V14x). Blocks `0x0100`-`0xFFFF`, `ENDR`, and
  the write path are unchanged (the CPS writes `0x0060`-`0xF3FF` and
  `0xFEE0`/`0xFF00`-`0xFFFF`, ending `ENDW`).
- Decode policy: preserve active channels when a stored CTCSS or DTCS field
  is outside CHIRP's supported range; use the 88.5 Hz or DTCS 23 default in
  the decoded memory while retaining the original image bytes
- Evidence: upstream CHIRP fixture `TYT_TH-9800.img`; the 2026-11-01 report
  showing `1666.5` rejected as an invalid `ctone`; and the 2026-11-06 report
  showing DTCS `1230` rejected as not in CHIRP's valid list
- Hardware validation: pending
- Next milestone: the UID 1302 reporter retests the download with the next
  build; the 2026-11-06 reporter retests the download and, if it succeeds,
  compares one edited channel against the radio display before an
  upload/re-read cycle
- Write path (2026-12-14, mailbox UID 1474): a write stopped at block
  0x2500 when the radio answered `C1`, an `A` with its top bit set, after 72
  good blocks. TYT CPS v2.0.8 (`FUN_0043c0d2`, "Write" dialog
  `FUN_00430f9d`) clears the input before each `W` block and sends `ENDW`
  when a block is refused; the override now does both. It also accepts up
  to three `C1` replies per write (blocks carry no checksum, so `A` proves
  no more than `C1`) and then stops, naming the cable. The CPS writes
  0x0060-0xF3FF and 0xFF00-0xFFFF; CHIRP's 0x0100-0xF3FF range is kept.
  Offline-tested, including the reporter's image; not hardware-validated.
  The Web Programmer TH-9800 write accepts `C1` the same way.

### Yaesu VX-6

- Maintained compatibility: `drivers/newchirp_vx6_compat.py`
- Transport: upstream CHIRP Yaesu clone serial at 19200 8N1
- Decode policy: treat only a flagged memory whose stored frequency cannot be
  corrected to a supported tuning step as empty, retaining the original image
  bytes so untouched slots are not erased during an upload
- Evidence: upstream CHIRP fixture `Yaesu_VX-6.img` plus the 2026-11-02 report
  showing `666.666000 MHz` aborting the full read
- Hardware validation: pending
- Next milestone: retest with the reporter's saved image and confirm the
  channel count against the radio

### Yaesu FT-70D

- Maintained compatibility: `drivers/newchirp_ft70_compat.py`
- Transport (Yaesu ADMS-10 1.0.1.0, `adms10.exe`
  `SerialProtocol.backgroundWorker1_DoWork`, static .NET decompile): 38400
  8N1, no handshake. The radio sends a 10-byte ID starting `AH51G`; ADMS
  rejects any other ID, sends one ACK (0x06), then reads 65,216 data bytes
  in 64-byte pieces (5 s first-byte, 1 s inter-block timeout) and one
  checksum byte. Checksum is the low byte of the sum of the ID and data
  bytes, matching CHIRP's `YaesuChecksum(0x0000, 0xFEC9)` at 0xFECA. ADMS
  writes the same order with 64-byte blocks 15 ms apart after a 2 s pause.
  `default_en.dat` is 65,216 bytes, so the stock image size is unchanged.
- Read policy: clear stale serial input, discard bytes received ahead of
  `AH51G` (up to 64), reject a non-FT-70D stream, and turn a checksum
  failure into ADMS-from-cold recovery guidance. Layout, checksum and the
  stock write path are unchanged.
- Squelch types: the 4-bit `tone_mode` field holds 12 radio squelch types;
  pinned CHIRP maps only 0-3 and raised `list index out of range` on the
  rest. The override maps 4 RV TN to `TSQL-R` and 9-11 (D CD, T DCS, D TC)
  to Cross `DTCS->`, `Tone->DTCS`, `DTCS->Tone`, as CHIRP master
  `49b6c7021f` (#8725). 5-8 (JR FRQ, PR FRQ, PAGER, unused) and 12-15 read
  as no tone and the stored value is kept on write unless another tone mode
  is chosen.
- Tuning steps: the 4-bit `tune_step` field indexes the step list. Pinned
  CHIRP read 2 as 0 kHz and raised `list index out of range` on 10-15. The
  override uses CHIRP master's table (`ce03843098`): 2 = 8.33 kHz,
  10 = 9 kHz (medium wave). 11-15, never written by the radio menu, read as
  5 kHz and the stored value is kept on write unless another step is
  chosen.
- Evidence: static ADMS-10 REA (package sha256 `ea61c942…499c`); 2026-11-23 report (INBOX:938) of
  `Checksum Failed [0000-FEC9 (@FECA)]` after an early-[BAND] attempt;
  2026-12-22 report (INBOX:1657) of five NOAA weather memories with squelch
  type 6 failing to decode (owner image decodes fully and round-trips
  byte-identical offline); offline tests in
  `test/ft70_id5100_compat_test.py`
- Hardware validation: pending
- Next milestone: reporters re-read with the update; a clean read confirms
  the stray-byte cause, and INBOX:1657 confirms all channels decode

### Icom ID-4100 / ID-5100 tone modes

- Maintained compatibility: `drivers/newchirp_icom_id5100_tone_compat.py`
- Decode policy: tone-mode value 8 (`DTCS-T`, the radio's DTCS(T) encode-only
  setting) is CHIRP cross mode `DTCS->`; values 2 and 4 (TSQL/DTCS with
  pocket beep) show as TSQL/DTCS and keep the pocket-beep value when an
  unchanged channel is written; undefined values 12-15 read as no tone
  without changing image bytes; TSQL-R and DTCS-R are editable
- Evidence: CHIRP `id5100.py` TMODES table and the 2026-11-23 report
  (INBOX:940) of `` `DTCS-T' is not in valid list ``; no image attached;
  offline tests use the CHIRP ID-4100 and ID-5100 fixtures
- Hardware validation: pending
- Next milestone: reporter reads the radio with the update and confirms the
  DTCS(T) channel shows as Cross `DTCS->`

### Binqi BQ-889 analog probe

- Maintained probe: `drivers/newchirp_bq889_probe.py`
- Protocol notes: `docs/BQ889_PROTOCOL.md`
- Related OEM utility: KSUN `POC写号通用工具V6.2_BLT`, SHA-256
  `9e2d4a316225e1e5837d535b53c7fa1d9a34c625af96723a222b22304fab5577`
- Hardware evidence: FCC ID `2BNNE-BQ-889`, Beken `BK4819`, and
  `BQ-889_MAIN_V2.3`
- Transport: candidate USB/AT serial interface; baud rate and control lines
  are not yet confirmed
- Implemented: selectable read-only probe for `AT`, `AT*READVER`, `AT+CGMR`,
  `AT+HSQ=R`, `AT+HXTO=R`, and `AT+HCHDATA=R`, with a bounded transcript
- Read/write policy: no codeplug decode yet; all writes disabled
- Evidence: FCC teardown, manual, and static strings from the related KSUN
  utility only (E0)
- NewChirp hardware validation: none
- Next milestone: Frank Lopez Sr. selects `Binqi BQ-889 Analog Probe`, runs
  Download From Radio, and sends the generated read-only transcript

### QYT KT-780 Plus (VHF 256 channels, UHF 200 channels)

- Driver: `drivers/newchirp_qyt_kt780plus.py` (SHA-256 27751005...),
  IDs `QYT_KT-780_Plus_VHF` and `QYT_KT-780_Plus_UHF`. Read-only
  (`NEWCHIRP_WRITE_DISABLED`), radio settings hidden. Ledger
  `w-20261202-fece`; protocol notes in `docs/QYT_KT780PLUS_PROTOCOL.md`.
- Source: QYT's CPS from qytradio.com (VHF V18.6.18, UHF
  TK780Plus_UHF_CPS), Wouxun-built VB6 analysed statically with Ghidra.
  Its handshake, 50-byte identification ending in 0x55, 64-byte `S` reads
  answered with ACK + `X` header (the CPS waits for 69 bytes), 16-byte `X`
  writes and dummy first-block read are the BTECH/QYT protocol CHIRP's
  `btech.py` already uses on hardware for sibling radios.
- Layout: taken from btech's GMRS-50X1 (256 x 16-byte channels at 0x0000,
  names at 0x1000 in 16-byte slots, 2-bit power). The CPS's field names
  match, but no KT-780 Plus image has been seen. The identification
  fingerprint is unknown, so any well-formed identification is accepted
  and saved in the image metadata (`kt780plus_ident`).
- Web Programmer: `qyt-kt-780-plus-vhf` / `-uhf`, same handshakes,
  read-only, any well-formed identification.
- Hardware: none. Next milestone: an owner's read; compare channels and
  names with the radio, record the fingerprint, then decide on writes.

### Retevis NR40 (UHF DMR/analog, 128 channels)

- Driver: `drivers/newchirp_retevis_nr40.py` (SHA-256 3fed8b38...),
  ID `Retevis_NR40`. Read-only (`NEWCHIRP_WRITE_DISABLED`), radio settings
  hidden. Ledger `w-20261217-d31c`; protocol notes in
  `docs/RETEVIS_NR40_PROTOCOL.md`; offline tests in
  `test/retevis_nr40_driver_test.py`.
- Source: Retevis's official `NR40-Programming-Software.zip` (SHA-256
  `c7bf6f9a...`), the multi-model .NET 8 "RetevisCps Client V1.3.8"
  (`RetevisCps_Client_V1.3.8_X86.exe`, SHA-256 `7b80afb8...`), unpacked
  from its single-file bundle and decompiled (`CpsHelper.dll` SHA-256
  `0e7af4a4...`, class `NR40Cps` on `RDTP_RRCP_ReadAndWrite`). Static only
  (E1) plus synthetic replay (E2).
- Family: same RDTP frame and CRC as pinned CHIRP's `retevis_ha1g.py`
  (hardware-proven for the HA1G); the NR40 handshake body, region types and
  channel layout are its own, so no existing driver could be reused.
- Read: handshake (type 0, 32 zero bytes + 00 + 8-byte empty read password,
  reply must carry "NR40"), then the CPS's 17 region reads in its order,
  then the exit frame (type 0x6F). Image = the CPS's `NewProgramData`
  layout (191,550 bytes); returned region lengths go in image metadata.
- Owner evidence: CPS-saved codeplug JSON from the radio (mailbox INBOX
  UID 445, SHA-256 `c70bfb80...`; firmware V2.01.07BB, 400-470 MHz, 5
  channels). It is a decoded table, not a raw image; the test fixtures use
  the CPS encoder's field packing with synthetic values instead.
- Write policy: disabled. The CPS rewrites 16 regions with lengths from
  record counters, and its zone (292 vs 296 bytes) and settings (420 vs
  436 bytes) lengths disagree with its own structures.
- Known limitations: zones, scan lists, contacts, RX groups and settings
  are not decoded; read passwords are not supported (reported as an
  error); power watts are nominal (CPS shows only Low/High).
- Web Programmer: `retevis-nr40`, Web Serial 115200 8N1, same RDTP
  handshake and reads, read-only.
- Hardware: none. Next milestone: an owner's read; compare channel names,
  frequencies, tones, type, color code and slot with the radio and the CPS,
  and record the returned region lengths from the image metadata. Then
  plan writes (an OEM write capture would settle the zone/settings
  lengths).

### TYT TH-8600 (200 channels)

- Requested 2026-12-22 in a YouTube comment (ledger w-20261222-074d).
  Not in pinned CHIRP or CHIRP master; a community beta module
  (chirpmyradio.com issue 4851, `th8600 v2025_01_05b.py`) has owner reports
  of working reads and writes.
- Source: TYT CPS `TH-8600.exe` Ver1.0 (2016.08.05), .NET 2.0, from the
  radio's mini-CD (`TH8600 New.zip`, SHA-256 126ac004...7651; program
  7b228d0d...f68f), analysed statically. Protocol: docs/TH8600_PROTOCOL.md.
- Transport: 9600 8N1, DTR and RTS on. `FE FE EE EF` commands: E0 identify
  (36-byte reply, header `FE FE EF EE E1 26 98 00 00`), E2/E3 enter read/write,
  EB read and E4 write of 32-byte ASCII-hex blocks, E5 exit; 7-byte acks.
  Reads 0x0000-0x16BF + 0x1940-0x229F (257 blocks); writes 0x0000-0x167F +
  0x1940-0x229F (255 blocks) with the CPS checksum
  `256 - (addr_hi + addr_lo + 0x20 + sum(data))`.
- Write safety: never writes the band table (0x1680), factory calibration
  (0x16B0-0x193F) or anything at or above 0x22A0 (the beta wrote
  0x22A0-0x23FF). Stops before entering write mode if the identity reply is
  wrong, the radio has a programming password (ident bytes 29-30 = "45"), or
  the image has no band table. A wrong returned block address is a hard error.
- Channels: 21-byte records at 0x0000, name chars 6-15 at 0x1960, valid and
  scan bitmaps at 0x1180/0x11A0. Fixed against the beta: RX DCS polarity is
  TX-word bit 14 (RX-word bits 12-15 are the scrambler), tone words masked to
  12 bits, edits keep unmodelled bits (reverse, TX inhibit, talk-around, GPS,
  scrambler), Wide/Mid/Narrow bandwidth (Mid as an extra), valid bands from
  the radio's table. Extras: Mid bandwidth, busy lock, reverse, talk-around,
  optional signalling, DTMF/5-tone PTT-ID, scrambler, CT&Tone squelch.
- Settings: basic settings at 0x116C-0x117F, power-on text lines at 0x1940
  (line 1 also kept upper-cased at 0x1160), power-on password, band limits
  shown read-only.
- Not exposed yet (preserved byte for byte): scan edges L1/U1/L2/U2, VFOs,
  DTMF/2-tone/5-tone/GPS blocks, programming password, 57600 read speed-up,
  `.icf` import. Watt values (25/10/5 W, from the beta) are unconfirmed.
- Evidence: the decoder matches the beta's on both community images except
  Wide shown as FM rather than WFM. Tests: test/tyt_th8600_driver_test.py,
  website scripts/test-experimental-web-programmer.mjs.
- Hardware: not yet tested with NewChirp. Next milestone: an owner's read
  compared with the CPS, then a channel write that reads back after a power
  cycle.
- Website: experimental catalog entry and Web Programmer profile
  `tyt-th-8600` with the same ranges and stops.

### Quansheng UV-K10 Pro (999 channels, APRS)

- Driver: `drivers/newchirp_quansheng_uvk10pro.py` (SHA-256 c083a2c3...),
  ID `Quansheng_UV-K10_Pro`. Channel write experimental (2026-12-17);
  radio settings hidden and never written. Per-channel extras (scan list,
  squelch, busy lock, reverse, scrambler, PTT ID, signalling, APRS
  PTT/TX channel) are read and written. Ledger `w-20261202-d1b5` (driver)
  and `w-20261217-1158` (.dat); protocol in
  `docs/QUANSHENG_UVK10PRO_PROTOCOL.md`.
- Source: the owner's copy of Quansheng's CPS "UV-K10 Pro 0.57" (mailbox
  UID 1202; installer SHA-256 acd62c9e..., `UV-K10 Pro.exe` aacae556...),
  a Setup Factory installer unpacked without running it and a .NET
  program decompiled with ILSpy (`wfm_progress.cs` WriteChannel/WriteBlock,
  `protocol_struct.cs` Write/Reboot, `main.cs` GetCpsData,
  `cps_convert.cs` convert_data). Same XOR key and frame markers as the
  UV-K5 but its own message set (32-bit addresses, per-session magic
  code). Not compatible with any UV-K5 profile.
- Read: connect, read the in-use table, then only the channels it marks,
  as the CPS does. Refuses radios with a CPS password set and any
  parameter version other than 0 (the only one this CPS accepts).
- Write: connect (same checks), one 709 write of 64 bytes
  for every channel the table marks, in order, then the 1024-byte table
  (999 channel bytes, VFO band bytes 0-6, FF) in eight 128-byte writes,
  wait 1 s, reboot (1501), wait 0.5 s: the CPS's WriteChannel() and the
  end of its write sequence. One attempt per block and a 1 s wait for the
  710 reply, like the CPS; the driver stops on the first missing reply.
  It never writes outside 0x00000-0x113FF (settings, VFOs, scan lists,
  APRS, picture, frequency lock and firmware are untouched). Records of
  channels already on the radio keep every byte NewChirp does not edit.
- `.dat` import: a CPS backup is the CPS's raw 880,640-byte image at radio
  addresses; it opens from File > Open and can be written (channels only).
  NewChirp does not export `.dat`: its read holds only channels, and a
  `.dat` with blank settings written by the CPS would erase them.
- Evidence: the owner's backup (`UV-K10 Pro.dat`, c66e35d7...) decodes to
  16 channels that match his CSV export; re-encoding each of them gives
  the CPS's bytes exactly, and the planned table write equals the CPS's
  table. The second owner's NewChirp read (UID 1401, dab5ab49...)
  re-encodes byte for byte. First physical reads: UID 1212 (16 channels
  match the CPS, firmware 8.02.16) and UID 1401 (5 channels).
- Known limitations: names are written as ASCII (existing Chinese names
  are kept when unchanged); TX-off is not offered (the CPS has none); the
  power level wattages are placeholders; CPS-password radios are refused.
- Web Programmer: `quansheng-uv-k10-pro`, same transport, read-only
  (needs updating to the write policy above).
- Hardware: read confirmed on two radios. First write (2026-12-21,
  mailbox UID 1629): an owner wrote 19 channels from a CPS `.dat`, and the
  CPS read every changed channel back after the radio's restart, except
  channel 16, which NewChirp had refused (below). Next milestone: the
  owner confirms the channels after a power cycle; then the radio leaves
  experimental.
- Tuning steps (2026-12-21, ledger `w-20261221-794e`): the record stores
  the frequency in 10 Hz units with no step rule, but the driver kept
  CHIRP's default step list (no 6.25 or 12.5 kHz), so PMR 446.05625 MHz
  was refused with "Unable to find a supported tuning step". The driver
  now sets `has_nostep_tuning`. Offline-tested only.
- Hardware validation 2026-12-22 (mailbox UID 1660): the owner wrote a channel
  list, turned the radio off and on, read it back, and the two exports are
  identical. Core read/write confirmed; the radio left Experimental.
  Limitations: radio settings, scan lists, VFOs and APRS are not edited; the
  F4HWN v8 custom firmware is not supported (UID 1671).

### Quansheng UV-K5 with IJV firmware VN3.x

- Maintained driver: `drivers/newchirp_uvk5_ijv.py`
  (`Quansheng_UV-K5_IJV_N3`), model "UV-K5 (IJV N3)"
- Layout source: IJV's own CHIRP module `IJV N3_60.py` from
  `firmware_IJV_V3.60.zip` (module SHA-256
  `36181f9f7de643c112255d900d07c324e1f356781a9a3ad66b157b8fd0e2bbef`, GPLv2+,
  based on the sq5bpf UV-K5 driver), variant `IJV_VAR = 0`: 200 channels of
  32 bytes at `0x0500` (10-character name, ten selective-call nibbles,
  group/band, freq/offset in 10 Hz units, code bytes, flags), calibration
  from `0x1E00`, image `0x2000`. A slot is empty when freq is 0/0xFFFFFFFF or
  band is `0xF`. TX off is stored as a minus offset equal to the frequency.
  The firmware binary is not analysed (its license forbids it).
- Transport: stock UV-K5 hello and 0x80-byte 0x051B reads of `0x0000-0x1FFF`,
  38400 8N1. Accepted identity: firmware starting `V-N3.` (an IJV owner
  reports `V-N3.60`; a `V-N3.40` report, UID 1081, is likely IJV but
  unconfirmed). IJV's changelog: VN3 is the build for the
  original 8 KB 24C64; VS3 (slow 24M02) and VX3 (EEPROM > 64 KB, 999
  channels at `0x2000`) are refused. Selecting the stock UV-K5 routes a
  V-N3 radio here; images saved by CHIRP with IJV's module (variant
  `IJV_V3`) open read-only.
- Implemented: frequency, offset/direction, TX off, FM/NFM (FM with an
  N/U bandwidth), AM, USB, CW, WFM, DIG, Low/Med/High power, 10-character
  name, CTCSS/DCS with polarity and cross modes, step, scan skip;
  read-only extras for modulation, bandwidth, group number, squelch,
  compander, AGC, PTT ID and its code, digital code, scrambler, busy lock,
  reverse, TX lock and write protect. Group names at `0x0300` are not shown:
  an owner's V-N3.60 read holds no text there.
- Read/write policy: read-only (`NEWCHIRP_WRITE_DISABLED`); `sync_out`,
  `set_memory` and `set_settings` refuse before any radio I/O. Web
  Programmer profile `quansheng-uv-k5-ijv-n3` is read-only too.
- Driver SHA-256: `56ddb4dc521fac8da7bf2865d80b525dbe15a66999c97ca02c51ec3332743dee`
- Evidence: owner's NewChirp read with the unsupported profile (V-N3.60,
  8413-byte image, SHA-256 `3a87dfd7aea166355529175727c08f01773d5a410f2bd9af81e33d51c6b0cfc2`,
  mailbox UID 1187) decodes to 175 named repeater/simplex channels with
  consistent offsets and tones. Offline decode only; not committed.
  Ledger `w-20261128-260c`.
- Hardware validation: none (offline decode of a real read only)
- Next milestone: an owner reads with this profile and confirms channels
  against the radio; then a controlled single-channel write and read-back
  before enabling writes

### Quansheng UV-K5 (V1) with Robzyl RO-KO 512K firmware

- Maintained driver: `drivers/newchirp_uvk5_roko512k.py`
  (`Quansheng_UV-K5_RO-KO_512K`), model "UV-K5 (RO-KO 512K)"
- Firmware oracle: K5Quan/Robzyl_512K_RO_KO commit
  `a4ab1a0b6ff56fbe33c1ea202d0e07d5241fc81a` (Apache-2.0). `misc.h` with
  `ENABLE_EEPROM_512K`: 999 channels, 16-byte records at `0x2000`,
  attributes at `0x5E80` (band low nibble, scan list high nibble), names in
  16-byte slots at `0x6280` (10 characters used), history at `0xA100`.
  `radio.c` `RADIO_ConfigureChannel` defines the field rules; `dcs.c` has 55
  CTCSS tones (standard 50 plus 55.0-65.0 Hz); `frequencies.c` the 21-step
  table. The author's own CHIRP module carries a stale 24-entry step list;
  the firmware table is used.
- Transport: stock UV-K5 hello and 0x80-byte 0x051B reads of `0x0000-0xA0FF`,
  38400 8N1. Accepted identity: firmware starting `RO-KO` (V6.11 reports
  "RO-KO V6.11"). The 8K and 512K builds report the same version, so the
  driver refuses an image whose `0x2000-0x7FFF` repeats the first 8 KB (a
  24C64 ignores the upper address bits).
- Implemented: frequency, offset/direction, FM/NFM/AM/NAM, SSB shown as USB,
  Low/Mid/High power, 10-character name, CTCSS (including the five low
  tones)/DCS with cross modes, step; read-only extras for bandwidth,
  modulation, scan list, scrambler, busy lockout and reverse
- Read/write policy: read-only (`NEWCHIRP_WRITE_DISABLED`); `sync_out` and
  `set_memory` refuse before any radio I/O. Web Programmer profile
  `quansheng-uv-k5-roko-512k` is read-only too.
- Driver SHA-256: `a2d05335e3abb873114ef73a43e36d86df84de6aa5593b7f19e151da9ed7f463`
- Field request: forum file drop `512k_CHIRP_UV-K5_V1_ROBZYL-KO.py`
  (2026-11-22, SHA-256
  `06df9e84441162d9e65e044f7cecb3b6308c69c3d6a1cef6c3d09de5fd2086ef`). That
  module split the attribute byte 5/3, used 16-character names and wrote
  0xA100 bytes without a firmware or EEPROM-size check; it was not used.
  Ledger `w-20261123-211e`.
- Hardware validation: none
- Next milestone: a physical read from an upgraded radio, then a controlled
  single-channel write and read-back before enabling writes

### Ailunce HD2 (V3 firmware)

- Maintained driver: `drivers/newchirp_ailunce_hd2.py` (`Ailunce_HD2`);
  protocol and field map: `docs/AILUNCE_HD2_PROTOCOL.md`
- Credit: built from the contributor's MIT-licensed Massi CPS
  (<https://github.com/massieffect/ailunce-hd2-cps>, commit
  `735391dc2048feffd106f3fc9eb4b3dd5f7a62bd`; PROTOCOL.md, rdtp.ts,
  layout.ts, hd2.ts); the driver header credits it and its MIT LICENSE. Ledger item
  `w-20261201-d219`, mailbox UIDs 1160, 1175, 1186.
- Transport: RDTP frames (`RDTP` 01 00x7, body length u16 LE, body,
  CRC-16/ARC low byte first, FF) at 115200 8N1. Handshake `00 00 00 00 01
  00` + `HD2  ` (32 bytes) + 9-byte read-password field; reads by data type
  in 1024-byte pages (5 tries x 2.5 s); type-111 end request after every
  session.
- Official CPS evidence: `RetevisCps_Client_V1-4-7_X86_20261124134038257.exe`
  (SHA-256 `a17bb4bd4ea99a4b3f673d01d5cc0fabf1c0159b17162323352a3779be183703`,
  linked from ailunce.com), static analysis of `CpsHelper.dll`
  (`HD2Cps`, `RDTP_RRCP_ReadAndWrite`, `HD2ReadUtil`) and
  `RetevisCps.Model.dll` (`HD2_Channel`, `HD2_Zone`). It corrected three
  points of the Massi field map: analog bandwidth (1 = 12.5 kHz, 3 = 25 kHz),
  big-endian CTCSS/DCS words, and the big-endian TX-contact field. With
  those, the contributor's sample read (SHA-256 `ccef0312...`, kept local)
  decodes to standard tones on all 199 channels, and names, frequencies and
  zones match his reference JSON (17 zones, MassiOS layout).
- Implemented: 3000 channel slots (index-table order as in the CPS), name,
  RX/TX frequency, FM/NFM/DMR, four power levels as the CPS names them
  (Extra Low, Low, Middle, High; no wattages), CTCSS/DCS including cross
  modes, and read-only extras: TX admit, squelch, scan list, color code,
  time slot, TX contact, RX group list, radio ID, encryption on/off. Stock
  16-channel zones; MassiOS 32-channel zones are detected and shown. A
  non-standard tone is listed in the extras instead of being guessed.
- Not read: settings (passwords), encryption keys, VFO, address book, quick
  text, alarms, DTMF, FM. A radio with a read password is refused with a
  message. HD2 V1 firmware (C7000 protocol) is not supported.
- Read/write policy: read-only (`NEWCHIRP_WRITE_DISABLED`); `sync_out`,
  `set_memory` and `set_settings` refuse before any radio I/O. Writes stay
  off until the write acknowledgement and a single-type write are confirmed
  (the official CPS rewrites every block, re-sending unanswered pages).
- Driver SHA-256: `f9bb377db9bb67aa6dc01ebf729da4082a29ad3cd2d15ed9a3f9a9c11d18d9aa`
- Hardware validation: none. The contributor's report covers his own
  software, not this driver.
- Next milestone: an owner reads the HD2 with NewChirp and compares
  channels, tones and zones with the official CPS (E4); then trace a
  channel/zone-only write before enabling writes.

### AnyTone AT-D168UV

- Maintained driver: `drivers/newchirp_anytone_d168uv.py` (`AnyTone_AT-D168UV`),
  a subclass of the AT-D878UVII Plus driver with its own controlled write
- Protocol notes: `docs/ANYTONE_D168UV_PROTOCOL.md`
- Transport: the shared AnyTone session (`PROGRAM` -> `QX 06`, `02` -> `I` +
  model + bands + version + `06`, 16-byte `R`/`W` frames, `END`) at 115200
  8N1 over the radio's own STM32 USB serial port (USB-C). Accepted identity:
  `D168UV`.
- Official CPS evidence: BridgeCom "D168UV V1.07 official release 250614"
  (ZIP SHA-256 `a517795a49beead86dea25f16009343e1bf08c6c73ec0a1e59972b7fd9b3f7ef`),
  `D168UV_Setup_1.07.exe` (SHA-256
  `68c2a58a6e3e738b993d431a8d99c4261b12fa47ec0b349ad9238885626fcef1`),
  `D168UV.exe` (VB6, SHA-256
  `184db500c2c77c82914fdafe3d19bc68a201a6a5ca8d4b0d98278376036ea8c5`):
  holds the `D168UV` model string and, as little-endian code constants, the
  channel-bitmap `0x024C1500`, zone-bitmap `0x024C1300` and zone-name
  `0x02540000` addresses shared with the D878UV, plus the D168-only
  `0x02504800` (fixed-location names) and `0x025C2000`. Static constant
  evidence only; the VB6 serial code was not disassembled.
- Implementation reference: QDMR commit
  `fb9c96af53f646c0706fa360209b2e0e6cd79a08`: `anytone_interface.cc` maps
  `D168UV` through `AnytoneSTM32Interface` (USB 2E3C:5740), which uses the
  shared AnyTone session code; `D168UVCodeplug` inherits `D878UVCodeplug`'s
  channel banks, bitmap and zones and adds a DMR CRC bit (channel byte 34
  bit 3), settings differences and two extra blocks.
- Implemented: 4000 conventional channels (128 per bank), frequency/offset,
  FM/NFM/DMR, four power levels named as the official CPS shows them (Low, Mid,
  High, Turbo; the user manual says "super high"; no wattages published), name, CTCSS/DCS, color code, time slot,
  TX contact, RX group, receive-only, talkaround, and 250 zones.
- CPS write path (2026-12-17, static disassembly of `D168UV.exe`, never
  run): write frame `57 addr[4 BE] 10 data[16] sum 06` built at
  `0x5826d9`-`0x582a51`, checksum = low byte of bytes 1-21 (`0x5b6980`),
  1-byte 06 reply, one frame at a time, "END" to close; the channel
  encoder `0x555dc0` marks the channel bitmap plus, per used channel, the
  64-byte record and the extension record at +0x2000; zones also write the
  zone A/B channel table `0x02500100`. Details in the protocol notes.
- Read/write policy: experimental controlled write. `sync_out` re-reads the
  radio's channel bitmap and refuses (nothing written) unless it matches
  the image, then writes only the 64-byte records of channels already in
  the radio. Never written: channel bitmap, extension records (TX color
  code, 5-tone IDs), zones, zone A/B table, scan lists, contacts,
  settings. Unchanged field groups keep their bytes (mixed A+D types, CPS
  defaults, D168-only bytes). Adding or deleting channels, zone edits and
  color-code changes are refused with a message. No frame retries.
  "No answer to PROGRAM" explains the USB-C data cable and the VirtualCOM
  driver shipped with the CPS. Web Programmer profile `anytone-at-d168uv`
  is still read-only (website not changed in this commit).
- Fixed while adding the write (D168 only): power is matched by label (the
  inherited D578 code compared label-only levels by dBm and would have
  written every edited channel as Low); TSQL writes the same tone both
  ways; DCS polarity follows CHIRP's TX-then-RX order; cross tone modes are
  shown and written. The D578/D878 base still swaps DCS polarity and uses
  the TX tone for TSQL; left unchanged here.
- Driver SHA-256: `be61d54a25e4cfbbc31d7c325e35229307624f74c01e3bead3f48f11001c5e38`
- Request: owner of an AT-D168UV offered to test (mailbox UID 1266).
- Hardware validation: physical read matched the CPS (below); write not yet
  run on a radio
- Next milestone: owner test of one channel edit (CPS backup, NewChirp
  read, edit, write, power cycle, NewChirp and CPS read-back); then
  channel creation with the extension record, and zones
- CPS comparison (2026-12-16, mailbox UIDs 1488/1491): after a factory
  reset, NewChirp's read of 8 channels matches the owner's CPS v1.07
  channel export in name, RX/TX frequency, bandwidth, tones and power.
  CPS mixed channels read by their transmit side ("A+D TX A" as FM,
  "D+A TX D" as DMR); CHIRP has no mixed mode. The top level is now
  labelled Turbo as in the CPS. The owner's CSV had no power because the
  bridge blanked label-only levels (fixed with the Ferrite report).
  Opening a saved image by file name left it empty (the shared D578 base
  reset its image after CHIRP loaded it); fixed. Next: a controlled
  single-channel write and read-back before enabling writes.

### AnyTone AT-D878UVII Plus

- Maintained driver: `drivers/newchirp_anytone_d878uvii.py` (`AnyTone_AT-D878UVII_Plus`),
  a read-only subclass of the AT-D578UVIII Plus driver
- Protocol notes: `docs/ANYTONE_D578UVIII_PROTOCOL.md` (shared AnyTone session)
- Transport: `PROGRAM` -> `QX 06`, `02` -> `I` + model + bands + version + `06`,
  16-byte `R`/`W` frames, `END`; 115200 8N1. Accepted identity: `D878UV2`.
- Official CPS evidence: BridgeCom "D878UVII PLUS V4.00 official release 250815"
  (ZIP SHA-256 `5ba14d88cebef105365e8977529a5817d1d163a9e9eccc5156ccd9575be500e6`),
  `D878UVII.exe` (SHA-256
  `4e7f8b4d6e119b8b9ef0a4ffd82aef2bd83d1887d11e5651596b86f371711005`): contains
  the `D878UV2` model string and the channel-bitmap `0x024C1500`, zone-bitmap
  `0x024C1300` and zone-name `0x02540000` addresses as constants (static string
  and constant evidence only, no disassembly).
- Implementation reference: QDMR commit `fb9c96af53f646c0706fa360209b2e0e6cd79a08`
  (`anytone_interface.cc` maps `D878UV2` to the D878UVII; `D878UV2Codeplug`
  inherits the D878UV/D868UV channel and zone layout; channel bytes
  `0x00-0x33` match the fields decoded by the D578 driver).
- Implemented: 4000 conventional channels (128 per bank), frequency/offset,
  FM/NFM/DMR, Low/Mid/High/Turbo power (1/2.5/5/7 W nominal), name, CTCSS/DCS,
  color code, time slot, TX contact index, RX group index, receive-only,
  talkaround, and 250 zones; VHF 136-174 and UHF 400-480 MHz
- Read/write policy: read-only (`NEWCHIRP_WRITE_DISABLED`); `sync_out` refuses
  before any radio I/O. Web Programmer profile `anytone-at-d878uvii-plus` is
  read-only too.
- Driver SHA-256:
  `f7c4a1f39d0dd931ec1015b4898bb0c22f761630bdbc9932f227053534f8aca8`
- Field request: forum topic "Can you configure a connection to Anytone
  AT-D878UVII PLUS" (2026-11-21); the owner's radio rebooted harmlessly when
  the D578 profile refused its identity and ended PC mode. Ledger
  `w-20261123-2772`.
- Hardware validation: first owner read 2026-12-27 (UID 1807):
  894 channels, which the owner says look like the radio. Not yet compared
  with the official CPS or qDMR; zones not confirmed.
- Next milestone: a physical read compared with the official CPS, then a
  controlled single-channel write and read-back before enabling writes
- 2026-12-19: when the identity belongs to another NewChirp AnyTone driver
  (D578UV/D578UV2/D578UV3/D578UVIII, D878UV2, D168UV) the error names the
  model to choose, e.g. "Choose the \"AnyTone AT-D578UVIII Plus\" model"
  (D578UV V111 read as a D878UVII, mailbox UID 1572). Ledger
  `w-20261219-7fa4`.

### AnyTone AT-D578UVIII Plus

- Maintained driver: `drivers/newchirp_anytone_d578uviii.py`
- Protocol notes: `docs/ANYTONE_D578UVIII_PROTOCOL.md`
- Transport: AnyTone D578UV serial protocol at 115200 8N1
- Implemented: 4000 conventional channel records, RX/TX frequencies,
  FM/NFM/DMR mode, power, names, CTCSS/DCS, color code, time slot, contact
  index, RX-group index, receive-only, talkaround, and 250 ordered zones
- Preserved but not edited: contacts, RX-group members, scan lists, optional
  signalling, APRS, encryption, call lists, and radio-wide settings
- Official CPS evidence: `AT-D578UV_PLUS_PC_SOFTWARE.zip`, CPS 1.21 executable
  SHA-256
  `47737a24a496efdfe4924419ad81ab91317abcf30618801b7a4b631801b6146b`
- Implementation references: REA 6.5.0/Ghidra 12.1.4 analysis of the official
  CPS, QDMR commit `fb9c96af53f646c0706fa360209b2e0e6cd79a08`, and public
  D578UVIII Plus codeplug commit
  `65ec2c0700fdaae027536aeaa90f92bf116386ee`
- Driver SHA-256:
  `c1405f878dd8fbabf986029eb551f75373f6b2ca882acce1b136b5af26f852a5`
- 2026-11-23 channel-bank correction: QDMR computes `0x00800000 + (i / 128)
  * 0x40000 + (i % 128) * 0x40` for the D868UV/D878UV/D578UV codeplugs
  (`d868uv_codeplug.cc:1618`, `d578uv_codeplug.cc:3415`); the driver used
  1000 channels per bank, which put channel 129 at `0x00802000`, the
  channel-extension area. Reads of channels 129+ were wrong and a write
  could have overwritten other channels' extension records. Now 128 per
  bank (desktop and Web Programmer). No hardware reports were affected.
- Known limitation: High and Turbo have the same wattage in the power list,
  so a Turbo channel edited here is written as High.
- Hardware validation: none
- Next milestone: physical channel/zone edit, upload, read-back, and comparison
  with the radio display and official CPS

### Yaesu FTX-1

- Maintained driver: `drivers/newchirp_yaesu_ftx1.py`
- Protocol notes: `docs/YAESU_FTX1_PROTOCOL.md`
- Transport: documented Yaesu CAT serial, auto-baud from 4800 through 115200
  on reads and writes
- Implemented: 999 live memories, frequency, 12-character name, every
  MR/MW mode code (LSB, USB, CW-U/L, FM, FM-N, AM, AM-N, RTTY-L/U, DATA-L/U,
  DATA-FM(-N), PSK, C4FM; a channel whose mode is unchanged is written back
  with its own code), standard repeater shift, CTCSS/DCS squelch type.
  Tone numbers are read but cannot be stored over CAT (see 2026-12-14)
- Not represented: nonstandard repeater splits and optional signalling
- Evidence: Yaesu FTX-1 CAT reference and public `cat-ftx1` commit
  `e77b599dbb27eff5b4bd49c01a689989cfcc9495`
- Driver SHA-256:
  `17f3925287ccfe9e0257e0cd7708019de2fb964565ce234ad2bed6aa61feaadd`
- Hardware validation: none
- 1.0.48 field correction: active-channel selection now reads with `MC0;`
  and sends `MC0nnnnn;` without waiting for a nonexistent response.
- 2026-11-29 write fix (field report, macOS 1.0.79, mailbox UID 1107): the
  radio answered `ID` but was silent for `AI0` and `MW`, and every write
  failed with "No response to FTX-1 CAT command MW...". The CAT reference
  lists `MW` as set-only, and all set commands are silent. `AI0`, `MW`,
  `MT` (tag write), `CT0n` and `CN0...` are now send-only, a `?;` answer
  fails the write, and every `MW` is verified with an `MR` read-back. `MW`
  P3 is the 0-9990 Hz clarifier; it was carrying the repeater offset
  (`+600000` for 2 m), so it is now always `+0000` and P10 alone selects the
  band-plan shift. `MT` tags are padded to 12 characters. The Web
  Programmer had the same faults plus the invalid `MC;` query and a
  one-byte CTCSS image field that clamped tones above 25.5 Hz.
- 2026-12-03 tone fix (field report, macOS 1.0.82, mailbox UIDs
  1206/1207/1210, radio firmware v0.1.8 / base v1.0.38): first hardware write
  of three TSQL repeaters kept frequency, name and shift, but tones read back
  as none and the write check failed. The read sent `CN0;`, which the radio
  refuses (`CN` reads are `CN00;`/`CN01;`), and `MW` P8 had Tone and TSQL
  swapped (P8 1 = ENC/DEC, 2 = ENC; `CT` uses the reverse). Desktop and Web
  Programmer fixed; tone storage through `MC`+`CT`/`CN` still unconfirmed.
- Hardware so far: frequency, name and repeater shift written and read back
  on a real radio (not yet power-cycled); tones not yet confirmed.
- 2026-12-06 erase (field report, Windows 1.0.87, mailbox UID 1308, radio
  ID 0840): a 25-channel CSV written over 62 stored channels stopped at
  channel 5, because clearing a memory sent `MW` with frequency 0 and the
  radio answered `?;`. The CAT reference has no erase command. Desktop and
  Web Programmer now keep such a channel, finish the write and list it
  ("cannot erase a memory over CAT"); the owner erases it on the radio.
- Known limitation: channels cannot be erased over CAT.
- 2026-12-12 tone storage (field report, macOS 1.0.92, mailbox UIDs
  1440-1442): three TSQL channels (88.5, 100.0, 192.8 Hz) kept name,
  frequency, shift and TSQL mode after a power cycle, but every tone read
  back as 100.0 and the radio's own display agreed. `MW` has no tone-number
  field and `CN` only changes the working state. The CAT reference's only
  store path is `AM` (MAIN-side to memory channel): the driver now selects
  the memory, sends `CT`/`CN`, stores with `AM`, falls back to `MA` (memory
  to VFO) + `CT`/`CN` + `AM` if `AM` is refused, writes the tag last, and
  reads the tone back (`MC` + `CN0x;`) before continuing. Trace labels now
  show five-digit reads whole (`MR memory=00001`, not `memory=000`). Web
  Programmer changed the same way. Not yet hardware-confirmed.
- 2026-12-14 AM withdrawn (field report, macOS 1.0.93, mailbox UIDs
  1459/1461): with the radio on its VFO at 3.573 MHz DATA-U, the first
  write selected memory 1 with `MC`, sent `CT`/`CN` and `AM`; `MC` does not
  put the main side into memory mode, so `AM` copied the VFO into memory 1
  (3.573 MHz, DATA-U, no tone). The tone check stopped the write there.
  Writes now send no `AM`, `MA`, `CT` or `CN`: `MW` writes frequency, mode,
  squelch type and shift, `MT` the tag, then the tone number is read back
  and a channel holding another tone is listed with the write ("set the
  tone on the radio") while the write continues. The same read showed
  DATA-U as FM: the driver knew six of the seventeen MR mode codes and
  read the rest as FM, so a write would have turned them into FM. All codes
  are now read (an unknown one stops the read), and an unchanged mode is
  written back with the radio's own code. `MW` trace labels show five
  digits. Web Programmer changed the same way (radio mode code kept in
  byte 29 of its browser image). Affected builds: macOS 1.0.93, Windows
  1.0.93, Linux 1.0.95 and the Web Programmer deployed 2026-12-13.
- Known limitation: tone numbers cannot be stored over CAT. Upstream CHIRP's
  clone-mode FTX-1 driver (block commands A0R/A0W over the Enhanced COM
  Port at 38400) stores the whole channel record including the tone.
- Next milestone: decide whether to move tone writing to the block
  transport; confirm on hardware that a write leaves the VFO and untouched
  memories alone
- Precedence (2026-11-28): upstream CHIRP after the pin adds a clone-mode
  `Yaesu_FTX-1` driver with the same ID. NewChirp's live CAT driver keeps
  the ID and replaces it on any pin (`test/newchirp_precedence_test.py`).
  Upstream FTX-1 image files cannot be opened by the CAT driver; opening
  one now explains that instead of failing with a NoneType error.
- 2026-12-16 memory without a mode (field report, Windows 1.0.94, mailbox
  UID 1500): the read stopped at memory 53 with "mode code '0', which
  NewChirp does not know". The CAT reference lists MR/MW P6 codes `0`, `G`
  and `J` as "-" (no mode). Such a memory now reads as mode Auto and is not
  rewritten while unedited; an edited Auto channel is skipped and reported
  ("Choose its mode"), since MW needs a mode. The Web Programmer shows it
  with its band's usual mode (FM from 30 MHz, else USB), keeps the record
  when unedited (the tag is still written) and writes the shown mode when
  edited. Yaesu publishes no free FTX-1 programming software (RT Systems
  YPS-FTX1 is paid), so the CAT reference is the evidence. Offline-tested.
- 2026-12-29 baud detection (field report, Windows 1.0.114, mailbox UID
  1900): the read stopped with "CAT identification was not received". `ID;`
  at 38400 was answered `?;` because the 115200 probe before it had left
  garbage in the radio's command buffer, and detection moved on. A `?;` now
  makes NewChirp ask again at the same rate. Also fixed in the FT-991/FT-991A
  driver and the Web Programmer. Offline-tested; not confirmed on a radio.

### Yaesu FT-991

- Maintained driver: `drivers/newchirp_yaesu_ft991a.py` (`YaesuFT991Radio`,
  a subclass of the FT-991A class)
- Protocol notes: `docs/YAESU_FT991A_PROTOCOL.md`
- Transport: the FT-991A's Yaesu live CAT serial, 4800-38400 auto-baud;
  identity `0570`. Either model stops at its sibling's clean ID reply and
  names the right model instead of probing other rates (2026-12-05 report:
  an FT-991 answered `ID0570;` at 38400 and NewChirp reported no rate)
- Implemented: same channel fields and write policy as the FT-991A
- Evidence: the CHIRP issue 2531 exchange capture (SHA-256
  `8ca3fe60db1ad2294c963ecc2db495d647fc32cda2ae6b801d1214935b9949c0`) is RT
  Systems programming an FT-991 that answers `ID0570`; its SPR/SPW traffic
  covers the visible/filled bitmaps at `0x3229`/`0x3239` and channel
  records from `0x3249`, and records 1-29 decode with the FT-991A offsets
  (frequency at 76, tag at 84, CTCSS index at 70)
- Channel range (2026-12-07, mailbox UIDs 1316, 1317, 1319): memories
  accept any receive frequency, 30 kHz-56 MHz, 118-164 MHz and
  420-470 MHz (FT-991/FT-991A specifications), not only the transmit bands,
  and frequencies are stored in hertz with no step check. Before this a
  462.6625 MHz GMRS channel ("out of supported ranges") or 5.3465 MHz
  ("no supported tuning step") stopped the whole live write. A channel the
  radio still cannot hold is now skipped and listed in the write summary
  (`newchirp_skip_channel`); the rest of the write continues.
- Hardware validation: none. macOS 1.0.85 owner (mailbox UID 1276/1278) has
  the radio on the rear CAT jack with an RT Systems cable at 38400. On
  1.0.89 the owner's writes identified the radio and exchanged SPR/SPW
  traffic before stopping at the channel checks above; no read-back yet.
- 2026-12-10 (macOS 1.0.92, mailbox UID 1395): three writes of 21 channels
  completed and the following read returned them at memories 2-22, so the
  radio holds them. The tab did not reopen at start-up (`'NoneType' object
  has no attribute 'timeout'`: the driver talks to the radio when created);
  the live snapshot now opens without a port. CHIRP's CSV sample channel 0
  (146.010 MHz) had also been saved into the snapshot; the live adapter now
  starts empty.
- Next milestone: owner write with the wider ranges, then a read-back after
  a power cycle

### Yaesu FT-991A

- Maintained driver: `drivers/newchirp_yaesu_ft991a.py`
- Protocol notes: `docs/YAESU_FT991A_PROTOCOL.md`
- Transport: Yaesu live CAT serial at 38400, 19200, 9600, or 4800 baud;
  identity `0670`. The driver probes the rate on writes too (the bridge
  only detects on reads; before 2026-12-03 a write opened at 38400 and
  failed on a radio set to another CAT rate)
- Implemented: 117 live memory channels, 12-character tags, frequency,
  repeater shift, FM/NFM, AM, LSB/USB, CW sideband, RTTY sideband, DATA
  sideband/FM, C4FM, CTCSS, and DCS
- Write policy: read/modify/write only validated channel pairs through
  documented/field-traced SPR and SPW commands; unknown channel bytes remain
  unchanged
- Safety limits: unsupported nonstandard split frequencies, per-channel RF
  power, and radio-wide DCS polarity are not modified
- Evidence: Yaesu CAT reference SHA-256
  `52164f737e37a3ffc8276eccedf8ecb524607198c38d386ae4ff7b2fc1d60c95`,
  Gil Kloepfer memory map revision 0.7f SHA-256
  `dc72359ca2c5b983b5821a727c0b5f62a5d9b7b87461259765bcf4d450e26e5c`,
  SPR/SPW pseudocode SHA-256
  `ae87abeac11960fcd65a18ae0d1bb00e39cfd1649b0e6e651844d9610a8c5bee`,
  and CHIRP issue 2531 packet capture SHA-256
  `8ca3fe60db1ad2294c963ecc2db495d647fc32cda2ae6b801d1214935b9949c0`
- Driver SHA-256:
  `784440ff17a1023782da6c002398150f89bdcbcc53de4b023b178eba085b5f01`
- Hardware validation: Windows 1.0.82 owner report (mailbox UID 1219): a
  read completed; the write failed on identification at 38400 (4 garbled
  bytes), fixed by probing the rate on writes. No write confirmed yet
- Next milestone: physical read-only comparison against the radio and an
  existing programmer, followed by one inactive-channel write and read-back
- 2026-12-08 (mailbox UID 1355): a channel in DATA-USB stopped a read with
  "not in valid list". Radio modes now use CHIRP's names: CW-USB `CW`,
  CW-LSB `CWR`, RTTY-LSB `RTTY`, RTTY-USB `RTTYR`, DATA-USB and DATA-LSB
  `DIG` (a write keeps the channel's existing DATA sideband; a new DIG
  channel is DATA-USB), DATA-FM `PKT`, C4FM `DN`. Offline-tested; driver
  SHA-256 `f3b16cf0d310eba18aef0b69a5a3c44ce12b9f4d47760ba14a6d488a45b74b97`.

### TYT MD-UV380

- Maintained driver: `drivers/newchirp_tyt_mduv380.py`
- USB transport: `scripts/newchirp_usb_dfu.py`
- Protocol notes: `docs/TYT_MDUV380_PROTOCOL.md`
- Transport: ST DfuSe USB `0483:DF11`, 1024-byte blocks, with libusb
- Implemented: two complete codeplug segments, 3000 conventional channels,
  frequencies, FM/NFM/DMR mode, power, UTF-16LE names, CTCSS/DCS, color code,
  time slot, contact/group indexes, receive-only, talkaround, and 250 zones
- Frequencies: BCD in 10 Hz units, so the driver declares no tuning-step
  grid (`has_nostep_tuning`); 6.25/12.5 kHz GMRS and narrow channels are
  accepted (2026-11-28, mailbox UID 1105: GMRS starter refused with
  "Tuning step 2.50 not supported")
- Preserved but not edited: contacts, RX-group members, scan lists, optional
  signalling, APRS, encryption, buttons, and radio-wide settings
- OpenGD77 firmware (2026-12-27): a radio running it answers the same DFU
  commands but uses its own codeplug layout. The desktop and Web Programmer
  now refuse it on read, on opening an image, and before any erase. Checked
  against one owner's image; not yet tried on a physical radio.
- Evidence: official MD-UV380 CPS 2.42 executable SHA-256
  `62aa2101f75368ba61082fe3ceb999aa20573897f7b86a1ab616e47b390612bc`,
  REA 6.5.0/Ghidra 12.1.4, editcp commit
  `64fc5857ef0f33c1363a6e5d138964c9c21f663c`, and QDMR commit
  `fb9c96af53f646c0706fa360209b2e0e6cd79a08`
- Driver SHA-256:
  `37626dfbf0a556cd9f02bc7712c5581e805e7e39d1debe6fda4e9b1d87121f81`
- USB transport SHA-256:
  `b1580f7f518810e959c653ddd517c929caad1e25392820052b5430dca47b6b15`
- Saved interface: the port is `usb-dfu:<bus>:<address>`, and the address
  changes whenever the radio re-enumerates. When the saved address is gone,
  the transport uses the only DFU radio connected, and asks for a refresh
  when there are several (2026-11-29 macOS 1.0.80 report, mailbox UID 1122:
  read worked, a write minutes later said "interface was not found").
- Hardware validation: full read on macOS 1.0.77 (2026-11-27, mailbox UIDs
  1083/1085; two reads of the same radio match byte for byte apart from one
  edit). Write not yet working: both writes stopped with libusb "Pipe
  error" (USB stall) before any erase, and the radio's codeplug was intact
  afterward.
- Write transport (2026-11-28, ledger `w-20261128-e650`): aligned with
  dmrconfig `dfu-libusb.c` and QDMR `tyt_interface.cc`: only dfuIDLE counts
  as ready (download/upload-idle states are aborted), erase re-enters
  programming mode first, control transfers wait up to 30 s, and a stall on
  the status poll after an accepted page erase is retried once after 1 s
  (QDMR ignores those errors). A refused erase or write stops with its
  address in the message. Like dmrconfig and QDMR, the 64 KiB page at 0 is
  erased and rewritten from 0x2000.
- Next milestone: physical identify/read/edit/write/read-back test and
  libusb-runtime validation in native platform release builds
- Identity: the 0xA2 identity upload asks for 64 bytes and accepts a shorter
  reply, as dmrconfig's identify() does; the model name is in the first 32
  bytes. A 2026-11-25 macOS report (INBOX:986) got 32 bytes and stock-strict
  handling stopped the read. Memory reads still require full blocks.

### Retevis RT22

- Maintained file: `drivers/newchirp_retevis_rt22.py`; replaces
  `retevis_rt22._rt22_enter_programming_mode` in place for the plain
  `Retevis_RT22` model only. KD-C1, RT22FRS, RT622, BF-T20 and the other
  RT22-family models keep CHIRP's ID list.
- Driver SHA-256:
  `77433ffc6919b2b81628af26f7adfb4f527407d745b5e84fad6d30eba495930c`
- Field issue (ledger `w-20261121-badb`, INBOX:871/875): 2025 RT22 units fail
  "Radio identification failed" in NewChirp and stock CHIRP while older units
  read; upstream CHIRP #6747 has been open since 2019.
- OEM evidence: Retevis "RT22-Programming-Software" (retevis.com, listed
  2025-10-31; ZIP SHA-256
  `acefd8d334c55ec34edd0b05de4dc74c115d5ab70073084c9bc2d52b2f08f68d`),
  installer `RT22-DSETUP-V1.05.EXE` (SHA-256
  `8fe80ec050b121a9cffdfd9a507a4020226b64bcab33bba9aa05d20cfbae58f1`), main
  MFC program (SHA-256
  `6c0c179ccf5da02d737374b10d54dc7efc4289ca86db2d890982d1df839a4ea4`).
  Disassembly at `0x4022CC`: `PROGRGS` with up to 10 tries for `06`, then `02`
  and an 8-byte read (500 ms); it fails only on no reply or fewer than 8
  bytes, sends `06`, and reads memory. The ID buffer is overwritten by the
  first `R` reply before any comparison. Writes are `W <addr> 10` up to
  `0x3F0`, the same `0x400` bytes CHIRP reads.
- Change: the plain RT22 accepts any complete 8-byte ID (unknown IDs are
  logged); a short reply reports its bytes. CHIRP's extra `07`/`4E` step,
  which the Retevis software does not send, is kept because older units
  answer it; if a newer unit refuses it, that step is the next suspect.
- Tone OFF (2026-11-23, INBOX:925): the Retevis software writes "no tone" as
  `FF FF` (`0x40DAAE`/`0x40DBA4`), as stock CHIRP's `tone_init=0xFFFF` does
  on the desktop. The Web Programmer wrote `00 00`, and a 2025 unit then
  stayed muted on those channels as if a tone were set. Web fix `b89bf7a`
  writes `FF FF` and repairs `00 00` on channels in use. The Retevis
  software also writes the identity block at `0x000` and checks a 6-byte
  password at `0x360` before writing; it never changes channel bytes 12, 14
  or 15.
- Hardware validation: none.

### Radtel RT-1000 Pro

- Maintained file: `drivers/newchirp_radtel_rt1000pro.py` (driver ID
  `Radtel_RT-1000_Pro`, the same ID and 1 MiB image as the third-party GPL
  module github.com/RevEngOps/CHIRP-Radtel-RT-1000-Pro-Plugin, whose code is
  not used). Driver SHA-256:
  `916a1727eba1d2a622424504764fefd5f08358f1e91222c4beccd7ad17e36ef6`
- Request: forum (Windows module-loading thread, ledger `w-20261225-2d84`).
  Not in the pinned CHIRP catalog.
- OEM evidence: Radtel RT-1000 Pro CPS V1.09 260806
  (`afa7470c134255418d6a81e2a8658e0706c67f47509022ec66c9d5677fd54804`) and
  V1.06 260611 (`eb13a5f61780bf5c12719ae9e427fa748778af62152b16475bb0db5d9f5c4cf2`)
  from radtels.com, decompiled (.NET), not run; identical serial code. Full
  contract in `docs/RADTEL_RT1000PRO_PROTOCOL.md`. Static evidence only. The
  connect/end commands and `R`+block+sum8 framing are the same as CHIRP's
  hardware-used Radtel RT-880G driver.
- Read: the CPS's 187 blocks in CPS order; replies checked for length,
  checksum and block number, each block re-requested up to three times; END
  always sent. No identity check exists in the CPS; the radio's password is
  checked only by the CPS, so reads are never refused.
- Write: disabled. Blockers: the CPS writes the scan "Remove" flag to channel
  byte 3 bit 7 but reads bit 6; unknown radio-owned areas (block 0,
  0x1C000-0x1C0FF, block 964, block 1019, settings bytes 960-1023). The CPS
  sequence (read block 0 and 8, then 186 frames; settings merged with the
  radio's password and bytes 960-1023) is implemented and tested offline.
- Web Programmer: `radtel-rt-1000-pro` (`lib/radtel-rt1000pro-web.ts`), same
  read and read-only policy.
- Tests: `test/radtel_rt1000pro_driver_test.py` (fake radio, 9 tests).
- Hardware validation: none. Next milestone: an owner's full read, with one
  channel set to skip on the radio, to settle the skip bit; then enable writes.

### Retevis H777D (FRS) and H777D PMR

- Maintained file: `drivers/newchirp_retevis_h777d.py` (driver IDs
  `Retevis_H777D` and `Retevis_H777D_PMR`). Driver SHA-256:
  `ccb50ecc9330142ae60b19645def25dd831e609b9100972745af63692fbd72fd`
- Request: YouTube comment on the NewChirp channel (ledger
  `w-20261224-ba01`). Not in the pinned CHIRP catalog.
- OEM evidence: Retevis H777D-FRS and H777D-PMR programming software 0509,
  decompiled from the .NET program; hashes and the full wire contract are in
  `docs/RETEVIS_H777D_PROTOCOL.md`. Static evidence only.
- Read: the 40 CPS blocks (0x0000-0x00FF, 0x0800-0x10FF), headers and ACKs
  checked. Write: exactly the CPS frame list; empty channels as one `FF`
  byte, names always as full rows (the CPS's single-byte name clear would
  leave a stale tail).
- Frequency, duplex, offset and bandwidth are fixed per channel, as in the
  CPS; the PMR variant also keeps power fixed. Radio settings are read and
  written back unchanged, not edited.
- Web Programmer: `retevis-h777d` and `retevis-h777d-pmr`
  (`lib/retevis-h777d-web.ts`), same frames and policy.
- Channel frequencies accept 2.5, 6.25 and 12.5 kHz steps. Until
  2026-12-25 the driver used CHIRP's default step list (5 kHz and up) and
  refused PMR446 channel 1 (446.00625) on write (mailbox UID 1721).
- Write reply (2026-12-30, mailbox UID 1918): the radio answered `00` to the
  second row and NewChirp stopped. The CPS accepts `06` or `00` and pauses
  about 35 ms per row; both drivers now do the same. Offline-tested only.
- Tests: `test/retevis_h777d_driver_test.py` (fake radio, 10 tests).
- Hardware validation: a full read of an H777D PMR (16 channels) completed
  on Windows 1.0.101 (mailbox UID 1721); the write was stopped by the step
  check above. Next milestone: a channel edit that reads back after a power
  cycle.

### Retevis RA87

- Maintained file: `drivers/newchirp_retevis_ra87.py`; it replaces
  `retevis_ra87._enter_programming_mode_download` in place, so the
  `Retevis_RA87` IDs and images are unchanged.
- Driver SHA-256:
  `c55ada0767c973f21c643f709c82ae0956dd8bf75913f4bc23871336d759c615`
- Field issue (ledger `w-20261122-8452`, INBOX:888): "Radio identification
  failed" after `PROGRAM` (echo + ACK) and `0x02` (echo + 8-byte ident). The
  ident bytes are not in the 1.0.66 trace.
- OEM evidence: Retevis RA87 CPS `RunApp.exe` (VB6) inside
  `ra87-programming-software_20251104150930_0234.zip` (SHA-256
  `54d14be98e42274419946de60ccf998f19114ae47d69b98f347bf02c7fdf8eb0`; an
  Advanced Installer bootstrapper whose payload's first 512 bytes per file
  are XOR 0xFF). Its command scripts give the read handshake as
  `TX PROGRAM RX 06 TX 02 RX VA*8 TX 06 RX 06` (any 8 bytes) and identify the
  model with `TX 52 1F 05 01 RX 57 1F 05 01 <5A|79|A5>`. The exit script
  `45 5A A5 32 23 45 F2` equals CHIRP's `CMD_EXIT`. The three model values sit
  next to the 134-176, 340-400 and 400-480 MHz range strings in that order;
  the A5/400-480 pairing is static string-table evidence, corroborated by the
  CHIRP sample image and the stock upload check, not by disassembly.
- Change: the 8-byte ident is the image's 0x1F00-0x1F07 block (CHIRP's sample
  holds `FF FF FF FF FF A5 2C FF` there), so the download accepts any ident
  whose byte 5 is A5. 5A/79 are refused by band name; anything else reports
  the bytes. Everything after identification is the stock sequence.
- Hardware validation: none. Next: the reporter's 1.0.68 trace or a read on
  the fixed build.

### Baofeng UV-5R Mini

- Maintained file: `drivers/newchirp_uv5r_mini.py`; sets
  `UV5RMini.download_function`. `UV-5G Mini` (a subclass) keeps the stock
  read.
- Driver SHA-256:
  `241f80a303405a2201aeb001cfbd97dbb35ab43124908326729f549b82b8de89`
- Field issue (ledger `w-20261122-e807`, INBOX:885/886): about 75 blocks read
  normally, then one block request got no reply and the read failed. A first
  attempt on another port got `P` (the handshake echoed), so that port was
  not the programming cable.
- OEM evidence: Baofeng UV-5R Mini CPS v1.0.7
  (`Baofeng_UV_5R_Mini_CPS_V1.0.7.zip`, SHA-256
  `f96977b15bd9859fc53d0fe432ea48d4c4994074de73555ce8615d3d9e38f607`), .NET,
  decompiled `KDH.Communication.Read`: `52 hi lo 40`, wait for 68 bytes, a
  1 s timer resends the same request up to five more times
  (`timesOfRetry = 5`); address walk 0x0000-0x803F, 0x9000-0x903F,
  0xA000-0xA1BF, matching CHIRP.
- Change: each block is requested up to six times, the input is flushed
  between attempts, and a final failure names the block. Upload is stock.
- Handshake (2026-11-24, ledger `w-20261124-87c9`, INBOX:948/950): two more
  owners got `P` (0x50) as the first handshake byte; one read a UV-5RM on the
  same cable and port right after. CPS v1.0.7 `KDH.Communication.HandShake`
  (`STEP_HANDSHAKE_2`) reads one byte at a time and ignores anything that
  is not 0x06, so a stray byte or an echoed command is skipped and a later
  ACK is accepted; its 1 s timer resends the code up to five times. The
  UV-5R Mini now uses `drivers/newchirp_uv5rm_plus.py`'s handshake retry,
  which also reads up to 24 more bytes in that second looking for the ACK.
  If all five attempts hear only the echoed `PROGRAMCOLORPROU`, the error
  says the plug is not fully in (or the radio is off) instead of
  "Unexpected response". This applies to every model in that module's
  `RETRY_MODELS` (UV-5RM Plus, UV-5RH, UV-32, UV-5R Mini).
- Late reply bytes (2026-12-27, ledger `w-20261227-2eb5`, mailbox UIDs
  1782/1787/1788): two macOS owners, after several good writes, got
  `00 00 0e 06` for the code and 13 of 16 bytes for `F`, on every attempt.
  The end of one `F` reply seems to arrive with the next command. CPS v1.0.7
  keeps the bytes and resends `F` after 1 s, up to five times, and ignores
  a block that does not start with 0x52. The Mini now does the same, clears
  leftovers between steps, and after a slipped handshake must read one block
  whole before any read or write continues; otherwise it stops with nothing
  changed. Why the replies slip (radio, cable or macOS driver) is unknown.
- Hardware validation: none.

### Yaesu VX-170 / VX-177

- Maintained file: `drivers/newchirp_yaesu_vx170.py`; `VX170Radio` and
  `VX177Radio` replace the stock registrations, keeping the `Yaesu_VX-170`
  and `Yaesu_VX-177` IDs.
- Driver SHA-256:
  `8bbc373d93ef8ee955646c509a4685487430666bff3e05fc8ac5841359b527f1`
- Transport: unchanged stock CHIRP Yaesu clone (FT-7800 family, 6057 bytes).
- Field issue (ledger `w-20261122-28ff`, INBOX:893): a 193-channel codeplug
  from another tool downloaded, then decoding failed with "list index out of
  range". The memory `tmode` field is 3 bits but stock `TMODES` lists five
  values, so `self.TMODES[_mem.tmode]` overflows on 5-7 (the same traceback
  is in upstream CHIRP #11624's debug log; upstream master is unchanged).
- Evidence for 5-7: the VX-170 manual's Set Mode Item 44 SQL.TYP lists OFF /
  TONE / TSQL / REV TN / DCS, then, with Item 43 SPLIT on, D (DCS encode
  only), T DCS and D TSQL; CHIRP's FT-60 driver (same generation, same
  `tmode:3` layout) maps 5-7 to `DTCS->`, `Tone->DTCS`, `DTCS->Tone`. No
  Yaesu CPS exists for this radio (only RT Systems ADMS-VX170), so there is
  no CPS or OEM-capture evidence. EPCS (ECS) is not mapped.
- Change: raw 5-7 decode as CHIRP Cross with those cross modes and encode
  back to the same raw value; 0-4 use the stock code unchanged. Offline tests
  use a synthetic image (CHIRP ships no VX-170 sample).
- Hardware validation: none. The reporter's image has been requested to
  confirm which values their channels hold.
- Next milestone: decode the reporter's image; then a physical read and an
  unchanged write/read-back.

### Yaesu FTM-7250D

- Maintained file: `drivers/newchirp_ftm7250.py`
- Driver SHA-256:
  `0c62595012849167149afe5893bfeda18b31007bbbf9fa0d5e82f04b3ff96ded`
- Experimental prompt: added 2026-12-12 so the desktop warning matches the
  website's experimental label (`scripts/check_website_catalog.py`).
- Transport: pinned CHIRP Yaesu clone serial at 38400 8N1
- Read policy: stock `ftm7250d.py` image layout and 199-memory decoder
- Field issue: the 2026-11-10 report from `[redacted-email]` showed
  that selecting Low power programmed High. The pinned driver's decode path
  treats stored codes 1/2/3 as Low/Mid/High, but its inherited write helper
  encoded them in reverse.
- Change: NewChirp overrides `_encode_power_level()` so Low/Mid/High write as
  1/2/3. The bundled FTM-7250D image test verifies all three values round-trip.
- Settings: the pinned CHIRP driver does not implement radio-wide settings;
  NewChirp reports that state rather than treating it as a failed read.
- Hardware validation: Radio-Club Cyrano reported real FTM-7250D programming
  before this correction. A physical Low/Mid/High write and radio-display check
  after the fix is pending.
- Follow-up: the 2026-11-18 report confirmed that removed channels still
  survived an upload and that transmit-power controls disappeared after a CSV
  replacement. The CSV path incorrectly discarded the selected radio's
  capability set, which hid power controls on every channel. Full-image
  uploads now also derive their clear set from every in-range location absent
  from the active library instead of relying only on tracked removals.
- Next milestone: the reporter verifies power labels on a harmless channel,
  then reuses the corrected image to confirm removed memory slots are erased.

### Yaesu FTM-150R/E/ASP

- Maintained driver: `drivers/newchirp_ftm150.py`
- Device help: SCU-56 USB cable or CT-163 serial cable on the DATA jack
- Image model: `AH086`, based on the ADMS-17 v1.0.1 default image
- Transport: FTM-300DR family clone transport at 38400 8N1
- Implemented: channel read, channel write, standard channel fields
- Intentionally omitted: APRS, GPS, and digital settings
- Required validation: complete radio download, controlled channel edit and
  upload, then restore from a microSD ALL backup
- Current gap: no repository record yet confirms hardware validation of this
  NewChirp-maintained layout
- Precedence (2026-11-28): upstream CHIRP after the pin adds its own
  `Yaesu_FTM-150E` driver. NewChirp's driver is also registered as
  FTM-150E (same AH086 radio), so ours replaces upstream's on any pin
  (`test/newchirp_precedence_test.py`). Web Programmer profile
  `yaesu-ftm-150e` added with the same read/write policy.

### Yaesu FT-1D/2D/3D/5D clone-read timing

- Maintained file: `drivers/newchirp_yaesu_clone.py`
- Scope: the shared upstream CHIRP Yaesu clone reader used by the FT-1D,
  FT-2D, FT-3D, and FT-5D families
- Transport: 38400 8N1 clone serial with the radio in CLONE mode
- Implemented: completion-first receive handling, a five-second idle limit,
  and multi-bank mapping classification for the radios whose CHIRP bank model
  stores independent membership lists
- Read/write policy: channel image layout and radio-specific fields are
  unchanged. The compatibility layer corrects bank-model metadata so a
  channel may remain in multiple radio banks instead of being rejected.
- Evidence: upstream CHIRP `yaesu_clone.py` and the 2026-10-29 NewChirp 1.0.23
  report from [redacted-email]. The FT5D completed its Send operation after
  a 3.2-second final chunk, but the upstream reader checked its two-second
  timeout before recognizing that the requested byte count was complete.
- Field evidence 2026-11-01: a macOS FT-5D write was rejected because channels
  34 and 38 were present in multiple banks. The upstream `FT1BankModel` and
  `FT2BankModel` contain independent per-bank channel lists but were declared
  as single-bank models. The compatibility override now marks those models as
  multi-bank and corrects FT-5D clone instructions to use `[F MENU]`.
- Early key press (2026-12-17, mailbox UIDs 1477, 1517; VX-5 on COM1):
  serial settings match CHIRP, but NewChirp opens the port a few seconds
  after the read starts, so a [VFO(DW)SC] press in that gap loses the first
  block and leaves the radio waiting for an ACK. When the first read times
  out, NewChirp now keeps acknowledging blocks until the radio goes quiet
  for 1 s, then shows the "Radio is ready" cue again and reads once more.
  Applies to every radio using `yaesu_clone._clone_in`; a silent radio
  behaves as before. Offline-tested with a simulated one-wire VX-5. Driver
  SHA-256 `7d40c6c7188c430ac0280b148d7c67492c7a6e07ea89dfd32c522bcb8f3310c3`.
- Longer listening and VX-8 cable (2026-12-27, mailbox UID 1770; VX-8R on
  Windows COM5): the radio sent nothing during the single 15 s window and
  our ACK came straight back. After a silent window NewChirp now repeats the
  cue and listens 45 s more, without sending, on every radio using
  `yaesu_clone._clone_in`. VX-8R/DR prompts now say MIC/SP jack (VX-8R
  manual, page 135); only the VX-8GR/GE clones through a DATA jack (VX-8GE
  manual). The VX-8 uses separate TX and RX lines, so a 2-wire VX-7 style
  cable is unsuitable (help file of G4HFQ FTBVX8, installer SHA-256
  `419488d418e15159c5593621bc8dc19d0f1dca5f52278090561247bd9243f256`; the
  licence forbids decompiling, so only its help was used). The VX-8 failure
  message explains this. The cable is the likely cause of the report, not a
  confirmed one. Offline-tested only. A VX-8DR owner read 103 channels with
  the same clone code on macOS 1.0.24 (mailbox UID 174).
- Driver SHA-256:
  `b16870ff311c6bfc125b30dd437bb3ebac1800b27288a3da31619229669a34ae`
- Hardware validation: a VX-5 owner read the radio with 1.0.96 after waiting
  for the ready cue (mailbox UID 1557). None for the 45 s listening window.
- Next milestone: FT5D owner retests the multi-bank write in the next normal
  build and confirms the bank memberships survive a radio read-back.

### Yaesu FT2D/FT3D/FT5D squelch types

- Maintained file: `drivers/newchirp_ft5d_compat.py`, SHA-256
  `a200dd59f9ccfb829dca99428bece3efa306cdbdd7fb2141b06c1c83de6a3703`
- Report (2026-12-30, mailbox UID 1927): an FT5D channel with squelch type 8
  failed with "list index out of range"; the other channels read.
- Change: types CHIRP has no name for read as no tone and are kept on write
  unless the tone mode is changed. An unused slot starts at no tone. Layout,
  transport and all other fields stay stock. Web Programmer keeps the stored
  type the same way.
- Tests: `test/yaesu_ft5d_compat_test.py`; the owner's file decodes and keeps
  the type. Hardware validation: none.
- Next milestone: find out what type 8 is called on the radio.

### Radtel RT-950

- Maintained driver: `drivers/newchirp_rt950.py`
- 2026-11-23 tone decoding (INBOX:919): mirrors the CPS exactly
  (`GetQTInfo_HexToStr`): a zero high byte is a 1-based DCS index, otherwise
  CTCSS with a low byte of `00`/`FF` meaning OFF. Previously `0x0800`-style
  words decoded as tones, and a channel holding `0x5750` (shown as "2235.2"
  by the CPS too) stopped the whole read; out-of-list tones now read as none
  (driver is read-only). Web Programmer decoder updated to match.
- 2026-12-17 experimental write (ledger `w-20261217-8b67`, promise in
  Sent:282 after the owner confirmed reads in INBOX:423): `WriteRadioData`
  of the official CPS 1.3.0 traced statically (ILSpy decompilation, IL
  checked for `SetCHOtherInfo_Parameter`). Same 249 blocks as the CPS read,
  `0x57` (APRS `0x58`), one `0x06` per block, no resend, about four seconds
  per ACK, `E` after the last ACK, no checksum. The read now includes the
  APRS block (`0x54`), so images are `0xC180`; older `0xC100` images open but
  cannot be edited or written. Unedited channels and settings blocks are
  written back byte-for-byte; edited channels use the CPS encoder (byte 15
  bit 1 always set, as the CPS does). A radio reporting `RT-950` (an RT-950
  Pro, INBOX:309) is refused before any memory write. After `E`, NewChirp
  waits two seconds, starts a new session and compares all 960 channel
  records with what it wrote.
- Correction: byte 15 bit 1 is not a transmit-disable flag (the CPS always
  writes it set and ignores it on read). The "Transmit enabled" extra was
  removed; TX off is Duplex "off" (empty TX frequency). PTT ID and signalling
  group now use the CPS labels (OFF/BOT/EOT/BOTH, 1-15).
- Protocol notes: `docs/RT950_PROTOCOL.md`
- Evidence: official RT-950 CPS v1.3.0, native .NET metadata and CIL
- CPS artifact SHA-256:
  `605054c46ec17520b0f79b78585c3be431a6dcb95164dc638985455e813d7a1e`
- Transport: CHIRP serial path at 115200 8N1 with RTS/DTR asserted and no
  hardware or XON/XOFF flow control
- Implemented: 960 channel records, frequencies, duplex, CTCSS/DCS, mode,
  power, scan-skip, GB2312 names, and documented channel extras
- Read strategy: 248 verified 128-byte blocks over CPS memory ranges through
  `0xC0FF`
- Read/write state: read implemented and confirmed by an owner with the
  Radtel USB lead (INBOX:423); write implemented as experimental, offline
  replay only (`test/rt950_driver_test.py`), no physical write yet
- Hardware validation: a connected FTDI port opened but did not answer the
  RT-950 handshake, so no physical read has completed
- Diagnostics: a 2026-10-31 macOS report received the expected one-byte ACK,
  16-byte `F` reply, and 12-byte `M` reply on the first handshake attempt,
  then the driver retried and replaced the deterministic model mismatch with
  a later no-response error. The driver now retries only genuine
  `RadioNoResponse` failures, so a model mismatch reports the actual received
  model code immediately.
- Field evidence 2026-11-01: a macOS RT-950 read received `RT-950` from the
  model command after the `BT-9000` handshake was acknowledged. Both identity
  strings are now accepted as the same read-only RT-950 protocol; writes
  remain disabled until a complete physical read is validated.
- Field evidence 2026-11-02: a macOS 1.0.36 read completed the handshake and
  model alias, then received no bytes for the first 128-byte read block before
  the old two-second timeout. Re-analysis of the exact official CPS v1.3.0
  artifact recovered two missing facts: flow control is disabled, and a
  randomized 25-byte `SEND` authentication packet must be acknowledged before
  reads. The driver now performs that exchange, decrypts returned payloads with
  the selected session symbol, and allows the Web Programmer's 3.5-second
  block response window.
- Frequency encoding: receive and transmit frequencies are four little-endian
  base-100 fields. A 2026-11-02 field report showed `462.575000` MHz rendered
  as `7.525460` MHz because the bytes were decoded in the wrong order.
- Driver SHA-256:
  `ab88ed02ec34495415c7acb2e0e63248f85644f406984a3a9478b75f889baa7b (2026-12-17 write)`
- Next milestone: the owner reads, saves a backup, edits one empty channel,
  writes, and confirms the automatic read-back, then power-cycles and reads
  again (see the owner test steps in the 2026-12-17 handoff). A pass
  graduates core read/write; a read-back difference keeps writes
  experimental and needs the saved images

### Radioddity TRIVOX

- Added 2026-12-23 (ledger `w-20261221-7638`; older duplicate
  `w-20261217-c552`). The owner read a TRIVOX successfully with the
  RT-950 Pro profile; 8 channels at 800 MHz were flagged out of band
  because the Pro profile's bands stop at 580 MHz (mailbox UIDs
  1635/1644/1645).
- Maintained driver: `drivers/newchirp_rt950pro.py`, class
  `RadioddityTrivoxRadio` (`Radioddity_TRIVOX`), a subclass of the RT-950
  Pro class. Only vendor/model, prompts, messages and bands differ.
- Evidence (E1 static): Radioddity download page,
  `Radioddity_Trivox_CPS_V1.3.3.rar` SHA-256
  `0144e2e7aad3575db9e35090b187992822873cca8cf54e757d34fbc96a0027b8`,
  `BT-RT950PRO_CPS.exe` SHA-256
  `1678ff7570ae560e8bc25567bfd8472c95f32e80d973d874586d0d653eb9b612`.
  Decompiled, it differs from the Radtel Pro CPS 1.3.3 (`1a20aa53...`) only
  in `FormAbout` (branding index 5, "Radioddity Trivox_EnCPS") and three
  forms that hide FHSS, encryption and RX-modulation columns and two key
  options. `RWDataOperation`, `ChannelData`, `FreqHelper` and all data
  classes are identical: handshake `PROGRAMBT9000U`, model code `RT-950`,
  the same 272-block read/write map, encoder and ACK/retry rules.
  Firmware `Radioddity Trivox v1.0.BTF` carries the `RT-950` model string.
  Notes: `build_support/trivox/REA_TRIVOX.md` (local).
- Bands: CPS `FreqHelper` 18 <= f < 1000 MHz (same as the Pro). The
  TRIVOX manual (2026-08-22) lists 18-64 (27 MHz TX/RX), 64-136 RX only,
  136-580 TX/RX, 760-999 TX/RX; NewChirp uses those ranges.
- Zones: function settings part 1 byte 6 selects Zone CH Mode (10 zones of
  99) or All CH Mode (990). Zone *n* is channels 99(*n*-1)+1 to 99*n*;
  NewChirp numbers channels as All CH Mode does. Zone names at 0xC000
  are kept but not edited.
- TRIVOX CPS 1.4.2 (with firmware v1.0, 2026-12-01) adds a 256-entry
  contact list read/written with `0x54/0x58` at 0x1000-0x2FFF after APRS.
  NewChirp follows the 1.3.3 map and does not read or write contacts, so a
  NewChirp write leaves them untouched.
- Read/write policy: same as the RT-950 Pro (USB writes experimental with
  read-back verification; Bluetooth read-only).
- Physical validation: read confirmed only through the RT-950 Pro class on
  one TRIVOX (same code path); no TRIVOX write.
- Next milestone: the owner reads with the TRIVOX profile and confirms the
  800 MHz channels; then a channel write that reads back after a power
  cycle.

### Radtel RT-950 Pro

- **Write pause 2026-11-20, lifted the same day.** An owner reported that
  the RT-950 Pro beeped on PTT and would not transmit after a NewChirp write
  (INBOX:849, ledger `w-20261120-9877`), so writes were suspended on desktop
  and in the Web Programmer. REA of the Pro CPS 1.3.3 (`BT-RT950PRO_CPS.exe`
  SHA-256 `1a20aa53...`) showed NewChirp's channel encoder matches
  `SetCHInfo_Parameter` byte for byte, the CPS accepts TX at 18-1000 MHz
  with no amateur-band limit, and no radio-wide setting blocks transmit; the
  only per-channel TX-off is a blank TX frequency (Duplex "off"). The owner
  then found his channels had transmit off; after turning it on and
  re-writing, the radio transmits on 156.800 MHz (INBOX:853). Cause: TX-off
  channels, not the write. The write confirmation now lists receive-only
  channels, the marine template explains its receive-only default, and the
  write prompt mentions TX off. An earlier amateur-band TX warning
  (8a815371) was reverted as unsupported by the CPS.
- Maintained driver: `drivers/newchirp_rt950pro.py`
- Protocol notes: `docs/RT950PRO_PROTOCOL.md`
- Separation: distinct `Radtel_RT-950_Pro` model; the base RT-950 has its
  own CPS 1.3.0 write path and refuses to write a radio reporting `RT-950`
- Evidence: Radtel RT-950PRO CPS V1.3.3 (2026-06-22) from radtels.com.
  Archive SHA-256
  `96bf4f13089dd401e74f91d7a7c32d56d98300c1fb03daf2798b40d43fd5191f`;
  `BT-RT950PRO_CPS.exe` SHA-256
  `1a20aa5390345f879f64cfe8d3a299671ca0fb975c38bb191958840e9fa6441d`;
  traced `KDH.RWDataOperation` (`HandShake`, `ReadRadioData`,
  `WriteRadioData`, `Set/GetCHInfo_Parameter`) and `ChannelData`
- Transport: shared RT-950/BT-9000 handshake at 115200 8N1 with a 3.0-second
  initial ACK window; writes require model code exactly `RT-950` (the base
  radio reports `BT-9000`)
- Map: 272 blocks in CPS order: `0x52/0x57` 0x0000-0x7FFF (990 channels),
  0x8000, 0x9000, 0xA000-0xA17F, 0xB000-0xB0FF, 0xC000-0xC0FF (zone names),
  0xD000-0xD2FF, then APRS `0x54/0x58` 0x0000. Image 0xD380 with APRS at
  0xD300; legacy 0xD300 images open read-only
- Implemented: 990-channel decode and CPS encoder (frequency, tones, power,
  scramble, encryption, BCL, scan, AM, bandwidth, FHSS code in CPS byte
  order, PTT ID BOT/EOT/BOTH, signalling group 1-15, GB2312 names);
  6.25/12.5 kHz steps accepted
- Read/write policy: writes enabled as experimental. Every block is written
  with one `0x06` ACK, up to three resends after 1 s, then `E`; blocks not
  edited are written back byte-for-byte. Refused for a non-`RT-950` model or
  a legacy image before any write byte is sent
- Evidence levels: E1 static CPS trace; E2 replay in
  `test/rt950pro_driver_test.py` (CPS block order, ACK retry/stop, encoder,
  app round trip of 580 random channels byte-identical); physical read on
  the old map confirmed by a reporter (INBOX:789, 1.0.58, stock firmware)
- Physical write validation: none
- Write read-back (2026-12-19): after the `E`, the stock write starts a new
  session and reads the 990-channel area back (blocks below 0x7BC0), comparing
  each 32-byte record with what was sent. A radio that ACKs every block but
  keeps nothing now fails with the channel numbers instead of reporting a
  completed write. Added on desktop and in the Web Programmer after an owner
  saw "completed" writes leave the radio unchanged (mailbox UIDs 1573/1579);
  the session captures showed stock firmware answering the writes and
  Ferrite firmware answering a later read, so the radio likely changed
  firmware between them.
- Android Bluetooth (2026-11-20, ledger `w-20261120-36d6`): experimental
  read-only support for stock `Radtel_RT-950_Pro` over FFE0/FFE1. The setup
  tells the owner to enable BT Write; a zero-byte BLE handshake or first block
  explains BT Write and the stock-versus-nicFW950 profile choice. Bluetooth
  upload is refused in both the model/controller and the Python driver before
  a radio command is sent.
- Bluetooth evidence: Radtel's official product page advertises phone
  programming; Play package `com.uniapp.kdh.uniplugin_kdh` version 1.4.7
  statically shows `flutter_blue_plus`, `write_without_response`,
  `handleBluetoothData`, and KDH secret-key generation; the CPS stores the BT
  Write switch at function-settings part 1 byte 29. No OEM BLE capture or
  complete app call path has been recovered. Reusing the raw stock frame over
  BLE remains a hypothesis.
- Bluetooth write: not implemented. Uploading over BLE is blocked until a
  complete physical Bluetooth read is confirmed and a separate write design
  review covers dropped-link recovery.
- Next milestone: a stock-firmware owner enables BT Write, selects
  `Radtel RT-950 Pro`, completes a full Android Bluetooth read, and sends the
  Bluetooth diagnostics. A one-channel USB write/read-back remains separate.

### Radtel RT-880G

- Maintainer: NewChirp override of CHIRP's `RT880G` (`radtel_rt880g.py`);
  only the upload transport changes. Layout, read and settings are stock.
- Maintained file: `drivers/newchirp_radtel_rt880g.py`
- Transport: 115200 8N1. Upload enters with `4R 05 10 9B`, reads block 0,
  then writes 1 KiB frames `<region> <block:be16> <payload> <sum8>` for
  settings (0x90, 4 blocks), channels (0x91, 48), zones (0x92, 128) and FM
  (0x99, 4), each answered by one `06`, then exits with `4R 05 EE 79`.
- Write ACK timing: stock CHIRP waits one second for each ACK. On
  2026-12-11 (Windows 1.0.92, COM9, mailbox UID 1424) a write sent all 4
  settings and 48 channel blocks, then got no ACK within that second for the
  first zone block, and the radio stopped answering until restarted (UID
  1426). The Radtel RT-880 CPS V1.10 (`RT-880_CPS_V1_10_250806_1.zip`
  SHA-256 `d689bd8d70732d52d904de1c1c57764b944f2a02bd3aec0b33b5740581028b8d`,
  executable SHA-256
  `b2533229c783c86150a4230a8a51c5ee274092e9f1b036bbb7a5b511c34dabd6`,
  .NET, decompiled with ILSpy; `MainForm.RevDateOperation` case 3 and
  `WriteForm.CommWTimer_Tick`) sends the same frames in the same order and
  has no per-block deadline: it waits on `DataReceived` and abandons the
  whole write only after about 100 seconds. NewChirp now waits up to 10
  seconds for each ACK, never resends a block, and names the region and
  block that stopped. Evidence class: static CPS analysis plus the owner's
  trace; the cause (flash erase at the start of a region) is inferred.
- Driver SHA-256: `02e9d74075f8bc3116b97e781548d3e11d02b50bd41e65b46dfb3f3648c1b531`
- Hardware validation: none for the override. The owner's stock read
  completed (151 channels; image SHA-256
  `93df7b7fedc9d3b340a3e2499dc2c0375ed73a2d188b2a3e81dd51de93693a2f`).
- Next milestone: the owner power-cycles the radio, reads it, and writes
  with a build containing the override; confirm the zone region is
  acknowledged and the channels read back after a power cycle.

### Radtel RT-860

- Maintained driver: `drivers/newchirp_rt860.py`
- Protocol notes: `docs/RT860_PROTOCOL.md`
- Evidence: official RT-860 CPS V1.06 (2025-06-20), .NET metadata and CIL
- CPS artifact SHA-256:
  `4a5a4b00a79fa4f6aae8ab77ae40cbaa954033b0089a3250e0a02448ae478a26`
- Extracted CPS executable SHA-256:
  `f9b3d9d3fadae96caa3a1a0480a0f8a8622957d2142a745e70c1b711393ada69`
- Transport: 115200 8N1, DTR asserted, RTS not asserted, no hardware or
  XON/XOFF flow control
- Handshake: `34 52 05 10 9B`, one-byte ACK `06`; exit is
  `34 52 05 EE 79`
- Read blocks: 1,028-byte binary frames with an echoed `52` page header,
  1,024-byte payload, and one-byte additive checksum over the first 1,027
  bytes
- Read strategy: the exact OEM sparse 184-page sequence for settings,
  1,024 channels, 256 zones, and 128 broadcast memories
- Implemented: receive/transmit frequency, duplex, CTCSS/DCS, FM/NFM/AM/USB,
  Low/High power, scan skip, 16-character GBK names, channel extras inherited
  from the shared RT-880G record layout, and GBK zone membership
- Read/write state: read implemented; every upload entry point is disabled.
  The CPS write opcodes are recorded but the password branch and complete
  acknowledgement flow are not yet validated.
- Offline validation: registration, serial policy, exact sparse-page order,
  fragmented 1,028-byte responses, malformed checksums, wrong page echoes,
  short responses, channel decoding, zone decoding, GBK names, and write
  rejection
- Hardware validation: a 2026-11-08 macOS NewChirp 1.0.48 report from
  `[redacted-email]` completed two RT-860 reads and decoded 311 channels
  through the same USB serial adapter that had just read a UV-5R Mini. No
  saved image, serial capture, or OEM-CPS comparison was attached, and
  uploads remain disabled.
- Unresolved: LSB/USB/CW selection, setting-block semantics, unknown channel
  bytes, and the complete upload state machine
- Next milestone: capture the OEM reading a physical RT-860, compare an
  unedited NewChirp read with the CPS export, then replay-test the write path

### Retevis MA1 and MA1 model A9305B

- The original MA1 continues to use the pinned upstream CHIRP `th9800.py`
  implementation at 38400 baud. Its image is 65,296 bytes with 1,000
  channels, 6-character channel names, and per-channel settings. The driver
  provides read and write support but remains classified as experimental.
- The newer A9305B is a separate radio path. Retevis labels the distinction
  explicitly: the A9305B CPS is only for radios carrying a label showing
  `MA1 A9305B`.
- Maintained A9305B driver:
  `drivers/newchirp_retevis_ma1_a9305b.py`
- Driver SHA-256:
  `c7c5a230e8cdd90e3832487cb418521751bae9fc9eda75861fe0ef03b665f85e`
- Official CPS evidence:
  `MA1-A9305B Programming Software-V1.0.zip`, downloaded from Retevis'
  official software page. Archive SHA-256:
  `8febcc09f1c546bd9f632fcc7beea91e94ad05fba637fb99ddef85c98281ea18`
- Extracted CPS application: `TM-70WPlus.exe`, SHA-256:
  `d2acb13359329a64d923282e3bcfcc0576436d7cb5aa2db71e02327e8458dafb`
- Analysis used the requested REA project and its static .NET/CIL inspector.
  The CPS setup resource identifies `RadioName=MA1-A9305B V1.0` and
  `Baudradio=57600`; the application assembly contains the 9600-baud
  handshake, baud command, programming-code path, read/write/end commands,
  two's-complement block checksums, and the 1,000-channel table.
- Old MA1 CPS evidence: `MA1-Programming-Software.zip` V3.6. Archive SHA-256:
  `6a78cc7a29c8a3e7ccb11830d80c9dea6f203c7ac1a96a4140c90c74852b015b`.
  Its extracted WPF application assembly SHA-256:
  `4f817a2738ff7a332cdfd3f6a698b5cd01d5073f88a276ac2de1b6d7ad9125f1`.
- A9305B transport: 9600 8N1 handshake with DTR/RTS asserted, 57600-baud
  negotiation, then addressed `FE/FD` blocks. Reads use up to 240-byte blocks;
  frames mix binary delimiters with ASCII-hex fields. The five-byte command or
  response marker and final `FD` are binary; the address, length, payload, and
  trailing checksum field are uppercase ASCII hexadecimal. The CPS read path
  strips the response checksum without validating it, so reads are checked by
  marker, address, encoded length, complete payload, and terminator. The CPS
  write path uses an additive two's-complement checksum over the binary address,
  one-byte length, and payload. Responses may return fewer bytes than requested,
  so the driver follows the encoded length and advances by the actual payload
  returned. Writes use the CPS' 32-byte rows.
- A9305B memory map: channels 1-200 use 21-byte records at `0x0000`, active
  and skip bitmaps at `0x1180`/`0x11A0`, and 6+10-character names at
  `0x000F` and `0x2300`. Channels 201-1000 use records at `0x4000`, bitmaps
  at `0xB600`/`0xB680`, and 6+10-character names at `0x4015` and `0x8200`.
- A9305B scan (2026-12-05, mailbox UID 1260; CIL of `TM-70WPlus.exe`,
  `Class1::SavOneChgDatPro`, `SetSttEn_DisablePro`,
  `ChinfDetail::SaveCurrenScanList`): the bitmaps at `0x11A0`/`0xB680` are
  set for empty slots and cleared for every channel in use; the CPS has no
  per-channel skip control. The driver had read a cleared bit as "skip", so
  every channel showed Skip. It now reads and writes the CPS polarity.
  Scanning itself uses ten scan lists (`0xAC00`, 256 bytes each: 32-byte
  name, then u16 channel entries padded with `FF`) and a per-channel
  big-endian u16 membership mask at `0xB700` (bit n = ScanList n+1). The
  mask was shown read-only as "Scan lists (OEM CPS)" (superseded below).
  Driver SHA-256
  `f3c50edacd24bd72d72905d4c78ae2ce2bc3fb8a4ccf8f4838fc497b19c4d606`.
- A9305B scan-list editing (2026-12-17, ledger w-20261217-1d9d; ilspycmd
  decompilation of the same `TM-70WPlus.exe`, classes `扫描_区域列表`
  (ScanList editor), `Class1.GetCurChDataZoneScanPro` and
  `ChinfDetail.SaveCurrenScanList`): each of the ten ScanList records at
  `0xAC00 + 256*(n-1)` holds a 32-byte GBK name padded with spaces, then
  112 big-endian u16 slots. A slot is a zero-based channel index; `FFFF` is
  empty. The editor reads only the first 100 slots, keeps members gapless in
  user order, appends a new member after the last one, removes a member by
  shifting later slots left, and drops members whose channel is empty. There
  is no count byte and no checksum. The per-channel u16 at `0xB700` is a
  separate flag word that only the CPS channel dialog writes; the list editor
  never updates it, and the dialog's own row arithmetic (`ch/32` rows of 32
  bytes) aliases channels 17-32 with 33-48 and so on, so it is not a
  reliable membership record. NewChirp now edits membership through ten
  per-channel booleans, ScanList 1-10, read from and written to the list
  records exactly as the editor does. It writes only slots 0-99 of each
  record, never the list names, slots 100-111, or the `0xB700` flag words
  (preserved byte-for-byte), refuses a 101st member before changing
  anything, keeps a channel's membership when a memory without these extras
  is pasted, and removes an erased channel from every list. Which of the two
  structures the radio firmware scans by is not proven statically; the list
  records are what the CPS ScanList editor manages. Offline-tested only, not
  hardware-confirmed. List names are not editable yet. Driver SHA-256
  `c7c5a230e8cdd90e3832487cb418521751bae9fc9eda75861fe0ef03b665f85e`.
- A9305B implemented fields: receive/transmit frequency, duplex and
  odd-split, FM/NFM/AM/NAM, three power levels, 16-character names,
  CTCSS/DCS with polarity and cross modes, tuning step, scan skip,
  transmit inhibit, talk-around, reverse, and ScanList 1-10 membership
  (offline-tested only). Unknown channel bits,
  signalling fields, factory/calibration data, and unproven settings bytes
  are preserved.
- A9305B channel byte 12 is split into four two-bit fields. Bits 0-1 are
  transmit inhibit and reverse, bits 2-3 are busy-channel behavior, bits 4-5
  select Wide/Mid/Narrow, and bits 6-7 select High/Mid/Low. The official CPS
  reads and writes power with masks `0xC0`/shift 6 and bandwidth with
  `0x30`/shift 4. The first driver had those two fields reversed, so power
  appeared High and every wide channel appeared narrow.
- Zoran's 2026-11-10 OEM CPS screenshot and 2026-11-05 `.icf` independently
  show channels 6-14 as Low, channel 15 as Mid, channel 16 as High, channels
  17-21 as Mid, channel 22 as Low, and all 22 as Wide. Decoding the payloads
  from the `.icf` now matches that table exactly. An `.icf` row contains a
  four-character address, a two-character row checksum, and 64 data
  characters; the checksum is not part of the channel record stream.
- A9305B writable ranges mirror the CPS and exclude
  `0x1680-0x19BF`, `0x2B80-0x31FF`, `0x3284-0x3FFF`, and
  `0xBED0-0xCFFF`.
- A 2026-11-08 complete read from another A9305B-labelled unit omitted the
  expected `MA1-A9305B` marker at `0x19C0`. NewChirp now retains and decodes
  that image for evidence collection but forces it read-only until the variant
  is compared with its CPS.
- Offline validation: registration of both MA1 variants, channel decoding
  across both 200/800 sections, 16-character names, tone fields, active/skip
  bitmaps, model fingerprinting, complete binary and ASCII-hex read framing,
  short response packets, opaque read checksums, write-side block checksums,
  complete write framing, and the reported power/bandwidth table. The focused
  A9305B suite runs 20 tests, including scan-list set/clear round trips that
  check the CPS slot encoding and that no byte outside the edited channel and
  list-member slots changes.
- Hardware validation: the OEM software successfully read and wrote the radio
  from two Windows 11 PCs with two different USB cables. Zoran's 2026-11-01
  NewChirp 1.0.33 read reached every protocol stage, but reported a 214-byte
  response where the driver expected a binary frame. Zoran's 2026-11-02
  NewChirp 1.0.37 test exposed that the first implementation also treated the
  binary response marker as ASCII text. Direct CIL tracing of
  `SendReadDatAddComPro` and `DisplayText` shows the mixed framing above.
  Zoran's 2026-11-05 NewChirp 1.0.38 test received a complete 494-byte block
  response at `0x0000`, but the radio returned checksum `F3` while NewChirp's
  write-side calculation expected `A2`. `DisplayText` strips that field without
  comparing it, so the driver now mirrors the CPS read policy and logs any
  difference at debug level. A successful physical read and comparison with
  the CPS-exported image remain pending.
- Radio version: `M V136`
- Next milestone: complete an unedited physical read, save the raw backup,
  compare it with a CPS-exported image, then perform one channel edit,
  read-back, and restore test. For scan lists: add one channel to a list in
  NewChirp, write, confirm the CPS ScanList editor shows it and the radio
  scans it after a power cycle.

### Retevis RA89R

- Maintained driver: `drivers/newchirp_ra89r.py`
- Protocol notes: `docs/RA89R_PROTOCOL.md`
- Official CPS package: `RA89R-Programming-Software_20260302090810_0853.zip`,
  SHA-256 `daec6f92031a58ad876a1babe57ab477bd97ef58097eedfa7d5669713db7f540`
- Inner installer: `RA89R+V1.0_20251224.exe`, SHA-256
  `2b42e8a22b6b4d95d7c396e9f3426201979e0c81a1dd985231aa9f8c541cffd3`
- Main .NET application SHA-256:
  `8f9f5d302de49fe202a0ee5aecac08ae239c67da38effcf46a3af83cf76d9921`
  (identical in the RA89G package)
- Transport: 57,600 baud, 8N1, DTR and RTS asserted, 1 s delay after opening
  the port, 5 s per reply. Every frame body is encoded (+0x80 with an `FF`
  escape) and LRC-checked; one-wire cable echoes are skipped.
- Session: `RA89` identify, optional `E7` code stage (only the no-password
  code `FFFFFFFF`; a password-protected radio stops with an explanation),
  `E2`/`E3` with the range `0-0x2F80`, 512-byte addressed blocks, `E5` exit.
- Implemented: 200 channels, 8-character names, RX/TX frequency,
  duplex/split/off, CTCSS/DCS with polarity and cross modes, FM/NFM (plus the
  CPS's Mid bandwidth as a channel extra), three power levels, scan skip,
  busy lock, optional signaling, and scramble.
- Read/write policy: full 0x2F80 image read; the write sends every 512-byte
  block in order, as the CPS does, waits for each ACK, and never resends.
  Bytes outside the edited channel fields are preserved.
- Evidence: static decompilation only (see the protocol notes). The vendor
  default image (`DefaulFile.icf`, SHA-256
  `60c38160b7eaed11566f9c5f76b8017b97da2f67789cce98e9548318d7a26d6f`)
  confirms the channel record, bitmaps and name area.
- Tests: `test/ra89r_driver_test.py` (framing, fake-radio read/write,
  password refusal, write abort, channel layout).
- Known limitations: radio settings, DTMF, 2-Tone, 5-Tone, FM radio and
  phone book are not exposed; programming passwords cannot be entered.
- Hardware validation: none.
- Next milestone: an RA89R owner reads the radio, then writes one channel edit
  and confirms it after a power cycle.

### Retevis RA89

- Maintained driver: `drivers/newchirp_ra89.py`
- Protocol notes: `docs/RA89_PROTOCOL.md`
- Official CPS package: `RA89-Programming-Software.zip`, SHA-256
  `ba792a74a122f33c4b70405aae0ab35018efa3e75842b8efe4e94f360015a500`
- Inner installer: `RA89_20230909_V108.exe`, SHA-256
  `610cbca1ba74cde6fed09ea7ff8639a23f7bced111210569f4c86c14ab61194e`
- Main .NET application SHA-256:
  `d313f027c3310ca5166cdcfe98022e6f59d98716584487e5b47210825b0ea3c6`
- Newer official CPS (session evidence since 2026-12-23): Retevis lists
  "RA89-Programming-Software-V1.4.7" (2026-11-10), the shared Retevis CPS
  Client `RetevisCps_Client_V1-4-7_X86_20261124134038257.exe`, SHA-256
  `a17bb4bd4ea99a4b3f673d01d5cc0fabf1c0159b17162323352a3779be183703`
  (.NET single-file bundle, unpacked without running it); `CpsHelper.dll`
  SHA-256 `c52b2b983604c553d9b4f8d7ce197ec8e301abc8a4e68581dbe960f5fc928ab6`
  (class `CpsHelper.Spec.RA89Cps`), `RetevisCps.Utils.dll` SHA-256
  `523e28ee02f27e30862ef8b818d2a03e5f22d959fdcfd6e3036332a7797bb641`.
- Driver SHA-256:
  `d9bca7d4d673754c0d3fc2cc0b0d2ce96b1371af245631329e0793097cc89e8d`
- Transport: 57,600 baud, 8N1, DTR and RTS asserted, no hardware or software
  flow control. NewChirp waits 500 ms after opening the port (V1.08; V1.4.7
  waits 100 ms) and allows three seconds per response.
- Session: `UV99` identify, optional `E7` programming-code stage (V1.08 only,
  when the identify code field is `3435`), `E2`/`E3` read/write mode,
  32-byte addressed block commands, and `E5` exit. No `E6` baud command:
  V1.08 sent `E6 ... 04` at 57,600 baud, but a real RA89 never answered it
  (mailbox UID 1669, NewChirp 1.0.99: identify answered in 0.02 s, then 0 of
  7 bytes to `E6`). CPS V1.4.7 (`RA89Cps.Read`/`Write`), CHIRP's `th_uv88`
  RA89 class and the Web Programmer (read an RA89 in UID 1396) all go from
  identify straight to `E2`/`E3`. Identify is sent up to six times in 1 s
  windows (V1.4.7 `SendPageData`: up to 15 sends, 400 ms windows), with an
  `E5` between attempts so a radio left in programming mode by an aborted
  session recovers. Replies are synchronised on the `FE FE EF EE` header and
  stray leading bytes are dropped, as in `RA89Cps.HandleReciverFeedbackEvent`.
  An unanswered read request is resent up to three times; block writes and
  `E3` are never resent. `E5` is now sent on every failure path, including a
  failed session start (1.0.99 skipped it).
  The receive path uses exact 36-byte identify, 7-byte ACK, and
  `payload length + 13` block response counts; NewChirp accumulates fragmented
  responses until the exact count arrives or the command deadline expires.
- Implemented: all 200 channels, 16-character names, RX/TX frequency,
  duplex/split/off, CTCSS/DCS with polarity and cross modes, FM/NFM/WFM, three
  power levels, scan skip, bus lock, optional signaling, PTT ID, tuning step,
  scramble, core settings, startup text, side keys, and work modes.
- Read/write policy: full 0x22A0 image read and ordered 32-byte writes, except
  the OEM protected range `0x1680-0x193F`. Read-side checksum differences are
  logged but not rejected because the OEM receive path discards that field.
  Unknown fields and the protected range are preserved byte-for-byte.
- Evidence: static CIL analysis of `serialPortResSetPro`, `SendComDatPro`,
  `SendBaudComDatPro`, `GetDataTxRxBytePro`, `SendReadDatAddComPro`,
  `GetChkSum_AddrPro`, `SendWriteDatAddComPro`, `SaveReadDataPro`,
  `DisplayText`, and `serialPort1_DataReceived`; vendor sample ICF SHA-256
  `cd5fb8f5ad492d6e28bc6db108547558176783ea965e32cfcbd5da30b01ed811`
  independently confirms the 21-byte channel records, 200-bit active/skip
  maps, 10-byte extended names, and sample frequencies. The pinned CHIRP
  `th_uv88.py` profile was used only as a field-semantic comparison.
- Field layout corrected 2026-12-27 (mailbox UID 1768): up to 1.0.107 the
  tone words were read big-endian and most packed fields (power, bandwidth,
  busy lock, step, PTT ID, name flag and most settings) from the wrong end of
  the byte. Both official CPS versions were decompiled and agree on every
  field now used; see "Packed fields" in the protocol notes. The A/B select
  and region controls were removed because neither CPS confirms them; their
  bytes are kept.
- Hardware validation: full read confirmed by an owner on Windows with
  1.0.107 (2026-12-27, UID 1768). With the corrected layout the same owner's
  61 channels matched the image, and a changed channel written to the radio
  read back correctly after a power cycle (2026-12-27, UID 1809). Settings
  writes, cross tones and the V1.08 programming code are not confirmed. The 2026-11-07 report from [redacted-email]
  stopped at the inherited CHIRP driver's 10-byte TYT handshake. The OEM CPS
  asserts DTR/RTS and emits the same `FEFEEEEFE055563939FD` identify frame
  after its 500 ms setup delay; this maintained driver now follows that path.
  2026-12-23 (NewChirp 1.0.99, Windows): one owner's radio answered identify
  on COM17 and then stalled on the `E6` baud frame (UID 1669; the same
  owner's COM4 attempt, UID 1668, got no identify reply); a second owner got
  no identify reply twice on COM14 although upstream CHIRP reads the radio
  (UID 1674). The `E6` frame is removed and identify is retried as above;
  offline replay tests are in `test/ra89_driver_test.py`.
- Known limitations: the `E7` programming-code path is static V1.08 evidence
  only; V1.4.7 never sends it.
- Next milestone: an owner confirms a settings write.

### Radtel RT-950 Pro with Ferrite

- Maintained driver: `drivers/newchirp_ferrite.py`; protocol notes in
  `docs/FERRITE_PROTOCOL.md`; tests `test/ferrite_driver_test.py`
- Catalog entry: `Radtel_RT-950_Pro_Ferrite` (separate from stock and
  nicFW950)
- Evidence: Ferrite's published specification only, FerriteFW/docs commit
  `7dcbe19` (2026-11-23), `manual/G-link-protocol.md` SHA-256
  `58373b6a417b930c46df3e8d562c4ead75dc42836c06ff1dee37974bff5e11c4`; record layouts cross-checked against
  the Ferrite Console and firmware sources for field order. No Ferrite code
  is copied (Ferrite is PolyForm Noncommercial; NewChirp's code is GPL).
- Driver SHA-256: `99e8ce328e720e7e1aaf149562cb5fc7183e30a6b3198e5e861a5d50082458cf`
- Transport: 115200 8N1; 0x03 then 0x00 takes the cable from Ferrite's
  terminal; COBS frames with CRC-16/CCITT-FALSE; `HELLO` must report
  protocol 1, may-go-on (no PIN lock) and chip layout 3. Compression is not
  requested. Bluetooth (FFE0/FFE1, 20-byte paced writes) is specified but
  not implemented.
- Implemented: 4,000 channels, 16-character names in Ferrite's character
  set, RX, shift/split/RX-only, FM/NFM/AM/NAM/WFM (USB/LSB/CW on HF
  channels), CTCSS 60.0-260.0 and DCS normal/inverted per direction,
  Low/Mid/High, skip/priority, and extras for zone, squelch, step, busy
  lockout, reverse, APRS and hidden. Zones are read and kept; settings,
  positions, APRS and other lists are untouched.
- Names (2026-12-24, mailbox UID 1700): Ferrite's link refuses a name
  ending in a space (LINK-41.4, reason `name: no trailing space`); a write
  stopped at channel 13 after 7 of 21 changes. Desktop and Web Programmer
  now drop trailing spaces after the 16-character cut.
- Read/write policy: `READ_MANY` of channels and zones. Writes use
  `BEGIN`/`WRITE_MANY`/`END` for changed, new and deleted channels only,
  after checking each against the radio; the radio validates every record
  and a refusal stops the write naming the channel and reason. The image
  keeps an as-read baseline so a saved image or a second write is checked
  the same way; written channels are read back.
- Physical-radio validation: none yet. Next milestone: one owner's full
  read and a one-channel write that reads back after a power cycle.
- Power levels (2026-12-15, mailbox UID 1476): Ferrite's levels carry no
  watts, so CHIRP rates them 0 dBm, which tests false. The bridge sent every
  channel's power as blank (the app showed Low) and the driver skipped
  every power change on write. Both now test `is not None`; the reporter's
  image reads 85 High and 60 Low channels as stored. Offline-tested.

### Radtel RT-950 Pro, Bajeton BJ-9000 with nicFW950

- Maintained driver: `drivers/newchirp_nicfw950.py`
- Protocol and test procedure: `docs/NICFW950_PROTOCOL.md`
- Separate catalog entries: `Radtel_RT-950_Pro_nicFW950`,
  `Bajeton_BJ-9000_nicFW950`
- Model scope: standard RT-950 (non-Pro) excluded. Nicsure's release hub
  lists the RT-950 Pro; no non-Pro nicFW950 compatibility evidence is recorded.
- Evidence: user-supplied `nicfw_950_v4.py`, SHA-256
  `bb20f6252dba38bfa604f2ba0c0e465f0d98c67b73d1cfdc5071576dfdcc1f45`
- Driver SHA-256:
  `f333be00bea3c731006f256fa21d5d4446415a20a7760f7eff9f5fbc47fb9a29`
- Transport: 38400 baud negotiation to 460800 baud, 8N1, 128-byte blocks,
  address echoes and additive checksums; no stock CPS handshake or flow control.
  Retry only an initial baud ACK timeout, once after a three-second quiet
  interval, to recover the radio's idle baud reset after a previous download.
- Implemented: 999 channels, 30-character ASCII names, RX/TX frequencies,
  duplex/TX inhibit, seven power labels, FM/NFM/AM and native DSB/automatic
  extras, CTCSS/DCS with octal DCS storage, four A-Z groups in a channel extra
  (legacy Comment group letters remain supported), free-form notes in saved
  image metadata, global settings and 26 editable group names
- Read/write policy: read `0x50200..0x5FCFF`; only changed 128-byte blocks
  are written. Compare all affected blocks with the radio before the first
  write. Preserve reserved/VFO records, calibration, power-band data and gaps.
  Require commit ACK before requesting reboot. No wxPython UI dependency.
- Image baseline: rebuilt from saved CHIRP images in each bridge process so
  channel uploads and settings-only uploads share the same guarded behavior
- Offline validation: 23 driver tests, including real bridge JSON channel and
  settings upload paths, imported-note persistence and independent group edits,
  plus 7 stock RT-950/catalog regression tests passed. The note/group separation
  was verified offline; it did not add another physical-radio write.
  Two failures in the general upload suite were reproduced on unmodified
  upstream code (Windows temporary-file sharing and a BCL documentation assertion).
- Hardware validation, 2026-10-31: one user-provided unit already running
  nicFW950 **6.00.16c**, CH340 USB serial. Read 64,256 bytes and 209
  occupied channels. No-op channel/settings round-trip changed zero bytes.
  Channel-name, squelch and group-A-name writes each matched the complete
  expected raw image after reboot. All test edits were restored and verified;
  reserved/VFO records, calibration and power-band bytes matched the backup.
- Original raw-image SHA-256:
  `a928d10955de1096f5d99f2cfc07687695c0a2a23adb5f16b6a570003fb02ee6`
- Final raw-image SHA-256:
  `7514da597c1793c18731cbb3d4fc5958883c1ff3b508864c55b6841e82425339`
- Three settings bytes at `0x5F634`, `0x5F6A4` and `0x5F6EA` changed while
  the user selected slot B, channel mode and channel 1. Those user-confirmed
  operating-state changes were retained; later downloads were byte-identical.
- Immediate post-download renegotiation reproduced a missing ACK and
  recovered with exactly two baud requests and a three-second quiet interval
  (4.783 seconds total). Flash writes and commit commands are never retried.
- The unpopulated FM Receive Method field (`0xFFFF`) on this firmware was
  displayed using its default and remained unchanged throughout testing.
- The supplied standalone CHIRP reference was not executed. Validation is
  specific to this NewChirp port and this one unit, not every alias/version.
- 2026-11-15: a read-only nicFW950 map on Ubuntu failed to decode because an
  unset 16-bit subtone field stored `0xFFFF`; the driver treated it as DCS
  octal `37777`, outside CHIRP's valid DCS list. The driver now treats
  `0xFFFF` as no tone, matching an unset `0x0000`. This fixes the same
  reported sentinel on the RT-950 Pro nicFW950 maps and does not change the
  guarded write policy.
- Next milestone: upstream review and additional firmware/alias coverage.
- 2026-12-19: when both 38400-baud handshakes get no byte back, the error
  says a radio that the Radtel/Bajeton Windows software programs is on
  stock firmware and should use "Radtel RT-950 Pro" (BJ-9000 owner, two
  cables, Windows and Linux, mailbox UID 1559). No protocol change.
  Ledger `w-20261216-542f`.

### Connect Systems CS750

- Maintained importer: `drivers/newchirp_cs750.py`
- Importer SHA-256:
  `dec316cfd0a5e4bf3992605e90f5097bbed32f88e2540031e1ccdc11f4e530f1`
- Raw transport SHA-256:
  `6f449f1034003a5e5a5584c1f96a5fc7759fb7f2fc5d19b2c82afb700f2f57cc`
- Protocol notes: `docs/CS750_PROTOCOL.md`
- Evidence: official CSI CPS R4.01.010 / S8.00.10
- CPS installer SHA-256:
  `e55ee07f245baf41e35b1a867e50b8c1c7e49f11938c4c08716aefa5ff8a2639`
- Main executable SHA-256:
  `72b1b767f1ab4b90dff1d4ecfe9975710269e5d992a738a9e25923fde1c8d023`
- Transport: USB mass storage using vendor SCSI passthrough and RAP packets
- Device identity: SCSI vendor `STM     `, product `microSD Flash   `
- Implemented today: import of M100000/2000-channel CPS `.rdb` archives,
  ordered channel list, RX/TX frequencies, 6-bit channel names, and
  analog/DMR mode
- Read/write state: live read and CPS import are implemented; every write is
  disabled
- Missing decode: analog tones, DMR contacts/talkgroups, color code, time slot,
  scan lists, zones, and write verification
- Reusable transport: `scripts/newchirp_mass_storage.py` plus
  `tools/newchirp_scsi_mac.c`
- Transport adapters exist for macOS, Windows, and Linux behind one interface;
  only the macOS IOKit helper has been compiled on this host. Windows opens
  `PHYSICALDRIVE` handles with read-only access because CS750 writes are
  disabled; access-denied errors now explain the Administrator requirement.
- Field evidence: the 2026-11-15 report from [redacted-email] reached
  `\\.\PHYSICALDRIVE2` but Windows rejected the previous read/write handle
  with error 5. The new path requests read access only and retains an
  explicit fail-closed diagnostic.
- Next milestone: capture a `0x44010`-byte M100000 image from physical hardware
  and compare it byte-for-byte with a CPS export

### Retevis RT97L and RT97L GMRS

- Maintained driver: `drivers/newchirp_rt97l.py` (`Retevis_RT97L_GMRS`,
  `Retevis_RT97L`)
- Protocol notes: `docs/RT97L_PROTOCOL.md`
- Ledger: #99 (RT97L GMRS needs its own programming protocol)
- Evidence (static REA of the official Retevis programmers, 2026-12-17):
  `RT97L-Programming-Software-GMRS.zip`
  `78dd810ce72281cf2f99c6440b843dd6ab6e629f748d28f8329a00780431ced4`
  (`RT97L.exe` `d382a9aff607e95cac01375f5658504e4ea96e388c169103aeb48d5eb8d692b9`),
  `RT97L-Programming-Software-Custom.zip`
  `88139fa53a9b3558b3427581380a66e9d092f96a15ad979cbc775004ad0157d9`
  (`RT97L.exe` `1d2cfd579eaaa0807b13c8b2476995cd79ea92b6fb353798cee3f1c7337988ca`),
  GMRS manual `58760161ce2008c7880e4abbb848f7e460e9f6e92811ce9444a23ff7942eee5e`
- Root cause of the field failures (2026-10-27, INBOX:786, UID 1129): the
  radio answers only after the host sends the 7-byte programming request
  `50 48 4F 47 52 92 25`; the old driver waited for an unsolicited ACK and
  then sent STX. The old byte map (big-endian BCD, one-byte tone indexes,
  squelch/lock fields) came from public notes and was wrong.
- Transport: 9600 8N1, DTR/RTS on, input purged before every write; request
  resent up to 6 times about 1 s apart (OEM timer); `02` -> 8-byte `P3...FF`
  identity -> `06`/`06`; reads `R hi lo 20` -> `W hi lo 20` + 32 bytes, no
  ACK after block 0, ACK/ACK after later blocks; `E` ends
- Implemented: RX/TX frequency (little-endian BCD, 10 Hz), blank TX as
  duplex off, CTCSS (tone x 10) and DCS (octal code, inverted bit) per
  direction, High/Low power (22 W / 5 W), Wide/Narrow, per-channel scan add
  (GMRS 0x4E-0x4F, Custom 0x3E-0x3F)
- Read/write state: `RT97L GMRS` downloads and uploads (experimental);
  upload sends the OEM sequence (block-0 read, then 16 `W` records covering
  0x00-0xFF), one attempt per record, and always keeps the radio's password
  bytes. `RT97L` (Custom layout) is download-only.
- Settings: repeater menu settings live in spare record bytes; they are
  preserved byte-for-byte and not exposed
- Validation: replay tests only (`test/rt97l_driver_test.py`); no physical
  read, OEM capture or write/read-back yet
- Next milestone: an RT97L GMRS owner downloads with the new build and
  compares the 16 channels with the Retevis GMRS programmer; then changes
  one channel, uploads, power-cycles and downloads again

### Fixed-zone radios (StaticBankModel)

- Override: `drivers/newchirp_static_bank_compat.py` reports the fixed zones
  of 13 radios (BF-F8HP-PRO, UV-17ProGPS family, GM-32, RT-910 and others)
  as read-only "Zone N" blocks of channels.
- 2026-11-19 write fix (mailbox INBOX:812, BF-F8HP-PRO on 1.0.60): after
  channels were inserted or moved, the app shifted fixed-zone memberships
  with them and the write stopped with "Zones are fixed by this radio and
  cannot be changed." The app now leaves fixed zones alone
  (`remapRadioMappingLocations`, `_restoreMappingMembershipsAt`), never
  counts them as a mapping change (`radioMappingsSignature`), and the
  bridge ignores a fixed zone's membership list instead of refusing the
  write. Tests: `test_write_ignores_shifted_fixed_zone_memberships`,
  `test/radio_mapping_test.dart`.

### Baofeng GM-32

- Maintained driver: `drivers/newchirp_gm32.py`
- Protocol notes: `docs/GM32_PROTOCOL.md`
- Evidence: official Baofeng BF-UVs Pro CPS v1.4.7 managed metadata and CIL
- CPS executable SHA-256:
  `9bd0a5eaa01d2cdda2ffe5b65d6cc7b7e71008f8fef99739794e5f02556ed06a`
- Transport: UV-32 clone serial at 115200 8N1
- Modem control: DTR and RTS asserted, matching the CPS; no flow control
- Implemented: shared UV-32 channel, VFO, DTMF, radio settings, and ten
  16-byte bank-name records
- CPS block map: `0x0000-0x803F`, `0x9000-0x903F`, `0xA000-0xA2BF`, and
  `0xD000-0xD03F`
- Base radio: Baofeng UV-32. The GM-32 answers the same ident
  (`PROGRAMCOLORPROU`, fingerprint `UV32PRO`) and uses that memory map.
  Pick Baofeng GM-32 before a read. An image saved as UV-32 still opens as
  a UV-32.
- Evidence captures, kept in Downloads and not committed:
  - `/Users/randybrown/Downloads/gm32/Baofeng_UV-32_20261025.img`
    `92d5f133bde5303741b4f01a073e6927265871ccb3253df8d8a9a73295d3eb8c`
  - `/Users/randybrown/Downloads/gm32/gm32-read.pcap`
    `b647bfe1af426f74ea1def3b531a5504c61f55bcb4a4a679bb35308d4da0d338`
  - `/Users/randybrown/Downloads/gm32/gm32-write.pcap`
    `6fee9dafc5c6f282d1cd10b51a3c1905e44d026c8f6da204e32382811e0fa7ab`
- Read/write state: both implemented with exact CPS block ranges
- Write policy: GMRS 1-7 stay simplex. GMRS 8-14 may be simplex or
  receive-only, and they are stored narrowband on Low. GMRS 15-22 may be
  simplex, a +5 MHz repeater, or receive-only. Repeater inputs may be
  simplex or receive-only. Any other frequency is stored receive-only.
  A channel with no frequency is left empty.
- Read policy: the channel list shows the stored image. The editor and a
  write apply the GMRS rules.
- Cold-start symptom: an affected reporter stalls near the beginning of a
  download and then receives no response; the CPS asserts DTR/RTS while
  upstream UV-32 leaves them deasserted in NewChirp
- Hardware validation: a read and a write were tested successfully on
  2026-10-25. The driver stays experimental. These captures show the
  UV-32 programming link. On 2026-11-19 a reporter confirmed NewChirp
  1.0.61 reads the radio's fractional CTCSS tones (141.3, 103.5 Hz)
  correctly after the `uv17progps_compat` tone fix (mailbox INBOX:813).
- Website catalog: listed as experimental in both the Baofeng section and
  New Experimental Radio Support
- Next milestone: on later writes, confirm channels 8-14 stay simplex
  unless set receive-only, a non-GMRS channel such as the sample image
  channel 31 (HAMs, 470.550 MHz) becomes receive-only, and settings plus
  bank names survive.

### TIDRADIO TD-H3 family

- Maintainer: NewChirp override of the upstream CHIRP `TDH3`, `TDH3_HAM`, and
  `TDH3_GMRS` settings path
- Maintained file: `drivers/newchirp_tdh3.py`
- Driver SHA-256:
  `71d7d18c8a64700c78118307423156163e2b450cefd6e8a00923dd6055cf6757`
- Experimental prompt: added 2026-12-12 so the desktop warning matches the
  website's experimental label (`scripts/check_website_catalog.py`).
- Transport: OEM-confirmed TD-H3 clone serial at 38400 8N1; the framing
  matches the pinned upstream CHIRP driver
- Implemented: all channel, settings, and write behavior from the pinned
  upstream TD-H3 drivers. The override normalizes a stored brightness value of
  `0xFF`, which upstream treats as list index `-251`, to the brightest valid
  display setting before building the settings UI.
- Read/write policy: channel layout and write sequencing are unchanged.
  Brightness normalization only changes an invalid value and prevents
  unrelated shortcut-key changes from failing during settings serialization.
- Identity routing: selecting the HAM or GMRS catalog entry now delegates to
  the TD-H3 family detector. The reported `P31183` identity therefore resolves
  to the generic TD-H3 profile even when a variant entry was selected.
- OEM CPS evidence: the official `TD-H3 GMRS` package dated 2025-03-31 was
  reverse engineered. It sends the same `PVOJH 5C 14` probe at 38400 8N1,
  enables RTS, uses 5-second serial timeouts, and retries the probe up to five
  times. NewChirp now matches the retry policy and clears stale input once
  before identification. See `docs/TIDRADIO_TD-H3_PROTOCOL.md`.
- Evidence: pinned CHIRP `tdh8.py` SHA-256
  `6cc013c387f4728df4db826cd758fad805fd855e43bc44e70e2004aac845cc6c`;
  2026-10-30 NewChirp 1.0.25 report from [redacted-email]. The radio
  stored `0xFF`; the upstream settings path reported an out-of-range index and
  blocked a short-key change from Lamp to Monitor.
- Hardware validation: none for the invalid-value normalization.
- Next milestone: the reporter confirms that brightness displays as level 5
  and the PF1 short-press Monitor setting writes successfully.
- Damaged channel records (2026-12-15, mailbox UID 1485): a
  TD-H3-HAM read stopped on channel 90, whose record
  had lost a byte after the RX frequency (TX frequency ending `FF`, TX tone
  read as 476.5 Hz). A tone that is not a real CTCSS tone or DCS code now
  reads as none, and a TX frequency that is not valid BCD reads as TX off,
  so the channel loads with its RX frequency and a later write cannot
  transmit on a garbage frequency. Offline-tested on the reporter's image and
  a synthetic record; the Web Programmer decodes the same way.

### Baofeng GM-21 firmware variants

- Maintained compatibility: `drivers/newchirp_baofeng_gm21.py`
- Driver SHA-256:
  `17d6bfa54e271ff8b60ef40e4c10c79bbce0ca20dc4016a4922e2da7a7bf4def`
- Transport: pinned CHIRP UV-17-family clone serial at 115200 8N1 with
  DTR/RTS asserted.
- Handshake policy: try the field-confirmed `PROGRAMBFGMRS05U` GM-5RH
  handshake with the GM-5RH `F`/`M`/`SEND` magic sequence, then the existing
  `PROGRAMCOLORPROU` UV-17Pro GPS handshake with its own seven-byte-`M`
  sequence.
- Field evidence: a GM-21 with firmware 0.02 and hardware 01 rebooted or did
  not answer the original UV-17Pro GPS handshake. The same cable read and wrote
  the radio without errors when the GM-5RH profile was selected.
- 1.0.40 field report: the GM-21 entry accepted `PROGRAMBFGMRS05U` but then
  used the UV-17Pro GPS follow-up magic, causing the first clone read to return
  eight bytes instead of 68. Selecting GM-5RH still succeeded. The override
  now keeps each identification string paired with its matching magic sequence.
- Channel layout remains the pinned CHIRP GM-21 layout and settings path.
- Next milestone: confirm the compatibility override reads and writes that
  radio through the GM-21 catalog entry.

### TIDRADIO TD-H8 fourth-generation serial

- Maintained file: `drivers/newchirp_tdh8_serial.py`
- Protocol evidence: `docs/TIDRADIO_TD-H8_G4_PROTOCOL.md`
- Transport: pinned CHIRP TD-H8 clone serial at 38,400 8N1; ODMaster uses the
  same application frames over its Bluetooth programmer
- Identities: `TDH84GEH` Ham, `TDH84GEN` Normal, and `TDH84GEG` GMRS from
  ODMaster 2.6.4. The first two were also observed in NewChirp 1.0.30 and
  1.0.37 reports.
- Implemented: complete `0x1FEF` image download/offline editing and the
  ODMaster G4 write state machine
- Write map: exactly 170 32-byte pages across `0x0000-0x1380`,
  `0x1800-0x18E0`, `0x1900-0x1980`, `0x1C00-0x1C40`, and
  `0x1F20-0x1F40`; every other image byte is preserved
- Failure policy: validate image completeness and regional identity before
  the first write, then stop immediately on a missing or incorrect page ACK
- Evidence: ODMaster APK SHA-256
  `52e6d0516f49de17f2869c800ef8fc84f41933b768e1205a0d7876705e2afdf5`;
  identical 170-page maps from all three public G4 templates; E1 call-path
  analysis and E2 synthetic replay
- Driver SHA-256:
  `58be680bf3412923ca2ef9448c5ea855bcb99cdc8bd15962872558f4774a6c07`
- Experimental prompt: added 2026-12-12 so the desktop warning matches the
  website's experimental label (`scripts/check_website_catalog.py`).
- Hardware validation: E4 reads only. The 2026-11-08 NewChirp 1.0.46 report
  completed a 151-channel read with `TDH84GEN`.
- Next milestone: the reporter edits one unused channel, uploads, reads back,
  and verifies the edited channel on the radio. This is required before
  claiming E5 hardware validation.

### TIDRADIO TD-H9

- Maintained file: `drivers/newchirp_tdh8_serial.py` (`TIDRadioTDH9`,
  `TIDRadioTDH9HAM`, `TIDRadioTDH9GMRS`; IDs `TIDRADIO_TD-H9`,
  `TIDRADIO_TD-H9-HAM`, `TIDRADIO_TD-H9-GMRS`), reusing the G4 mixin.
- Field report: ledger `w-20261124-dfcb` (INBOX:949, macOS 1.0.70, TD-H8 G4
  selected): the entry magic was ACKed and `02` returned
  `54 44 48 39 FF FF FF 4E` (`TDH9...N`), then "Unsupported model".
- Identities: `TDH9\xff\xff\xffN` Normal, `...H` HAM, `...G` GMRS (from
  TIDRADIO's templates; the HID cable profiles in the website list the same
  three).
- OEM evidence (2026-11-24):
  - ODMaster 2.6.4 `IndexFragment` reads `TD-H9` with `H8ReadUtil`, the
    same path as TD-H8 and TD-H3.
  - TIDRADIO's public `protocol/readProtocol` templates for `TD-H9`,
    `TD-H9 Ham` and `TD-H9 GMRS` are identical to `TD-H8 4rd`, `TD-H8 4rd
    Ham` and `TD-H8 4rd GMRS` except for `initresult` (same entry codes, same
    225 block requests). SHA-256 of the saved responses: `1ca88ca709d0e67e16f368b459c4743182ae8b33babf1477af0a048cff559edf`,
    `3b64d3bddf67ad714bf14ee14206d1b1770fab6a40295610fe1cce228800f375`, `1874d8c765e573dafb3cc75bbe5f87e1f82c9284c8f339c4d98a537d8ea0cc1d`.
  - `protocol/wfDirect` for `TD-H9` (from its `protocol/defaultRecord`)
    returns exactly the 170 pages of `TDH8_G4_WRITE_RANGES`, every frame
    `57 addr 20 <32> <sum>` (`d1a5c02182da2e8379be7b3c2276c6f86721a30deb473eb704721bc152219fdf`).
  - `protocol/translateRead` decodes one synthetic image (CHIRP
    `TIDRADIO_TD-H8-HAM.img` packed into the template's 224 replies,
    `e06c142da96944d732179c5b6e8f435404b8a16ccf1df9bda41943f49b03d176`) identically for TD-H9 and TD-H8 4rd in all three
    regions: all 2,493 G4 fields match. The TD-H9 adds two settings, DTMF
    speed and backlight brightness, which NewChirp preserves but does not
    show yet.
- Read/write: read and write enabled as experimental, the same policy as the
  G4 profiles (validated image, identity check before writing, stop on the
  first missing page ACK). Hardware validation: none.
- Graduation (2026-12-12): a TD-H9 GMRS owner wrote the radio with
  NewChirp (macOS 1.0.92), power-cycled it, read it back and found the
  channel as written (mailbox UIDs 1409, 1433). TD-H9-GMRS leaves
  Experimental; the plain and HAM identities stay experimental until an
  owner confirms them. Known limitations: radio settings untested; the
  h9toolbox custom-firmware layout is unsupported.
- Website: `TD-H9`, `TD-H9-HAM` in the experimental catalog, `TD-H9-GMRS`
  in the supported list since 2026-12-12;
  Web Programmer USB-serial profiles with the same names in
  `lib/tdh8-web.ts` (reads like the G4, writes only the 170 pages with the
  ODMaster entry magic). The existing read-only HID cable profiles are now
  listed as `TD-H9-... (HID)`.
- Variant mismatch (2026-12-10, macOS 1.0.92, mailbox UID 1389): a TD-H9
  GMRS (`TDH9...G`) was selected as the plain TD-H9. The read does not
  check the variant; the write's identity check stopped before any page
  with only the raw identities. The message now names the model the radio
  reports and says nothing was written. Driver SHA-256
  `58be680bf3412923ca2ef9448c5ea855bcb99cdc8bd15962872558f4774a6c07`.
- Read-side variant check (2026-12-17, Windows 1.0.96, mailbox UID 1556):
  a plain TD-H9 (`TDH9...N`, firmware ver 32) read as TD-H9-HAM stopped
  with CHIRP's bare "Unsupported model", because the auto-detect step only
  knows the selected profile. All six G4 profiles now override
  `detect_from_serial` and name the model the radio reports ("Select
  TIDRADIO TD-H9, then read again. The radio was not changed."). The Web
  Programmer names it the same way. Offline-tested. Driver SHA-256
  `da4fc4e92be222cafe1f4680d6302e93529fb9daeba6b224e6b4dd669f8e77bd`.
- RX modulation (2026-12-17, Windows 1.0.94, mailbox UID 1533,
  w-20261217-9ad5): airband channels set to AM received FM. TIDRADIO CPS
  `TIDRadioCPS__20260123.zip` (SHA-256 `7fc35af4...6a03`)
  `ChannelOne.RxModel` = byte 15 & 3 (FM=0, AM=1), any frequency. Stock
  CHIRP showed 108-136 MHz as AM and wrote narrow FM with byte 15 cleared.
  The TD-H9 classes now read and write those bits; other byte-15 bits and
  the bandwidth are kept. TD-H8 G4 unchanged. Driver SHA-256
  `fdb1648fc71944de33af478c92d7e35adc6e3d1e171dad07f53f6ab298337c71`. Offline-tested only.
- Next milestone: a physical read, then one channel edit, write, power
  cycle and read-back.

### Radioddity GA-510 V2

- Maintainer: NewChirp transport recovered from official GA-510 CPS
  v1.00.36
- Maintained file: `drivers/newchirp_ga510_v2.py`
- Protocol evidence: `docs/GA510_V2_PROTOCOL.md`
- Transport: 57,600 8N1, DTR and RTS asserted, no flow control
- Implemented: the full OEM `PSEARCH`, `PASSSTA`, `SYSINFO`, `DMR1702`,
  memory-info, unlock, descriptor-map, 64-byte read/write, and ACK sequence
- Memory: five logical 4 KiB blocks (`2, 4, 6, 16, 24`) assembled into a
  `0x5000` image; physical page locations are read from the radio
- Read/write policy: read and write are enabled for experimental testing;
  the driver fails closed on a missing or malformed page map
- Selection policy: the explicit `Radioddity_GA-510_V2` entry uses this
  transport directly. The generic `Radioddity_GA-510` entry probes V2 first
  and falls back to the legacy 9,600-baud protocol.
- Evidence: official CPS ZIP SHA-256
  `e4e9638dd86e88a05299ed38886ccfc2b2d8a05942e565fc8d6392718b5067f5`;
  native CPS executable SHA-256
  `28e865070f5a46024b4f5e30458b9b044689dc99c6f1c5a68a6ba127ef6631b9`;
  upstream V2 fixture SHA-256
  `ab9848966a53ad26fd065d5d7101e77109120113ba467664b90a4c8c3d64ce4a`;
  static call-path analysis E1 and synthetic replay E2
- Driver SHA-256:
  `8f6f8c13e916a7efec87f3587ee5e50ff168c91cbb179b635a73cab7bdd4cd0d`
- 2026-12-05 physical attempt (mailbox UID 1264, Windows COM4): the radio
  answered `PSEARCH` (`06 DMR1702`), `PASSSTA` (`50 00 00`) and `SYSINFO`
  (`06`), then stayed silent to a `DMR1702` sent straight after `SYSINFO`.
  Stock CHIRP's V2 sequence has no DMR1702 there; the driver now goes from
  `SYSINFO` to the memory-info queries and sends DMR1702 only after the
  unlock. Driver SHA-256
  `af318529fa02e9d9b2455087530d062ea2edd4c1fcee5f060854a6d339ac8819`.
- 2026-12-11 physical attempt (mailbox UID 1400, Windows 1.0.92, COM4):
  with the reordered handshake the radio answered every stage through the
  memory unlock and `DMR1702` (`06`), then returned `FF FF FF FF FF FF FF FF`
  to the `02` identity follow-up. The driver required `06` there, so the
  session stopped, and the generic selector's legacy fallback then hid the
  real error behind "No response from radio". Stock CHIRP's V2 sequence reads
  those eight bytes and the confirm byte without checking them; the driver
  now does the same, and stops only on a missing or short reply. The generic
  `Radioddity_GA-510` entry no longer falls back to the legacy protocol once
  the radio has answered `PSEARCH`; it reports where the V2 handshake stopped.
  Driver SHA-256 `8f6f8c13e916a7efec87f3587ee5e50ff168c91cbb179b635a73cab7bdd4cd0d`.
- 2026-12-23 physical attempt (mailbox UID 1672, Windows 1.0.99, COM4,
  generic `Radioddity_GA-510` entry): the whole handshake now completed
  (`PSEARCH` `06 DMR1702`, `PASSSTA` `50 00 00`, `SYSINFO`, four
  memory-info replies, unlock, `DMR1702` `06`, identity `FF` x8, confirm
  `06`). The first page-descriptor read `52 FF 1F 00 01` was answered
  `57 FF 1F 00 01 02`: correct address, length and a valid descriptor
  (logical block 2), but framed with `W` (`57`) instead of an `R` echo. The
  driver compared all five header bytes and stopped with "mismatched read
  header at 0x1FFF". Same `DMR1702` identity as stock CHIRP's V2
  fingerprint, so this is the GA-510 V2, not another model or memory map.
  Stock CHIRP never checks the read header. Reads now accept `52` or `57`
  as the first byte and still require the address and length to match.
  Driver SHA-256
  `ff0d68667a1ef8e4c0e5b2d49fdd1d6bd45289c9626ad0129c49b5abf4eca34c`.
  Offline-tested only; the CPS v1.00.36 package was not on this machine to
  re-check its header comparison at `0x419C50`.
- 2026-12-24 page map (mailbox UID 1694, Windows 1.0.100, COM4): the
  handshake completed and the descriptors at 0x1FFF-0x6FFF read
  `02 24 06 00 00 16`, so block 4 (settings) was not in the six pages the
  driver scanned. REA of CPS v1.00.36 (ZIP hash above, static only;
  FUN_00404aa0): the CPS takes the page range from the memory-size reply
  (start/end addresses at reply bytes 0-2 and 4-6, page = address >> 12),
  compares raw marker bytes, treats a repeated marker as free, uses 0x00 as
  the only free marker, skips a missing block on read, and on write puts it
  on the first 0x00 page (descriptor byte first, then the 4 KiB). The driver
  now scans that range (pages 1-16, as stock CHIRP, when the reply is not a
  plausible range), keeps every page at its own number (an unknown byte used
  to shift later pages, a write hazard), refuses a read with a missing block
  and says how to repair it, and on write relocates a missing block to the
  first free page, planning every page before writing anything. Driver
  SHA-256 `77e94a7fd57c05eb91e89d434b25fd357c5b6e2beae286a473a9d5e4e53d11d9`.
  Offline-tested only.
- 2026-12-25 (mailbox UID 1726, Windows 1.0.101, COM4, same owner as UID
  1694): the full read completed (22 channels), a write completed and the
  changes read back. NewChirp refused the radio's 10-character names: stock
  CHIRP caps GA-510 V2 names at 8, but the 11-byte name field holds 10
  characters and a NUL (`Col. Hghts`, `Moundsview` in the owner's image).
  The V2 class now allows 10. Driver SHA-256
  `08d5823b1a3b476ef65545ea9128520543a21184c9b0f039edf2a78df1bbe578`.
- Hardware validation: read, write and read-back confirmed by an owner
  (UID 1726); a read after a power cycle is not yet confirmed, so the radio
  stays Experimental. This replaces the bundled CHIRP transport while
  retaining its pinned channel/settings decoder.
- Next milestone: Don Huey should test the generic and explicit V2 entries on
  the same COM4 cable, compare a full read with CPS, then perform one channel
  edit and read-back.

### Radioddity DB25-G

- Maintainer: NewChirp driver recovered from the official Radioddity DB25-G
  GMRS CPS 20250903
- Maintained file: `drivers/newchirp_db25g.py`
- Protocol evidence: `docs/DB25G_PROTOCOL.md`
- Transport: 9600 8N1 through the programming cable; InputMode is binary,
  InputLen is one byte, and the OEM CPS does not assert DTR or RTS
- Handshake: `55 20 16 08 01 FF DC 02`, then a 50-byte binary identity reply
  beginning with ACK `06` and containing fingerprint `VC7062` or `VC6182`
- Commands: read uses `06 53 <address:u16be> <length:u8>` and expects
  `ACK X <address:u16be> <length:u8> <payload>`; write uses the corresponding
  21-byte `X` frame with a 16-byte payload
- Implemented: OEM-style four-attempt handshake retry, fragment-safe exact
  reads, header validation, and the inherited DB25-G channel/settings decode
- Read/write policy: read enabled; write enabled only through the OEM
  `0x3100` upload range in 16-byte blocks. The driver does not write
  `0x3100` through `0x3FFF` or calibration pages
- Evidence: CPS archive SHA-256
  `97e18276039ea344297fc7be2f4d45ec7433015ee547b3c1a46803418666a258`;
  CPS executable SHA-256
  `f4e3affa512eca914888a888af156365a1b4f06df55da1a31d71a2b67a77ea87`;
  REA/Ghidra 12.1.4 static call-path analysis E1 and synthetic replay E2
- Driver SHA-256:
  `375174dffa76fec537ea3a17befffe0359102cbbcf0da5f2df31ebf19b1cde9e`
- Hardware validation: none
- Next milestone: reporter performs a physical read and one controlled write
  with the new profile, compares channels/settings against CPS, and returns
  the resulting diagnostic report and read-back image

### Radioddity DB35-G

- Maintainer: NewChirp driver reverse engineered from the official Radioddity
  DB-35G Programming Software 20251029V3
- Maintained file: `drivers/newchirp_db35g.py`
- Transport: 115200 8N1 through the rear microphone programming port
- Handshake: `02 PROGRAM`, ACK `06`, then `02`, identity `SMP558 FF FF`,
  then ACK `06`
- Commands: 4-byte read/write headers followed by 16-byte pages. Read uses
  `R + address:u16be + length:u8`; write uses
  `W + address:u16be + length:u8 + data`; exit uses `62`.
- Memory map: 80 channel pages from `0x0000`, then the settings page at
  `0xE000`. NewChirp writes only those known pages and does not write the
  undocumented gap between them.
- Implemented: RX/TX frequency, CTSS/DCS including split tones, FM/NFM,
  low/high power, scan include/skip, busy lock, squelch, NRC level, timeout
  timer, key beep, Roger beep, and priority watch. Read is enabled.
- Read/write policy: write encoding is implemented and offline-tested, but
  upload is blocked in the driver until a physical radio read and controlled
  write are verified.
- Evidence: official CPS ZIP SHA-256
  `114a74ab0810f7eb0a05a00d5cf1f205de36e6a4c91f2718ab5850947822847d`;
  `model.xml` SHA-256
  `6ee2463d1aff8e782b1fbb48bf8ec6b256f3f900558fa3649f056de064df842f`;
  executable SHA-256
  `4833286753c3cf2538a5f95db28be9881d5ad9056ae9f4e48c05eea799f9750b`
- Driver SHA-256:
  `9e2091e6d5ed230c0c6f87a8ecb2374480783f481a9032940d98a9047aacbaf7`
- Hardware validation: none. The protocol, pages, tone values, and settings
  are covered by synthetic transport tests only.
- Next milestone: read a physical DB35-G, compare every channel and setting
  against CPS, then write one modified channel page and verify it by reading
  the radio back with CPS and NewChirp.

### Radioddity X1 Pro GMRS

- Maintainer: NewChirp driver recovered from the official Radioddity X1 Pro
  firmware/CPS package dated 2026-07-15
- Maintained file: `drivers/newchirp_x1pro.py`
- Protocol notes: `docs/X1PRO_PROTOCOL.md`
- Transport: 115200 8N1, no flow control, no DTR/RTS; fixed `02PROGRAM` and
  `SMP558 FF FF` CPS handshake
- Commands: 16-byte settings and channel pages. Read is
  `52 <address:u16be> 10` and returns the four-byte echo plus 16 data bytes.
  Write is `57 <address:u16be> 10 <16 bytes>` and requires ACK `06`.
- Memory map: 30 channel records from `0x0000` through `0x01DF`, plus the
  settings record at `0xE000`. No channel-name field exists.
- Tone byte order: read replies return CTCSS/DCS words little-endian.
  `writeChannelAsync` accepts big-endian tone words, so NewChirp converts only
  channel payload bytes 8-11 at the transmission boundary. Download images
  remain in read order for lossless reloads and comparisons.
- Implemented: RX/TX frequency, simplex and +/-5 MHz repeater offsets,
  arbitrary split TX, CTCSS/DCS including independent TX/RX tones and DCS
  inversion, three power levels, narrow/wide, scan add/skip, busy lock,
  squelch, key tone, record, Roger beep, power save, scan mode, NRC, and VOX.
- Read/write policy: both are enabled for experimental testing. Upload writes
  the settings page followed by all 30 channel pages, matching the OEM state
  machine, and never writes the undocumented image gap.
- Evidence: official ZIP SHA-256
  `88715c06694994d58b4791deeaa6641d7b4303fb15c317f062591eff56bb9519`;
  executable SHA-256
  `64f90289b838adae6d01691649b08812e5783751a6bbcae157b39d5e2af87339`;
  `model.xml` SHA-256
  `51b0e546fe644a865fe46c021f1fccf655723d953fc326a0cdd9276f7dde0005`;
  CIL static call-path analysis E1 and synthetic replay E2. The CPS tone table
  stores `03 75` for 88.5 Hz; `writeChannelAsync` writes those bytes directly,
  while `readChannelAsync` reverses them when assembling the same table value.
  A 1.0.46 physical report from Dustin showed an unedited write causing the
  radio to reboot at channel 23, which is the first receive-tone exception.
  That report exposed the previous little-endian-on-write assumption.
- Driver SHA-256:
  `4e262b160e698b957b480cacc9df9ac9fa999a1cf429773b70f2e8b516090dd2`
- Hardware validation: none. Focused offline transport and field tests pass.
- Next milestone: ask Dustin to test the corrected CPS-matched write order on
  the next prerelease, then compare all 30 channels plus settings with a saved
  OEM image before promoting the driver.

### Radioddity GS-5B 1.XX

- Maintained driver: `drivers/newchirp_gs5b.py`
- Protocol notes: `docs/GS5B_PROTOCOL.md`
- Transport: `PROGRAMSHXPU`, 115200 8N1, DTR/RTS asserted, 64-byte pages
- Memory map: 512 inline 32-byte channel records plus VFO, settings, DTMF,
  zone-name, and FM ranges through `0xB03F`
- Implemented: RX/TX frequency, names, independent CTCSS/DCS, DCS polarity,
  cross tones, three power levels, wide/narrow, scan add/skip, and busy lock
- Read/write policy: both enabled for experimental testing. All documented
  pages are written; gaps are never touched. Settings and aux data are
  preserved but not yet exposed in the editor.
- Compatibility: the normal `Radioddity_GS-5B` entry remains the upstream
  0.XX driver. Select `Radioddity GS-5B (1.XX)` for the current CPS transport.
- Evidence: official CPS ZIP SHA-256
  `628ed2f64c644673a8a9a3c7aa6d45d1d42f2baaf32f860e3922c824e501396f`;
  extracted CPS SHA-256
  `7878a58b2e33a153e3e137ab803b90db43ac438a00851853641fe2bccba92d54`;
  CIL static call-path analysis E1 and synthetic replay E2
- Driver SHA-256:
  `b33acbb7e43ab83b46e1e7b16719d082f4366aca093cafbfd3ac2294370cd48a`
- Hardware validation: none. The 2026-11-08 report confirmed that the same
  cable and COM4 successfully read 52 channels when using `Baofeng_5RM`, while
  the upstream GS-5B selector failed at `PROGROMSHXU`.
- Next milestone: ask reporter `[redacted-email]` to select
  `Radioddity GS-5B (1.XX)`, save the full image, and compare it with the OEM
  CPS before any controlled write.

### Baofeng DM-32UV

- Maintainer: NewChirp override of the upstream CHIRP `DM32UV` driver
- Maintained file: `drivers/newchirp_dm32uv.py`
- Transport: 115200 8N1 with DTR and RTS asserted; no hardware flow control
- Implemented: all 4,000 channels, editable named zones with multi-zone channel
  membership, analog and DMR channel fields, contacts, RX groups, scan lists,
  privacy-key references, and settings provided by the pinned upstream CHIRP
  implementation
- Receive coverage: 108-136 MHz airband channels are accepted when duplex is
  `off`; transmit validation rejects the same channels because the radio only
  supports airband reception.
- Read/write policy: channel and zone writes use the upstream CHIRP image
  policy. NewChirp applies zone create, rename, and membership changes to the
  downloaded image before upload and returns the resulting mapping state to
  the editor. This override changes only serial timing, read-only handshake
  retry handling, and diagnostics.
- Serial policy: set one short device timeout per connection, enforce command
  deadlines in the read loop, retry the read-only PASSSTA query up to three
  times, retry SYSINFO up to three times, and retry fragmented `V`
  radio-information queries up to three times. Information queries allow up
  to 1.5 seconds for the header and two seconds for the body. A malformed
  final response reports its hexadecimal reply bytes.
- Unreadable tones (2026-11-23, INBOX:907): firmware `DM32.00.01.048` stored a
  tone of `0x3E08`, which the stock BCD decoder read as "3e08" = 3e8 Hz and
  the whole read failed. DM-32UV CPS v1.60 (SHA-256
  `8541dc78b2fb5b4a09de9954519b0c8a96baa3ca5717bd4caf04893e095ef895`) offers
  exactly CHIRP's 50 CTCSS tones, and an OEM save file from another radio
  stores BCD; so a tone value that is not valid BCD CTCSS/DCS now reads as
  no tone and its raw bytes are written back unless the user sets a tone.
  The meaning of `0x3E08` on that firmware is unconfirmed (image requested).
- Write-stall watchdog (2026-11-23, INBOX:902): the owner reports the app
  can sit at 17-19% indefinitely while the radio times out and reboots. The
  bridge now ends any radio write after 150 s without serial activity, with
  the trace and a stack dump of where it stopped.
- Upload progress (2026-11-22, ledger `w-20261121-ab4d`): stock reports once
  per memory tag and kept the "Scanning flash pages" label until the first
  page was erased and written, so a ~50-60 s write sat near 18%; the
  reporter cancelled two working writes. The label now switches to
  "Writing to radio - this takes about a minute" when scanning ends and
  reports each page written. The app asks before cancelling any radio
  write. Protocol and written bytes are unchanged.
- Evidence: upstream CHIRP commit
  `832d349e050fbdcde50185f77cdb34fbe5bab57a`, vendor CPS v1.60 protocol
  work recorded by the upstream driver author, and CHIRP issue 12652
  documenting intermittent DM-32UV failures with some FTDI adapters. The
  2026-10-28 report from [redacted-email] returned only the first byte of
  the `V00000007` information reply after the previous 0.5-second window.
  A second report from [redacted-email] reached a slow, retried PSEARCH
  sequence and received a non-ACK SYSINFO reply.
- Driver SHA-256:
  `fc20250e8b8b8a890e87f94e504fcfbabc3f6595cf0b277b8ccf0bbc2e20f204`
- Hardware validation: the upstream driver completed read and write tests on
  firmware DM32.01.01.047. This NewChirp timing and retry override has
  synthetic serial coverage but no physical revalidation. The NewChirp
  Banks / Zones editor has offline image coverage for rename, creation, and
  multi-zone membership; its radio write path has not been validated on
  physical hardware.
- 2026-12-09 (Windows 1.0.91, firmware DM36.NRFB.01.020, mailbox UID 1378):
  an analog FM channel carrying the DMR-only TX admit `Always` (copied from
  or changed from a DMR channel) stopped every write with "Always is not
  valid for this setting". The bridge now keeps the radio's TX admit for
  that channel and lists it in the write summary instead of stopping
  (`test/dm32uv_driver_test.py`).
- Next milestone: retest with the affected adapters, record the SYSINFO reply
  or `V` query header and body bytes if it still fails, then repeat a complete
  read and verified write with both a working cable and the affected cable.
  Include a zone rename, a spare-zone creation, a channel in two zones, and a
  read-back comparison against the CHIRP CPS image.
- Flash read retry (2026-11-28, ledger `w-20261128-5455`, mailbox UID
  1087): during a write's scan one 0x1000-byte block read returned 4007 of
  4102 bytes on a macOS `/dev/cu.usbserial` cable and stock CHIRP stopped
  with "Bad reply reading flash at 020000". Block reads are idempotent, so
  `_Link.read_block` now retries up to 3 times (0.3 s apart) before
  failing. Writes are not retried.
- Upstream compatibility (2026-11-28, ledger `w-20261128-d1f0`): upstream
  CHIRP after the pin drops the timeout arguments from `_Link.xfer`,
  `recv` and `read_block` and sets one port timeout per transfer
  (`LINK_TIMEOUT`). NewChirp's link layer no longer calls upstream's
  `xfer`/`read_block`: it sends and checks replies itself, keeps its 0.05 s
  port timeout (and sets `LINK_TIMEOUT` to it when present), and gives
  calls without a timeout a 5 s deadline. Tests pass on the pinned and the
  reviewed upstream CHIRP.
- 2026-12-19: a flash page whose header is correct but whose body stops
  short is reported as the radio stopping mid-page ("Turn the radio off and
  on, push the cable plug fully in"), not as CH340 bit corruption. Before
  the retry the link waits 1 s and discards late bytes until the line is
  quiet; if the retry hears nothing, the mid-page stop is reported. Seen on
  firmware DM32.NRF.01.049 with macOS `usbserial-<digits>` ports (mailbox
  UIDs 1549, 1550, 1558: 4061-4085 of 4102 bytes, then silence). Cause
  (macOS CH34x driver vs. firmware) unproven; CPS recovery behaviour not
  yet traced. Offline tests only; ledger `w-20261219-8d19`.

### Baofeng BF-V12D

- Maintainer: NewChirp transport recovered from the official Baofeng
  BF_Series CPS 1.5.1
- Maintained file: `drivers/newchirp_baofeng_bfv12d.py`
- Protocol evidence: `docs/BAOFENG_BF_V12D_PROTOCOL.md`
- Transport: 9,600 8N1 through a standard Baofeng K-type programming cable.
  FTDI adapters are explicitly not recommended based on public field reports.
- Unlock: fixed CPS sequence `02ucbfpwd`, `10c5ea35`, encoded model token
  `Q041OTUwMA==` plus four NUL bytes, then `02prOGRAM`; every password stage
  requires ACK `06` and the radio ID must report P3107 model byte `0x0A`
- Clone protocol: model A with magic `80 82`, eight-byte read/write blocks,
  `52` reads, `57` writes, ACK after each block, and exit `45`/reply `46`
- Memory: legal `0x03E0` image with sparse read windows
  `0x0000-0x010F`, `0x02B0-0x02BF`, `0x0330-0x033F`, and
  `0x0380-0x03DF`; channel rows are `0x0010-0x010F`
- Implemented: NewChirp-owned unlock transport with fragment-safe fixed-length
  reads, exact CPS frame bytes, five one-second retries, and detailed
  fail-closed diagnostics
- Read/write policy: retained from the pinned CHIRP image/upload implementation
  after the NewChirp unlock succeeds. The image and channel decoder remain
  experimental until a physical read/write/read-back is reported.
- Evidence: official CPS ZIP SHA-256
  `c07f3664c7bf87721376042c53a06b29055fec0c2ccc3d6192c8d005b4582f72`;
  installer SHA-256
  `6bf5c0feda83007e7d5bce468c059af499bd2fd89335422b28771d787e655a2a`;
  ASAR renderer/main hashes and E1 call-path analysis, plus public E3 read and
  write captures from an original-firmware unit
- Driver SHA-256:
  `2adc7e1e35ccb597e5b8ad0580393c3dd9915eebc60794c4953b5ef381bcb93d`
- Unsupported firmware: public V1.19 and V2.02 units reject the fixed password
  stage. Baofeng CPS 1.5.1 also reports password failures on those units, and
  its renderer contains no alternate version-dependent handshake. NewChirp
  does not guess credentials or attempt writes on those variants.
- Hardware validation: none by NewChirp. Upstream support was validated by its
  author on earlier firmware, and public OEM captures prove the same sequence.
- Official CPS retained at
  `/Users/rlopez/Downloads/Baofeng_BF_Series_CPS_1.5.1.zip`.
- Next milestone: read an original-firmware radio with a standard K-type cable,
  compare its image with CPS, then perform one controlled write/read-back.
  Supporting V1.19/V2.02 requires a working OEM capture or documented newer
  password challenge.

### Baofeng K67 Pro

- Maintainer: NewChirp driver recovered from the official shared K6/K63 CPS
- Maintained driver: `drivers/newchirp_baofeng_k67pro.py`
- Protocol notes: `docs/BAOFENG_K67PRO_PROTOCOL.md`
- Official CPS: `BAOFENG_K6_CPS_1.1.2_20240913.zip`, SHA-256
  `3f9c52ece3a8b6726fba4135b5a0f458b5d81f47d2e83af75045e82d8931b917`
- Installer SHA-256:
  `62b3cd09bedc8c5d789e293743363efe7434fec2fe631959954e3ca80d91162e`
- Extracted `BF-K6 CPS.exe` SHA-256:
  `a9017b8b840c4e00e9d575077dc2d44f465ccab2f30fba6dbb4c18e58f08e271`
- Driver SHA-256:
  `c6a98d6365c135a56e5054a25311b33a71cfd018195c4bd58a3efdc628563603`
- Transport: 115200 8N1 with DTR and RTS asserted; entry
  `PROGRAMBF-K6PROU`, ACK `06`, identity request `F`, 31-byte identity response
  containing `K6PROU`, 64-byte addressed reads, and exit `E`
- Image: `0xd040` bytes with sparse program ranges. The first 1,000
  32-byte records map CHIRP memories 1-1000 to CPS indexes 0-999.
- Implemented: receive/transmit frequencies, split and transmit-disabled
  channels, independent CTCSS/DCS and polarity, GB2312 names, wide/narrow FM,
  airband AM presentation, High/Low power, and scan skip. All unknown bytes
  remain in the saved image.
- Read/write policy: complete sparse read. Write (2026-12-05) sends the
  1,000-channel table only, in CPS order and framing: entry and identity as
  for a read, then `57 addr:u16be 40 payload[64]` for `0x0000-0x7CFF`, one
  `06` ACK per block, a 1 s wait and five resends, and no exit command
  (CPS `Communication::Write`). The CPS also rebuilds and writes
  `0x7D00-0x803F` (VFO A/B at `0x8000`), `0x9000-0x907F`, `0xA000-0xA2BF`,
  `0xC000-0xC03F` and `0xD000` from its own settings model; NewChirp never
  sends those. New channels start from the CPS template (all `FF`, bytes
  12-15 zero); deleted channels are all `FF`. Unverified on hardware: that
  the radio keeps a write that ends after the channel table.
- Evidence: static IL analysis of the artifact-hashed CPS, covering serial
  setup, handshake, read framing, sparse ranges, channel serialization,
  frequency packing, tone tables, and flags. No CPS executable was run.
- Model provenance caution: Baofeng's official page names the CPS K6/K63 and
  has no official K67 Pro product entry. The K67 Pro association currently
  relies on a third-party CPS tutorial, so exact model/firmware variants remain
  unverified.
- Offline validation: raw frequency vectors, 68-byte block framing, all sparse
  ranges, channels 1 and 1000, CTCSS/DCS, airband AM, sparse image assembly,
  registration, and read-only policy.
- Hardware validation: none. No physical read, OEM capture, or reporter image
  has been received.
- Website catalog: listed as `K67 Pro (experimental)`; the browser Web
  Programmer profile reads and writes the same channel table.
- Next milestone: a physical read, then one channel edit, write, power
  cycle and read-back.

### Quansheng TK11 / TK11(8) upload

- Stock driver: pinned CHIRP `tk11.py`; NewChirp overlay
  `drivers/newchirp_tk11_upload.py` (SHA-256 `d28fcf14e037d9e4ca7e0501e742733cb919bf0f019c852911e6fc9853caaf68`).
- Problem (2026-11-26, 1.0.75, firmware 5.00.18, mailbox UID 1044): reads
  work, but the write got no reply, then an unframed one. Stock `do_upload`
  never sends the connection request (0x1F4) that registers the session's
  magic code, and ignores each block's response.
- OEM evidence: Quansheng's official package "TK11 Firmware+CPS+Upgrade
  Tool 2025.10.17" (zip SHA-256 `c14118ad...dfdd6`), `TK11_EN(2.19).exe`, a
  Setup Factory installer whose payload is XOR 0x07 + PKWARE DCL; the
  recovered `TK11.exe` (.NET, SHA-256 `0839e005...a843`) runs `main.Login()`
  (connect 500 -> 501, model and password checks) before every read and
  write, stops at the first block not answered with 510, and reboots (1501).
- Fix: connect first (3 tries), refuse a radio with a programming password,
  check every block, reboot. Offline-tested against a radio model that only
  accepts writes inside a session; not yet confirmed on hardware.
- Known differences from the CPS: CHIRP writes the whole 0x23000 image; the
  CPS writes region by region (channels, VFO, FM, settings, scan, DTMF,
  5-tone, NOAA, password, picture).

### Moonraker Metis

- Maintained driver: `drivers/newchirp_qyt_kt780plus.py` (`MoonrakerMetis`,
  SHA-256 `27751005b55f9db03e7741801065042286b8a8e5d4771f3008c74dab1b579da0`)
- Ledger: `w-20261203-e693`. Protocol notes:
  `docs/MOONRAKER_METIS_PROTOCOL.md`
- Evidence: Moonraker's Metis software is QYT KT5500_CPS V22.08.12
  (`KT5500_CPS.exe` sha256
  `77e2fa3e6521ae438c71c730a6fcbe05208cce32ead6f19d8e25bcc0d052ae8b`,
  from `MOONRAKER_Metis_PC_Software.rar` sha256
  `aea856b47dc4ed8470480b77743813b3c4f2fce1dbe21e3d00b542060a33c159`);
  its handshake is CHIRP's `MSTRING_KT5000`. Write sequence from the CPS
  write dialog (`FUN_0054c6b0`, `FUN_0054da00`), static analysis only.
  Owner read through the Web Programmer (mailbox UID 1253, image with
  `WP9114` at 0x3F70) and confirmation that it matches the radio (UID 1279).
- Implemented: read of 0x0000-0x3FFF, channels decoded with CHIRP's QYT
  KT-5000 layout; identification accepted as the CPS does and kept as
  `metis_ident`. Power 0 High, 1 Low (CPS), 2 Mid (radio menu; mapping
  unconfirmed), 3 shown as High as the CPS does.
- Read/write policy: experimental channel write. Writes 0x0000-0x30FF as
  the CPS does (first block `58 00 00 10`+16, then `06 58 AH AL 10`+16,
  one `06` per block, no retry, stop on the first missing ACK). Refuses an
  image without `WP9114` at 0x3F70 and a radio whose identification
  differs from the saved `metis_ident`. Nothing above 0x30FF is written.
  Settings hidden. Re-encoding the owner's 200 channels changes no byte.
- Hardware validation: read confirmed by an owner (UID 1279, Web
  Programmer). Write: none.
- Known limitations: Mid power mapping and per-level watts unconfirmed;
  radio settings not editable; Web Programmer profile still read-only.
- Next milestone: an owner writes one changed channel, power-cycles the
  radio, and confirms it on the radio and in a fresh read.

### Zastone D500

- Maintained in `drivers/newchirp_qyt_kt780plus.py` as `ZastoneD500`
  (driver ID `Zastone_D500`), a subclass of the Moonraker Metis
  driver. File SHA-256 `356ad775f17ff3baea69c9dadfdd7d43904942ae0fef0433a90380d1a2e234f2`.
- Field report (mailbox UID 1679, Windows 1.0.99, COM9): with the QYT
  KT-5000 entry the D500 answered the KT-5000 magic with a 50-byte
  identification, and CHIRP's KT-5000 check stopped on the missing WP9114
  fingerprint ("Radio identification failed"); stock CHIRP and the Web
  Programmer behave the same.
- OEM evidence (static only): Zastone "D500 Software V1" (zastone.com,
  `1777176750.rar`, SHA-256
  `2a0eb1d66e84b2b8f83c42265b83ba55051502881495d3f1a1050dd16f0cf399`;
  `D500_EVIP_CPS.exe` SHA-256
  `55ad0926c7eef77ff9378fdfe4535d1e1800ca27a0792d325e1299b223c1b820`), a
  rebuilt QYT KT5500_CPS V22.08.12 (build path `MP32_KT5000_2B_separate`):
  magic `55 20 21 01 23 FF DC 02` (0x465201), 9600 8N1, identification
  accepted when byte 0 is 06 and byte 49 is 0x55 (0x482b95), no model
  string compared; reads `53 AH AL 40`; writes `06 58 AH AL 10` + 16 bytes;
  200 channels. "D500 V2 Version" (`1777175996.rar`, SHA-256
  `61377a5c22129b209aab97ffee301e0912383b0a43c2dc3775299a3afdc38d00`,
  `D500_V20_CPS.exe` SHA-256
  `aa1038eb8ad162555fa69e67862f5c5710c9ddb6c6b96d06dbd2958e53c32fa5`)
  uses magic `55 20 25 07 06 FF DC 02` and an all-band layout; not covered.
- Write evidence (static, 2026-12-28): the V1 CPS write dialog (start
  0x54fb70, OnComm handler 0x550ec0; 4,235 instructions) and its channel
  decoder (0x475450) are instruction-for-instruction the KT5500 CPS's with
  addresses masked, with the same 16.0/256.0 address constants. See
  docs/MOONRAKER_METIS_PROTOCOL.md for the sequence.
- Owner's reads (mailbox UIDs 1834, 1836, 1837): channels 1-25 match a photo
  of the CPS; `WP4214` at 0x3F70 and, with `D500`, in the identification.
  Re-encoding all 105 stored channels changes no byte.
- Read/write policy: channels only, 0x0000-0x30FF in 16-byte blocks, no
  block resent. Refused before the first block when the image or the
  connected radio lacks `WP4214`, or the identification differs from the one
  saved with the image. Raw power 2 is shown as Mid as on the Metis, but the
  D500 CPS offers only High and Low.
- Web Programmer: `zastone-d500`, same policy.
- Hardware validation (mailbox UIDs 1863/1864, Web Programmer in Firefox):
  the owner renamed one channel, wrote it, restarted the radio and read it
  again. The name had changed, no other channel had, and the radio's own menu
  agreed. The radio restarts after a read or write, as with Zastone's
  software. The desktop write uses the same sequence but has not been tried on
  a radio. This does not confirm the Moonraker Metis.
- Known limitations: settings are hidden, Mid power is unconfirmed, and the
  V2 all-band D500 is not covered.

### Quansheng UV-K5 family

- Maintainer: NewChirp override of the upstream CHIRP UV-K5 handshake helpers
- Maintained file: `drivers/newchirp_uvk5.py`
- Transport: UV-K5 framed serial at 38400 8N1
- Implemented: all channel, settings, and variant behavior from the pinned
  upstream CHIRP UV-K5 implementation
- Read/write policy: unchanged. Unknown firmware continues to use CHIRP's
  read-only restricted profile and remains blocked from memory or settings
  writes.
- Identification policy: retry a missing or non-printable firmware reply up to
  five times, accept a fully printable version field without requiring a
  trailing non-printable byte, and report bounded reply bytes if all attempts
  fail.
- Evidence: upstream CHIRP `uvk5.py` and the 2026-10-28 NewChirp 1.0.22 report
  from [redacted-email] showing a complete 16-byte hello reply while the
  selected UV-K5 unsupported profile reported that it could not determine the
  firmware version
- Driver SHA-256:
  `f2c98269c04030de71c5e228edc036b5925137ba0b3af3e714c12025b88da3b4`
- Hardware validation: none for this identification override.
- Next milestone: affected owner retests after restarting the radio in normal
  mode; if it still fails, submit the hexadecimal `UV-K5 hello` reply and the
  firmware string shown by the radio.
- Retevis RA79 read (2026-12-03, mailbox UID 1204, Windows 1.0.82 "Memory
  download incomplete" after about 20 s): Retevis ships Quansheng's UV-K5
  CPS for the RA79 (`RetevisPortableStationCPS_Setup_EN.exe`, PSCPS.exe
  sha256 `06da6e6c6061bf4fbef8b7e8349dd897759f14858fb197f20840334614fd82c1`;
  FCC and CE zips carry the same installer). Its protocol matches CHIRP's,
  but it reads only below 0x1D00 and never 0x1D00-0x1FFF (calibration).
  The RA79 profile now keeps a refused calibration block blank (0xFF,
  metadata `newchirp_calibration_unread`) instead of failing; writes never
  touch calibration. A refused block below 0x1D00 still fails and names its
  address. Hypothesis from the CPS and timing, not yet confirmed on the
  reporter's radio.
- Echoing cables (2026-12-04, UIDs 1204/1257): the RA79 owner's trace shows
  every UV-K5 command echoed by the cable and no radio reply. A command and
  a reply share the UV-K5 framing, so stock CHIRP decoded the echo as the
  answer ("Memory download incomplete"; Web Programmer "Unexpected UV-K5
  response footer"). `drivers/newchirp_uvk5_echo_compat.py` (all UV-K5
  family drivers) and the Web Programmer drop an exact copy of the last
  command and read the radio's reply after it; an echo-only cable now fails
  as no response. The calibration hypothesis above is unconfirmed; the
  owner's radio has not answered yet (plug seating).

### Quansheng UV-K1 / UV-K5 V3 (F4HWN 6.3)

- Maintained profile: `QuanshengUVK1F4HWN63` in
  `drivers/newchirp_uvk5.py`
- Protocol notes: `docs/QUANSHENG_UVK1_F4HWN_PROTOCOL.md`
- Identity: the reporter's hello deobfuscates to `F4HWN v6.3.0`
- Firmware evidence: `armel/uv-k1-k5v3-firmware-custom` release `v6.3.0`,
  source commit `3261ca7883d5b0b60c0905d8766612dee7b4191d`, and the matching
  F4HWN CHIRP driver SHA-256
  `a307886d90b6481b441c2cd34b622c8dacfc2080a34fc1e0ea2377054ee4ef96`
- Transport: UV-K5 framed protocol at 38400 8N1, 128-byte chunks
- Memory: `0xB190`-byte image, 1,024 channels, 1,024 channel names, 1,031
  attributes, 24 scan lists, and 14 VFO records
- Implemented: channel and VFO read/write, frequency, offset, duplex, CTCSS,
  DCS, mode, tuning step, power, TX lock, busy-channel lockout, frequency
  reverse, PTT ID, compander, and scan-list assignment
- Read/write policy: require `F4HWN v6.3.x` or `v7.0.x`; write only
  `0x0000-0xA177`; preserve calibration at `0xB000-0xB18F`. An image is
  written only to a radio of the series it was read from (6.3 images
  without firmware metadata are still accepted by 6.3 radios).
- F4HWN 7.0 (2026-11-22, ledger `w-20261119-7381`): the official
  `f4hwn.chirp.v7.0.0.py` (SHA-256
  `8eb622ec4a4eeaa26cf77ef878022e066b3d674d9fa214bf99c889571b9f4f41`)
  differs from the 6.3 module only by naming two formerly unused bytes,
  `set_rxg` (RX noise gate) and `set_fnt` (display font). Layout, size and
  every channel structure are unchanged. Settings stay hidden; the bytes
  round-trip unchanged within one series.
- Settings: hidden until the complete F4HWN settings layout has dedicated
  validation. Firmware and scan-list MIX data remain untouched by channel
  edits.
- Evidence: static tracing of the F4HWN firmware serial paths and matching
  official CHIRP driver, plus replay tests derived from the reporter's exact
  obfuscated hello and synthetic EEPROM traffic
- Hardware validation: none. Offline protocol and image tests pass.
- Next milestone: reporter downloads and saves an image, edits one unused
  channel, uploads it, reconnects, reads it back, and confirms the channel on
  the radio before wider write support is enabled.

### Quansheng UV-K5 with F4HWN firmware v4.x

- Maintained driver: `drivers/newchirp_uvk5_f4hwn4.py`
  (`Quansheng_UV-K5_F4HWN_4.x`), model "UV-K5 (F4HWN 4.x)"
- Protocol notes: `docs/QUANSHENG_UVK5_F4HWN4_PROTOCOL.md`
- Identity: hello reply starting `F4HWN v4.` (owners report `F4HWN v4.3`,
  mailbox UIDs 1145, 1333, 1420; the UV-K1 / UV-K5 V3 port reports
  `F4HWN v4.3.x`). The stock UV-K5 and UV-K1 selections route these radios
  here; the egzumer profile (which wants `EGZUMER `) and the F4HWN 6.3
  profile name this profile in their errors.
- Evidence: firmware source `armel/uv-k5-firmware-custom` tag `v4.3`
  (tarball SHA-256
  `a88a7b98ac41b0551cd21e5c37ab8e283207d98bea7e93273f00f1888b331bec`) and
  `armel/uv-k1-k5v3-firmware-custom` tag `v4.3.2` (tarball SHA-256
  `484560841439e7e11e950a8fbf6a92df05e0de76dd0293f8bf86f4006daf36e7`);
  F4HWN's CHIRP module `uvk5_egzumer_f4hwn_ver_4_3_0.py` (SHA-256
  `fb123e10f99efe89fecbc16ce732a4355b3a9528b511bbb9c4566137b90b534d`),
  whose memory format is identical in the 4.0, 4.1, 4.2 and K1 4.3 modules.
- Transport: stock UV-K5 framing, 38400 8N1; reads `0x0000-0x1FFF` in
  0x80-byte blocks with reply ID, length and address checks.
- Memory: 8 KB; 200 16-byte channels at `0x0000`, 14 VFOs at `0x0C80`,
  attribute bytes at `0x0D60` (band, compander, scan lists 1-3), names at
  `0x0F50`, calibration `0x1E00-0x1F8F`.
- Implemented: channel and VFO read/write: frequency, offset/duplex, TX off,
  CTCSS/DCS with polarity and cross modes, FM/NFM/AM/NAM/USB, 24 tuning
  steps, eight power levels, 10-character name, TX lock, busy lockout,
  reverse, PTT ID, DTMF decode (when the build has DTMF calling),
  compander, scan lists 1-3. Images saved by F4HWN's own module
  ("UV-K5 (egzumer + f4hwn)") open through an alias.
- Read/write policy: requires `F4HWN v4.x` on read and write; writes only
  `0x0000-0x1CFF` in 0x80-byte blocks, then resets. Calibration, build
  options and the `0x1FF2-0x1FFF` F4HWN settings are never written. An image
  NewChirp read from other firmware is refused before any write.
- Known limitations: radio settings hidden; BYP/RAW demodulator channels
  show as FM (kept unless the mode is changed); off-grid airband
  frequencies show as the nearest channel, like the stock UV-K5 driver.
- Hardware validation: none. Offline: synthetic serial replay tests
  (`test/uvk5_f4hwn4_driver_test.py`) and decode plus channel round-trip of
  two owners' F4HWN v4.3 reads (UID 1145 SHA-256
  `31e979b7a4a4fe275b4d34a7bb2675e59e19c0dd96d579f02b4b2bbe1560ba60`, UID
  1420 SHA-256
  `b0077ac82f14f48f58b14d88fcf9fa978501929bad6705aed0d66849ac51d919`; not
  committed). Ledger `w-20261201-726a`.
- Next milestone: an owner reads with this profile and compares channels;
  then edits one unused channel, writes, power-cycles, reads back and
  confirms it on the radio.

### KSUN UV-K60 rebrand

- Compatibility profile: `KSUNUVK60` in
  `drivers/newchirp_uvk5.py`
- Transport: pinned CHIRP Quansheng UV-K5 framed serial at 38400 8N1
- Implemented: the complete stock UV-K5-family channel, settings, read, and
  write path under the selectable `KSUN_UV-K60` model identifier
- Read/write policy: unchanged from the selected pinned UV-K5 profile. Known
  UV-K5-family firmware prefixes use the normal driver; unknown firmware uses
  CHIRP's read-only restricted profile.
- Evidence: HamTech M0FXB community documentation identifies the KSUN UV60
  family as UV-K5-family hardware, and the 2026-11-05 submission uses the same
  family protocol. No NewChirp physical read or write comparison exists yet.
- Driver SHA-256:
  `ef1a5561b2bc2e64b8273faec2db8510d5ca29434a9ffce6f44547d59d7cb83a`
- Hardware validation: none
- Next milestone: select `KSUN UV-K60`, download the full image, compare its
  channel and settings fields with the stock UV-K5 profile, then perform a
  controlled write and read-back before promoting it beyond experimental.

### Icom IC-V3500

- Maintained driver: `drivers/newchirp_icom_icv3500.py`, SHA-256
  `35af286526dff64752d754c0f738bc2f3fce19b2bca3efa99e8d75bff24f5f9a`
- Protocol notes and CPS hashes: `docs/ICV3500_PROTOCOL.md`
- Implemented: 200 channels with 6-character names, scan edges, call channel,
  tone/TSQL/DTCS and their reverse forms, FM/FM-N, four power levels, skip,
  banks A-J, reverse duplex, transmit inhibit, DTMF; settings, bank link,
  DTMF memories, bank names and comment.
- Read policy: refuse a wrong size or an IC-2300H, which reports the same
  model number but keeps its settings elsewhere.
- Write policy: check image, model and map revision first; send all 197
  blocks at 9600 baud; require the radio's OK. Nothing is retried.
- Known limitations: marine channels, VFO records and the F-1/F-2 profiles are
  preserved, not shown (DTMF speed and memory are copied to them, as CS-V3500
  does). The Web Programmer edits channels 0-199 only.
- Hardware validation: none.
- Next milestone: the owner's full read compared with CS-V3500, then one
  changed channel written and read back after a power cycle.

### KSUN UV125D

- Maintained driver: `drivers/newchirp_ksun_uv125d.py`, SHA-256
  `2630fe84ae353de78334d1e33098850b43a1a1b556310850e6fab03c84bdb763`
- Protocol notes and CPS hashes: `docs/KSUN_UV125D_PROTOCOL.md`
- Implemented: 1000 channels with 10-character names, split, CTCSS/DCS and
  cross tones, three power levels, narrow/middle/wide, scan, PTT ID, busy
  lock, scrambler, compander, reverse/talk around, frequency hopping;
  settings, key functions and zone names.
- Read policy: find each page by its marker; the last channel
  and name pages may be missing (UID 1905: no `1A`/`1B`), which lowers the
  channel limit; stop on any other missing channel, name or settings page. A password-locked radio is refused.
- Write policy: whole pages in CPS order after all pages are located. Tuning
  data (marker `02`) is never read or written. No page is created and no
  failed block is retried.
- Known limitations: DTMF, 2-tone, 5-tone, MDC1200, GPS, colours, passwords
  and VFO records are preserved, not shown.
- Hardware validation: none complete. One radio identified itself and gave its
  page list, then the read stopped at the missing pages (UID 1905).
- Next milestone: the owner's full read compared with the KSUN software, then
  one changed channel written and read back after a power cycle.

### KSUN UV-K60 Plus

- Maintained driver: `drivers/newchirp_uvk60plus.py`
- Protocol evidence: `docs/KSUN_UVK60PLUS_PROTOCOL.md`
- OEM programmer: KSUN `MH-580` version 0.2, dated 2025-10-24
- OEM ZIP SHA-256:
  `790507b60b875259a1a2ba665ca39f5be31793870722706494123ddd7e8b2ac9`
- OEM executable SHA-256:
  `b241af593ba2b327a0b155bd287813df37becaa275294bae5ca77b5c3a19e79f`
- Radio evidence: `X-TFSI V5: UV60dplus`, serial `26UV60DPLUS00798`
- Transport: 38,400 8N1, `P{OJI}E` entry, eight-byte `P311` family
  identity, 32-byte `R <address:u16be> 20` reads, and `E` exit
- Image: `0x2A00` bytes across `0x0000-0x1F40` and `0x2000-0x2A00`;
  the `0x1F40-0x2000` gap is preserved without a read
- Implemented: complete raw-image retention; 199 channels (MH-580 grid);
  RX/TX frequency, duplex/split, CTCSS and DCS on RX and TX with polarity,
  High/Mid/Low power labels, Wide/Narrow, scan skip (map `0x1A20`), 8-byte
  names at `0x0D40` (the `0x2000` table read before was the radio's default
  `频道NNN` labels), and Busy Lock and PTT ID extras. In-use map `0x1A00`
  decides which channels exist
- Read/write policy (2026-12-17): experimental channel write. Upload sends
  the whole image exactly as MH-580 does: `R 1B40` password block first
  (refused unless it matches the image), then 32-byte `W` blocks
  `0x0000-0x1F3F` and `0x2000-0x29FF` with a byte-sum checksum, one `06`
  per block, no block retries, `E` only after the last block. New channels
  and deletes use MH-580's exact bytes; edits keep every bit MH-580 does not
  edit. Receive-only channels cannot be created (MH-580 cannot either).
  No settings page
- Evidence: E1 static Ghidra/objdump trace of `MH-580.exe` (receive state
  machine `FUN_00415ce0`, password check `FUN_00410430`, timer `0x412060`,
  grid `FUN_00413f40`, editor `FUN_00411210`, maps `FUN_00411f50`); E2
  offline replay of the read and write sessions; E3 the three owner images
  (UIDs 667, 878, 1431) round-trip byte-identically. Details in
  `docs/KSUN_UVK60PLUS_PROTOCOL.md`
- Driver SHA-256 (2026-12-17):
  `4cf681e068d30b19d62dfb1c4919c6ad399517a107c10ef5ef28aa0613058f8b`
- Website: experimental catalog entry; the Web Serial profile is still
  read-only and needs the same write sequence before it can write
- Hardware validation: reads confirmed by the owner (UIDs 878, 1431);
  **no physical write yet**
- 2026-11-22: the first same-state NewChirp read and MH-580 file agree on
  every byte both read, except that MH-580 blanks records 84-97, whose bits
  are clear in the in-use map. NewChirp shows 83 channels, as MH-580.
- Known limitations: the meaning of MH-580's "SPEC" and "SPEC QT/DQT"
  flags, Scramble, and byte 15 is preserved but not exposed; transmit power
  in watts is unknown
- Next milestone: owner writes one changed channel, power-cycles, reads
  back, and compares with the saved image (see the protocol notes)

### Radioddity DB40-G (tone fix on the CHIRP driver)

- Maintained file: `drivers/newchirp_db40g_compat.py`, a wrapper around the
  tone decoder of CHIRP's `radioddity_db40g.py`; transport and layout are
  CHIRP's.
- A stored tone of 0 now means no tone. An owner's channel 36 (RX tone
  `FFFF`, TX tone `0000`) failed to decode (mailbox UID 1974).
- Evidence: the owner's file decodes offline. No write tested on a radio.

### Baofeng UV-9R

- Maintainer: NewChirp override of the upstream CHIRP `UV9R` driver
- Maintained file: `drivers/newchirp_uv9r.py`
- Transport: CHIRP WP970I clone serial at 9600 8N1
- Implemented: all channel, VFO, settings, and memory-map behavior from the
  pinned upstream CHIRP `UV9R` implementation
- Read/write policy: read behavior is unchanged. Upload resends the identical
  16-byte block at the same address up to three times when the radio does not
  return the expected `06` acknowledgment. An exhausted retry reports the
  exact block address.
- Evidence: upstream CHIRP `baofeng_wp970i.py` and the 2026-10-29 NewChirp
  1.0.24 report from [redacted-email]. The second radio completed a 92-channel
  read but did not acknowledge the first upload block; another UV-9R Pro could
  both read and write.
- Driver SHA-256:
  `5a6e55d29462acd87f9670b0c4653e9a100752da68ad3a984f38f72e6151198e`
- Hardware validation: none for this retry override. The upstream layout has
  existing hardware use, but the reported newer unit has not completed a write.
- Next milestone: affected owner retests an unmodified read image. If writing
  still fails, upload that image and the vendor CPS installer so the changed
  chipset’s write command can be reverse engineered.
- UV-9R Pro "V2" writes (2026-12-28, ledger `w-20261227-d0af`): the owner's
  trace (mailbox UID 1785) shows the radio silent from the `06` after the
  block at 0x1FC0 onward, so it seems to end the session once the end of
  memory is read; stock CHIRP reads that block right before writing. Static
  analysis of Baofeng's UV-9R CPS (`WP970I_ENG_CPS.exe`, download SHA-256
  `9d0786e094c2e028febfb49ce19c8b7a1b0530657cb26298f36f0b5fd3587610`): the
  OnComm handler at 0x4A9500 answers the radio's identity with the first
  frame, `06 58 hi lo 10` + 16 bytes (21 bytes, length set at 0x4ABE2F),
  sends every later frame the same way (0x4A9E37), and reads nothing first.
  The owner says that software writes these radios and the change stays.
  NewChirp follows it only after an unanswered first block. Offline-tested
  against a simulated radio.
- V2 retest (2026-12-30, mailbox UID 1935, 1.0.114): block 0x0000 was
  acknowledged, block 0x0010 was not. NewChirp now waits for a late second
  `06` before the next frame. This is a hypothesis from the owner's traces;
  the CPS analysis does not settle whether a frame gets one `06` or two.
  Offline-tested only.
- V2 write order (2027-01-02, mailbox UID 1996, 1.0.116 still stopped at
  0x0010, so the longer wait was not the answer): further static analysis of
  the CPS channel window shows it does not write in memory order. It sends
  channel block 0x0000, its name block 0x1000, then 0x0010, 0x1010 and so on
  for 128 channels (0x4AA133, flag 0x5F121E, step 16.0 at 0x4014A0), and cuts
  a block that starts with `FF` to one byte (`06 58 hi lo 01 FF`). NewChirp
  now sends exactly those frames. Settings are written by other CPS windows
  and are not written to these radios yet; NewChirp compares them afterwards
  and says so when they differ. Static and simulated-radio evidence only.
  Next milestone: the owner's V2 write on the next build.

### Kenwood TS-2000

- Maintainer: NewChirp override of the upstream CHIRP live CAT driver
- Maintained file: `drivers/newchirp_ts2000.py`
- Transport: Kenwood live CAT serial connection
- Evidence: CHIRP's `ts2000.py` driver and a field report from a TS-2000 owner
- Hardware verified: channel download succeeds
- Field issue: channel upload can exceed the shared Kenwood live driver's
  one-second command-response ceiling
- Change: NewChirp retains the upstream protocol implementation but allows up
  to two seconds for read commands and five seconds for `MW`/`MC` write
  commands. A 2026-11-11 TS-2000 report showed `ID` replying after 1.20 seconds,
  which exceeded the former one-second read window.
- Settings: the TS-2000 does not expose radio-wide settings through CHIRP.
  NewChirp now reports that state without first downloading all 290 channels.
- Diagnostics: serial errors include a bounded CAT trace with the failed
  operation and memory location, elapsed time, refusal/no-response result,
  and detected radio ID. Channel contents are not recorded.
- Write status: protocol-level tests pass; upload/read-back retest on physical
  hardware is required before calling the timeout fix hardware-verified
- Next milestone: the affected owner retests the identification/read with 2.0
  seconds, then validates both a small loadset and the full 258-channel
  loadset with a read-back comparison. Submit the generated communication
  trace if either operation still fails.

### Kenwood TH-D75

- Maintainer: NewChirp override of the upstream CHIRP `THD75Radio` driver
- Maintained file: `drivers/newchirp_thd75.py`
- Transport: Kenwood PC/CAT commands through the TH-D75 USB programming cable;
  auto-baud from 9600 through 57,600, then clone transfers at 57,600
- Implemented: all channel, D-STAR, bank, and MCP-D75 image behavior provided
  by the pinned upstream CHIRP driver
- Read/write policy: unchanged from upstream CHIRP. This override changes only
  CAT response handling.
- CAT policy: accept a two-second reply window and ignore one exact command
  echo before accepting the radio response. A missing second response still
  fails normally.
- Evidence: upstream CHIRP `thd74.py` and the 2026-10-29 NewChirp 1.0.23 report
  from [redacted-email] showing ID-like replies at every baud without a
  recognized model response
- Driver SHA-256:
  `afd8176a9f3389addfee863462086938aa59cda57e7d361feda9dde04a85ab91`
- Hardware validation: none for this echo/slow-response override.
- Next milestone: affected owner retests with MCP-D75 closed and the same
  COM port selected throughout. If it still fails, submit the new ID reply
  text so the adapter echo behavior can be distinguished from radio settings.

### Kenwood TK-3401D

- Maintained driver: `drivers/newchirp_kenwood_tk3401d.py`
- Protocol notes: `docs/KPG171D_PROTOCOL.md`
- Model: Kenwood TK-3401D dPMR446/analogue PMR446
- Device help: Kenwood-compatible USB programming cable. Close KPG-171D
  before starting a transfer.
- Transport: KPG-171D command protocol, starting at 9600 8N2 and continuing
  at 19200 baud
- Implemented: model identification, a zero-key session, 64 KiB addressed
  read, 128-byte block acknowledgements, complete raw-image retention, and a
  provisional PMR446 record scan for the 32 channel slots
- Read policy: read-only. The complete image is retained even if the channel
  decoder cannot identify it.
- Write policy: disabled. The physical direction flags, tones, power, keys,
  zones, and dPMR-specific fields have not yet been confirmed.
- Evidence: KPG-171D `1.10.1.0` executable SHA-256
  `3bd15b126fa0776e7f4206ed81931bba1ca4f5884cc81d1f719c1ec9331fb6fd`;
  REA 6.5.0 and Ghidra 12.1.4 analysis of the handshake, identity checksum,
  addressed reads, writes, and programming-mode exit
- Driver SHA-256:
  `48325e592ab71d1d2d6f029484f547082ee0e0598a5e7c0a6401132310d16fd8`
- Hardware validation: none. Offline tests cover identification, the 128-byte
  address sequence, PMR446 record discovery, and blocked upload.
- Next milestone: perform a physical TK-3401D read, compare the discovered
  records and names with KPG-171D, then map the remaining fields before
  considering any upload capability.
- Website catalog: must be listed as experimental.

### Kenwood TK-350 and TK-359

- Maintained driver: `drivers/newchirp_kenwood_kpg23.py`
- Protocol notes: `docs/KPG23_PROTOCOL.md`
- OEM programmers: KPG-23D 1.01 and KPG-32D 1.00
- CPS archive SHA-256 values:
  - `kpg23d.zip`:
    `2407d17f2f8890db3b21bdfe69beb7154444c3ecd5d44dd743c4e9d45d0279af`
  - `kpg32d.zip`:
    `91b828a2d1e032b807ae3bed107426b844833483015a73c7b801f89446c8f37e`
- Representative channel-data hashes:
  - KPG-23D `SAMPLE.V1B`:
    `6b61db4739fc1e19d18f47171620bdbb3ced2decb63c4aca9aaa87abb970b981`
  - KPG-32D `SAMPLE.FDT`:
    `0107e63b70d156acabb2873b6ab8ddcbb0e291e94b15b0cff95889ae00ba5189`
- Driver SHA-256:
  `694fee9f466e86c0373ccc7b0ef2e034df8d46c64827dc30f369097cf3fb761c`
- Ground-truth files saved by the OEM programmers in QEMU with known
  frequencies typed in (2026-11-26; hashes in `docs/KPG23_PROTOCOL.md`):
  `sample.u1f` (TK-350 450-470), `sample.u4f` (TK-350 400-430),
  `uhf359.fdt` (TK-359 450-470). The bundled `.V1B` samples are TK-250 VHF
  files.
- Transport, TK-350 (KPG-23D 1.01 QEMU register trace with a simulated
  radio, 2026-11-26): 4,800 baud 8N2 through BIOS INT 14h (DTR raised, RTS
  raised only while sending on a real PC), `0x02` answered by a 6-byte
  identity that is not checked, `06`/`06`, 28 `R <hi> <lo> 80` requests from 0xF000 answered
  `W <hi> <lo> 80` + 128 bytes with `06`/`06` after each, no exit command;
  a `Z` reply fails the read (KPG-23D). The 2026-11-13 notes (9,600 8N1, 8-byte
  identity, `Z`, `E`) came from the BIOS's boot-time COM1 set-up and were
  wrong; no TK-350 owner's radio ever answered them.
- Transport, TK-359 (KPG-32D 1.00 QEMU trace, run to "Done Reading"
  against a simulated radio, 2026-11-26): 9,600 baud 8N2, BIOS INT 14h lines,
  `PROGRAM`/`06`, `02` -> 8-byte identity checked back to front ("P0359" +
  band + `81`), `06`/`06`, `S 03 <hi+AC> <lo> 80` -> `X` echo + 128 bytes +
  sum8, `06`/`06` (bad sum: `15`, retry), `E`/`06`. A uniform block comes
  back as `Z` echo + one fill byte with no checksum (0x16468); a real TK-359
  sends it for blank blocks, and NewChirp 1.0.74 rejected it as a bad header. NewChirp reads every
  0x80 block except 0x0400-0x04FF (a superset of the CPS's data-driven
  reads).
- Implemented: full raw-image retention; TK-350 16-byte records with RX/TX
  decode in every KPG-23D UHF band (band digit at 0x0D05) and names;
  TK-359 32-byte records at 0x3400 with flag-byte frequencies (6.25/5 kHz,
  bit 16) and names. Before 2026-11-26 the TK-350 hid channels outside
  450-470 MHz and the TK-359 decoded unused offset 0; an owner's TK-350
  read showed 0 channels. The `0x02` identity request is retried up
  to three times when the radio enters PC mode late or the first reply is
  fragmented.
- Read/write policy: read-only. Uploads remain disabled because the
  channel option fields, settings map, model-specific write protection,
  and final partial-block behavior have not been validated on hardware
- Evidence: official CPS static traces plus the supplied KPG-23D/KPG-32D
  sample data. The identity/read request sequence was also observed in a
  controlled DOS VM. The response header after `W` remains classified as
  a family-derived replay rule, not hardware capture. On 2026-11-17,
  [redacted-email] reported zero identity bytes on both COM3 and COM4
  with NewChirp 1.0.56 and TK-350 selected; the bounded retry covers a
  late-ready radio without retrying memory writes.
- NewChirp hardware validation: TK-350 full read completed on the owner's
  radio with 1.0.74 (2026-11-26, mailbox UIDs 1011-1016); channels not yet
  confirmed. TK-359 handshake and `Z` replies observed (UIDs 1014, 1015,
  1018); read not yet completed.
- TK-359 real-radio decode (2026-11-28, ledger `w-20261126-95c9`, owner
  image from mailbox UID 1054, SHA-256
  `2c3bb88fd91e949cdcb2e3e71ff9f14b419bbdbc95ac4cfa21323f51a1829ba6`): the
  name is the 4 bytes at 0x11 stored last character first ("OPEN" is held
  as `NEPO`, "GYM" as `FF MYG`); KPG-32D's own " 1 " sample reads the same
  either way, which hid this. 20 of the 22 channels decode to RX 460.550
  with a TX word of 0x23E8 and TX flag 0x00, which the 5 kHz rule turns into
  373.64 MHz; channel 4 has the same word with flag 0x80 (467.050) and
  channel 5 is 460.700 simplex. A TX value outside 406-470 MHz is now shown
  as TX off instead of a -86.9 MHz offset.
- TK-359 step rule corrected (2026-11-28, second owner radio, mailbox UID
  1093, image SHA-256
  `6befe9b408dfadd5aa9d27a37e955d2bc5de020efd6590378a2357b78858fb4a`): all
  counts are 6.25 kHz steps; flag bit 7 is not a step bit. Bit-7-clear words
  decode to the KPG test pairs 460.100/460.000, 450.100/450.000 and
  469.900/470.000 (RX matching the owner's screen), 459.925 MHz instead of
  367.94, and the first radio's TX to 467.050 (+6.5 MHz). Flags are kept on
  write; non-6.25 kHz frequencies are refused. Writes stay disabled: the Web
  Programmer has no KPG-32D write session yet, and the desktop write needs
  a controlled owner test.
- Write path (2026-11-26): both OEM write sessions traced in QEMU and
  implemented (TK-350: 26 `W` blocks, never 0xFC00-0xFCFF, identity must
  match the image's `P350n`; TK-359: only blocks changed since the read, `Z`
  or `X` + `03` commit). Offline-tested against simulators of the traced
  behaviour. TK-350 writing enabled 2026-11-26 (desktop and Web
  Programmer) for a controlled owner test: edit one existing channel, write,
  power-cycle, read back.
- TK-359 writing enabled 2026-12-01 (desktop and Web Programmer) for a
  controlled owner test, after the owner confirmed channels with TX flag
  0x00 and 0x80 both transmit (mailbox UIDs 1162/1163) and writing every
  unchanged channel back left both owner images byte-identical. Edits are
  RX/TX frequencies of existing channels in 6.25 kHz steps, flag bytes kept;
  renames, TX off, tones and new channels are refused. Only blocks that
  differ from the image read from the radio are sent, and the radio's
  identity must equal the image's copy at 0x0500. The Web Programmer
  compares with the last read or write in the page, never an imported file,
  and refuses a change to the partial last block (0x5380). The identity is
  model and band only, so two TK-359s of the same band are not told apart:
  write only to the radio just read.
- First owner write attempt (2026-12-02, Windows 1.0.82, mailbox UIDs
  1196/1197): nothing reached the radio. The attached image (sha256
  c844bc17...) is byte-identical to his 2026-11-28 read (6befe9b4...). None
  of his edits were writable, so the driver found no changed blocks and
  returned without contacting the radio, but the app showed "Write
  completed". His channel 21, the 469.900/470.000 MHz test pair, was skipped
  because CHIRP's `validate_memory` treats the band top as exclusive for TX,
  and deleting it was ignored because the bridge swallowed the driver's
  refusal. Fixed in the desktop app: the TK-359 band now includes
  470.000 MHz, the bridge reports `nothingWritten` and refused deletes of
  occupied slots, and the app shows "Nothing was written to the radio".
  The Web Programmer already stopped with "nothing to write" and accepts
  470.000 MHz.
- Hardware (2026-11-27, desktop 1.0.76, mailbox UIDs 1055/1056): the owner
  wrote his TK-350 about a dozen times; the radio kept working and the other
  channels receive and transmit. His edited channel 114 did not transmit:
  it is a 5 kHz channel (record byte 13 = `80`), which NewChirp decoded and
  re-encoded as 6.25 kHz. KPG-23D 1.01 (records loaded in QEMU) shows byte
  13 bit 5 = RX 6.25 kHz / clear 5 kHz and bit 6 the same for TX, with 5 kHz
  anchors `8C5E` (RX) and `AF90` (TX) at 450 MHz; channel 114 was 428.310 /
  435.910 and the edit stored 353.020 / 344.010. Fixed in desktop and Web
  Programmer: decode by the bits, encode keeping the channel's step when the
  frequency fits it, otherwise setting the bits for the step it needs.
- 2026-12-17 channel tables, QT/DQT, names and TX off (ledger
  `w-20261127-dc5d`, `w-20261127-75b5`, `w-20261217-8241`; full notes in
  `docs/KPG23_PROTOCOL.md`, "Channel tables, QT/DQT, names and TX off").
  Evidence class: OEM-saved files. KPG-23D 1.01 and KPG-32D 1.00 (hashes
  above) ran in FreeDOS 1.4 under QEMU (`FD14-FloppyEdition.zip`
  `45b1fa7c...efc5a`); known values were typed in, each step saved and
  diffed. Eleven files are in `docs/evidence/kpg/` (`kpg23d_t1`-`t8`,
  `kpg32d_a1`, `a2`, `a8`) and the tests replay every step byte for byte;
  five steps on the UID 1093 owner file are recorded by bytes and hashes
  only.
  - TK-350: DQT word = `111 0` + the 12 bits `1 0 0 <9-bit octal code>`
    in reverse bit order, complemented for Inverse (D023N `81 ec`, D754N
    `79 e3`); bit 15 of the Decode word is the Signal option and is kept.
    `0x0D05` = model type (00 Basic 32ch, 01 Full 160ch), band `S` = Sp
    tune 327-550 MHz (both owner radios). No channel count exists: a
    channel is a record with an RX word; Scan bitmap `0x0D40` (set = Del,
    cleared for a new channel), group bitmap `0x0D60` (Full only, Add when
    a channel enters an empty group, Del when its last channel goes).
    Erased record `FF`*13 `E0` `FF FF`. Default name `"%3d "` of the
    channel number within its group.
  - TK-359: tone types in `+5` (bits 1-0 Decode, 3-2 Encode; 01 QT, 10
    DQT), QT word Hz x 10, DQT word `0x0800` | octal code, bit 15 Inverse.
    TX off: TX count `FFFF`, RX flag bit 3 cleared, Encode cleared to
    `(old & 0x7000) | 0x0FFF`. Names: first character at `+0x14`, `FF`
    padding. `0x050C`/`0x050D` = lowest/highest channel in use, recomputed
    by KPG-32D on every channel edit; the radio uses channels up to
    `0x050D` only, which explains why the UID 1093/1237 owner sees three
    channels (`0x050D` = 3) although 20 are stored. Deleted record `FF`*5
    `f3 7f` `FF`*25; new record and default name `"%2d "` as in the notes.
  - Driver: both radios add, delete (never the last channel), rename and
    set QT/DQT (CHIRP Tone/TSQL/DTCS/Cross, both polarities); TK-359 TX off
    and back on; TK-350 Skip = Scn Del and memory bounds from the model
    type (32 or 160). Writing every unchanged channel back leaves all
    three TK-350 owner images (UIDs 1055, 1066, 1250) and all three TK-359
    owner images (UIDs 1054, 1093, 1237) byte-identical, so a no-op write
    still sends nothing. The first real TK-359 edit recomputes `0x050D`,
    as KPG-32D does, so the UID 1093 radio's channels 5-21 become usable.
  - Offline validation: `kenwood_kpg23_driver_test` 47 tests pass.
    Hardware: none of the new fields has been written to a radio yet.
  - Driver SHA-256 `403e33f807f467a2d2feb2be2774f06a05f7a7866438a79c8e2f7fae2f36a0cf`.
- Known limitations: power (TK-350 byte 12 bits 7-6), busy lockout,
  shift, signalling (kept, not editable), TK-359 scan list, TK-359 5 kHz
  frequencies and the settings pages are not supported. Text the owners'
  TK-359s hold at record `+0x0C..+0x10` is kept but not shown.
- Next milestone: TK-359 owner changes one channel's frequency, writes,
  power-cycles, reads back and confirms it on the radio (then graduate the
  core read/write); TK-350 controlled write/read-back; then one owner test
  each of an added channel, a DQT channel and (TK-359) a renamed / TX-off
  channel. The Web Programmer profiles need the same changes before the
  owners can test there.

### Kenwood TK-863G

- Maintained driver: `drivers/newchirp_kenwood_tk863g.py`
- Protocol notes: `docs/KPG76D_PROTOCOL.md`
- OEM programmer: Kenwood KPG-76D 1.00 for TK-373G/TK-863G
- CPS archive SHA-256:
  `94cfae17605565e92cf14135c7a391a450395e697f2a8d7053090b73df63cbee`
- CPS executable SHA-256:
  `2041afe2b14883ea1411d139227bb6c19ff4292c909c89599a812c475bafcfde`
- Uploader DAT SHA-256:
  `5afb8f37a3a28a0882b98eb8d340e6caec64f1b8b53b742426cac52ca3b89434`
- Transport: KPG-76D `PROGRAM` session at 9600 8N2 with the OEM
  9600/19200/4800/2400/1200 fallback order, `M0863` identity, `NRK`
  tuning record, `0x7C` memory-session request, 256-byte blocks asked for
  by number (`R`, `T` for 0x50-0x53) in KPG-76D's block set, additive
  checksums, fill responses, three-attempt recovery, and `E` exit
- 0x7C memory session: 3 s read timeout per try (KPG-76D 0x403110) and up to
  three tries in the same session, as KPG-76D's Retry button does
  (0x4037b0 -> 0x402ff0, MessageBoxA 0x15). 2026-11-25 Linux 1.0.75 report
  (INBOX:1000) got 1 of the 2 bytes; the error now shows the bytes received.
- Implemented: complete 32 KiB image read, OEM DAT unwrapping, model
  validation, 128 channel records, RX/TX frequency, offset, name,
  wide/narrow, CTCSS, DTCS, and cross-tone decode. All unknown channel bytes
  remain unchanged in the image.
- Read/write policy: read-only. The CPS write framing is understood, but the
  complete ownership map and physical write/read-back behavior are not yet
  validated.
- Offline validation: five focused tests pass, including three-byte
  fragmentation across all 128 blocks, checksum recovery, DAT unwrapping,
  supplied record encoding, wrong-model rejection, and blocked writes. The
  complete Python suite passes 404 tests with two fixture-dependent skips;
  all 215 Flutter tests pass and `flutter analyze` is clean.
- Hardware validation: none.
- Next milestone: the uploader performs a NewChirp read, compares all decoded
  channels with KPG-76D, and reports any missing option fields before the
  write map is considered.
- 2026-11-24 correction (INBOX:943, Linux 1.0.72 read stopped with "0 of
  2 bytes while starting the memory session" after a valid `NRK` record):
  KPG-76D's `0x403110` calls its SetCommTimeouts helper with 3,000 ms, not a
  sleep. The CPS sends `0x7C` right after `NRK` and waits up to 3 s for the
  two-byte reply, then 500 ms for the ACK. The driver used to idle 3 s and
  then wait only 1 s; it now matches the CPS. Framing is `9600,N,8,2` (the
  only mode string; the baud probe rewrites just the speed), so the driver
  and Web Programmer now use no parity instead of even. Offline-tested; no
  physical read yet.
- Website catalog: live as `TK-863G (experimental)` in the Kenwood catalog
  and **New Experimental Radio Support** from website source `be979f0`
  (`index-CbTrONP8.js`). The read-only `kenwood-tk863g` Web Programmer
  profile is included.
- 2026-12-14 (mailbox UID 1467, Windows 1.0.93, same `0x0D00` failure):
  KPG-76D asks for blocks by number (`52 00 0D`, `0x402580`), not byte
  address (`52 0D 00`), and reads only block 0, blocks 1-2, the channel
  blocks named at `0x5C`/`0x5E` when byte `0x40` is not `FF`, `0x50`-`0x53`
  with `T`, and `0x58`-`0x7F` (`0x403a10`). The DAT image starts at 0x40,
  not 0x70 (`0x406d10`), so channels are at radio `0x0320` and the identity
  at `0x5900`. Driver and Web Programmer now match; older saved images are
  moved back. Offline-tested; no physical read yet. Driver SHA-256
  `49131ebf0d316102fc02f85cf9286fc1be37e3ceeceeeffcd8224e36ef4d4401`.
- 2026-12-08 (mailbox UID 1339, second owner, Windows 1.0.90): the same
  block `0x0D00` checksum mismatch after the `0x0C00` fill block, with a
  different checksum on each run, and `0x15` in reply to the NAK. A `0x15`
  reply now asks for the block again (reads are harmless), and a block
  that never checks out reports both checksums and its 256 data bytes so
  the next report can be compared with a KPG-76D read. Web Programmer
  matched. Driver SHA-256
  `2ac53b9f20d1cb42653d0c70aa05888c8ce942f1e65ea5ab7fa2e476ed7bea8a`.

### Kenwood TK-270G

- Maintained driver: `drivers/newchirp_kenwood_tk270g.py`; the
  `NewChirpTK270G` class supersedes CHIRP's `Kenwood_TK-270G` registration.
- Driver SHA-256:
  `3c0bb1ad22bf94d32ba5cf687d7604028fdad375d79c7d73c0c7a04e83dd97b4`
- Transport: pinned CHIRP Kenwood Series 60G clone serial at 9600 with even
  parity and one stop bit. KPG-56D statically configures `9600,N,8,2`; the
  live serial setting remains unchanged pending an OEM capture or physical
  comparison.
- OEM evidence: KPG-56D v4.22 package SHA-256
  `7168c25603ab592cb5f3061ac56f71f80c6a83dccede4fbd54165bda5ea023e4`;
  main executable SHA-256
  `51530de3587c72c7cd4a7d6808b7a202614affbcc63a9f66917b90b61d380b28`.
  Full artifact and protocol evidence is in `docs/KPG56D_PROTOCOL.md`.
- Issue: the pinned `tk760g.py` extra-setting loop tests
  `setting != "bank" or setting != "bnumb"`, which is always true. It converts
  `bank` and `bnumb` to inverted booleans during every channel write. The
  NewChirp bridge writes active channels one at a time, so each upload can
  clear another channel from its bank and eventually generate zero programmed
  channels and zero banks.
- Correction: NewChirp now owns the channel decode and write methods. Decoded
  bank metadata no longer mutates raw image bytes. `set_memory()` writes
  `bank` and `bnumb` directly and never sends those two fields through the
  broken upstream boolean loop. Existing inversion handling for beat shift,
  compander, and busy-channel lockout is unchanged. A post-write bank-state
  check stops the upload before radio I/O if generated counts disagree with
  the active channel records. Before rebuilding those tables, upload now
  replaces erased bank and bank-index sentinels with safe defaults: bank 1
  and the channel's zero-based memory position.
- 2026-11-19 correction: `set_memory()` validated every channel's bank
  metadata but normalized only during `sync_out()`, so editing channel 1 on
  a radio whose channel 24 held index 128 stopped with "invalid bank
  metadata" before radio I/O (1.0.60 report, mailbox INBOX:808). Each
  channel write now normalizes all erased sentinels before rebuilding the
  bank tables, matching what `get_memory()` already shows. Regression test:
  `test_editing_one_channel_tolerates_erased_index_elsewhere`.
- Write recovery: if the radio rejects a data block with checksum status
  `0x15`, NewChirp resends the identical block up to three times. A persistent
  rejection closes programming mode and reports the block and attempt count.
  Other write acknowledgements are not retried.
- Offline validation: the shared `Kenwood_TK-272G.img` fixture is
  re-identified as a TK-270G. Its 36 active channels are round-tripped through
  the same decode/write path used by the bridge; all active bank assignments
  and bank indexes are retained and the generated channel/bank counts remain
  nonzero. A regression injects one block-51 checksum rejection and verifies
  that the identical frame is retried before the session exits. Another
  regression changes an active channel's bank index to the erased sentinel
  128 and verifies that an unchanged upload normalizes it before preparing
  the bank tables.
- Field evidence: the 2026-11-15 report from [redacted-email] failed
  with `Bad checksum in block 51 write`.
- Field evidence: the 2026-11-16 report from [redacted-email] downloaded
  channel 24 with bank index 128. NewChirp 1.0.56 then rejected the unchanged
  upload before radio I/O because validation ran against the unnormalized
  image.
- 2026-11-20 correction (ledger `w-20261120-8af9`, INBOX:855): 1.0.63 wrote
  without error but the last channel in the list was unusable on the radio.
  CHIRP's OEM-style `Kenwood_TK-760G.img` sample stores each record's
  `bnumb` as the 1-based position within its bank, matching the 0x300 table
  `(bank, position, bank-1, slot)`. Stock CHIRP, and so NewChirp, gave new
  channels and the 0x80 sentinel `slot - 1` (0-based), duplicating a KPG
  position and leaving the last one empty; `_prep_data` rebuilt 0x300 by
  slot order without touching record positions. NewChirp's `_prep_data`
  now renumbers every bank 1..n in the order of the current 0x300 table
  (new or moved channels after, by slot), writes the same positions to the
  records and the table, clears stale table entries through 0x4FF, and
  validation requires positions 1..n per bank. The TK-760G sample's table,
  bank counts and record positions rebuild byte for byte. The 0x7000
  per-channel ID area is still filled by count as in stock CHIRP; whether
  the radio indexes it by slot is unconfirmed.
- 2026-11-22 correction (ledger `w-20261120-8af9`, INBOX:877/884/887): 1.0.66
  still stopped at channel 24. The owner's read-back after the 1.0.66 write
  (SHA-256 `2fe8044a22fa40a0fbb2fb29eeb9383284f0c051dd118ffe98c10efba22788a4`)
  holds the corrected record positions 1..25, a 25-entry 0x300 table and a
  header count of 25, but the 0x1000 per-bank count is still `01 18` (bank 1,
  24 channels) from KPG-56D. NewChirp's `sync_out` override skipped every
  `RO_BLOCKS` entry, including 0x10-0x1E, which stock CHIRP writes when not
  empty, so the rebuilt counts never reached the radio. The override now
  matches stock: 0x10-0x1E are written unless empty, and 0x59-0x5E are never
  sent. A dry run of the owner's image against a fake serial port sends block
  0x10 as `01 19`. Regression:
  `test_upload_writes_rebuilt_bank_counts_block`.
- Hardware validation: none. No controlled NewChirp write/read-back has been
  performed on a TK-270G, and the OEM serial setting has not been compared on
  the wire.
- Next milestone: with a saved radio image and physical TK-270G, compare
  KPG-56D and NewChirp reads, perform an unchanged NewChirp write, then compare
  both read-backs for all channel and group metadata.

### Alinco DR-735T/E/R/J

- Maintained file: `drivers/newchirp_alinco_dr735.py`. It replaces the stock
  `AlincoDR735T` methods in place, so the `Alinco_DR735T` ID and existing
  64,000-byte images keep working. Protocol: `docs/ALINCO_DR735_PROTOCOL.md`
- Source: Alinco DR-735 Memory Editor 0.06. Download SHA-256
  `3931cfc1cab4b977d4f433582850995ed323cd7dc3c1f62e247281c0c7992924`,
  assembly SHA-256
  `a7e5ce73a821bb2469b546edfe943c8c7cac6cea39314b4a2599c7aa71f80eaa`
- Transport: 38400 8N1. Every command is CRLF-terminated, and its echo from
  the single-wire ERW-7 is validated; cables that don't echo are accepted.
  Read: `AL~` → `OK`, `AL~WHO` (9 OEM identities), `AL~EEPEL` for common
  channels and `AL~EEPDL` for extended channels and trailer blocks, with
  500 ms per block. Write: `AL~DR735J` → `OK`, 1000 `AL~EEPEL W` → `OK`,
  `AL~RESET` → `OK`.
- Implemented:
  - Channel fields: OEM tone semantics (TSQL encodes and decodes the same
    tone; Cross Tone->Tone for split tones), both DCS bytes, and the
    48-character name set.
  - Records: delete writes 0xFF (`can_delete` on), 10 banks, and the pch
    link, fav, bell, BCL, heterodyne, dcsOff and colors as extras.
  - Bands: per-model ranges (EN and RN narrow, no airband).
  - Extended channels: rows 1000–1413 use the OEM numbering (L, R, P, APL,
    APH, CAV, CAU, d00–d99 L/R) and are read-only.
  - Reads: if the extended part of a read fails, the 1000 common channels
    are still kept.
- Read/write policy: the read covers everything the OEM reads. The write
  sends only the 1000 common channels, the same EEPEL path stock CHIRP
  uses. Before entering write mode, it rejects any channel outside the
  connected model's bands, and an image read from a different model ID.
  Extended channels, VFOs, colors, settings and DTMF are never written.
- Evidence:
  - E1: static trace of `sio`, `btRead_Click`, `btWrite_Click`, `ExpandMem`
    and `Memory.btnOK_Click`.
  - E2: replay in `test/alinco_dr735_driver_test.py` (identities, OEM
    addresses, echo/no-echo, missing-echo and missing-reply diagnostics,
    short block, stock image decode and round trip, tone/DCS/name encode,
    delete, banks, upload sequence, band and model refusals, extended
    channels not written).
  - Web mirror: `lib/alinco-dr735t-web.ts` in the web repo, covered by
    `scripts/test-experimental-web-programmer.mjs`.
- Physical-radio validation: none
- Next milestone: a physical DR-735T read (common and extended) compared
  with the OEM editor, then one controlled common-channel write and
  read-back. After that, decode settings and enable extended-channel writes
  through `EEPDL` with the OEM's settings read-modify-write.

### Kenwood TM-V71A/E clone mode

- Maintained file: `drivers/newchirp_tmv71.py` (`Kenwood_TM-V71_CloneMode`).
  Protocol: `docs/KENWOOD_TMV71_PROTOCOL.md`
- Source: Kenwood MCP-2A 3.22. Archive SHA-256
  `901596b9b52d398131408d257c54dfb0548e79f269dfe830792a6e9ebce0e678`,
  `MCP-2A.exe` SHA-256
  `e7a71f0e58b32ec02f41f6da5f1b6b927177c0ba5a3b7a497c19cff23421bf48`
- Transport: 8N1, RTS/CTS, DTR+RTS asserted. Pinned CHIRP Kenwood `ID` baud
  probe, then `0M PROGRAM\r` → `0M\r`. Blocks `R hi lo 00` →
  `W hi lo 00` + 256 bytes, with the echo validated; host `06` → radio `06`;
  `E` → `06`. Reads `0x0000–0x7EFF` only; `0x7F00`+ (factory adjustment)
  and `0x8000`+ (RC-D710 head) are never requested.
- Implemented: the 1000 memories plus scan, WX and call specials, and body
  settings from the pinned CHIRP TM-D710 layout, which matches MCP-2A's
  shared map. Uppercase 8-character names. A TM-D710/RC-D710 identity is
  rejected with a pointer to the TM-D710 driver.
- Read/write policy: read-only. `sync_out` raises before sending any bytes.
- Evidence: E1 static trace of `Communication` (ctor, `Seq_ID/TY/0M/E`,
  `b(int,int)`, `Sequense_MemRead/MemWrite`) and E2 replay in
  `test/kenwood_tmv71_driver_test.py` (full, fragmented, wrong echo, short
  block, NAK, refused `0M`, TM-D710 identity, upload disabled, channel and
  settings decode)
- Physical-radio validation: none
- Next milestone: a physical TM-V71A/E read compared with MCP-2A. Then port
  the MCP-2A pre-write password and repeater rules and write from `0x0004`
  with a controlled edit and read-back.

### Kenwood live-mode write cache (TM-D710, TM-D710G, TM-V71, TH-D72, TH-D74, TM-V7)

- Maintained file: `drivers/newchirp_kenwood_live_cache.py`
- Transport: unchanged pinned CHIRP `kenwood_live` CAT commands (`ME`/`MN`
  for the TM-D710 family), 1 s per-command timeout, hardware flow
- Defect: stock `KenwoodLiveRadio.set_memory` runs
  `del self._memcache[number]`. NewChirp writes through a newly opened radio
  instance with an empty cache, so the first channel raised `KeyError(0)`,
  which was reported as "Reported error: 0", and nothing was written. Stock
  `erase_memory` also returned early for uncached slots, so channels deleted
  in NewChirp were silently left on the radio.
- Fix: `set_memory` no longer requires a cache entry, and no placeholder is
  left behind if spec construction fails. `erase_memory` reads an uncached
  slot first and erases it only when the radio holds a memory there.
- Evidence: 2026-11-18 NewChirp 1.0.57 Windows report (TM-D710, COM8). The
  read returned 51 channels. The write ended with five baud-probe `ID`
  timeouts, a successful `ID TM-D710` at the sixth attempt, `AI`, and then
  error `0`. Offline reproduction against the pinned CHIRP source raises
  `KeyError('0')` without the override.
- Offline validation: `test/kenwood_live_write_cache_test.py` covers a
  fresh-connection write, a failed spec that leaves no placeholder, erasing an
  occupied uncached slot, and skipping an empty uncached slot.
- Not covered: TH-G71, TS-590 and TS-480 override these methods themselves
  and keep their stock behaviour. Erase verification is not added to
  `verify_live_write` (it still receives `cleared=[]`).
- Hardware validation: none. Next milestone: the reporter writes one edited
  and one deleted channel on a TM-D710, then reads both back.
- Write readback (2026-12-06, TM-V71 macOS 1.0.86, mailbox UID 1282, ledger
  `w-20261206-7ade`): a 410-channel write finished, then the readback check
  logged five `Timeout waiting for data / Giving up` and reported channels 2,
  3, 4, 5 and 562 as "did not retain". Stock `_command` gives up after 1 s
  and returns a partial reply (a missing name then fails the comparison),
  and `get_memory` caches what it read, so the check never looked again.
  `verify_live_write` now re-reads a mismatched or failed channel up to two
  more times after a 0.5 s pause, a cache drop and `reset_input_buffer`. A
  channel that still differs is reported as before; one that cannot be read
  back is reported as unverified with a request to read the radio again.
  Offline tests only; whether the five channels were stored is unknown.

### Kenwood TM-D710P / TM-D710GP identity compatibility

- Maintained file: `drivers/newchirp_tmd710.py`
- Driver SHA-256:
  `63f9199a5d3ceca790228af78a3f782ac07e3133bed6c239e1531c40233f70a9`
- Transport and layout: unchanged pinned CHIRP clone protocols
- Implemented: accepts `D710GP` for the TM-D710G profile and `D710P` for the
  TM-D710 profile. The P suffix is treated as a compatible identity response,
  not as proof of a regional hardware model.
- Evidence: 2026-11-01 NewChirp 1.0.30 report from [redacted-email]; the
  complete command handshake reached `ID TM-D710GP` instead of `TM-D710G`
- Additional evidence: 2026-11-15 NewChirp 1.0.54 reports from
  [redacted-email] reached `ID TM-D710P` while the non-G TM-D710 profile was
  selected
- Name policy: the TM-D710 accepts eight-character channel names. NewChirp
  blocks an upload before radio I/O when an imported name is longer, instead
  of silently truncating it.
- Hardware validation: partial. On 2026-11-17, Robby reported that the control
  head COM port could not read, while the rear PC port read successfully on
  a TM-D710A. A RepeaterBook HMK file with names within the eight-character
  limit wrote successfully. A file containing longer names did not write.
- Next milestone: read the radio back after a short-name write, power-cycle,
  and compare every channel. Confirm the accepted `D710P` suffix on another
  firmware/unit before treating it as universal.

### Icom IC-746PRO

- Maintained driver: `drivers/newchirp_icom_ic746pro.py`
- Experimental prompt: added 2026-12-12 so the desktop warning matches the
  website's experimental label (`scripts/check_website_catalog.py`).
- Transport: Icom CI-V serial, 9600 baud, 8N1
- Model distinction: the original IC-746 uses CI-V address `0x56`; the
  IC-746PRO uses `0x66`. Sending IC-746 commands to address `0x56` leaves an
  IC-746PRO silent even when the cable and port are working.
- Implemented: exact IC-746PRO model identity and CI-V address, using the
  established IC-746 family live-memory implementation for channel fields and
  write policy.
- Evidence: Hamlib's public `ic746.c` definitions list address `0x56` for the
  IC-746 and `0x66` for the IC-746PRO; the NewChirp report from
  [redacted-email] showed CI-V address `0x56` selected for a radio reported as
  an IC-746PRO.
- Offline validation: exact model registration, CI-V destination address,
  frame construction, and separation from the original IC-746 profile.
- Hardware validation: none.
- Next milestone: read the IC-746PRO with CI-V address `66h` and
  CI-V Transceive off, then perform one controlled memory edit and read-back.

### Baofeng DM-32UV (OpenDMR firmware)

- Maintained driver: `drivers/newchirp_dm32_opendmr.py`
  (`Baofeng_DM-32UV_OpenDMR`); protocol and hashes in
  `docs/DM32_OPENDMR_PROTOCOL.md`.
- Evidence: static reading of the OpenDMR 0.13.1 source and CPS 0.15.1.
  Offline tests use a fake radio written from that source. No physical
  validation.
- Writes are enabled as experimental: only changed bytes of channels and zones
  are sent, and every sector is checked by CRC-32.
- Web Programmer: `baofeng-dm-32uv-opendmr`, same transport and policy; it
  gave the same result as the desktop driver for 4,500 random channel copies.
- Known limitations: settings, DMR ID, contacts and TG lists are not editable.
- Next milestone: an owner's read, then one channel write that survives a
  power cycle with zones and settings intact.

### Baofeng DM-32UV (WaveX firmware)

- Maintained driver: `drivers/newchirp_dm32_wavex.py`
  (`Baofeng_DM-32UV_WaveX`); protocol and hashes in
  `docs/DM32_WAVEX_PROTOCOL.md`.
- Evidence: static reading of the WaveX 1.8 source and web CPS. Offline tests
  use a fake radio written from that source. No physical validation.
- Writes are enabled as experimental: only channel sectors 0-42 can be
  written, every sector is checked by CRC-32 and the zone list goes last.
- Web Programmer: `baofeng-dm-32uv-wavex`, same transport and policy; it
  produced the same bytes as the desktop driver for 1,500 random edits.
- Known limitations: no settings, contacts, talk group names or receive list
  contents; reflector, room and D-STAR routing fields are kept but not shown.
- Next milestone: an owner's read, then one channel write that survives a
  power cycle with zones and receive lists intact.

### Icom IC-705

- Maintained driver: `drivers/newchirp_icom_ic7110.py` (`Icom_IC-705`, shared
  with the IC-7110); evidence and hashes in `docs/ICOM_IC705_PROTOCOL.md`.
- Evidence: Icom's IC-705 CI-V Reference Guide p. 18, checked against wfview's
  published field offsets and, statically, CS-705 1.30. Offline tests use a
  simulated radio. No physical validation.
- Web Programmer: `icom-ic-705`, groups 00-04 only (rows 1-500).
- Known limitations: USB only; no radio settings, group names, scan edges or
  D-STAR lists; cross-tone channels are read-only because Icom does not
  document how a memory stores them.
- Next milestone: an owner's read of one group (with a blank slot and, if
  possible, a cross-tone channel), then one channel write that survives a
  power cycle.

### Icom IC-7110

- Maintained driver: `drivers/newchirp_icom_ic7110.py`; protocol and hashes in
  `docs/ICOM_IC7110_PROTOCOL.md`.
- Evidence: Icom's IC-7110 CI-V Reference Guide (memory record, p. 22), with
  option lists and split layout checked statically against CS-7110 1.01.
  Offline tests use a simulated radio. No physical validation.
- Writes are enabled as experimental because the command is documented by Icom,
  affects one channel, and is acknowledged and read back.
- Web Programmer: `icom-ic-7110`, groups 00-04 only (rows 1-500), same write
  rules.
- Known limitations: no radio settings, group names, scan edges or D-STAR
  lists.
- Next milestone: an owner's read of one group, then one channel write that
  survives a power cycle. Check first how the radio answers for a blank slot.

### Icom IC-7100

- Maintained driver: `drivers/newchirp_icom_ic7100.py`
- Driver SHA-256:
  `5a1d39629cb1736c709d513b964672ab5dd44b90c6e4210f97a7f7556e2c011c`
- Transport and layout: unchanged pinned CHIRP live CI-V driver
- Issue: some stored memories contain reserved or undocumented mode indexes,
  including `11` and `0x85`. The stock driver assigns `None` to
  `Memory.mode`, which raises before its intended unknown-mode guard.
- Correction: unknown mode indexes are displayed as FM with an explicit
  comment, the mode field is immutable, and an upload to that channel stops
  before radio I/O. Known modes and all other channel fields retain the stock
  IC-7100 behavior.
- Evidence: the 2026-11-16 report from [redacted-email] reached the channel
  records and failed on mode `0x85` in bank 1 location 0, then exposed the
  stock `None` valid-list exception.
- Offline validation: fallback indexes, immutable-mode annotation, branch
  registration, and pre-I/O upload blocking.
- DV and record length (2026-12-17, mailbox UID 1534, w-20261217-8976):
  the mode byte is BCD; DV is 0x17 (IC-7100 Full Manual p.20-11, memory
  layout p.20-16), while stock `icomciv` puts DV at 0x18. Memory replies vary
  from about 90 to 121 bytes (TX block and D-STAR call signs optional); the
  stock 114-byte layout crashed on shorter replies. Short records are padded
  for decoding and written back at their reported length; DV and short
  records are edited in place so call signs, DSQL and the TX block are kept;
  DV forces filter 01; a CI-V NG reply to a write raises an error. Driver
  SHA-256 `032eb06775c2472a06b288c6dd46f5c614c63c5af84fad9c3b95c44def124960`. Simulated CI-V tests only.
- Hardware validation: pending. The reporter must retry a read and verify the
  affected channels against the radio before editing.
- Next milestone: identify the OEM meaning of the unknown mode byte from a
  reviewed CPS export or the reporter's saved channel details.
- 2026-12-19: every IC-7100 memory record is 114 data bytes (121 on the
  wire with header and FD). The owner traced the earlier 90-121 byte replies
  to a shared virtual CI-V port (VSPE with HDSDR running) and short flrig
  timings; on a direct connection every channel returned 121 (mailbox UID
  1580). A shorter record is now treated as cut off: it is read again up to
  three times, then the read or write stops with a message to close
  port-sharing software. A write never rebuilds a channel from a cut-off
  record (previously it sent the record back at the short length). DV
  channels still start from their own full record. Ledger
  `w-20261217-8976`.

### Icom IC-9700

- Maintainer: NewChirp override of the upstream CHIRP live CI-V driver
- Maintained file: `drivers/newchirp_icom9700.py`
- Transport: Icom CI-V over USB serial, 8N1, no hardware flow control
- Baud detection: 19200, 115200, 9600, 38400, 57600, and 4800
- Implemented: all channel fields, band views, satellite view, and settings
  provided by the pinned upstream CHIRP `Icom9700Radio` implementation
- Read/write policy: unchanged from upstream CHIRP. This override only
  validates the connection and does not alter channel memory encoding.
- Connection policy: a baud rate is accepted only after a CI-V memory response
  has the controller address `E0`, radio address `A2`, command `1A`, and
  subcommand `00`. Band and satellite views reuse the parent connection.
- Evidence: pinned CHIRP source
  `21e42e4518c167548af90ed7f9edf75e516c491a`, upstream IC-9700 CI-V format,
  and the 2026-10-29 NewChirp 1.0.23 report from [redacted-email] showing incomplete
  responses on COM13
- Driver SHA-256:
  `ab65a5b0699585d042257b727dc18003d0d5c41f649ed83dfdff659973d5a4d0`
- Band switching (2026-11-20, mailbox INBOX:825): a live radio keeps no
  clone image, so its saved snapshot holds only the band that was read.
  Choosing the 430 band from the Radio section list fed that snapshot to the
  image reader, which stopped with `Unknown file format`. `model-info` now
  reports `liveRadio`, and the app reads the chosen band from the radio.
  Tests: `test/chirp_bridge_catalog_test.py` (`ModelInfoTest`).
- Hardware validation: 2026-11-19 NewChirp 1.0.61 read 28 channels from a
  physical IC-9700 on COM7 (mailbox INBOX:825). Read only; no write and no
  second-band read confirmed yet.
- Next milestone: the 430 band read after the band-switch fix, then a channel
  write that reads back after a power cycle. Earlier: luc retests after confirming CI-V address `A2h`, USB baud
  rate 115200, `Unlink from [REMOTE]`, and `CI-V Transceive off`; then record
  a successful multi-band read and separate read/write validation

### Icom IC-E90 / IC-T90A clone transport

- Maintainer: NewChirp-owned transport with the upstream ICX90 memory schema
- Maintained file: `drivers/newchirp_icx90.py`
- Protocol notes: `docs/ICX90_PROTOCOL.md`
- Models: Icom IC-E90 and IC-T90A
- Transport: legacy Icom ICF clone serial at 9600 8N1
- Image: model bytes `25 07 00 01`, fixed size `0x2D40`
- Implemented: NewChirp ICF frame construction/parsing, four identity attempts,
  echo handling, checksum validation, fixed 32-byte block writes, clone-in
  turnaround, required clone completion, completion-safe readout, and the
  upstream channel, bank, settings, and special-memory schema. Memories marked
  `invisible_channel` are treated as empty before stale fields are decoded.
- Read policy: a download is successful when decoded frames cover the entire
  `0x2D40` image contiguously. This handles IC-E90 revisions that omit or
  malform the generic final end frame after sending the complete image. A
  normal end frame is still accepted. Every data frame's address, returned
  length, and checksum are validated.
- Write policy: wait for clone-in after `E3` before streaming 362 32-byte
  blocks. Each block uses the CPS checksum. The driver requires a final `E6`
  status byte `00` and reports a radio that does not complete the clone rather
  than claiming success.
- Upload procedure: power-cycle the radio and enter cloning mode as a fresh
  operation before writing. The radio must display `CL IN`; a radio left on
  `CL OUT` from the preceding download will not accept the write.
- Evidence: CS-T90A CPS archive SHA-256
  `c520827dd586f4bcd4304c999699b01c723ee0d4cbc0fbb0f07b6d04892d0fae`;
  executable SHA-256
  `aae6ea1353a3b0f85379bf30eb66a69fc7814a5a370a555acee2579d64ff7adf`;
  VB6 inventory identifies `clsCmcIcf3Drv`, `clsCmcIcf3Sequence`, and
  `clsCmcRadio`, with retry, answer, echo, and packet-size state.
- Field image 2026-11-02: Klas supplied a 11,769-byte CHIRP image,
  SHA-256
  `356041292a5b3edb9204c023359798981c19e406ccd02b5f87993ff3d770cc26`.
  NewChirp failed on stale data in memories 83 and 89; both carry
  `invisible_channel=1`, but upstream attempted to decode tone mode `4`.
  With the visibility guard, the image loads 82 visible channels and no
  parser exception.
- Driver SHA-256:
  `50a202391cbc2a5fceef7edc666fb79f6327c1123da742a3c6af2ae16e5cc42c`
- Experimental prompt: added 2026-12-12 so the desktop warning matches the
  website's experimental label (`scripts/check_website_catalog.py`).
- Hardware validation: NewChirp 1.0.45 completed a read and repeated writes on
  Tony G4WIF's IC-E90 once the radio had been reset to a clean codeplug. The
  new retry transport has not yet been physically retested.
- Offline tests cover identity retries, echoed and non-echoed cables, normal
  and missing download end frames, malformed checksums, truncated images,
  clone-in ordering, all 362 write blocks, exact image round trips, and
  missing completion status. The public 500-channel image also loads.
- Next milestone: Tony retests the next build from an unrepaired radio state,
  confirms the display changes to `CL IN`, and verifies the edited channel by
  read-back.

### Icom IC-F50V / IC-F60V capture

- Profile: `drivers/newchirp_icom_f50v_capture.py` (2026-11-19, request
  mailbox INBOX:816). Web Programmer: `icom-ic-f50v-f60v-capture`.
- Why: no public memory map, protocol notes or shared files exist, CHIRP
  has no driver, and Icom's CS-F50V is dealer software that NewChirp has
  not obtained.
- Basis: CHIRP's `icf520.py` (IC-F621-2, same land-mobile line) uses
  Icom's standard clone protocol: CLONE_ID `E0` → 4-byte model ID,
  CLONE_OUT `E2` with that ID → 16-byte legacy hex data frames → `Icom Inc.`
  end frame. The profile learns the model ID from the radio, clones out up
  to 64 KiB with 2-byte addresses, truncates to what the radio sends, and
  stores the model ID in the image metadata.
- Policy: read-only (`NEWCHIRP_WRITE_DISABLED`, `sync_out` refuses). Shows
  no channels. Decodes nothing.
- Driver SHA-256: `a00c14061e82ad8e578891466ff7f581a952ecf3809361660080a73e42d28465`
- Evidence: `test/icom_f50v_capture_test.py` (CHIRP's Icom clone simulator
  with an unknown model ID and size). Hardware: none.
- Next milestone: two or three owner captures with known channels, or
  CS-F50V `.icf` files, to map channel records; then a write-limited driver.

### Icom IC-F50V / IC-F60V (read-only channels)

- Driver: class `IcomF60V` in `drivers/newchirp_icom_f50v_capture.py`
  (2026-11-20), CHIRP ID `Icom_IC-F50V_F60V`. Same transport as the
  capture profile.
- Evidence: one owner's IC-F60V capture read in the Web Programmer
  (INBOX:842, image SHA-256
  `f94c00f3a034df39836a2eeb12066a27090e975e5ff337acd3db4c27d18eff3b`, kept
  out of Git) and the owner's list of eight channels (INBOX:843). This is
  a physical read through the browser transport, not through the desktop.
- Layout: 3538-byte image. `ICOM Inc` at `0x100`; the big-endian u16 at
  `0x110` is the data length minus 8. A section directory of 10-byte
  big-endian entries (id, record size, count, offset, 0) sits at the end
  and its 18 sections tile `0x180` up to the directory with no gaps. The
  driver locates the directory by that contiguity, not by a fixed offset.
  Section 2 is the channels: 16 records of `0x22` bytes. Record: name
  (8 ASCII, space padded), RX Hz u32 BE, TX Hz u32 BE (RX 0 = empty), two
  tone words at `0x10` (`0x8000` = none; values 0-50 seen, encoding
  unconfirmed), then flags/options.
- Check: all 8 listed channels match name and frequency. DECK 2 decodes
  460.500 MHz; the owner first listed 460.550, then confirmed 460.500
  (INBOX:848).
- Policy: read-only (`NEWCHIRP_WRITE_DISABLED`, `set_memory` and
  `sync_out` refuse). Every field is immutable. Images without a valid
  directory are refused with a pointer to the capture profile.
- Known limitations: tones, power, bandwidth, scan and zones are not shown.
- Driver SHA-256: `2178d6c8219b156808b8b4ba268729528343f630061515454b50ab9a3b75768b`
- Tests: `test/icom_f60v_driver_test.py` (5, synthetic image only).
- Write status (2026-12-17): still read-only. The programmer for this
  radio is Icom CS-F50V (there is no "CS-F60"; dealers also list a
  "CS-F50V Non-MM" build for radio firmware 3.6 or earlier). Icom does not
  publish it: the Icom America and Icom Japan firmware/software searches
  return no result for CS-F50V, F50V or F60V, and it is sold only through
  dealers. No copy reached the mailbox, so its clone-in path has not been
  reverse engineered. Write is not enabled on a guess because the capture
  shows real hazards: `0x000`-`0x0FF` holds what looks like per-radio
  tuning tables (CHIRP's IC-F621-2 driver skips `0x000`-`0x0FF` on write),
  the image is `0xDD2` bytes (not a whole number of 16-byte frames), and
  the header at `0x110` stores the data length twice (`0x0DCA`), so the
  radio may also check a sum or size the CS computes.
- Evidence needed for write: a dealer-supplied CS-F50V installer
  (static REA of its clone-in path: CLONE_IN command and model ID, the
  address ranges and frame sizes it sends, the order, any header or
  checksum it recomputes, the end frame and inter-frame timing), or a
  serial capture of CS-F50V writing this radio. A `.icf` saved by CS-F50V
  would also help map the remaining fields.
- Next milestone: obtain CS-F50V from an owner or dealer; tone settings
  for two or three channels to decode the tone words; a desktop read on
  hardware.

### Icom CI-V unset tone compatibility

- Override: `drivers/newchirp_icomciv_tone_compat.py` (2026-11-19, IC-910H
  report on 1.0.60, mailbox INBOX:810).
- Issue: `icomciv` decodes `mem.rtone = value / 10`. A channel that never had
  a tone set reports 0, which raises `'0.0' is not a valid value for
  'rtone'`. CHIRP's GUI marks only that channel bad; NewChirp's single-pass
  live read stopped after about four seconds.
- Correction: every CI-V memory frame's parsed object (including NewChirp's
  IC-7200 and IC-9700 frames) reads a non-standard `rtone`, `ctone`,
  `rtone_tx` or `ctone_tx` as 88.5 Hz, CHIRP's default. The tone is unused on
  such a channel. A later write stores 88.5 Hz in that unused field.
- Driver SHA-256: `fa9fb3d71c02bb70b27290e6e281cf4448e96fe31ae62a3929b94d7df1f146a5`
- Evidence: `test/icomciv_tone_compat_test.py` reproduces the reported error
  without the override and passes with it. Hardware validation: none.

### Icom CI-V empty template memory (IC-7410 write)

- Override: `drivers/newchirp_icomciv_template_compat.py` (2026-12-09,
  IC-7410 on Linux 1.0.92, mailbox UID 1371).
- Issue: `icomciv` `set_memory` reads the fixed `_template` memory and edits
  that frame into the channel being written. The IC-7410 template is memory
  99, an ordinary user memory. Empty, it answers `1A 00 00 99 FF` (the
  trace's 19-byte "incomplete response" is the 9-byte echo plus that
  10-byte reply), and the 42-byte IC-7410 layout laid over three bytes
  stopped every write with `ord() expected a character, but string of
  length 0 found`. Reads were unaffected. The reporter's export held only
  memories 1-3. Other CI-V models use P1 or scan-edge memories (100, 102,
  201) as their template.
- Correction: when the template frame is shorter than the layout, the
  channel being written is read and used as the template (its unknown
  fields and filter are kept). If it is empty too, a blank full-length
  frame is used with FIL1 in `filter`/`filter_tx`, the channel's mode in
  `mode_tx`, and 88.5 Hz in `rtone_tx`/`ctone_tx`. A filled template and
  channel erase behave as in CHIRP. The Web Programmer builds IC-7410
  frames itself and never reads a template, so it is unaffected.
- Known limitation, unchanged from CHIRP: the IC-7410 second (TX) block's
  frequency is shown as `Offset` multiplied by 100 (for example 2958 MHz
  for 29.58 MHz). It round-trips on write.
- Driver SHA-256: `c09ea5e45590f366912ffc875322fd472d3bd07a9d4f87c04586b996bfb66eb2`
- Evidence: `test/icomciv_template_compat_test.py` (fake IC-7410 behind an
  echoing interface) reproduces the reported error without the override and
  passes with it. Hardware validation: confirmed 2026-12-10 by the
  reporter on Linux 1.0.94 (mailbox UID 1386): reading and writing with
  memory 99 empty both work.

### Icom CI-V scan skip on radios without a skip field (IC-7300 write)

- Override: `drivers/newchirp_icomciv_skip_compat.py` and `apply_json` in
  `scripts/chirp_bridge.py` (2026-12-23, IC-7300 on Linux 1.0.99,
  `/dev/ttyUSB1`, mailbox UID 1670).
- Issue: `icomciv` `set_memory` runs `memobj.skip = 0` for a channel whose
  skip is `S`, with no guard. Only the IC-7000 (`BankMemFrame`) and IC-7410
  layouts have a `skip` field; on every other CI-V layout the bitwise struct
  raises `KeyError: 'skip'` (the `""` branch already caught it). The owner
  read the IC-7300, edited the channels (a saved CSV), and wrote 17: the
  trace shows the P1 template read, two channel writes (48-byte frames),
  then the third channel's template read and the KeyError before any bytes
  for it were sent. The IC-7300 reports `valid_skips = []`, but the edit
  screen offers Include/Skip/Priority when a radio lists no skip values,
  and CSV imports keep the `Skip` column, so a channel could carry `S`.
  Same path, same failure: IC-7610, IC-9700 bands, IC-7200, IC-746/746PRO,
  IC-7400, IC-910 and IC-7100 (all inherit `IcomCIVRadio.set_memory`; the
  IC-9700 satellite view has its own `set_memory` and never sets skip).
  No IC-705 driver exists in the pinned CHIRP.
- Correction: the driver writes a Skip channel as an ordinary channel when
  its frame layout has no `skip` field (detected per frame class), so
  P1/P2 special channels and direct CHIRP-API callers are covered too;
  IC-7000/IC-7410 keep CHIRP's behaviour. The bridge no longer applies a
  scan value the radio does not list in `valid_skips`: it keeps the
  driver's value and reports `skip` among the channel's adjusted fields.
- Known limitation: the IC-7300/IC-7610/IC-9700 CI-V memory frames have no
  scan-skip flag, so a Skip mark cannot be stored on these radios.
- Driver SHA-256: `22851bf411793e70de296c628a88e941b9971c6fc285ad3445c66dafe270c908`
- Evidence: `test/icomciv_skip_compat_test.py` (fake CI-V radios for the
  IC-7300 incl. P1, IC-7610, IC-9700 band, IC-7200, IC-7410, and a 17-channel
  bridge upload with alternate channels marked Skip). Stock
  `IcomCIVRadio.set_memory` raises `KeyError: 'skip'` on the IC-7300 and
  IC-7610 fakes. Hardware validation: pending.
- Next milestone: the reporter writes the edited channels with the update
  and reads them back.

### Kenwood TK-x80 channel table check (TK-880 write)

- Override: `drivers/newchirp_tk280_mapping_compat.py` (2026-12-21,
  TK-880 on Windows 1.0.99, mailbox UID 1607).
- Issue: `tk280` keeps each channel's place in a 250-entry table at 0x0300
  (group, number, group record, memory slot). The reported image held other
  data there (channel number 0, two entries sharing slot 68) and no channel
  frequencies at 0x2000. Allocating a slot raised a bare `KeyError: 68`, so
  every write stopped with "Could not prepare channel 1 (GMRS/FRS 1): 68".
  Nothing was sent: the bridge prepares every channel before uploading.
- Correction: before a channel is changed, the table is checked (group has
  a record, number 1-250, group record matches, slot below 250 and used
  once). An invalid table stops the write with a message naming the
  problem. Valid tables write as in CHIRP.
- Next milestone: the owner was asked whether the radio has working
  channels, whether KPG-49D last programmed it (and for its `.dat`), and
  whether it uses LTR trunking, to find the layout this radio uses.
- Driver SHA-256: `d54c2ba08c995bf911fccb9fb6f16276766b71ed3c46a876fd8ee8c68607a773`
- Evidence: `test/tk280_mapping_compat_test.py` (CHIRP's TK-880 test image,
  clean and with a shared slot or channel number 0). Hardware validation:
  none.

### Icom IC-7200 memory grammar compatibility

- Maintainer: NewChirp override of the upstream CHIRP `Icom7200Radio`
- Maintained file: `drivers/newchirp_icom_ic7200.py`
- Transport: Icom CI-V serial at 19200 8N1
- Implemented: the upstream live-memory channel, mode, filter, and read/write
  behavior with a corrected shared `MemFrame` field grammar
- Issue: pinned upstream `MEM_FORMAT` omits the comma after `unknown:3`, causing
  every CI-V memory response to fail with
  `syntax error in input:3: split:1` before channel decode
- Correction: the override supplies the same 11-byte frame layout with valid
  bit-field continuation punctuation and installs it only for the IC-7200
- Evidence: 2026-11-02 NewChirp 1.0.34 report from [redacted-email] on
  Windows COM3. The radio returned repeated 19-byte CI-V `1A 00` status
  responses before the parser error.
- Write record (2026-12-16, mailbox UIDs 1463, 1472): the IC-7200 `1A 00`
  record is 19 bytes (Icom IC-7200 Advanced Instructions p. 11-6): channel
  number, split (`00`/`10`), then a receive block (frequency, mode, filter,
  data mode) and the same block again, used for transmit when split is on.
  CHIRP edits the P2 template into each written channel, so every channel
  kept P2's frequency in its transmit block. The override now copies the
  receive block into the transmit block when split is off, as the manual
  recommends. The Web Programmer sends the same 19-byte record (it sent 12
  bytes for a new channel) and clears with the number and one `FF`.
- Readback (same report): channels 196-199 were stored but reported as
  "did not retain" because they had names and the IC-7200 stores none. The
  bridge's live readback now skips names, duplex and tones on radios that
  cannot store them (`live_memory_matches`, all live radios).
- Driver SHA-256:
  `59f4d9aa4ec0026452f80fd255b4aa9c96ab541fd10706e0c0e382442f39e82d`
- Hardware validation: read confirmed on the radio's own USB port (Linux
  1.0.95); writes to channels after the last used one kept on the radio
  (reporter, UID 1472). The corrected transmit block is offline-tested only.
- Next milestone: reporter retests a complete IC-7200 read, then verifies one
  controlled channel edit and read-back

### Icom ID-50 and ID-52

- Maintained driver: `drivers/newchirp_icom_id50_id52.py`
- Models: Icom ID-50 and ID-52
- Device help: Icom USB programming cable. Close CS-50 or CS-52 before
  starting a NewChirp transfer.
- Transport: Icom clone serial using the `IcomCloneFormat3` family protocol.
  Frames use `FE FE` framing and `FD` termination; commands `E0` through `E6`
  cover identification, model data, clone in/out, data, end, and completion.
  The driver uses raw escaped payloads and the high-bit transform recovered
  from the CPS.
- Serial settings: 9600 baud, 8 data bits, no parity, one stop bit
- Implemented: live model identification, full-image read, download-end
  truncation, model/revision checking, and 500 physical ID-50 channel records
  with channel availability, names, frequency, mode, duplex direction, offset,
  CTCSS, tuning step, output level, scan skip, and D-STAR callsigns
- Channel map: each record is 51 bytes. Receive frequency and positive offset
  are 32-bit big-endian Hertz at offsets 0 and 4. The 16-byte Shift-JIS/ASCII
  name starts at offset 12. Byte 9 is the physical mode selector: `00` FM,
  `03` AM, and `05` DV. Byte 10 packs scan skip in the high nibble and tuning
  step in the low nibble. Byte 11 packs duplex in the high nibble (`00` off,
  `01` minus, `02` plus) and output level in the low nibble. Byte 28 selects
  the tone mode (`00` off, `01` tone, `0B` TSQL); offsets 30 and 31 are the
  transmit and receive CTCSS indexes. D-STAR UR, RPT1, and RPT2 calls occupy
  offsets 30, 37, and 44 as 7-byte packed Icom callsigns in DV records.
  A separate 500-byte channel-availability table starts at image offset
  `0xA632`; `00` exposes the memory to CHIRP and `FF` marks a retained but
  unavailable factory record as empty.
- Unresolved fields: DTCS, reverse/cross-tone modes, remaining packed flags,
  zones, and settings. Unrecognized mode-selector values are logged and
  exposed as FM so they cannot abort a download.
- Read/write policy: reads are enabled and writes are explicitly disabled
  until the unresolved fields are validated with controlled physical images.
  Clone upload code remains in the driver for later validation but is not
  reachable from a normal write operation.
- Evidence: static REA/Ghidra analysis of Icom CS-50 1.03 (`CS50.exe` SHA-256
  `b9ce2ccc067560f8db8922f74889d5a4ecb88832ae1cba6760d6006a0f890470`) and
  CS-52 1.23 (`CS52.exe` SHA-256
  `50bd026943aeed5375e625a7eee65ec4d3c057a03097bfea3b668354a3daa933`);
  both contain `IcomCloneFormat3`, the Icom clone frame handlers, serial port
  setup, and the corresponding ID-50/ID-52 model strings. A physical ID-50
  image supplied by Nick Hale has size 229,669 bytes (`0x38125`) and SHA-256
  `908f22ecfa95b4e1eb6993f3dec123499cbd90a6e64f4099f44c46b2dff1d5db`;
  the two supplied read attempts are byte-identical. Radio firmware is CPU
  `1.05`, DSP `1.01`, and GPS `13196`.
- Field image 2026-11-01: Nick Hale's NewChirp 1.0.32 Windows read produced
  229,669-byte image `newchirp-7b9wb35_.img`, SHA-256
  `42b0f30169073cf679f283b0b3e776e8f29eb21e0b808d3882e128bc80ab67e1`.
  Comparing it with the previous verified image and the CS-50 built-in
  channel templates established the tone, duplex, tuning-step, output-level,
  and scan-skip packing. The same image's `0xA632` table has 29 zero entries
  followed by 471 `FF` entries, matching Nick's 29 saved memories. The radio
  retains factory AM records after the last available memory, so frequency
  validity alone cannot determine whether a channel is present.
- Driver SHA-256:
  `d05cf80346574e2cdabbf2d38df11036417a0eb8236da699a77835200de8b20c`
- Hardware validation: the ID-50 completed the clone download twice and all
  500 records decode without an exception. The latest supplied image exposes
  the 29 available memories as 24 FM and 5 DV; 12 are DUP+, 9 are DUP-, 15 use
  TONE, 8 use TSQL, and all report scan skip off. Twenty use low output and
  nine use high output. The retained factory AM records in unavailable slots
  are now hidden. No upload has been attempted. ID-52 still needs an
  equivalent physical image.
- Field evidence 2026-10-31: Nick Hale's ID-50 (Windows, NewChirp 1.0.28,
  COM4) completed a 55-byte model handshake and the clone-in transfer. The
  provisional ID-4100 parser then rejected a decoded mode. The saved clone
  image established the real 51-byte map and the mode-selector byte.
- Next milestone: Nick verifies that only the 29 available memories appear and
  checks Tone, power, skip, Duplex, and tuning-step values in the next normal
  build; obtain an equivalent ID-52 image; then
  validate DTCS, reverse/cross tones, zones, settings, write encoding, and a
  controlled one-channel write/read-back before enabling uploads.
- Website catalog: must be listed as experimental for both radios.

### Icom ID-5200

- Maintained driver: `drivers/newchirp_icom_id5200.py`; protocol and map in
  `docs/ICOM_ID5200_PROTOCOL.md`. Ledger item `w-20261217-1ae2`.
- Models: Icom ID-5200 (A version file seen; the E version uses the same
  CS-5200 map). Model ID `45 37 00 01`.
- Device help: connect the radio's USB port and close CS-5200 first.
- Transport: ID-5100 family Icom clone protocol (`E0`/`E1` identity, `E2`
  clone out, raw escaped `E4` frames with 32-bit addresses, `E5` end) with
  the high-bit transform, 9600 8N1, no high-speed switch. The image must be
  0x3F7C0 bytes and end with `IcomCloneFormat3`; anything else is refused.
- Implemented: download, 1000 memory channels (frequency, duplex, offset,
  FM/FM-N/AM/AM-N/DV, tuning step, scan skip, tone modes including TSQL-R,
  DTCS-R and the four cross modes, repeater/TSQL tones, DTCS code and
  polarity, D-STAR UR/RPT1/RPT2 and CSQL code, 16-character name), the four
  call channels, and the 100 memory groups as read-only banks with slot
  numbers (CS-5200 group and channel chains). CS-5200 `.icf` files open
  directly. TRAIN1/TRAIN2, Auto step and digital squelch show as read-only
  extra fields.
- Read/write policy: read-only (`NEWCHIRP_WRITE_DISABLED`; `set_memory` and
  `sync_out` refuse). The owner file has only factory channels, so the
  encoder, byte-8 resolution flags, group and free-list updates and the
  upload end frame are not verified.
- Evidence: Icom CS-5200 1.02 `Cs5200_ver102.zip` SHA-256
  `25fd0b014c51d0ced99a505f290708dc7cdca6437d73e1514b7d348a34200e7b`,
  `CS5200.exe` SHA-256
  `42f4c6c215722a107e16371188d653689f3259d30e7f7ebbfd3339ae7753c72f`
  (static disassembly: channel encoder 0x403F40, decoder 0x402D9B, group
  builder 0x447F34, frame parser 0x43BEA4, lookup tables 0x5635B0-0x563604);
  owner CS-5200 file from INBOX UID 410, SHA-256
  `bec30ad6334ee74a750c1260e7b0dea9cf966b3fe1310a08f5c341d8b6934824`
  (radio Main CPU 1.10). Offline tests: `test/icom_id5200_driver_test.py`.
- Hardware validation: none. Static, OEM-file and replay evidence only.
- Next milestone: a NewChirp download from the owner's radio, then a CS-5200
  file from a radio programmed with known test channels (see the protocol
  document) to confirm field encodings before any write work.

### AnyTone 778UV family

- Maintainer: NewChirp compatibility override of CHIRP's
  `AnyTone778UVBase.get_memory` (covers every 778UV, RT95, Micron UV,
  DBR2500 and YCM04vus model, with and without VOX)
- Maintained file: `drivers/newchirp_anytone778uv_compat.py`
- Driver SHA-256: `2edda856c44a05f9b93e2bb32cdd8236f502125a3b40590c87c9ffc2a2ef8330`
- Issue (2026-12-06, AnyTone 778UV VOX, Linux 1.0.88, mailbox UID 1289,
  ledger `w-20261206-3ad0`): channel 200 was marked in use in the occupied
  bitfield, but its 32-byte record was entirely `0xFF`, which is what the
  driver's own erase writes. The reporter links it to a supply-voltage drop
  at the end of an earlier write. CHIRP decoded the `0xFF` tone byte and
  raised `unknown ctcss tone value: ff`, so every read reported an
  undecodable channel and the bridge protected the slot from writes.
- Fix: a fully `0xFF` record is reported as empty whatever its occupied bit
  says. The next write erases it like every other unused slot, which clears
  the stale bit on the radio; the slot can also be programmed again. A
  record that is not entirely `0xFF` still goes through CHIRP's decoder, so
  other damage is still reported.
- Hardware validation: 2026-12-07, Linux 1.0.91, the reporter (mailbox
  UID 1325) read the radio without the undecoded-channel warning, saw
  channel 200 empty, wrote it, then programmed channels 199 and 200 and
  selected both on the radio. A power cycle before the read-back was not
  stated.
- Handshake (2026-12-07, mailbox UID 1320, ledger `w-20261120-9d64`): the
  cable echoes every byte sent, and CHIRP strips the echo only when the
  reply starts with it. A read started right after the radio was switched
  on got stale bytes ahead of the echoed `PROGRAM` and the radio's
  `QX 06`, so a radio that answered was reported as "No initial response
  from radio." The port's input is now cleared before `PROGRAM`, and a
  reply that ends with the echoed command and `QX 06` is accepted. The
  version reply that follows is still checked strictly. Offline-tested.
- Next milestone: a read straight after power-on succeeds on Linux
  `/dev/ttyACM0`.
- 2026-12-19: a PROGRAM that draws only the cable's echo (or line noise
  plus the echo) and no `QX 06` is retried twice after emptying the port,
  then reported as "the radio did not answer" with power-cycle steps
  (Debian 1.0.97, `/dev/ttyACM0`, mailbox UIDs 1576-1578: caret noise +
  echo, a read that stopped at block 0x3030, then a radio hung in PC mode).
  The bridge trace now shows a binary reply that follows the echo as
  "reply (22 bytes after the 4-byte echo)" instead of "incomplete
  response (26 bytes)". Offline tests only; ledger `w-20261219-e157`.

### BTECH UV-PRO

- Maintainer: NewChirp compatibility override of CHIRP's
  `BTECHUVPRORadio._read_frame` and `_connect` (Bluetooth SPP link only;
  commands and bodies are unchanged), the 0.9.6 write/erase checks, and
  the 1-30 channel numbering (see below)
- Maintained file: `drivers/newchirp_btech_uvpro_compat.py`
- Driver SHA-256: `a043bfd27076aad24288700bb4ff500902ab68d79b762cffce029b358be2fec0`
- Issue (2026-12-06, Windows 1.0.86, COM13 Bluetooth SPP, firmware 0.9.6,
  mailbox UID 1281, ledger `w-20261206-cdba`): the first request,
  GET_DEV_INFO `FF 01 00 01 00 02 00 04 03`, got `fe 00 00 00` within
  0.11 s. CHIRP's driver requires the first four bytes to be a GAIA header
  and stopped with `Unexpected data from radio (cmd 4): fe 00`.
- Evidence: HTCommander source (Ylianst/HTCommander `a9f9e09`,
  `src/lib/radio/radio.dart`, `gaia_protocol.dart`), the program the
  CHIRP driver was built from, which owners use with these radios over the
  same link. It waits 200 ms after the link opens, skips any byte that
  does not start an `FF 01` frame, and resends GET_DEV_INFO up to three
  times when no reply arrives. The macOS build in `~/Downloads/HTCommander.dmg`
  (0.2.1 build 103, SHA-256 `f55da807c09bbdf8…`) is compiled Dart and
  contains the same `gaia_protocol.dart` library. The OEM app (BTECH UV
  Programmer, Android `com.benshikj.ht.btech.ham`) has not been analysed;
  the APK could not be downloaded.
- Fix: the override does the same three things. Up to 256 stray bytes are
  skipped and logged; more than that, or stray bytes followed by silence on
  every attempt, still fail with the bytes received. An error status in a
  reply is not retried.
- Unknown: what `fe 00 00 00` is. If firmware 0.9.6 sends it instead of a
  GAIA reply rather than before one, the read will still fail, now after
  three attempts with the bytes listed.
- Hardware validation: none. Offline tests use a scripted link.
- Read confirmed (2026-12-07, Windows 1.0.90, Bluetooth SPP COM26, mailbox
  UID 1332): all three channel groups read; one needed the radio to re-pair.
- Writes on firmware 0.9.6 (2026-12-09, Windows 1.0.91, mailbox UID 1375,
  ledger `w-20261209-2cd2`): the radio reports `soft_ver` 150 and CHIRP
  refused every write ("Writes refused: firmware soft_ver 150 is not the
  tested 147"). Neither HTCommander (`a9f9e09`) nor benlink varies the
  25-byte channel record by firmware (benlink picks the record type by
  length, `protocol/command/rf_ch.py`; its only firmware-gated layout is BSS
  settings, threshold 136, which this driver never touches). The override
  now allows `soft_ver` 147 and 150 (`WRITABLE_SOFT_VERS`); any other version
  stays blocked. CHIRP's protections are unchanged: read before write,
  25-byte non-DMR records only, read-back of every write, and restore with
  verification on a mismatch. Tests: `test/btech_uvpro_compat_test.py`
  (`BTECHUVPROFirmwareWriteTest`). Write on 0.9.6 is not hardware-confirmed.
- Snapshot reopen (2026-12-09, mailbox UID 1376, ledger `w-20261209-afca`): a live radio's saved
  snapshot is CSV text in its `.img` file, so reopening the tab at start-up
  and Discard changes stopped with `Unknown file format`. `read-image` now
  takes `--model` and, only when CHIRP cannot identify the file and that
  model is a live radio, opens the snapshot through the live adapter. This
  applies to every live radio (IC-9700, UV-PRO and others). Tests:
  `test/chirp_bridge_catalog_test.py` (`LiveSnapshotReadImageTest`).
- Firmware 0.9.6 erase and power (2026-12-10, Windows 1.0.92, mailbox UIDs
  1390-1393): two write failures.
  - An empty channel on 0.9.6 reads back with bit `0x04` of byte 13 set.
    CHIRP's erase of that already-empty slot wrote 25 zero bytes, read the
    bit back and stopped with `Read-back mismatch on memory 0` (the original
    record was restored and verified). The override now leaves a slot the
    driver already reads as empty (RX 0) untouched.
  - Every channel at memory 0 stopped with `Refused: power level '50W'`. The
    live adapter keeps channels in CHIRP's CSV store, which renames power
    levels by watts (`Low` becomes `0.5W`) and gives a channel without one
    `50W`; the UV-PRO accepts only `Low`/`Med`/`High`. The bridge's live
    adapter now maps a stored level back to the radio's own (same name,
    else nearest power) for every live radio.
  - CHIRP's "writes are blocked" warning for soft_ver 150 is filtered; it
    appeared in reports although 0.9.6 writes are allowed.
  - Driver SHA-256
    `a043bfd27076aad24288700bb4ff500902ab68d79b762cffce029b358be2fec0`.
    Tests: `test/btech_uvpro_compat_test.py`,
  `test/chirp_bridge_upload_test.py`.
- 2026-12-13 hardware (Windows 1.0.93, mailbox UID 1449): the reporter's
  0.9.6 write succeeded. Rearranging a channel group then failed (UIDs
  1450-1453): the radio sets byte 13 bit 0x04 (`sign`) on every record it
  stores, so writing a channel (sent `80`, got `84`) and erasing an
  occupied slot both stopped as "Read-back mismatch", leaving the group
  half written (old channels looked duplicated). The write, erase and
  restore checks now ignore that one bit; every other byte must match.
  Driver SHA-256
  `a7929ddb05a737ccb7281273eef63493d3f540b3cc32f779c847cfa9578381bc`.
- Channel numbering (2026-12-17, ledger `w-20261217-9a3f`): channels of
  the active group are now shown as 1-30, as the BTECH app numbers them,
  instead of CHIRP's 0-29 (`memory_bounds` (1, 30)). Memory N is radio
  index N - 1; only the wire (READ_RF_CH body, WRITE_RF_CH record byte 0
  and its acknowledgement, the erase record) uses the index, so the radio
  is addressed exactly as before. Reads and writes outside 1-30 are
  refused before anything is sent, and error messages name the number
  shown. Live snapshots (`.img`), Undo backups and tab restores saved
  before the change hold 0-29: the bridge's live adapter now writes a
  `# NewChirp live snapshot: radio numbering` first line for this radio
  (`NEWCHIRP_LEGACY_SNAPSHOT_OFFSET`) and moves an unmarked snapshot up by
  one when it opens, so every channel keeps its radio slot. Known
  limitation: a CSV library file saved from a UV-PRO tab before this
  change still holds 0-29; its Location 0 is refused as outside 1-30 and
  the rest would land one radio slot lower, so re-read the radio (or
  renumber the file) before writing it. Copy/paste uses the target row
  and is unaffected. No Web Programmer UV-PRO profile exists (catalog
  listing only). Driver SHA-256
  `fd6d18333f156f4806665499751f7e07f90b535e8f506d27634b4344ad646522`.
  Tests: `test/btech_uvpro_compat_test.py` (`BTECHUVPRONumberingTest`,
  `BTECHUVPROSnapshotNumberingTest`), `test/chirp_bridge_catalog_test.py`
  (`LiveSnapshotReadImageTest`). Offline only; not hardware-confirmed.
- Next milestone: the reporter rewrites a channel group with fewer
  channels, then reads it back after a power cycle (core write
  confirmation).

### AnyTone 5888UV

- Maintainer: NewChirp compatibility override of CHIRP's
  `AnyTone5888UVRadio`
- Maintained file: `drivers/newchirp_anytone.py`
- Issue: the upstream driver decodes `sqlMode` as a three-bit value but
  indexes a five-item list. Raw values 5 through 7 therefore abort the channel
  read with `IndexError`.
- Fix: unknown SQL values are exposed as `Off`, preserving the downloaded
  channel while leaving the unknown radio setting unchanged. The upstream
  `RadioSettingValueList` compatibility warning is also suppressed.
- Hardware validation: none. The 2026-10-31 macOS report from
  `[redacted-email]` completed the clone download and exposed the invalid
  value during channel decoding.
- Next milestone: the reporter confirms the channel list opens and verifies
  settings before any write.
- 588UVN blank slots (2026-12-12, Linux 1.0.94, mailbox UID 1429): a radio
  identifying as `588UVN` keeps the flag nibble at `4` for every slot and
  stores an empty slot as 32 `FF` bytes. Stock CHIRP treats only flag `0x0F`
  as empty, so 658 blank slots failed with "list index out of range". A
  slot whose 32 bytes are all `FF` now reads as empty, and deleting a channel
  also fills its slot with `FF` (as well as the stock 0x0F flag), so the
  radio sees it as blank under either convention. Image SHA-256
  `946c6ab08cfa6ec6ad663f39fc9cd3d4f31042487edbfc2ac32f757d2d472524`.
  Writing to a 588UVN is not yet validated. Driver SHA-256 `b998d0b96b43457791c391e9fa0daafb09f368b122cf045c6172bdd7b46c5451`.

### Icom IC-41S

- Maintained driver: `drivers/newchirp_ic41s.py`
- Protocol notes: `docs/IC41S_PROTOCOL.md`
- Model: Icom IC-41S only. The CS-41S Rev. 1.3 package contains no IC-41W
  model evidence.
- Device help: Icom OPC-478/U/UC programming cable; close CS-41S before a
  transfer.
- Transport: legacy Icom clone serial with hexadecimal `E4` payloads,
  checksums, 9600 8N1 normal speed, and the `Icom Inc.` end frame.
- Image: model header `29280000`, map revision 1, 16-byte records. The
  radio clones `0x0000`-`0x197F` (6,528 bytes); CS-41S files are `0x7D80`
  bytes with zero padding. The driver accepts both.
- Implemented: full-image read, experimental write of `0x0100`-`0x197F`,
  RX frequency, exact split TX frequency, eight-character names, empty
  channels, scan skip, TX inhibit, and channel-count-aware memory bounds.
- Preserved without editing: tone words, channel flag bits other than active
  and duplex, zone table, settings, scan lists, SelCall, and key assignments.
- Evidence: official CS-41S Rev. 1.3 CPS ZIP SHA-256
  `9d93ade74ca671a1a037bb39fc5f040cbe1e24ab1447d19747e0230aef23502f`;
  executable SHA-256
  `1b47aae5605044dfb45b937ee4326f0ec108306bf106575ac17ea7e29528d0d5`;
  populated sample ICF SHA-256
  `eb3dd05b5e4add4bcfeeddb6de8e86f1e2c6cdb2785469b71750891d608ddb9a`.
- Driver SHA-256:
  `3a62afec391bbc49e9486282ff0d1c143ef904c848428fde02a56a854c5f94c8`
- Read/write state: read enabled and hardware-confirmed; write enabled as
  experimental (2026-12-17), following CS-41S's normal-speed clone-in
  exactly. The Web Programmer profile is still `readOnly`.
- Hardware validation: read confirmed (UID 1383, byte-identical to a
  same-day CS-41S read; UID 1466 error-free). Write not yet tried on a
  radio. Offline tests cover CPS image parsing, channel editing, split
  operation, empty channels, model matching, preservation of unknown tone
  bytes, and the write sequence against a fake radio.
- Next milestone: an owner writes one changed simplex and one changed
  split channel, power-cycles the radio, and reads both back; that
  graduates the radio out of Experimental.
- Website catalog: listed as experimental in New Experimental Radio Support.
- First physical attempt (2026-11-28, ledger `w-20261128-ac5c`, mailbox
  UID 1090): the cable echoed the identify frame and the radio sent nothing.
  The CS-41S user manual connects the cable to the [SP] jack first and then
  turns the radio on with [VOL]; NewChirp's prompts had the reverse order
  and now follow the manual.
- Identify framing (2026-12-01, mailbox UIDs 1151, 1159): the same radio
  stayed silent with the manual's order, but CS-41S reads it through the
  same interface (owner's CS-41S backup, model `29280000`, dealer-converted
  from 40 channels). Ghidra on `EX2928E.exe` shows CS-41S sends 12 `FE`
  bytes and the model words `29 28 00 00` with E0/E2/E3; CHIRP's default
  identify sends two `FE` and `00 00 00 00`. The driver now sends the CS-41S
  bytes (see `docs/IC41S_PROTOCOL.md`). Offline-tested only.
- OEM serial capture (2026-12-05, mailbox UIDs 1269, 1271; owner's serial
  monitor logs of CS-41S and NewChirp on the same port, capture SHA-256
  `c10361e2...` CS-41S, `4a66a32b...` NewChirp, archive `63e46d9d...`):
  CS-41S opens the port with RTS set and DTR cleared and receives the E1
  identify reply (`P\x00IC-41S 15092011 Icom Aust`) about 320 ms after its
  E0 request. NewChirp sent byte-identical E0 bytes with DTR set and a
  250 ms read wait, and saw only the echo. The driver now clears DTR, sets
  RTS, and waits up to 1 s per read (`NEWCHIRP_READ_TIMEOUT`). The capture
  also shows CS-41S switching to 38400 with `E8` frames and 48 `FE` before
  E2; NewChirp stays at 9600, which CS-41S also supports. Offline-tested.
- E8 and clone size resolved (2026-12-06, same captures, SHA-256
  `2216cf40...` ADJ read, `090a61d2...` ADJ adjust): CS-41S ADJ reads the
  whole clone at 9600 with DTR set, no fill and no `E8`, so 9600 needs no
  speed switch and DTR was not the blocker (the 250 ms wait was). `E8` is
  also the radio's alignment command, so NewChirp never sends it. The radio
  sends only `0x0000`-`0x197F` before E5, and the driver rejected any image
  that was not `0x7D80` bytes, so a successful read would still have failed
  at the end; it now accepts the radio's size. Write ranges now end at
  `0x1980`, and writing is disabled until a CS-41S write is captured. See
  `docs/IC41S_PROTOCOL.md`. Offline-tested.
- CS-41S write capture (2026-12-06, mailbox UID 1297, `cs41WRITE.txt`
  SHA-256 `ec697403af824a398895ee67a89e8555d59a0b4694ea4877564c4c5ceba1aa4d`): CS-41S writes only `0x0100`-`0x197F` (392 records), never
  the `0x0000`-`0x00FF` alignment block; the radio sends `FB` after E3 and
  after every eighth E4; E5 `Icom Inc.88` gets `E6 00`. CS-41S wrote at
  38400 after its E8 switch. The driver's own write path (`_upload`) now
  follows this, stays at 9600 without E8, stops before sending data if E3
  gets no `FB`, and stops at the first missing group `FB`. Given the
  captured data it produces byte-identical E4/E5 frames (local replay).
  Still disabled; offline-tested only.
- 2026-12-08 (mailbox UID 1353, Windows 1.0.90 serial capture): the radio
  answered NewChirp's identify with `E1 29 28 01 00 "IC-41S 15092011 Icom
  Aust"`, and CHIRP's icf clone then stopped because it compares the reply
  with the query words `29 28 00 00` exactly ("I can't talk to this
  model"). The driver now has its own read: it keeps the CS-41S E0 query,
  accepts replies starting `29 28`, and sends E2 with the words the radio
  reported (as CS-41S ADJ does at 9600). The test fake now answers with
  the captured E1 payload; the old driver fails that test. Web Programmer
  E2 matched. Driver SHA-256
  `56316c8cdea17590a72c740f368026f4324c5ed1d4e3bd84998bb56f4231f53c`.
- First complete physical read (2026-12-10, Windows, mailbox UID 1383):
  NewChirp received all 408 E4 blocks and the E5 end frame (owner's serial
  capture, archive SHA-256
  `4e0d1b77b3f81470fae5f920e3d2ebd9b9b637a487799652e88633b91ac6072e`).
  The reassembled image (`d7b63b4c...`) is byte-identical to the owner's
  CS-41S backup of the same day (`467c87be...`) over `0x0240`-`0x197F`, the
  whole channel and settings area; only the header block `0x0100`-`0x023F`
  differs. Channels 49-93 did not decode: the driver passed the radio's
  whole-hertz frequencies through CHIRP's `fix_rounded_step`, which cannot
  place 12.5 kHz channels such as 476.4375 MHz. Frequencies are now used
  as stored, and all 128 slots (93 in use) decode identically from both
  images. Driver SHA-256
  `63c9c6566c6b74bd17da63b592ee21b1ce039800bea22c27e3b9879c7fb3bb67`.
  The Web Programmer decodes frequencies directly and was unaffected.
  Writing stays disabled.
- Channel flags (2026-12-15, mailbox UID 1479, the owner's CS-41S backup
  and his account of the CPS settings): flag `0x10` is scan inclusion
  (clear only on the skipped channel 5 / CB-R05 / channel 35 slots) and the
  TX frequency's top bit inhibits transmit (data channels 22 and 23 and
  every unused slot). Both now read and write as skip and TX off; writing
  without the bit would have enabled transmit on 22/23. The Australian
  80-channel model is narrowband only, so channels read as NFM (no
  bandwidth bit exists). `0x08` is set on every simplex and no repeater
  record; its meaning is unproven and it is preserved. The owner's backup
  round-trips byte for byte. Web Programmer decodes the same flags.
- Forbidden transmit (2026-12-18, mailbox UID 1536): any channel whose
  transmit frequency is UHF CB 22/23 (476.950/476.975 MHz, telemetry
  only) or 61-63 (476.9375/476.9625/476.9875 MHz, reserved) is written as
  TX off (RX | bit 31, `0x20` clear), simplex or split, and
  `validate_memory` warns. The Web Programmer's image editor applies the
  same rule. Offline-tested only.
- Write enabled (2026-12-17, ledger `w-20261217-0527`): Ghidra 12.2 on
  `EX2928E.exe` (`1b47aae5...`) settled the two open questions.
  The E5 suffix is the low byte of the E4 frame count as `%02X`
  (`FUN_00434f34` state `0x0D`, counter `param_4[0x15]`; `FUN_004366a0`
  checks the radio's the same way): 392 written frames give `88`, the
  radio's 408 read frames `98`. The normal-speed write is the captured
  transfer at 9600, preceded by CS-41S's fixed preamble (`FUN_00432f38`,
  `0x432fac`-`0x4330f2`): `E8 29 28 00 00 01 '2' '7'` at 38400,
  `E8 ... 55 '0' '1'` at 9600, `E8 ... 01 '2' '7'` at 38400, then E3 with
  12 `FE` at 9600. The earlier note that the normal path discards its E8
  frames was wrong; every CS-41S identify capture shows this preamble.
  The driver sends exactly that, treats `FA` as a refusal (as CS-41S does),
  and on local replay of the UID 1297 capture data produces the same
  18,049 bytes of E4/E5 frames. These are the only E8 frames it sends;
  the ADJ alignment form (`E8 29 28 01 00`) is never sent. Not yet
  confirmed on a radio.
- First owner write (2026-12-21, mailbox UID 1624): the owner renamed
  channel 1 to `CB01`, wrote it, and the CS-41S backup taken afterwards
  holds the new name. Power-cycle read-back not yet confirmed, so the
  driver stays experimental.
- Scan groups (2026-12-21, ledger `w-20261221-63a0`): Open, Group and
  Priority scan membership are three 16-byte bitmaps at settings
  `+0x20`, `+0x32` and `+0x44`, one bit per channel slot, MSB first,
  set = member. The owner's test (78 Group + Priority, 79 Priority, 80
  none, all others in all three) reads `c7`/`e7`/`f7` in byte 11, slots
  91-93. They are now per-channel settings (`scan_open`, `scan_group`,
  `scan_priority`), so they move with a channel on insert or reorder
  (before this, inserting 61-63 left them on the old slots). A new channel
  joins all three. Offline-tested only.
- Open questions: the owner calls CB05 the priority channel, and CB05 /
  CB-R05 are the only live records with flag `0x10` clear (shown as skip
  since 2026-12-15); `0x10` may mark the priority channel instead. The
  startup channel ("S" attribute) is not located yet. Both need a backup
  with the setting moved to another channel.
- Channel names (2026-12-30, mailbox UID 1934): flag `0x20` shows the name; it
  is not a split flag. A 1.0.114 write cleared it on named simplex channels, so
  the radio hid their names. The text stays in the radio, and rewriting such a
  channel sets the flag again. Rewriting every channel of the owner's backup
  (UID 1904) now changes no byte. Web Programmer editor corrected the same way.
  Driver SHA-256
  `d11b2c3846f3b44c22f6eedb0974e8983eb3340fc5210c5cff0d268df2e01485`.
  Offline-tested only.

### Midland MXT295

- Maintained driver: `drivers/newchirp_mxt295.py`
- Device help: MXPG15 USB-A to USB-C cable (CH340) on the radio base. Bluetooth mic off. 12 volt power.
- Image identity: `SMP558`
- Transport: clone serial at 115200 8N1. 107 channel slots of 32 bytes from `0x0000`, then one 32-byte block at `0xE000`. The gap is never written.
- Evidence: Randy's 2026-10-24 MXPG15 read and write, plus MXT Pro V1.0 (the programming program's Radio & Modes list)
- Read capture SHA-256: `3c17101b1e7c538daac06ed845480bcab399cd53aeb7ae422a3cc876537b0a77`
- Write capture SHA-256: `9d09bbd9e5b0a9a0ecdc9aa3dcdb3978dc13efefeda6c466b8cc14e4313b447f`
- MXT Pro setup SHA-256: `4e3abc15f9339875efa842973b9291797186624754e9bb389e7fb046118419b1`
- MXT Pro program SHA-256: `569602016f3857da1acfbab8ecfed2a1b86bd26819b0b74314b7e08c2b611a3d`
- Implemented: channel read and write, Midland channel numbers, and the Radio & Modes settings (VOX, Roger Beep, Call Tone, Backlight, Backlight Color, Repeater, Dual Watch Pro Channel, SQ Level, Key Beep, Mic Gain)
- GMRS limits: channels 1 through 22 stay on their FCC frequencies. The channel editor picks a receive channel from the 22 GMRS channels. Picking one starts simplex with offset 0. Choosing duplex + sets the offset to 5 MHz. Channels 1 through 7 stay simplex. Channels 8 through 14 stay receive only (duplex off). Channels 23 through 99 pick one of those 22 receive channels.
- Settings live in the first 10 bytes at `0xE000`. The other 22 bytes in that block are kept as read.
- Mic Gain is stored with the other settings. The Midland guide says it is only used by the MXT115P.
- Read/write state: a full image upload is implemented. NewChirp has written this radio several times, and those writes worked. Settings edits stay in the saved image until someone uses Write settings, which sends the whole image.
- Hardware validation: several NewChirp uploads to this MXT295 succeeded. The byte map was first checked against the captured read.
- Read guidance: download and check channels before an upload, and keep a backup of your radio from the Midland program. Steps: 12 volt power, Bluetooth mic off, MXPG15 on the radio base.
- Write guidance: make a backup before using NewChirp to change the radio.
- Next milestone: none for first read/write support. Several physical uploads have succeeded.
- Website catalog: listed in the normal Midland catalog with desktop and Web Programmer support, and not included in New Experimental Radio Support.

### Wouxun KG-UV9D Plus family (KG-UV9D Plus, KG-UV9PX, KG-UV9GX, KG-UV9K, KG-UV9G Pro)

- Driver: pinned upstream CHIRP `chirp/drivers/kguv9dplus.py`, with NewChirp's
  bridge applying a two-second serial read timeout to every class in that
  module (`serial_read_timeout` in `scripts/chirp_bridge.py`)
- Transport: 0x7D-framed, XOR-obfuscated records at 19200 8N1; the ident
  reply is a 4-byte header plus 74 payload bytes and a checksum byte
- Read policy: identification and transfer are unchanged. CHIRP's 250 ms
  total read timeout cut the 75-byte ident tail short ("Radio reply wrong
  size. Wanted 75, got 27/26") on a KG-UV9GX+ (Windows, NewChirp 1.0.79).
- OEM evidence (static): Wouxun `UV9DP_SEN.rar` (SHA-256
  `aee9d118c830a211114ed3a83eb43ad0bde949b727f4ec122bafb47dc12e5f95`),
  `KG-UV9D(Plus).exe` (SHA-256 `29cbfd2e6b5bfb04ee1524adc9ff524f9c6ee35f18c17f908504ab01819ef127`). The port-open routine at 0x40bbf0 sets
  19200 8N1, ReadIntervalTimeout 388 ms, ReadTotalTimeoutMultiplier 100 ms,
  ReadTotalTimeoutConstant 1000 ms; the ident routine at 0x40bd40 sends 0x80
  and sleeps 150 ms before reading. The CPS therefore allows about 8.5 s for
  this reply; two seconds covers the observed rate with margin.
- Write policy: stock CHIRP behavior; the timeout does not change the image or
  write sequence.
- Evidence: CHIRP `kguv9dplus.py` SHA-256 `dfb532a98caf2529791dfd68a9d3d6ffc87e7ac94caca317623d4e5fc8bc947d`; mailbox UID 1100.
- Hardware validation: none for the timeout override.
- Next milestone: the KG-UV9GX+ owner retests a full read on a build with the
  override.

### Wouxun KG-UVD1P / KG-UV2D

- Driver: pinned upstream CHIRP `chirp/drivers/wouxun.py`, with NewChirp's
  bridge applying a one-second serial timeout
- Transport: CHIRP Wouxun clone serial at 9600 8N1
- Implemented: the upstream KG-UVD1P channel image, settings, and write path.
  Upstream describes this driver as covering KG-UVD1P, UV2, and UV3 family
  radios, including the KG-UV2D.
- Read policy: the identification and transfer sequence is unchanged. The
  longer timeout only allows the first 64-byte page to finish arriving instead
  of failing with `Failed to read full block (67!=68)`.
- Write policy: stock CHIRP behavior. The timing override does not change the
  image layout or write sequence.
- Evidence: CHIRP `wouxun.py` SHA-256
  `8bbb0edf5587cbeccb2a586d7a2b560f9fd4fb062cc45a9a080ff640f315b790`
  and `wouxun_common.py` SHA-256
  `50db3fe632e704950c3ffe4f0d7091c4053fce0360035ac684587bd15daf2b9e`;
  2026-10-30 NewChirp 1.0.23 report from [redacted-email]. The radio
  completed identification, then returned 67 bytes for the first 68-byte
  block response.
- Hardware validation: none for the timeout override.
- Next milestone: the KG-UV2D owner power-cycles the radio and retests a full
  read. If the block is still short, capture whether Wouxun CPS can read it and
  provide the first response header bytes so the protocol variant can be
  separated from a cable timing issue.

### Wouxun KG-UV8D reserved DCS code

- Maintained compatibility: `drivers/newchirp_kg_uv8d_compat.py`
- Protocol notes: `docs/WOUXUN_KG_UV8D_PROTOCOL.md`
- Driver SHA-256:
  `153dc09aadb8adabc976e698eb8441afeca5c9be60799d30df1db4763573f7ff`
- Official CPS: `UV8D_SEN.rar`, SHA-256
  `86a9fbe354682ba9cdc658dc9ea1e17835b6425ad979af01f910affb35302eb2`
- Extracted CPS executable: KG-UV8D Commander B2.1.03 (140808), SHA-256
  `534e0e82248b4ce8391e215fe56679ce6c1a2f2a235fde4c1986d6c34c280d57`
- Transport: pinned CHIRP Wouxun clone serial, 19200 8N1, `0x7D` record
  framing, `0x80` through `0x83` commands, additive checksum, and 64-byte
  program blocks. The OEM application's DCB and serial call paths confirm
  19200, eight data bits, no parity, and one stop bit.
- 2026-12-12 tone encoding (field report, macOS 1.0.92, mailbox UID 1430):
  an owner's read stopped on "`1649.4' is not a valid value for `rtone'".
  The CPS (tone parser `0x0041FF20`, formatter `0x00420060`) writes no tone
  `0x0000`, CTCSS `0x8000 | Hz*10`, DCS normal `0x4000 | octal`, DCS
  inverted `0x6000 | octal`, and reads any word without bit 15 as DCS
  (low ten bits, inverted when the high byte is `0x50` or more). The pinned
  driver assumed `0x2800`/`0x8000`/`0xFFFF`. NewChirp now decodes and
  encodes the CPS's way (CHIRP-written `0x28xx` still reads as normal DCS);
  editing a channel without changing its tones keeps both stored words. The
  owner's image decodes all 46 channels (DCS 115/156/306/311/565/754). Web
  Programmer changed the same way (it also wrote CTCSS without bit 15).
- Decode policy: a reserved DCS word whose recovered octal code is outside
  CHIRP's `000`-`777` code set is exposed as no tone on that side. The raw tone
  word remains unchanged in the image. Report error `3777` corresponds to the
  stock decoder's reserved `0x2FFF` word and used to abort the entire map.
- Write policy: stock CHIRP channel, settings, and upload logic. If an affected
  channel is edited without changing its decoded tone state, both original
  reserved tone words are restored after encoding. Deliberately selecting a
  new tone writes the stock valid CHIRP encoding.
- Evidence: official CPS static trace of serial setup at `0x0040A650`, read at
  `0x0040A910`, write at `0x0040AA50`, tone formatting at `0x00420060`, and
  the main read/write maps at `0x004243C0` and `0x00424790`; plus the
  2026-11-04 and 2026-11-15 reports from `[redacted-email]`. The reporter's
  macOS download completed and saved a 32 KiB image, then channel decoding
  failed on code `3777`.
- Reporter image: unavailable. The reports did not include an attachment, so
  the regression uses the pinned upstream image SHA-256
  `ab44d24d89e95e01e717d1de9eb5b5f83e6e1e8a43153c5abc5867b005a346a7`
  with the reported reserved word inserted into channel 1.
- Offline validation: all 999 slots decode with the reserved word present,
  editing another field preserves the original tone bytes, valid DCS `023`
  still decodes and round-trips, and `0xFFFF` remains no tone. All 433 Python
  tests pass.
- Hardware validation: pending. The reporter must read the radio with the next
  NewChirp build and compare the formerly failing channel with the radio.
- Next milestone: reporter confirms the complete channel map opens, sends the
  saved image, and verifies the affected channel's tone and frequency before
  any upload.

### Wouxun KG-689E / KG-699E

- Maintained driver: `drivers/newchirp_wouxun_kg689e.py` (new 2026-11-19,
  forum topic 93). Protocol and evidence: `docs/WOUXUN_KG689E_PROTOCOL.md`.
- Source: static analysis of Wouxun's `KG-699E 689E.exe` (MFC), unpacked
  from the official Setup Factory 6 installer. Package SHA-256
  `9a7b56650b30b9eac691f7b638cf0d87b84051d63c1d51add239ae4fb3876c4b`;
  programmer SHA-256
  `21620918dc196e04631bc88e761fd7ff17add76156f3c57ca0bd2a55bd77f554`.
- Transport: 9600 8N1, DTR on. `HiWOUXUN\x02` → `06`; `02` →
  `06 KG669V F8`; `06` → `06`. Reads `R hi lo 40` → `W hi lo 40` + 64 bytes
  then `06`/`06`; writes `W hi lo 10` + 16 bytes → `06`.
- Read: 67 blocks (channels `0x0010-0x080F`, names `0x1010-0x180F`,
  settings `0x0810`, `0x0E20`, `0x1810`) plus the radio-limits block
  `0x0970`, which the CPS reads before every write.
- Write: exactly the CPS spans (full channel and name pages, 32 bytes of
  `0x0810`, 64 of `0x0E20`, 32 of `0x1810`). It first re-reads `0x0970` and
  refuses any channel outside the radio's own RX/TX limits (+0.995 MHz on
  the upper edge, as the CPS does), or a radio that reports no limits.
- Fields: RX/TX, CTCSS/DCS both directions, wide/narrow, high/low, scan add,
  6-character name; extras for busy lock, DTMF optional signal and mute
  mode. Unknown bits and bytes 14-15 are preserved.
- Cable echo (2026-11-20, INBOX:840): the first owner read got `48` ('H',
  the first wake byte) back on every wake because his cable echoes host
  bytes. The driver now detects an echoed wake, strips the echo from every
  later exchange (and refuses on an echo mismatch), and when only the echo
  comes back says the cable is the wrong type instead of "answered 48".
- Driver SHA-256: `d5f639986326fedb3c5d9852268d3a484372f3ed7e05ee5f028e053183cfd826`
- Hardware validation: none. Replay evidence:
  `test/wouxun_kg689e_driver_test.py` (12 tests, including echo cables).
- Website: the Web Programmer profiles (Nov 18) read the DTMF bit as
  bandwidth and the bandwidth bit as scan skip, invented a bit-0 split
  flag, wrote the second halves of `0x0810`/`0x1810`, and had no limit
  check. They were corrected on 2026-11-19 to match this driver.
- Next milestone: a reporter reads the radio, saves the image, writes one
  channel name change, power-cycles and reads back.

### Wouxun KG-905G

- Maintained driver: `drivers/newchirp_kg905g_original.py` (the original
  radio; the Plus is a different protocol and driver)
- Protocol notes: `docs/KG905G_ORIGINAL_PROTOCOL.md`
- Driver SHA-256:
  `0379c238b374f6556357c02606a12413d41acd3961a2352cce86bc2601353cbb`.
- Official programming software V3.0.4 package SHA-256:
  `b34d3f82c97dc5d690dcd39fb3ab78b8d6aa6cc5e72a48b04107dfc71fe6e868`.
- Extracted CPS SHA-256:
  `2841c64ad2c53e868dbfdc8d5dc08e75f3e856b9733f405230e3e5f099c74758`.
- Transport: 9600 8N1, DTR/RTS asserted, 16-byte random challenge with two
  proof bytes and a model byte (`1E`), then 16-byte blocks under a rolling
  XOR key.
- Image: `0x1800` bytes, `0x17F0` from the radio plus NewChirp's marker and
  the limits the radio reported.
- Implemented: 256 channels, 6-character names, receive/transmit frequency,
  transmit off, CTCSS/DCS per side, power, FM/NFM, and scan add. Busy lock,
  mute mode, call ID and hand-typed tones are preserved.
- Read policy: the CPS's 383 blocks, `0x0000-0x17EF`.
- Write policy: re-read the radio, then send only changed channel, name and
  bitmap blocks. Settings are never written. Transmit is limited to the 30
  GMRS frequencies, as in the CPS, and to the limits the radio reports.
- Offline validation: the handshake matches the CPS's own code on 5,000
  challenges; Wouxun's default codeplug decodes correctly and re-encodes
  byte-identical; full simulated read and write sessions, refusals and
  wrong-model cases.
- Hardware validation: pending. No radio or serial capture has been seen.
- Known limitations: settings, VFO, DTMF and call IDs are not exposed.
- Next milestone: an owner reads the radio, saves the image, changes one
  channel name, power-cycles and reads it back.
- Website catalog and Web Programmer: added as experimental with the same
  read/write policy.

### Wouxun KG-905G Plus

- Maintained driver: `drivers/newchirp_kg905g.py`
- Protocol notes: `docs/KG905G_PROTOCOL.md`
- Driver SHA-256:
  `fc4748422a39080c1cee91a253b2a9fe505c4ec63ad0c284938248428f5833a8`.
- Official programming software:
  `kg-905g_plus_setup_v2.1.1_20250514_.zip`, SHA-256
  `3a18b2d66313caad25a06dd5ed77dfe1ea33f41bea92b3e22242697e638a617a`.
- Installer SHA-256:
  `204534cdb8637ce19b0a326be3a6a1585a019e3fec35f8136b0c8e07f3b12b70`.
- Extracted CPS SHA-256:
  `5139fc67b4ed0a1dedffa6113200fc7120508dc9f72f454631098c30d6e1a83d`.
- Transport: Wouxun clone serial, 19200 8N1, DTR asserted, RTS asserted,
  64-byte blocks, rolling-XOR framing, and CPS checksum adjustment.
- Image: `0x4000` bytes. The model/firmware region at `0x0340` is read-only.
- Implemented: all 400 channels, 8-character names, receive/transmit
  frequencies, CTCSS/DCS and cross tones, power, AM/FM and wide/narrow mode,
  scan add, and empty slots. Unknown channel bits and all settings bytes are
  preserved.
- Read policy: the serial/model region followed by the eight program-data
  ranges assigned by `ReadFreqData_Init`.
- Write policy: write the eight program-data ranges used by the CPS and never
  write the model/firmware region. Simplex is limited to the 22 GMRS simplex
  frequencies. Repeaters require a GMRS output and an exact +5 MHz offset.
  The seven 467 MHz interstitial channels are narrow and Low.
- Offline validation: encrypted frame vector, complete read coverage, all 400
  channel bounds, record/name/valid-flag layout, tones, modes, unknown-bit
  preservation, write-range coverage, image validation, and malformed-image
  no-write safety.
- Hardware validation: pending for this CPS-based implementation. A
  contributor reported one channel-name write using an earlier map, but that
  does not validate this driver's full read, write, or read-back path.
- Read warning: keep an unedited official CPS backup before an upload.
- Next milestone: save a complete physical read, compare it with the official
  CPS export, and verify all 400 slots and preserved settings in a controlled
  write/read-back.
- Website catalog: not listed

### Wouxun KG-Q10H and KG-Q10G

- Maintained driver: `drivers/newchirp_kgq10h.py`
- Protocol notes: `docs/KGQ10H_PROTOCOL.md`
- Driver SHA-256:
  `5d69d74370775be4fbbdb396f603fed48340e1e38dc1ecb3d1340cddba7d51f1`
- Official programming software:
  `kg-q10h_setup_v2_1_.02.02_20231115_.zip`, SHA-256
  `a83483f9393fc4ff794faa2c0a703017a0f3bec7f054f62767bb2548b60807e7`
- Installer SHA-256:
  `7f2bdd283ef839d5ef61b6b6b20dd5ae2c13c754cdbeabb0a2f30654a8aa816b`
- Extracted CPS SHA-256:
  `2314ca128659c470ab4a8ca592d0751cb4f8b1e9f48fc8418871cd055a194ed6`
- Transport: Wouxun encrypted clone serial, 115200 8N1, DTR/RTS asserted,
  64-byte reads and 32-byte writes
- Image: `0x8000` bytes. The CPS reads a 256-byte identity region at `0x0340`
  but never uploads it.
- Implemented: 999 channels, 12-byte names, receive/transmit frequencies,
  CTCSS/DCS and cross tones, four power levels, FM/NFM/AM, and scan skip.
  Unknown channel bits and all hidden program-memory regions are preserved.
- Read policy: read the identity region followed by the nine program-data
  ranges assigned by `ReadFreqData_Init`.
- Write policy: write only those nine program-data ranges and never write the
  identity/calibration region. Transmit is limited to the amateur bands on
  the KG-Q10H and to GMRS channels on the KG-Q10G.
- KG-Q10G: added 2026-12-28 from its own CPS V2.03.01, which matches the
  KG-Q10H transport and layout. Choosing the wrong one of the two models is
  refused by name.
- Settings: system settings, priority channel, start-up text and keys.
- Identity failures report the decoded display name, internal model, and
  software string so Q10G-family variants can be diagnosed without exposing
  the raw identity-region image.
- Evidence: REA 6.5.0 managed metadata/CIL inspection of the official CPS.
  The IL traces cover serial setup, request construction, chained encryption,
  receive fragmentation and completion, checksum validation, retry timing,
  identity parsing, channel serialization, and all memory-region boundaries.
- Offline validation: CPS frame vectors, fragmented responses, all checksum
  and address checks, all read/write boundaries, 1,000-slot bounds, tones,
  modes, power, unknown-bit preservation, and malformed-image no-write tests.
- Hardware validation, KG-Q10G: 2026-12-28, an owner read the radio in the
  Web Programmer, changed power levels and tones, wrote and verified them,
  power-cycled the radio and read back every change, then restored the
  original values (mailbox UID 1871). Settings were not changed.
- Hardware validation, KG-Q10H: pending. The upstream prototype claimed physical
  round trips, but its seed and checksum differed from the official CPS and
  do not validate this implementation.
- Next milestone: a physical read and one controlled write/read-back on a
  KG-Q10H; one settings change on a KG-Q10G.
- Website catalog: KG-Q10G listed as supported; KG-Q10H stays experimental.

### Motorola MOTOTRBO R7

- Importer: `lib/services/mototrbo_cps2_xml.dart`
- Format notes: `docs/MOTOTRBO_CPS2.md`
- Evidence: public MOTOTRBO CPS 2.0 Zone XML structure and field names
- Transport: file import of XML copied or exported from CPS 2.0
- Implemented: conventional channel names, RX/TX frequencies, duplex,
  receive-only state, analog CTCSS/DCS, bandwidth, power, scan state, comments,
  and DMR color code, timeslot, contact, RX group list, and privacy-key
  references
- Read/write state: XML import only; direct radio communication and upload are
  disabled
- Hardware validation: none. The official CPS 2.0 installer requires a
  Motorola account with software entitlement and has not been downloaded or
  bundled by NewChirp.
- Next milestone: import a redacted R7 CPS 2.0 Zone XML sample, compare every
  field with CPS2, then research direct programming only if a physical R7,
  entitled CPS installation, and compatible cable are available

### Baofeng UV-5R family: settings block read first

- Driver: `drivers/newchirp_uv5r_aux_first.py` (2026-11-25, report on
  1.0.73 macOS, mailbox INBOX:985).
- Issue: the radio answered the `50 BB FF 20 12 07 25` handshake (ident
  `AA 30 76 04 00 05 20 DD`), the firmware-version reads at 0x1E80, 0x1EC0
  and 0x1FC0, and every channel block 0x0000-0x17C0, then sent nothing for
  0x1EC0. Stock fails with "Radio refused to send second block 0x1ec0". Same
  result five times as UV-5R, BF-F8HP and UV-5RX3.
- OEM evidence: Baofeng UV-5RX CPS 20231124 (ZIP SHA-256
  `4848128a68dcb0d2ddfa54c65ad43591718d8e9e3b62112691ff6cd60926590a`, same
  handshake in `WriFreq.hSTable1`). `ReadCHData` reads 0x0000-0x17C0 and stops.
  `ReadConfigData` reads 0x1FC0 then 0x1EC0, at the start of its own session.
  The CPS never asks for the settings block after the channels.
- Correction: the settings block is read straight after the firmware-version
  read, then the channels. The blocks, block sizes, the dropped-byte 0x10 tail
  reads and the image layout are unchanged. BJ-UV55 and radios without the
  settings block keep the stock download. Uploads are unchanged. An upload
  still writes the settings ranges after the channels; whether this radio
  accepts that is not known yet.
- Evidence: `test/uv5r_aux_first_test.py` (a fake radio that refuses the
  jump; stock fails on it, the override reads a byte-identical image).
  Hardware validation: none.

### Settings the driver cannot load (all clone radios)

- Bridge: `preserve_unloadable_settings` in `scripts/chirp_bridge.py`
  (2026-11-20, UV-5R report on 1.0.61, mailbox INBOX:833).
- Issue: a radio can store a value outside a driver's range, for example a
  UV-5R factory squelch calibration of 124 against `uv5r.py`'s 0-123. CHIRP
  logs `Failed to load ...` and leaves the value unset. The driver's
  `set_settings` then raised `int() argument must be ... not 'NoneType'`, so no
  setting could be written.
- Correction: before `set_settings`, each unloaded value gets the radio's own
  stored value back, without validation, and is marked read-only. The app
  already shows these values as unsupported, and the radio's bytes are
  written back unchanged. Clamping into range was rejected because it would
  overwrite factory calibration.
- Evidence: `UnloadableSettingTest` in `test/chirp_bridge_upload_test.py`
  (uv5r.py image with the service block). Hardware validation: none.

### Blank CSV cross mode

- Bridge `apply_json` and `lib/services/chirp_csv.dart` (2026-11-20, UV-32
  report on 1.0.54, mailbox INBOX:828).
- A CSV with an empty `CrossMode` cell gave every channel the cross mode
  `''`. CHIRP rejects that value, so the write stopped on the first such
  channel, even one that was not a Cross channel. Blank now imports as
  `Tone->Tone`, and the bridge ignores an invalid cross mode on channels that
  are not Cross. Tests: `chirp_csv_test.dart`, `chirp_bridge_upload_test.py`.

### Abbree AR-8118 and Hiroyasu IC-980Pro

- Maintained driver: `drivers/newchirp_abbree_ar8118.py` (registered as
  `Abbree_AR-8118`; `Hiroyasu IC-980Pro` is a CHIRP alias of it)
- USB transport: `scripts/newchirp_usb_hid.py` (`NEWCHIRP_TRANSPORT =
  "usb_hid"`, port `usb-hid:ASER-471`), using the operating system's own
  HID API through ctypes: Linux hidraw, Windows hid.dll/setupapi, macOS
  IOKit. No new bundled dependency.
- Protocol notes: `docs/ABBREE_AR8118_PROTOCOL.md`
- Transport: one output report (report ID 0, zero padded) per command, one
  input report per reply. "PROGR81\xff" -> "S" (3 attempts), `R C000`/`R
  C010` ID block (a programming password is refused), `R hi lo len` ->
  `W hi lo len` + data, `W hi lo len` + data -> `06`, "E" to end.
- Implemented: 240 channels; RX/TX frequency (TX 0 = receive only, shown as
  duplex "off"), CTCSS/DCS per direction with DCS polarity, wide/narrow,
  High/Low power, scan add, 10-character name, busy lock and compander.
  Byte 12 bits 0-2, byte 13 bits 0 and 2-3 and the scrambler byte are kept
  as read.
- Settings page (desktop): the controls the manufacturer's software shows for
  general, audio/VOX, display/keys, scan, power-on text and basic VFO A/B
  options. Map and exclusions are in the protocol notes. Every other settings
  byte, including the band limits, is kept as read.
- Frequency rules: 136-174 MHz and 400-470 MHz (the CPS `_config.ini`; the
  radio refuses airband, mailbox UID 1229), multiples of 5 or 6.25 kHz.
- Read/write policy: read follows the CPS (ID block, bitmap, 0xA000-0xA05F,
  0xB000-0xB0BF as in the GMRS and IC-980Pro CPS, used channels). Write
  follows the CPS `Write` order: used channels, bitmap, 0xA000-0xA05F,
  0xB000-0xB0BF (0xB0B0 only when it was read), with the CPS write time
  stamp at 0xB000. An image is refused only when its band limits are blank
  or out of order; radios with opened limits (110-300 / 300-590 MHz, mailbox
  UID 1789) were wrongly refused until 2026-12-27. That fix is checked
  offline only. 0xC000 (password) is never written. Each frame must be
  answered by `06`; a refusal or a 5 s timeout stops the write with no
  retry and sends "E".
- Evidence: Abbree `GMRS AR-8118 Programming Software.rar` SHA-256
  `2b9e552a9fe2c8df303b0cd15cf2816eedc9b9891c70006c879df9763e8c5dcd`
  (`app/SF-8118.exe`
  `e4ff298ff75334d4d8f200153c1795419859b4b51b88c805a1ea35db2a0e024f`);
  dual-band `8118_136-174M_400-470M.rar`
  `9f94cedfce439bc820c4cf7574844bb6ece154de15fe06e35d4e8b67d14ffd68`
  (clean inner `8118.exe`
  `48f29ab2c4bd02d50d8e6756d341e2cb11a13ce2311ea87ba1d35fdc23958cc3`;
  the outer copy is worm-infected and was never run); Hiroyasu
  `Hiroyasu_IC-980Pro_Official_Version.zip`
  `1bb3a8d7c95a98e8b2e599c27b6fa1a52247a09ce2452e1c27375a2884944f85`
  (`app/Hiroyasu IC-980Pro.exe`
  `4a19c91b56c9ad51bc5f544ee26712f54b2dd0a255f0a908091b10619f81b754`).
  Ghidra 12.2 headless, static only.
- IC-980Pro: same HID identity, handshake, session and channel layout as
  the GMRS AR-8118 CPS; its CPS maps one more settings byte (0xB088), which
  NewChirp keeps as read (1750 Hz tone hold). Listed as an alias with the same policy.
- Driver SHA-256: `6b593356d5fc3ea376f1d311ca541add85d1828d6e879316ab9afca62ebc2493`
- USB transport SHA-256: `7d3fcfedb8ad21ece55fbbc642c093987fd794c81572066b2c2036bdc4276814`
- Hardware validation: AR-8118 (GMRS) full read through the Web Programmer
  on Windows, 2026-12-01 (mailbox UID 1184). Core read/write confirmed
  2026-12-23 (mailbox UIDs 1655 and 1688): a Web Programmer write of a test
  channel (ch 38) read back identical to the written image, and the channel
  was still there after a power cycle. Desktop HID on Ubuntu: a forum post
  (2026-12-27) reports channel reads and writes working after adding a udev
  rule and power-cycling between a read and a write. The post says both
  profiles work, but not whether an actual IC-980Pro was used.
- Linux access: `linux/70-newchirp-radios.rules` (DEB, RPM, Pacman) gives the
  logged-in user the ASER-471 hidraw node. AppImage users follow
  `newchirp.net/faq#linux-usb-radio`. The rule has not been tried on Linux.
- USB failure on the program request (EPROTO on Linux when writing right
  after a read, same post): the interface is reopened and only that request
  is repeated, after 0.5, 1 and 2 s; then the user is told to power-cycle.
  Later USB failures still stop the session with no retry. The cause is not
  known, and the retry is not confirmed on a radio.
- Settings evidence: static analysis of all three CPS programs, plus an
  owner's four saved images (mailbox UID 1655), which decode to sensible
  values and stay byte-identical when nothing is edited. No settings write
  has been tried on a radio.
- Known limitations: VFO frequency, tones and offset, and the IC-980Pro's
  1750 Hz tone hold, are not edited; the Web Programmer has no settings page
  and keeps the settings as read; a radio with a programming password is
  refused.
- Status: left Experimental 2026-12-23 (ledger `w-20261126-044a`).
- Next milestone: a Linux write right after a read, without a power cycle, on
  a build with the retry; confirmation on an actual IC-980Pro; a
  settings change confirmed on a radio (ledger `w-20261223-cf1f`).
- GMRS band limits (2027-01-02, mailbox UID 1971): a GMRS AR-8118 stores
  462.55-467.725 MHz for both bands. The blank-image check wanted VHF below
  UHF and refused the write; each pair is now checked on its own, on desktop
  and in the Web Programmer. The owner's file passes offline; not written to
  a radio yet.

### Hiroyasu CQ-7373

- Maintained driver: `drivers/newchirp_hiroyasu_cq7373.py` (registered as
  `Hiroyasu_CQ-7373`, experimental prompt). Web Programmer profile
  `hiroyasu-cq-7373` (Web Serial) with the same policy.
- Protocol notes: `docs/HIROYASU_CQ7373_PROTOCOL.md`. Not the IC-980Pro
  family: no HID, different commands and memory map, despite the shared
  Hiroyasu USB-C cable.
- Transport: the CPS opens USB device `vid_0483&pid_5770` through
  GUID_DEVINTERFACE_USB_DEVICE and uses ReadFile/WriteFile/ClearCommError,
  which points to a USB CDC-ACM virtual serial port. NewChirp uses the normal
  serial path (no new transport); baud ignored, DTR and RTS low as in the
  CPS. Inferred, not observed.
- Session: no handshake or checksum. `R 0340` password block first (A5 at
  +0x18 / +0x19 = write / read password; refused), then `52 FF 00 lo hi 20`
  -> 0x26-byte reply (header echo checked on bytes 1-3, data at 6) for every
  32-byte block 0x0300-0xBFFF except 0x1F00-0x2FFF (1376 blocks). Write
  sends `57 FF 00 lo hi 20` + 32 bytes per block in the same order, each
  answered by `06` (CPS waits 500 ms; NewChirp 1.5 s), no retry; then
  `00 FF FF 00 00 00`.
- Implemented: 1000 channels at 0x3040 (32 bytes): RX/TX little-endian BCD
  (10 Hz), TX-prohibit bit as duplex "off", CTCSS/DCS per direction with
  DCS polarity, Low/Middle/High power, 12.5/20/25 kHz spacing (NFM/FM plus
  a spacing extra), PTT-ID, busy lockout, scan skip, 10-character name.
  Unknown bits, settings, VFO and other records are kept as read.
- Frequency rules: 108-616 MHz as in the CPS (`[modelV]`/`[modelU]`),
  multiples of 2.5 or 6.25 kHz; the radio limits transmit bands itself.
- Read/write policy: read and whole-image write as the CPS does. A write
  needs an image read from a radio (settings block present) and is refused
  for a password-locked radio or image. Writes are behind the experimental
  prompt.
- Evidence: `hiroyasu-cq-7373-eng-cps-setup-v1.00.zip`
  `ba9d319a589bd15e0084a4bad85edeb6ce3949699406771b87269856b0d46b2b`
  (installer `2761a3ad71bd05c64761010f3b77919f9d7fa24ff56b3b3e7406ffe3b66a4754`,
  `CPS.exe` `d2fb5fae21c78b9bc88324397a596988a76d605873ce3a493ceb7f8598338da2`).
  Ghidra 12.2 headless, static only; never run.
- Driver SHA-256: `c9a74cbc1e2585aa288812eb45912be9539fcdcf810e408a25fd3708f176ea61`
  (offline tests: `test/hiroyasu_cq7373_driver_test.py`).
- Hardware validation: none. Offline tests use a simulated radio only.
- Known limitations: settings are not edited; transport class unconfirmed;
  radios with a CPS password are refused; watts for the three power levels
  are nominal labels.
- Next milestone: an owner confirms the radio appears as a USB serial port
  (or sends its USB device listing), then a full read, then a one-channel
  write that reads back correctly after a power cycle.

## Reusable NewChirp transport work

The CS750 is the first expected consumer of a transport layer that should not
be tied to CHIRP:

1. Enumerate removable mass-storage devices by SCSI vendor and product on
   macOS, Windows, and Linux.
2. Open raw block-device access without mounting or formatting.
3. Send 16-byte SCSI passthrough CDBs and transfer bounded buffers.
4. Build and validate generic RAP packets:
   `A1 | command:u16be | length:u16be | payload | checksum:u16be | A4`.
5. Apply a radio profile for command IDs, block size, image limits, and image
   parsing.
6. Support macOS, Windows, and Linux backends behind one interface.

The transport and RAP codec are offline-tested. A physical read is still
required before enabling writes.

`scripts/newchirp_usb_hid.py` is the raw-report USB HID transport (Linux
hidraw, Windows hid.dll, macOS IOKit through ctypes; no extra package). It
matches devices by HID product string, listed in its `KNOWN_PRODUCTS`, and
appears in the bridge's `list-interfaces` as `usb-hid:<product>`. The
Abbree AR-8118 is its first user.

## Documentation requirements for every new driver

Every NewChirp-maintained driver must record:

- Vendor, exact model, variants, and intended radio firmware
- Transport type, cable, serial settings, or USB identity
- Source of protocol evidence and proprietary artifact hashes
- Implemented channel and settings fields
- Read/write policy and every known unsupported field
- Hardware test result, including failure details
- Rollback or backup instructions before write support is enabled
- Website catalog status

Do not claim released or hardware-tested status from synthetic tests alone.
