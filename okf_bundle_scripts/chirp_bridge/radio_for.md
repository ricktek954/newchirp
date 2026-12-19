---
okf_version: "0.2"
type: Function
title: radio_for
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-19T08:53:26Z"
concept_id: chirp_bridge/radio_for
language: python
---

# radio_for

## Signature

```python
def radio_for(directory, model, port, progress_range = (0.0, 1.0), image = None, detect_serial = True, channel_zone = None)
```

## Parameters

| Name | Type | Default |
|------|------|---------|
| `directory` | `—` | `—` |

| `model` | `—` | `—` |

| `port` | `—` | `—` |

| `progress_range` | `—` | `(0.0, 1.0)` |

| `image` | `—` | `None` |

| `detect_serial` | `—` | `True` |

| `channel_zone` | `—` | `None` |

## Source
Lines 3040–3117 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [get_radio_class](/chirp_bridge/get_radio_class.md) |
| calls | [set_radio_class](/chirp_bridge/set_radio_class.md) |
| calls | [ScsiPassthrough](/newchirp_mass_storage/ScsiPassthrough.md) |
| calls | [DfuTransport](/newchirp_usb_dfu/DfuTransport.md) |
| calls | [status_progress](/chirp_bridge/status_progress.md) |
| calls | [close](/chirp_bridge/close.md) |
| calls | [HidTransport](/newchirp_usb_hid/HidTransport.md) |
| calls | [TracedSerial](/chirp_bridge/TracedSerial.md) |
| calls | [headless_live_adapter](/chirp_bridge/headless_live_adapter.md) |
| calls | [live_channel_context](/chirp_bridge/live_channel_context.md) |
| calls | [open_serial](/chirp_bridge/open_serial.md) |
| calls | [reset_input_buffer](/newchirp_usb_hid/reset_input_buffer.md) |
| called_by | [main](/chirp_bridge/main.md) |
