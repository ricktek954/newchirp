# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental, read-only AnyTone AT-D168UV driver.

The D168UV uses the AnyTone serial session shared with the D578UV and
D878UV (PROGRAM -> QX06, 02 -> "I" model[7] bands version 06, 16-byte R/W
frames, END) at 115200 8N1, through an STM32 USB virtual COM port
(2E3C:5740), and the D878UV conventional channel and zone map. Evidence:

- Official AnyTone package "D168UV V1.07 official release 250614"
  (BridgeCom; ZIP SHA-256
  a517795a49beead86dea25f16009343e1bf08c6c73ec0a1e59972b7fd9b3f7ef), CPS
  installer D168UV_Setup_1.07.exe (SHA-256
  68c2a58a6e3e738b993d431a8d99c4261b12fa47ec0b349ad9238885626fcef1),
  D168UV.exe (VB6, SHA-256
  184db500c2c77c82914fdafe3d19bc68a201a6a5ca8d4b0d98278376036ea8c5):
  holds the "D168UV" model string and, as code constants, the
  channel-bitmap (0x024C1500), zone-bitmap (0x024C1300) and zone-name
  (0x02540000) addresses, plus the D168-only 0x02504800 and 0x025C2000.
- QDMR commit fb9c96af53f646c0706fa360209b2e0e6cd79a08: anytone_interface.cc
  maps "D168UV" through AnytoneSTM32Interface, whose session is the shared
  AnytoneInterface code; D168UVCodeplug inherits D878UVCodeplug's channel
  banks, channel bitmap and zones, adding only a DMR CRC bit (byte 34 bit 3),
  settings differences, fixed-location names and two unknown blocks.

Read-only until a physical read and a controlled write/read-back are
compared with the official CPS.
"""

import importlib
import importlib.util
import os
import sys

from chirp import chirp_common, directory, errors


def _sibling(name):
    """Load a NewChirp driver this one builds on.

    The bridge imports driver files in name order, so this file runs before
    the D578 and D878 drivers it subclasses. Load them under the bridge's
    own module names; the bridge then sees them loaded and skips them.
    """
    full_name = "newchirp.drivers.%s" % name
    if full_name in sys.modules:
        return sys.modules[full_name]
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        name + ".py")
    if os.path.exists(path):
        spec = importlib.util.spec_from_file_location(full_name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[full_name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(full_name, None)
            raise
        return module
    return importlib.import_module("." + name, __package__)


_sibling("newchirp_anytone_d578uviii")
_BASE = _sibling("newchirp_anytone_d878uvii")


# The user manual names four levels ("super high, high, middle and low");
# the official CPS v1.07 labels the top one "Turbo", as the owner's channel
# export shows (2026-12-16, mailbox UID 1491), and so does NewChirp's
# D578/D878 family. Neither gives wattages, so none are claimed here.
D168_POWER_LEVELS = [
    chirp_common.PowerLevel("Low"),
    chirp_common.PowerLevel("Mid"),
    chirp_common.PowerLevel("High"),
    chirp_common.PowerLevel("Turbo"),
]


@directory.register
class AnyToneD168UVRadio(_BASE.AnyToneD878UVIIPlusRadio):
    """AnyTone AT-D168UV dual-band DMR handheld (read-only)."""

    MODEL = "AT-D168UV"
    _model = "D168UV"
    _model_ids = ("D168UV",)
    _family = "D168UV"
    NEWCHIRP_WRITE_DISABLED = True

    @classmethod
    def get_prompts(cls):
        prompts = super().get_prompts()
        prompts.experimental = (
            "The AnyTone AT-D168UV driver is experimental and read-only. "
            "It reads conventional channels and zones over the AnyTone "
            "serial protocol, matched against the official D168UV CPS 1.07 "
            "and QDMR. Writing is disabled until a read and a write/read-"
            "back have been checked on a real radio; keep using the AnyTone "
            "CPS to program it."
        )
        prompts.pre_download = (
            "1. Connect the radio's USB-C programming cable and turn the "
            "radio on.\n"
            "2. Close the AnyTone CPS if it is open.\n"
            "3. Start the read and leave the radio on until it finishes."
        )
        prompts.pre_upload = "Writing to the AT-D168UV is not enabled yet."
        return prompts

    def get_features(self):
        rf = super().get_features()
        rf.valid_power_levels = list(D168_POWER_LEVELS)
        return rf

    def get_memory(self, number):
        memory = super().get_memory(number)
        if not memory.empty:
            level = _BASE._BASE._bit(self._channel_record(number)[8], 2, 2)
            memory.power = D168_POWER_LEVELS[min(level, 3)]
        return memory

    def sync_out(self):
        raise errors.RadioError(
            "Writing to the AnyTone AT-D168UV is not enabled yet; nothing "
            "was sent to the radio."
        )
