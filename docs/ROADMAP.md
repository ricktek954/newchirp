# NewChirp roadmap

Generated from `database/driver_work/` by `python3 scripts/driver_work.py export`. Do not edit by hand.

Everything we have told a user we would do later, plus every open
request for a new radio or feature. Record a promise with
`driver_work.py event <id> --type promise --summary "..." --ref mail:<Message-ID>`;
close it with `--type promise_kept` (done, user told) or
`--type promise_dropped` (decided against, user told).

## Open promises to users

- **2026-10-25** NewChirp Desktop (#w-20261217-9490, maintenance, open): Said a C/C++ bridge will replace the Python runtime and legacy drivers will be converted to it
  Ref: `mail:<wDI6BxquykPDRm8Lm9@newchirp.net>`
- **2026-10-27** NewChirp Desktop (#w-20261217-122d, enhancement, open): Accessibility for blind users (NVDA/JAWS): will work on making channel editing/pasting usable with screen readers (Sent 222/266)
  Ref: `mail:<H-08JINA1zfhIBgtdI@newchirp.net>`
- **2026-11-12** Yaesu FTM-7250D (#w-20261217-9fe8, enhancement, open): FTM-7250D: FM-broadcast station names/frequencies recorded as a future feature
  Ref: `mail:<Pmib9-aPYDlYx0FBp4@newchirp.net>`
- **2026-11-16** NewChirp Android app (#w-20261217-7519, enhancement, open): Said the Android app may go on Google Play; Sent 811 (same owner) promised to announce when it reaches Google Play
  Ref: `mail:<TykVS2akwOS3mR5BAI@newchirp.net>`
- **2026-11-16** NewChirp Desktop (#w-20261217-ccfa, enhancement, open): Said desktop Bluetooth programming will probably be added soon
  Ref: `mail:<TykVS2akwOS3mR5BAI@newchirp.net>`
- **2026-11-19** Baofeng UV-32 (#98, bug, investigating): UV-32: if the CSV came from Baofeng's software in another layout, send it and support will be looked at
  Ref: `mail:<179508123185.45159.2671269446641428635@newchirp.net>`
- **2026-11-19** Icom IC-F60V (#w-20261119-dada, new_driver, awaiting_user): IC-F60V: added to the list, promised a read-only driver and then (Sent 556) to say when writing is ready to test
  Ref: `mail:<179512368769.86536.11487167090424115926@newchirp.net>`
- **2026-11-26** Kenwood TK-3101 (#w-20261126-565d, new_driver, awaiting_user): TK-3101: added to the list of radios to support (needs KPG-54D software and a data file)
  Ref: `mail:<179567561963.92565.1699716391803220003@newchirp.net>`
- **2026-11-28** Quansheng UV-K5 family (#w-20261128-260c, bug, awaiting_user): UV-K5 firmware V-N3.40: asked for the image and source to add support
  Ref: `mail:<179585295643.19081.15136950110698177322@newchirp.net>`
- **2026-11-29** Wouxun KG-UV9PX (#w-20261128-a7f2, enhancement, awaiting_user): KG-UV9PX: would like to add import for the owner's CSV layout (asked for the file and source program)
  Ref: `mail:<179593837577.12769.7908588934676539158@newchirp.net>`
- **2026-12-01** Baofeng UV-5R Plus (#w-20261201-bf42, bug, awaiting_user): TD-BL-1 Bluetooth with UV-5R Plus on the phone: looking at Bluetooth ACK timing, will say when there is a build to try
  Ref: `mail:<179615064387.82985.5603796018225406431@newchirp.net>`
- **2026-12-03** Radtel RT-950 Pro (#w-20261203-d96b, bug, awaiting_user): nicFW950 owner: attach the UK CB CSV and its format will be looked at
  Ref: `mail:<179631268647.33599.12707730831603536448@newchirp.net>`
- **2026-12-06** NewChirp Desktop (#w-20261206-d2f3, enhancement, open): Noted the suggestion to change a channel value directly in the table row
  Ref: `mail:<179655459992.82996.8585676207810414262@newchirp.net>`
- **2026-12-10** BTECH UV-PRO (#w-20261217-9a3f, enhancement, fix_committed): UV-PRO: noted the suggestion to number channels 1-30 like the BTECH app
  Ref: `mail:<179693474568.96007.8189077636802422597@newchirp.net>`
- **2026-12-14** BTECH UV-PRO (#w-20261214-36a3, enhancement, open): UV-PRO: noted editing channel-group names and reading/writing every group in one go as requests
  Ref: `mail:<179726833484.66289.6735315549122601148@newchirp.net>`
- **2026-12-16** BTECH UV-PRO (#w-20261217-7026, enhancement, open): UV-PRO: copying channels from the Frequency Reference lists into a channel group added to the list of requests
  Ref: `mail:<179742940096.91281.1141347182329521381@newchirp.net>`
- **2026-12-19** NewChirp Desktop (#w-20261219-9d0d, enhancement, open): Told reporter full-image save is on the list; pointed to write-backups folder meanwhile
  Ref: `mail:<179767474548.2498.17178135617288521538@newchirp.net>`
- **2026-12-19** Retevis RB38V (#w-20261219-783c, new_driver, open): Told requester RB38V is on the list; will email if added
  Ref: `mail:<179767474435.2498.8673829555980486990@newchirp.net>`
- **2026-12-19** Retevis RT97L GMRS (#w-20261219-b9fe, enhancement, open): Told owner repeater settings editing is a possible later addition
  Ref: `mail:<179767474435.2498.8673829555980486990@newchirp.net>`
- **2026-12-20** Kenwood TK-359 (#w-20261220-7a27, enhancement, open): Told TK-359 owner scan-list editing is on the list; will email when in
  Ref: `mail:<179777242906.28731.10031739897421702191@newchirp.net>`
- **2026-12-20** TIDRADIO TD-H9 (#w-20261220-f9c5, enhancement, open): Told reporter PF2 short/long, GNSS switch and APRS settings may come later; will email
  Ref: `mail:<179777242348.28710.4058874486831125455@newchirp.net>`
- **2026-12-21** Ailunce HD2 (#w-20261201-d219, new_driver, fix_committed): Told owner HD2 writing will come later, sending only blocks that were read; zones decoded for both stock and 32-channel layouts
  Ref: `mail:<179786652481.68836.8209031973160241768@newchirp.net>`
- **2026-12-23** Abbree AR8118 (#w-20261223-cf1f, enhancement, pending_validation): Told reporter an AR-8118 settings page is on the list; will email if added
  Ref: `mail:<179803762833.85696.2785376350357706448@newchirp.net>`
- **2026-12-23** NewChirp Desktop (#w-20261223-4184, enhancement, open): Told reporter the RepeaterBook name truncation fix is on the list
  Ref: `mail:<179803763553.85696.18132582219529824351@newchirp.net>`
- **2026-12-23** NewChirp Windows desktop (#w-20261223-3931, enhancement, awaiting_user): Forum reply: Windows module loading is on the list; will post in the thread when a build includes it. Also asked where the RT-1000 Pro module came from.
  Ref: `forum:topic/111`
- **2026-12-23** Quansheng UV-K10 Pro (#w-20261223-023b, enhancement, open): Told reporter F4HWN v8 support for the UV-K10 Pro is on the list (UIDs 1660/1671)
  Ref: `mail:<179803762992.85696.6410249620555477393@newchirp.net>`
- **2026-12-25** NewChirp Desktop (#w-20261225-c357, enhancement, open): Told reporter miles in repeater search is on the list
  Ref: `mail:<179823910940.522756.2423807797440815252@newchirp.net>`
- **2026-12-25** NewChirp Desktop (#w-20261225-1422, enhancement, open): Told reporter automatic standard repeater offset is on the list
  Ref: `mail:<179823910940.522756.2423807797440815252@newchirp.net>`
- **2026-12-25** NewChirp Desktop (#w-20261225-4c31, enhancement, awaiting_user): Told reporter we will look at adding the ponti-italia CSV format once they send the file
  Ref: `mail:<179823910888.522756.15053077709024840475@newchirp.net>`
- **2026-12-25** Radtel RT-1000 Pro (#w-20261225-2d84, new_driver, awaiting_user): Forum reply: RT-1000 Pro reads in the Web Programmer now; built-in desktop driver in the next update; writing after an owner's read settles the skip bit
  Ref: `forum:topic/111`
- **2026-12-25** Wouxun KG-945G (#w-20261225-0bee, new_driver, awaiting_user): Told reporter the KG-945G is on the list of radios to support; will tell them when there is something to test
  Ref: `mail:<179823910799.522756.12042321744090936436@newchirp.net>`
- **2026-12-26** Yaesu FT-817ND (#w-20261226-a1f8, bug, fix_committed): YouTube reply posted by the owner: the desktop and Android apps get the FT-817ND instruction fix in their next versions
  Ref: `youtube:reply-2026-12-26`
- **2026-12-27** Baofeng DM-32UV (N2UGS firmware) (#w-20261227-9d14, new_driver, awaiting_user): Told the reporter N2UGS firmware is on the request list; asked for documentation
  Ref: `mail:179840832584.31633.7888147334552296458@newchirp.net`
- **2026-12-27** Icom IC-705 (#w-20261227-f6cb, new_driver, experimental): YouTube reply posted by the owner: IC-705 is in the Web Programmer now and comes to the desktop app in the next version; asked for a read report
  Ref: `youtube:reply-2026-12-27`
- **2026-12-27** NewChirp Android app (#w-20261217-7519, enhancement, open): Told an owner we will email when the Android app is on Google Play
  Ref: `mail:179840832044.31633.15342048383575168725@newchirp.net`
- **2026-12-27** NewChirp Desktop (#w-20261227-b8a6, enhancement, fix_committed): Forum reply posted by the owner: good idea, will add it
  Ref: `forum:Link (2026-12-27)`
- **2026-12-27** Puxing PX-888 (#w-20261227-f026, new_driver, open): Told the author we will review the pull request and email when the PX-888 is in a NewChirp version
  Ref: `mail:179840831256.31633.1758499963182789207@newchirp.net`
- **2026-12-27** Wouxun KG-905G (#w-20261227-4930, new_driver, experimental): Told the YouTube viewer the original KG-905G will be in the next desktop update
  Ref: `youtube:kg905g-reply-2026-12-27`
- **2026-12-27** Yaesu VX-8R (#w-20261227-cf93, bug, awaiting_user): Told reporter the corrected jack instructions will be in the next version
  Ref: `mail:179840406552.99073.6989907339254469043@newchirp.net`
- **2026-12-28** Alinco DJ-W70T (#w-20261228-a95c, new_driver, open): Told the owner the DJ-W70T is on the list and we will look into it; asked about a cable and testing
  Ref: `mail:179849151572.12670.17558572316362843320@newchirp.net`
- **2026-12-28** Baofeng UV-32 (WaveX firmware) (#w-20261217-1743, new_driver, pending_validation): Said WaveX 9.4 will be in the next Windows update
  Ref: `mail:179845993860.47881.14236505276952087077@newchirp.net`
- **2026-12-28** Icom IC-V3500 (#w-20261227-8b0f, new_driver, awaiting_user): Told the owner the desktop app gets the IC-V3500 in its next update, and that their file will be checked before they write
  Ref: `mail:179846681365.1006.9911185999767492431@newchirp.net`
- **2026-12-28** NewChirp Port detection (#w-20261228-660b, enhancement, open): Told the owner the names will be used to help pick the USB cable
  Ref: `mail:179845225333.71594.529707114007903584@newchirp.net`
- **2026-12-28** NewChirp Repeater search (#w-20261228-d7af, enhancement, open): Told the reporter filling blank slots and a free-slot count is on the list
  Ref: `mail:179845224809.71594.11061005223916742718@newchirp.net`
- **2026-12-28** NewChirp Windows desktop (#w-20261225-79d2, bug, investigating): Told the F4HWN 8 owner we will email when module loading works on Windows
  Ref: `mail:179849152108.12670.14830721336684922887@newchirp.net`
- **2026-12-28** NewChirp Windows installer (#w-20261228-9188, enhancement, open): Told the owner we will look into SignPath and Microsoft's false-positive form
  Ref: `mail:179846772947.6994.17825419791986895028@newchirp.net`
- **2026-12-28** QYT KT-780 Plus (#w-20261228-c30f, bug, released): Asked for VHF and UHF backups; said we can start looking at writing to the KT-780 Plus once we have both
  Ref: `forum:topic-104-2026-12-28`
- **2026-12-28** Radioddity GM-30 Pro (#w-20261228-b9c7, bug, fix_committed): Told the owner the 'Unexpected response' message will be made clearer; asked to reseat the plug
  Ref: `mail:179845227977.71594.9079202882681572512@newchirp.net`
- **2026-12-28** Wouxun KG-Q10G (#w-20261227-2fdc, new_driver, hardware_tested): Told the owner the desktop app gets the KG-Q10G in its next update
  Ref: `mail:179849150772.12670.16564209222948671914@newchirp.net`
- **2026-12-28** Zastone D500 (#w-20261224-f8b1, new_driver, hardware_tested): Told the D500 owner the Windows app gets channel writing in a later update (no date)
  Ref: `mail:179846135281.60373.822183924012542315@newchirp.net`
- **2026-12-29** AnyTone AT-D878UVII Plus (#w-20261123-2772, new_driver, experimental): Told the owner we will email if writing is ready to test
  Ref: `mail:179854038627.37478.496448638428883795@newchirp.net`
- **2026-12-29** Baofeng TP-5 (#w-20261229-1c41, enhancement, awaiting_user): Asked for the TXP power levels (two: UV-5R, three: BF-F8HP); told the owner we will email when the TP-5 is listed
  Ref: `mail:179854086599.43508.1540673245645984508@newchirp.net`
- **2026-12-29** Icom IC-41S (#w-20261221-63a0, enhancement, awaiting_user): Told the owner priority channel, startup channel and repeater scan can be added
  Ref: `mail:179854036678.37478.11525096725706634485@newchirp.net`
- **2026-12-29** NewChirp Desktop (#w-20261229-58e8, enhancement, open): Told the requester it is on the list and we will email if it is added
  Ref: `mail:179854037737.37478.8574422984646224603@newchirp.net`
- **2026-12-29** NewChirp Desktop (#w-20261229-ab28, enhancement, open): Told the owner we will look at making this easier
  Ref: `mail:179854038627.37478.496448638428883795@newchirp.net`
- **2026-12-29** Yaesu FTX-1 (#w-20261229-b7f3, bug, fix_committed): Told the owner the fix will be in the next Windows update; suggested the Web Programmer now
  Ref: `mail:179854036141.37478.4345131353197349615@newchirp.net`
- **2026-12-30** AnyTone AT-D890UV (#w-20261230-d2d7, new_driver, open): Told owner the AT-D890UV is not supported yet and is on the requested list
  Ref: `mail:179864704116.15853.10871663186323399381@newchirp.net`
- **2027-01-02** Baofeng UV-5R Mini (MEGA firmware) (#w-20270102-3f27, enhancement, awaiting_user): Told reporter this is on the list; asked which frequencies and model
  Ref: `mail:179888245507.67037.3113507163568485563@newchirp.net`
- **2027-01-02** Hiroyasu IC-980Pro MAX (#w-20270102-0588, new_driver, awaiting_user): Told owner the MAX is on the requested list; asked for its programming software
  Ref: `mail:179888241304.67037.5720085556006019716@newchirp.net`
- **2027-01-02** NewChirp Desktop (#w-20270102-0a7e, enhancement, fix_committed): Told the requester in the forum that shift-click ranges in the zone editor are on the list
  Ref: `forum:topic/118`
- **2027-01-02** Quansheng UV-K1 / UV-K5 V3 (F4HWN 8.0) (#w-20261228-3e45, enhancement, open): Told an F4HWN 8.0.0 owner it is not supported yet and is on the requested list
  Ref: `mail:179888238025.67037.1751117762941510583@newchirp.net`
- **2027-01-02** TIDRADIO TD-BL-1 (#w-20261221-9c04, enhancement, awaiting_user): Told reporter (UIDs 1963, 1966) that iOS 1.0.29 shows UV-5R channels as 0-127 and that we will email when it is in the App Store
  Ref: `mail:<179888590857.95422.18411280948062188648@newchirp.net>`

## Requested radios and features

### Features and enhancements

- Abbree AR8118 (#w-20261223-cf1f, pending_validation, normal): AR-8118 radio settings page
- AnyTone AT-779 (#w-20270102-a274, awaiting_user, normal): 4 m AT-779 is only reachable as Retevis RT98; owner picked 779UV and the read failed
- Baofeng BF-F8HP-PRO (#w-20261216-d04a, fix_committed, normal): Import RadioReference.com frequency CSV
- Baofeng TP-5 (#w-20261229-1c41, awaiting_user, normal): List the TP-5 as a UV-5R variant
- Baofeng UV-5R Mini (MEGA firmware) (#w-20270102-3f27, awaiting_user, normal): Allow receive frequencies outside the stock range on MEGA firmware
- BTECH UV-PRO (#w-20261214-36a3, open, low): Edit channel-group names; read/write every group in one operation
- BTECH UV-PRO (#w-20261217-7026, open, normal): Copy channels from Frequency Reference lists into a channel group
- BTECH UV-PRO (#w-20261217-9a3f, fix_committed, normal): Show UV-PRO channels as 1-30 to match the BTECH app
- Icom IC-41S (#w-20261216-037f, fix_committed, normal): Scan skip, TX inhibit (ch 22/23) and narrowband from the CS-41S backup
- Icom IC-41S (#w-20261217-0527, fix_committed, normal): Enable IC-41S write (CS-41S write capture analysed)
- Icom IC-41S (#w-20261218-d672, open, normal): Scan groups (Open/Group/Priority) and repeater bitmask
- Icom IC-41S (#w-20261221-63a0, awaiting_user, normal): Open/Group/Priority scan groups per channel; keep them with the channel on insert/move
- Kenwood TK-350 (#w-20261127-75b5, fix_committed, normal): Add channels to empty slots (ch121+, 15-channel radio ch16)
- Kenwood TK-350 (#w-20261127-dc5d, fix_committed, normal): DQT (DCS) tone read/write
- Kenwood TK-359 (#w-20261217-8241, fix_committed, normal): TK-359: rename channels, TX off, add and delete channels
- Kenwood TK-359 (#w-20261220-7a27, open, normal): TK-359 scan list editing (KPG-32D scan list not traced)
- KSUN UV-K60 Plus (#w-20261217-8038, fix_committed, normal): UV-K60 Plus write support (from KSUN MH-580 software)
- NewChirp Android app (#w-20261210-0aed, open, normal): Save and reopen full radio images (.img) on Android
- NewChirp Android app (#w-20261217-7519, open, normal): Publish the Android app on Google Play
- NewChirp Desktop (#w-20261120-393e, fix_committed, normal): Collapsible Channel Library summary cards
- NewChirp Desktop (#w-20261123-d293, fix_committed, normal): Write settings to radio disabled after a write
- NewChirp Desktop (#w-20261125-b6b9, fix_committed, normal): Import CSV with No./Channel Name/Channel Type/RX Frequency[MHz] columns
- NewChirp Desktop (#w-20261205-7813, fix_committed, normal): Import CSV with Channel Name/RX Frequency/TX Frequency/RX Tone/TX Tone columns
- NewChirp Desktop (#w-20261206-1ef0, fix_committed, normal): Reopen the last session's tabs at startup
- NewChirp Desktop (#w-20261206-d2f3, open, normal): Edit a channel field (e.g. power) directly in the channel table row
- NewChirp Desktop (#w-20261217-122d, open, normal): Screen-reader accessibility (NVDA/JAWS) for radio connection and channel editing
- NewChirp Desktop (#w-20261217-ccfa, open, normal): Bluetooth programming on desktop (Windows/macOS/Linux)
- NewChirp Desktop (#w-20261219-9d0d, open, normal): Save and reopen a full radio image (.img: channels + settings) from the main window
- NewChirp Desktop (#w-20261221-e7cd, fix_committed, normal): Sort the Channel Library by name (renumbering slots)
- NewChirp Desktop (#w-20261223-4184, open, normal): RepeaterBook copy: truncate long names with a warning instead of disabling the row
- NewChirp Desktop (#w-20261225-1422, open, normal): Channel editor: fill the standard repeater offset when the frequency changes (2 m 600 kHz, 70 cm 5 MHz)
- NewChirp Desktop (#w-20261225-4c31, awaiting_user, normal): Import Italian repeater list CSV (ponti-italia, columns QRG;TX, QRG;RX, Call, QTH...)
- NewChirp Desktop (#w-20261225-c357, open, normal): Repeater search: show distances and radius in miles (imperial option)
- NewChirp Desktop (#w-20261227-b8a6, fix_committed, normal): Visible link to newchirp.net in the apps
- NewChirp Desktop (#w-20261229-58e8, open, normal): Drag several selected channels up or down together
- NewChirp Desktop (#w-20261229-ab28, open, normal): Easier way to email radio files (Gmail blocks .img attachments)
- NewChirp Desktop (#w-20270102-0a7e, fix_committed, normal): Zones: shift-click to select a range of channels
- NewChirp Desktop app (#w-20261227-a6bc, open, normal): Hint when the port name suggests the wrong programming cable
- NewChirp Linux arm64 (Raspberry Pi) (#w-20261209-5c8c, open, low): Linux arm64 build for Raspberry Pi OS (Trixie)
- NewChirp Port detection (#w-20261228-660b, open, normal): Prefer USB-serial ports over COM ports named 'Communications Port'
- NewChirp Repeater search (#w-20261228-d7af, open, normal): Insert search results into blank slots and show how many are left
- NewChirp Web Programmer and desktop (#w-20261204-8025, fix_committed, normal): Expert mode: skip write confirmations, with a visible indicator
- NewChirp Windows desktop (#w-20261223-3931, awaiting_user, normal): Load CHIRP modules on Windows inside an AppContainer sandbox
- NewChirp Windows installer (#w-20261228-9188, open, normal): Installer is unsigned; Defender/SmartScreen blocks it by default
- Pxton PX-999S (#w-20261201-7003, experimental, normal): Pxton PX-999S reads as Baofeng BF-T20FRS (P3107 F7 00 00); list as alias once a write is confirmed
- Quansheng UV-K1 / UV-K5 V3 (F4HWN 8.0) (#w-20261228-3e45, open, normal): F4HWN 8.0.0 profile for the UV-K1 / UV-K5 V3
- Quansheng UV-K10 Pro (#w-20261217-1158, fix_committed, normal): Import/export Quansheng CPS .dat backups
- Quansheng UV-K10 Pro (#w-20261223-023b, open, normal): F4HWN v8.0.0 custom firmware for the UV-K10 Pro
- Quansheng UV-K5 (F4HWN 4.x) (#w-20261201-726a, fix_committed, normal): F4HWN v4.3 on UV-K5 is read-only (no profile); egzumer profile refuses it
- Radioddity GM-30 Plus (#w-20261226-e04f, fix_committed, normal): Fixed zones read as 'not writable'; dialog now names each zone's channel range
- Radtel RT-950 (#w-20261217-8b67, fix_committed, normal): Enable writes on the stock-firmware RT-950 after a validated write/read-back sequence
- Retevis MA1 model A9305B (#w-20261217-1d9d, fix_committed, normal): Edit scan-list membership (ScanList1..n)
- Retevis RA89R (#w-20261211-3c14, pending_validation, normal): RA89R not in the model list
- Retevis RT97L GMRS (#w-20261219-b9fe, open, low): Edit RT97L GMRS repeater menu settings like the OEM software
- TIDRADIO TD-BL-1 (#w-20261221-9c04, awaiting_user, normal): iOS TD-BL-1: set the adapter UART to 9600 for original UV-5R (ODMaster old-firmware option)
- TIDRADIO TD-H9 (#w-20261220-f9c5, open, normal): TD-H9 settings: PF2 short/long, GNSS switch, APRS
- Wouxun KG-UV9PX (#w-20261128-a7f2, awaiting_user, normal): Import CSV with columns Name, RX Freq., TX Freq., Offset, Shift Dir., Op. Mode, Tone Mode, CTCSS
- Yaesu FT-70D (#w-20261123-2df0, fix_committed, normal): Offer to shorten names longer than the radio allows
- Yaesu FTM-7250D (#w-20261217-9fe8, open, normal): FM-broadcast station names and frequencies

### New radios

- Ailunce HD2 (#w-20261201-d219, fix_committed, normal): Ailunce HD2 stock-firmware driver from contributor's MIT open-source CPS
- Alinco DJ-W70T (#w-20261228-a95c, open, normal): DJ-W70T support
- AnyTone AT-D168UV (#w-20261205-b3b9, fix_committed, normal): Support the AT-D168UV (read-only first)
- AnyTone AT-D878UVII Plus (#w-20261123-2772, experimental, normal): Support the AT-D878UVII Plus (read-only first)
- AnyTone AT-D890UV (#w-20261230-d2d7, open, normal): AT-D890UV support request
- Baofeng BF-888HD (#w-20261228-141f, awaiting_user, low): BF-888HD support request (digital radio)
- Baofeng DM-32UV (N2UGS firmware) (#w-20261227-9d14, awaiting_user, low): N2UGS firmware support request
- Baofeng DM-32UV (OpenDMR firmware) (#w-20261226-e0cd, experimental, normal): Baofeng DM-32UV (OpenDMR firmware)
- Baofeng DM-32UV (WaveX firmware) (#w-20261226-a806, awaiting_user, normal): Baofeng DM-32UV (WaveX firmware)
- Baofeng K67 Pro (#68, experimental, high): CPS-derived read-only driver and Web Programmer profile
- Baofeng UV-25 Plus (#w-20261218-7e5d, experimental, normal): UV-25 Plus read as UV-25: PROGRAMBFNORMALU answered 00
- Baofeng UV-32 (WaveX firmware) (#w-20261217-1743, pending_validation, normal): Baofeng UV-32 (WaveX firmware)
- Baofeng UV-5R Mini (WaveX firmware) (#w-20270101-8613, experimental, normal): UV-5R Mini WaveX Mini 1.0.7 profile
- Hiroyasu CQ7373 (#w-20261217-92f0, fix_committed, normal): Hiroyasu CQ7373 support (possible USB HID/mass-storage protocol)
- Hiroyasu IC-980Pro (#w-20261217-5d38, fix_committed, normal): Hiroyasu IC-980Pro (uses the Abbree AR-8118 software)
- Hiroyasu IC-980Pro MAX (#w-20270102-0588, awaiting_user, normal): IC-980Pro MAX support request
- Icom IC-705 (#w-20261227-f6cb, experimental, normal): Icom IC-705 support over CI-V
- Icom IC-7110 (#w-20261226-4267, experimental, normal): Icom IC-7110 support over CI-V
- Icom IC-F60V (#w-20261119-dada, awaiting_user, normal): IC-F60V commercial VHF handheld support
- Icom IC-V3500 (#w-20261227-8b0f, awaiting_user, low): IC-V3500 support request
- Icom ID-5200 (#w-20261217-1ae2, fix_committed, normal): Icom ID-5200 support (owner sent .icf clone file)
- Kenwood TK-3101 (#w-20261126-565d, awaiting_user, normal): Support the Kenwood TK-3101
- KSUN UV125D (#w-20261220-7e5e, awaiting_user, normal): KSUN UV125D support ('UV TD' CPS, UV-10F Setup v1.01)
- Moonraker Metis (#w-20261203-e693, awaiting_user, normal): Moonraker Metis support (forum request, Linux user; QYT KT5500 CPS)
- Motorola GR1225 (#w-20261219-86d4, open, low): Motorola GR1225 repeater support request
- Puxing PX-888 (#w-20261227-f026, open, normal): Puxing PX-888 (not PX-888K) support
- Quansheng UV-K5 V1 (Robzyl RO-KO 512K) (#w-20261123-211e, experimental, normal): Read-only profile for Robzyl RO-KO firmware on a 512K-EEPROM UV-K5 V1
- QYT KT-780 Plus (#w-20261202-fece, awaiting_user, normal): New driver for QYT KT-780 Plus (VHF 256ch / UHF 200ch)
- Radtel RT-1000 Pro (#w-20261225-2d84, awaiting_user, normal): Radtel RT-1000 Pro driver from the Radtel CPS
- Radtel RT-950 Pro (#w-20261124-4400, experimental, low): Ferrite firmware (FerriteFW 0.9.x) support
- Retevis NR40 (#w-20261217-d31c, fix_committed, normal): Retevis NR40 support (owner sent codeplug and CPS link)
- Retevis RB38V (#w-20261219-783c, open, normal): Retevis RB38V support request
- TIDRADIO TD-H3 Plus (#w-20261128-0ea3, awaiting_user, normal): Support request: TIDRADIO TD-H3 Plus
- TYT TH-8600 (#w-20261222-074d, awaiting_user, normal): TYT TH-8600 support (YouTube request)
- Wouxun KG-689 (#93, awaiting_user, normal): Legacy KG-689E programming support
- Wouxun KG-905G (#w-20261227-4930, experimental, normal): Original KG-905G support (not the Plus)
- Wouxun KG-945G (#w-20261225-0bee, awaiting_user, normal): KG-945G not supported; read attempted as KG-935G Plus (no response)
- Yaesu FT-991 (#w-20261205-0adf, experimental, normal): FT-991 (non-A, CAT ID 0570) live CAT driver
