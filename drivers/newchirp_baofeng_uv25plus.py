# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.

"""Baofeng UV-25 Plus (also sold as UV-25 Pro).

The UV-25 Plus is not CHIRP's UV-25. CHIRP's UV-25 opens with
``PROGRAMBFNORMALU``; a UV-25 Plus answered that with a single 00 byte and
the read stopped with "Unexpected response from radio" (2026-12-18,
Windows 1.0.96, mailbox UID 1564).

Baofeng's UV-25 Plus CPS (``Baofeng_UV_25_Plus_CPS_20250227.zip``,
SHA-256 ``1ec564a1...cb50fd``; ``BF-UVs CPS.exe`` SHA-256
``9bd0a5ea...56ed06a``) programs it as model ``UV25PRO`` in the same
program as the UV-21 Pro, UV-28 Pro, UV-29 Pro and UV-32 Pro:

- handshake ``PROGRAMCOLORPROU`` -> 06, ``F`` -> 16 band-limit bytes,
  ``M`` -> model text (``UV25PRO``), then the 25-byte encrypted ``SEND``
  -> 06, at 115200 baud (``Communication.HandShake``,
  ``FormProgress``);
- 64-byte ``W`` blocks at 0x0000-0x803F (1,000 channels, VFO A/B),
  0x9000, 0xA000-0xA2BF and 0xD000 (``Communication.Write``), the
  ranges of CHIRP's UV-17Pro GPS family;
- three power levels (``tblPwrLevel`` = 3) stored as 0 = High,
  1 = Low, 2 = Medium (``{0, 2, 1}`` remap to the H/M/L list), the
  order of CHIRP's UV-28Plus and UV-32;
- no Bluetooth setting, unlike CHIRP's UV-28Plus.

Baofeng's product page also tells CHIRP users to pick a UV-21 Pro, which
uses the same transport but only two power levels.
"""

from chirp import chirp_common, directory
from chirp.drivers import baofeng_uv17Pro


@directory.register
class UV25Plus(baofeng_uv17Pro.UV17ProGPS):
    """Baofeng UV-25 Plus / UV-25 Pro, from Baofeng's UV-25 Plus CPS."""

    VENDOR = "Baofeng"
    MODEL = "UV-25Plus"

    VALID_BANDS = baofeng_uv17Pro.UV21ProV2.VALID_BANDS
    MODES = baofeng_uv17Pro.UV21ProV2.MODES
    # CPS power byte order: 0 = High, 1 = Low, 2 = Medium.
    POWER_LEVELS = [chirp_common.PowerLevel("High", watts=10.00),
                    chirp_common.PowerLevel("Low", watts=2.00),
                    chirp_common.PowerLevel("Medium", watts=5.00)]
    _has_bt = False

    @classmethod
    def get_prompts(cls):
        prompts = super().get_prompts()
        prompts.experimental = (
            "The UV-25 Plus profile follows Baofeng's UV-25 Plus programming "
            "software and has not yet been confirmed on a radio. Read the "
            "radio and save the file as a backup before writing."
        )
        return prompts
