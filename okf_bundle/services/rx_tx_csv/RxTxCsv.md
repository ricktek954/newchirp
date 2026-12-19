---
okf_version: "0.2"
type: Class
title: RxTxCsv
description: Channel CSVs that list receive and transmit frequencies in separate
resource: services/rx_tx_csv.dart
tags:
  - "lang:dart"
  - "type:Class"
  - "module:services"
  - "domain:rx_tx_csv.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-16T13:42:20Z"
concept_id: services/rx_tx_csv/RxTxCsv
language: dart
---

# RxTxCsv

Channel CSVs that list receive and transmit frequencies in separate

## Signature

```dart
class RxTxCsv
```

## Docstring

Channel CSVs that list receive and transmit frequencies in separate
columns instead of CHIRP's Frequency/Duplex/Offset, as vendor CPS exports,
spreadsheets and repeater lists do. For example:

Channel Name,RX Frequency,TX Frequency,Mode,Bandwidth,RX Tone,TX Tone
No.,Channel Name,Channel Type,RX Frequency[MHz],TX Frequency[MHz],...
Frequency Output,Frequency Input,FCC Callsign,Agency/Category,
Description,Alpha Tag,PL Output Tone,PL Input Tone,Mode,...
(RadioReference.com's frequency download)

Headers match case-insensitively, ignoring spaces, punctuation and units
in brackets. Duplex, offset and CHIRP's tone mode are worked out from the
two frequencies and the two tones.

## Methods

- `decode`
- `find`
- `cell`
- `_key`
- `parseFrequency`
- `_applyTransmit`
- `parseTone`
- `_applyTones`
- `_mode`
- `_digitalOnly`
- `_isNarrow`
- `_power`

## Source
Lines 16–377 in `services/rx_tx_csv.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [rx_tx_csv](/services/rx_tx_csv.md) |
