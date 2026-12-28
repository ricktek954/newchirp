---
okf_version: "0.2"
type: Function
title: last_reply_was_ack_echo
description: True when a lone clone ACK (06) came straight back.
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-28T01:13:32Z"
concept_id: chirp_bridge/last_reply_was_ack_echo
language: python
---

# last_reply_was_ack_echo

True when a lone clone ACK (06) came straight back.

## Signature

```python
def last_reply_was_ack_echo(self)
```

## Docstring

True when a lone clone ACK (06) came straight back.

A radio does not answer an ACK with an ACK, so this is a one-wire
cable's echo. One-byte echoes are not labelled as such in general.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `self` | `—` | `—` |

## Source
Lines 414–424 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [RadioCommunicationTrace](/chirp_bridge/RadioCommunicationTrace.md) |
| calls | [_finish_pending](/chirp_bridge/finish_pending.md) |
| called_by | [bridge_error_message](/chirp_bridge/bridge_error_message.md) |
