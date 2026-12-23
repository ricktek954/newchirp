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

"""Baofeng AR-152 Pro (also sold under the Abbree name).

The AR-152 Pro is not the original AR-152, which CHIRP reads as a UV-5R.
An AR-152 Pro gave no reply to any UV-5R handshake (mailbox UID 1364).
With CHIRP's ``Baofeng_UV-28Plus`` it answered ``PROGRAMCOLORPROU`` with
06 and ``F`` with 16 bytes, then sent only 5 bytes to ``M``. CHIRP waits
for 7, so the read stopped with "not the amount of data we want"
(2026-12-21, Windows 1.0.99, mailbox UIDs 1642 and 1643).

Baofeng's "BF-UVs Pro" CPS v1.4.7 (``Baofeng_UV-32_CPS_v1.4.7.zip``,
SHA-256 ``d2635bde...73fbb2``; ``BF-UVs CPS.exe`` SHA-256
``9bd0a5ea...56ed06a``, the same program as the UV-25 Plus CPS) lists
the radio as model ``AR152``:

- ``FormMain``: handshake ``PROGRAMCOLORPROU``, model text ``AR152``,
  three power levels (``tblPwrLevel`` = 3, the same as UV28PRO and
  UV25PRO);
- ``Communication.HandShake``: ``F`` -> 16 BCD band-limit bytes. ``M``
  reads whatever is waiting and compares the text with the model name,
  so the reply length depends on the model: 7 bytes for ``UV25PRO`` or
  ``UV32PRO``, 5 for ``AR152``. Then the 25-byte ``SEND`` -> 06;
- one read and write routine for all ten models, with no per-model
  branch: 64-byte blocks at 0x0000-0x803F, 0x9000, 0xA000-0xA2BF and
  0xD000, the ranges of CHIRP's UV-17Pro GPS family.

Read-only until an owner confirms a full read on the radio. Writing uses
the same code as the UV-25 Plus and can be enabled once the channels read
from the radio match its display.
"""

from chirp import chirp_common, directory, errors
from chirp.drivers import baofeng_uv17Pro

# CPS model text the radio sends in reply to M (FormMain.model[6]).
MODEL_TEXT = b"AR152"


class AbbreeAR152Pro(chirp_common.Alias):
    VENDOR = "Abbree"
    MODEL = "AR-152 Pro"


@directory.register
class AR152Pro(baofeng_uv17Pro.UV17ProGPS):
    """Baofeng AR-152 Pro, from Baofeng's BF-UVs Pro CPS (model AR152)."""

    VENDOR = "Baofeng"
    MODEL = "AR-152Pro"
    ALIASES = [AbbreeAR152Pro]
    # Read-only until a physical read is confirmed; the app explains this
    # before a write starts (see chirp_bridge model-info).
    NEWCHIRP_WRITE_DISABLED = True

    # Same F and SEND steps as the UV-17Pro GPS family; M answers with
    # the 5-byte model text "AR152" instead of 7 bytes.
    _magics = [
        baofeng_uv17Pro.UV17ProGPS._magics[0],
        (b"\x4d", len(MODEL_TEXT)),
        baofeng_uv17Pro.UV17ProGPS._magics[2],
    ]

    VALID_BANDS = baofeng_uv17Pro.UV21ProV2.VALID_BANDS
    MODES = baofeng_uv17Pro.UV21ProV2.MODES
    # CPS power byte order for three-level models: 0 = High, 1 = Low,
    # 2 = Medium. Wattage labels are nominal.
    POWER_LEVELS = [chirp_common.PowerLevel("High", watts=10.00),
                    chirp_common.PowerLevel("Low", watts=2.00),
                    chirp_common.PowerLevel("Medium", watts=5.00)]
    _has_bt = False

    @classmethod
    def get_prompts(cls):
        prompts = super().get_prompts()
        prompts.experimental = (
            "The AR-152 Pro profile follows Baofeng's BF-UVs Pro programming "
            "software (model AR152) and has not yet been confirmed on a "
            "radio. It reads only; writing is turned off until a read has "
            "been checked against the radio. Save the file as a backup."
        )
        return prompts

    def sync_out(self):
        raise errors.RadioError(
            "Writing to the AR-152 Pro is not enabled yet; nothing was sent "
            "to the radio. Reading works, and writing will be turned on once "
            "a read has been confirmed on a radio."
        )
