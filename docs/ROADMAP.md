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
- **2026-11-02** Hiroyasu CQ7373 (#w-20261217-92f0, new_driver, open): Added the Hiroyasu CQ7373 to the radio-support request list; Sent 266 says the OEM archive will be inspected
  Ref: `mail:<179361513920.777421.14425965999755224047@newchirp.net>`
- **2026-11-02** Icom ID-5200 (#w-20261217-1ae2, new_driver, fix_committed): Icom ID-5200: offered to add support once the codeplug format is known (asked for .icf, firmware, method)
  Ref: `mail:<179361513985.777421.7442973902293590361@newchirp.net>`
- **2026-11-02** Radtel RT-950 Pro, Bajeton BJ-9000 with nicFW950 (#10, maintenance, hardware_tested): RT-950 Pro/BJ-9000 nicFW950 on Android: promised to send the download link once the Android build was live
  Ref: `mail:<1HlB3TmdVWf9IOfPD0@newchirp.net>`
- **2026-11-05** Radtel RT-950 (#w-20261217-8b67, enhancement, fix_committed): RT-950 (stock Radtel firmware): will let the owner know when there is a safe write test to try
  Ref: `mail:<179388103347.2949322.10488829237115155326@newchirp.net>`
- **2026-11-05** Retevis NR40 (#w-20261217-d31c, new_driver, fix_committed): Retevis NR40: may be possible to add; if evidence is sent it goes in the driver queue
  Ref: `mail:<179388103253.2949322.5301980848382588379@newchirp.net>`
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
- **2026-11-19** Retevis RT97L GMRS (#99, new_driver, fix_committed): RT97L GMRS: said GMRS support is being worked on from the OEM software; will say when there is a read-only test
  Ref: `mail:<179508123182.45159.17028160281287127312@newchirp.net>`
- **2026-11-20** Icom IC-9700 (#w-20261120-8a28, bug, fix_committed): IC-9700 430-band switch fix: promised to say when the update is out
  Ref: `mail:<179516599058.10257.13296998389533343614@newchirp.net>`
- **2026-11-22** Baofeng UV-5R Mini (#w-20261122-e807, bug, released): UV-5R Mini block-retry fix: promised to say when the release is out
  Ref: `mail:<179534182143.59889.13066286011462545504@newchirp.net>`
- **2026-11-22** Retevis RA87 (#w-20261122-8452, bug, released): RA87 ident fix: promised to say when the release is out
  Ref: `mail:<179534180484.59620.10375099112758923111@newchirp.net>`
- **2026-11-26** Kenwood TK-3101 (#w-20261126-565d, new_driver, awaiting_user): TK-3101: added to the list of radios to support (needs KPG-54D software and a data file)
  Ref: `mail:<179567561963.92565.1699716391803220003@newchirp.net>`
- **2026-11-27** Baofeng UV-5RM Pro (#w-20261125-2905, new_driver, hardware_tested): UV-5RM Pro: same fix in the next Windows desktop release; promised to say when it is out
  Ref: `mail:<179579132674.79328.13972046675712673063@newchirp.net>`
- **2026-11-27** Kenwood TK-350 (#w-20261127-dc5d, enhancement, fix_committed): TK-350 DQT/DCS tones: on the list; will say when NewChirp can write them (repeated in Sent 704)
  Ref: `mail:<179579130632.79156.3988517437683625866@newchirp.net>`
- **2026-11-27** Kenwood TK-350 (#w-20261127-75b5, enhancement, fix_committed): TK-350 adding channels to empty slots: on the list; Sent 726 promised to say when ready to test (repeated Sent 829)
  Ref: `mail:<179579130632.79156.3988517437683625866@newchirp.net>`
- **2026-11-28** Kenwood TK-359 (#w-20261217-8241, enhancement, fix_committed): TK-359: adding channels is on the list; Sent 772 says names, turning TX off and adding/deleting channels come later
  Ref: `mail:<179586177685.69862.9610911932732625331@newchirp.net>`
- **2026-11-28** Quansheng UV-K5 family (#w-20261128-260c, bug, awaiting_user): UV-K5 firmware V-N3.40: asked for the image and source to add support
  Ref: `mail:<179585295643.19081.15136950110698177322@newchirp.net>`
- **2026-11-29** Wouxun KG-UV9PX (#w-20261128-a7f2, enhancement, awaiting_user): KG-UV9PX: would like to add import for the owner's CSV layout (asked for the file and source program)
  Ref: `mail:<179593837577.12769.7908588934676539158@newchirp.net>`
- **2026-12-01** Abbree AR8118 (#w-20261126-044a, new_driver, fix_committed): Abbree AR-8118: writing is the next step; promised careful test steps when it is ready
  Ref: `mail:<179617092111.12929.3181724688448355402@newchirp.net>`
- **2026-12-01** Ailunce HD2 (#w-20261201-d219, new_driver, fix_committed): Ailunce HD2: glad to look at it, start from the contributor's protocol notes (read-only first)
  Ref: `mail:<179612842009.93805.7454918710751437487@newchirp.net>`
- **2026-12-01** Baofeng UV-5R Plus (#w-20261201-bf42, bug, awaiting_user): TD-BL-1 Bluetooth with UV-5R Plus on the phone: looking at Bluetooth ACK timing, will say when there is a build to try
  Ref: `mail:<179615064387.82985.5603796018225406431@newchirp.net>`
- **2026-12-01** Hiroyasu IC-980Pro (#w-20261217-5d38, new_driver, fix_committed): Promised (again, 'as promised') to add the Hiroyasu IC-980Pro to the list
  Ref: `mail:<179617092111.12929.3181724688448355402@newchirp.net>`
- **2026-12-01** Quansheng UV-K5 (F4HWN 4.x) (#w-20261201-726a, enhancement, fix_committed): F4HWN v4.3 on UV-K5 (first owner): opened an item to add F4HWN 4.x
  Ref: `mail:<179612852347.94140.3869301080229849086@newchirp.net>`
- **2026-12-01** Retevis RT97L GMRS (#99, new_driver, fix_committed): RT97L GMRS (repeat report on 1.0.80): working out the GMRS protocol; will write as soon as there is a read-only version to test
  Ref: `mail:<179612846818.93970.18085143014956371134@newchirp.net>`
- **2026-12-03** Quansheng UV-K10 Pro (#w-20261202-d1b5, new_driver, fix_committed): UV-K10 Pro: settings and writing come after the read; Quansheng .dat format is on the list; will write again when there is something new to test
  Ref: `mail:<179631263731.33277.697422218850949364@newchirp.net>`
- **2026-12-03** Quansheng UV-K10 Pro (#w-20261217-1158, enhancement, fix_committed): Quansheng CPS .dat backup format support is on the list
  Ref: `mail:<179631263731.33277.697422218850949364@newchirp.net>`
- **2026-12-03** Radtel RT-950 Pro (#w-20261203-d96b, bug, awaiting_user): nicFW950 owner: attach the UK CB CSV and its format will be looked at
  Ref: `mail:<179631268647.33599.12707730831603536448@newchirp.net>`
- **2026-12-05** Retevis MA1 model A9305B (#w-20261217-1d9d, enhancement, open): MA1 (A9305B): scan lists shown read-only; editing scan lists in NewChirp will come later
  Ref: `mail:<179646331958.10565.3817764581081336877@newchirp.net>`
- **2026-12-06** Moonraker Metis (#w-20261203-e693, new_driver, fix_committed): Moonraker Metis: will say when writing is available (repeated Sent 880)
  Ref: `mail:<179658806152.45136.4877345657125668678@newchirp.net>`
- **2026-12-06** NewChirp Desktop (#w-20261206-d2f3, enhancement, open): Noted the suggestion to change a channel value directly in the table row
  Ref: `mail:<179655459992.82996.8585676207810414262@newchirp.net>`
- **2026-12-06** NewChirp Website (#w-20261217-dad3, enhancement, open): Said a public change log would be useful and promised to look at adding one to the website
  Ref: `mail:<179658544590.7002.9163909071023845956@newchirp.net>`
- **2026-12-09** Quansheng UV-K5 (F4HWN 4.x) (#w-20261201-726a, enhancement, fix_committed): F4HWN v4.3 (second owner): added the report to the v4.3 request; will say when it is supported
  Ref: `mail:<179683373677.77057.15359302261454636794@newchirp.net>`
- **2026-12-10** BTECH UV-PRO (#w-20261217-9a3f, enhancement, open): UV-PRO: noted the suggestion to number channels 1-30 like the BTECH app
  Ref: `mail:<179693474568.96007.8189077636802422597@newchirp.net>`
- **2026-12-12** Quansheng UV-K10 Pro (#w-20261202-d1b5, new_driver, fix_committed): UV-K10 Pro (second owner): will say when writing is ready to test
  Ref: `mail:<179707035854.9230.7662135859484816294@newchirp.net>`
- **2026-12-12** Quansheng UV-K5 (F4HWN 4.x) (#w-20261201-726a, enhancement, fix_committed): F4HWN v4.3 (third owner): on the list, will say when ready to test
  Ref: `mail:<179707042509.9640.11418336673510784851@newchirp.net>`
- **2026-12-13** KSUN UV-K60 Plus (#w-20261217-8038, enhancement, fix_committed): KSUN UV-K60 Plus: writing not built yet; will write back when there is a version to try
  Ref: `mail:<179714884489.89579.2218256849639929525@newchirp.net>`
- **2026-12-14** BTECH UV-PRO (#w-20261214-36a3, enhancement, open): UV-PRO: noted editing channel-group names and reading/writing every group in one go as requests
  Ref: `mail:<179726833484.66289.6735315549122601148@newchirp.net>`
- **2026-12-14** Icom IC-41S (#w-20261217-0527, enhancement, fix_committed): IC-41S: writing still off; will get in touch when it is ready to test
  Ref: `mail:<179726838181.66478.12771561623084536052@newchirp.net>`
- **2026-12-16** AnyTone AT-D168UV (#w-20261205-b3b9, new_driver, fix_committed): AT-D168UV: controlled write next; will say when the update that allows it is ready
  Ref: `mail:<179742942511.91281.2150407501233235612@newchirp.net>`
- **2026-12-16** Baofeng BF-F8HP-PRO (#w-20261216-d04a, enhancement, fix_committed): Promised to email the reporter as soon as the Windows build with RadioReference CSV import is out
  Ref: `mail:<179744350264.87124.5129381489676515518@newchirp.net>`
- **2026-12-16** Baofeng UV-32 (WaveX firmware) (#w-20261217-1743, new_driver, fix_committed): Said WaveX firmware support for the UV-32 could be added later; added it to the list (no date promised)
  Ref: `mail:<179744350025.87124.9490428573358682375@newchirp.net>`
- **2026-12-16** BTECH UV-PRO (#w-20261217-7026, enhancement, open): UV-PRO: copying channels from the Frequency Reference lists into a channel group added to the list of requests
  Ref: `mail:<179742940096.91281.1141347182329521381@newchirp.net>`
- **2026-12-16** Trivox Trivox (RT-950 Pro rebrand) (#w-20261217-c552, new_driver, open): Trivox: if a read with the RT-950 Pro profile works, will add the Trivox to the list
  Ref: `mail:<179743553897.33681.455163336849302302@newchirp.net>`
- **2026-12-17** Icom IC-7100 (#w-20261217-8976, bug, fix_committed): Promised the IC-7100 owner a test build with the DV fix
  Ref: `mail:<179750847470.63964.3019104518407262147@newchirp.net>`

## Requested radios and features

### Features and enhancements

- Baofeng BF-F8HP-PRO (#w-20261216-d04a, fix_committed, normal): Import RadioReference.com frequency CSV
- BTECH UV-PRO (#w-20261214-36a3, open, low): Edit channel-group names; read/write every group in one operation
- BTECH UV-PRO (#w-20261217-7026, open, normal): Copy channels from Frequency Reference lists into a channel group
- BTECH UV-PRO (#w-20261217-9a3f, open, normal): Show UV-PRO channels as 1-30 to match the BTECH app
- Icom IC-41S (#w-20261216-037f, fix_committed, normal): Scan skip, TX inhibit (ch 22/23) and narrowband from the CS-41S backup
- Icom IC-41S (#w-20261217-0527, fix_committed, normal): Enable IC-41S write (CS-41S write capture analysed)
- Kenwood TK-350 (#w-20261127-75b5, fix_committed, normal): Add channels to empty slots (ch121+, 15-channel radio ch16)
- Kenwood TK-350 (#w-20261127-dc5d, fix_committed, normal): DQT (DCS) tone read/write
- Kenwood TK-359 (#w-20261217-8241, fix_committed, normal): TK-359: rename channels, TX off, add and delete channels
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
- NewChirp Linux arm64 (Raspberry Pi) (#w-20261209-5c8c, open, low): Linux arm64 build for Raspberry Pi OS (Trixie)
- NewChirp Web Programmer and desktop (#w-20261204-8025, fix_committed, normal): Expert mode: skip write confirmations, with a visible indicator
- NewChirp Website (#w-20261217-dad3, open, normal): Public change log / release notes page
- Pxton PX-999S (#w-20261201-7003, experimental, normal): Pxton PX-999S reads as Baofeng BF-T20FRS (P3107 F7 00 00); list as alias once a write is confirmed
- Quansheng UV-K10 Pro (#w-20261217-1158, fix_committed, normal): Import/export Quansheng CPS .dat backups
- Quansheng UV-K5 (F4HWN 4.x) (#w-20261201-726a, fix_committed, normal): F4HWN v4.3 on UV-K5 is read-only (no profile); egzumer profile refuses it
- Radtel RT-950 (#w-20261217-8b67, fix_committed, normal): Enable writes on the stock-firmware RT-950 after a validated write/read-back sequence
- Retevis MA1 model A9305B (#w-20261217-1d9d, open, normal): Edit scan-list membership (ScanList1..n)
- Retevis RA89R (#w-20261211-3c14, pending_validation, normal): RA89R not in the model list
- Wouxun KG-UV9PX (#w-20261128-a7f2, awaiting_user, normal): Import CSV with columns Name, RX Freq., TX Freq., Offset, Shift Dir., Op. Mode, Tone Mode, CTCSS
- Yaesu FT-70D (#w-20261123-2df0, fix_committed, normal): Offer to shorten names longer than the radio allows
- Yaesu FTM-7250D (#w-20261217-9fe8, open, normal): FM-broadcast station names and frequencies

### New radios

- Abbree AR8118 (#w-20261126-044a, fix_committed, normal): Support request: Abbree AR8118
- Ailunce HD2 (#w-20261201-d219, fix_committed, normal): Ailunce HD2 stock-firmware driver from contributor's MIT open-source CPS
- AnyTone AT-D168UV (#w-20261205-b3b9, fix_committed, normal): Support the AT-D168UV (read-only first)
- AnyTone AT-D878UVII Plus (#w-20261123-2772, experimental, normal): Support the AT-D878UVII Plus (read-only first)
- Baofeng K67 Pro (#68, experimental, high): CPS-derived read-only driver and Web Programmer profile
- Baofeng UV-32 (WaveX firmware) (#w-20261217-1743, fix_committed, normal): Baofeng UV-32 (WaveX firmware)
- Hiroyasu CQ7373 (#w-20261217-92f0, open, normal): Hiroyasu CQ7373 support (possible USB HID/mass-storage protocol)
- Hiroyasu IC-980Pro (#w-20261217-5d38, fix_committed, normal): Hiroyasu IC-980Pro (uses the Abbree AR-8118 software)
- Icom IC-F60V (#w-20261119-dada, awaiting_user, normal): IC-F60V commercial VHF handheld support
- Icom ID-5200 (#w-20261217-1ae2, fix_committed, normal): Icom ID-5200 support (owner sent .icf clone file)
- Kenwood TK-3101 (#w-20261126-565d, awaiting_user, normal): Support the Kenwood TK-3101
- Moonraker Metis (#w-20261203-e693, fix_committed, normal): Moonraker Metis support (forum request, Linux user; QYT KT5500 CPS)
- Quansheng UV-K10 Pro (#w-20261202-d1b5, fix_committed, normal): UV-K10 Pro support request; owner sent CPS 0.57, .dat backup and CSV export
- Quansheng UV-K5 V1 (Robzyl RO-KO 512K) (#w-20261123-211e, experimental, normal): Read-only profile for Robzyl RO-KO firmware on a 512K-EEPROM UV-K5 V1
- QYT KT-780 Plus (#w-20261202-fece, awaiting_user, normal): New driver for QYT KT-780 Plus (VHF 256ch / UHF 200ch)
- Radtel RT-950 Pro (#w-20261124-4400, experimental, low): Ferrite firmware (FerriteFW 0.9.x) support
- Retevis NR40 (#w-20261217-d31c, fix_committed, normal): Retevis NR40 support (owner sent codeplug and CPS link)
- Retevis RT97L GMRS (#99, fix_committed, high): RT97L GMRS needs its own programming protocol
- TIDRADIO TD-H3 Plus (#w-20261128-0ea3, awaiting_user, normal): Support request: TIDRADIO TD-H3 Plus
- Trivox Trivox (RT-950 Pro rebrand) (#w-20261217-c552, open, normal): List the Trivox as an RT-950 Pro alias once a read is confirmed
- Wouxun KG-689 (#93, awaiting_user, normal): Legacy KG-689E programming support
- Yaesu FT-991 (#w-20261205-0adf, experimental, normal): FT-991 (non-A, CAT ID 0570) live CAT driver
