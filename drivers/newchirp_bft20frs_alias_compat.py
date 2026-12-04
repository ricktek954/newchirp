# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""List the Pxton PX-999S as an alias of the Baofeng BF-T20FRS.

The PX-999S answers PROGRAM with the BF-T20FRS fingerprint (P3107 F7 00 00)
and reads with CHIRP's ``radtel_t18.BFT20FRSRadio`` (mailbox UID 1155). Its
owner confirmed that settings written with that driver stay in the radio
(UIDs 1203, 1238). The bridge lists driver ALIASES in the model picker, so
owners can choose the PX-999S by name; it programs with the BF-T20FRS class.
The radio's R1-R8 GMRS repeater channels are not in the 22-channel driver.
"""

from chirp import chirp_common
from chirp.drivers import radtel_t18


class PxtonPX999S(chirp_common.Alias):
    VENDOR = "Pxton"
    MODEL = "PX-999S"


_aliases = list(getattr(radtel_t18.BFT20FRSRadio, "ALIASES", None) or [])
if not any(alias.MODEL == PxtonPX999S.MODEL for alias in _aliases):
    radtel_t18.BFT20FRSRadio.ALIASES = _aliases + [PxtonPX999S]
