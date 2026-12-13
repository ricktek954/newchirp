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

"""KG-UV8D tone words as Wouxun's KG-UV8D Commander encodes them.

The pinned CHIRP driver uses DCS marker 0x2800, inverted flag 0x8000 and
0xFFFF for no tone. Wouxun's KG-UV8D Commander B2.1.03 (tone parser at
0x0041FF20, formatter at 0x00420060) writes instead:

- no tone: 0x0000
- CTCSS: 0x8000 | round(Hz * 10)
- DCS normal: 0x4000 | octal code
- DCS inverted: 0x6000 | octal code

and reads any word without bit 15 as DCS, octal code in the low ten bits,
inverted when the high byte is 0x50 or more. Radios programmed with the
Wouxun software therefore store 0x4xxx DCS words, which the stock decoder
read as CTCSS ("1649.4 is not a valid value for rtone").

NewChirp decodes and encodes the CPS's way. 0x28xx words that CHIRP wrote
still decode as normal DCS, as the CPS reads them. A word that decodes to a
tone or code CHIRP cannot represent is shown as no tone on that side, and
the stored word is kept. Editing a channel without changing its tones keeps
both stored words exactly.
"""

import logging

from chirp import chirp_common
from chirp.drivers import kguv8d
from chirp.kenwood_tone import KenwoodToneModel


LOG = logging.getLogger(__name__)

_NO_TONE = 0x0000
_ERASED = 0xFFFF
_CTCSS_FLAG = 0x8000
_DCS_NORMAL = 0x4000
_DCS_INVERTED = 0x6000
_INVERTED_HIGH_BYTE = 0x50
_DCS_CODE_MASK = 0x03FF
_ORIGINAL_INIT = kguv8d.KGUV8DRadio.__init__
_ORIGINAL_GET_MEMORY = kguv8d.KGUV8DRadio.get_memory
_ORIGINAL_SET_MEMORY = kguv8d.KGUV8DRadio.set_memory
_TONE_FIELDS = (
    "tmode",
    "rtone",
    "ctone",
    "dtcs",
    "rx_dtcs",
    "cross_mode",
    "dtcs_polarity",
)


def decode_tone_word(value):
    """Return (code, polarity) for a stored word, as the Wouxun CPS reads it.

    (None, None) is no tone; polarity None means CTCSS.
    """
    value = int(value)
    if value in (_NO_TONE, _ERASED):
        return None, None
    if value & _CTCSS_FLAG:
        return (value & 0x7FFF) / 10.0, None
    code = int("%o" % (value & _DCS_CODE_MASK))
    polarity = "R" if (value >> 8) >= _INVERTED_HIGH_BYTE else "N"
    return code, polarity


def encode_tone_word(code, polarity):
    """Return the stored word the Wouxun CPS writes for a tone."""
    if code is None:
        return _NO_TONE
    if polarity is not None:
        base = _DCS_INVERTED if polarity == "R" else _DCS_NORMAL
        return base | int("%i" % code, 8)
    return _CTCSS_FLAG | int(round(code * 10))


class WouxunCPSToneModel(KenwoodToneModel):
    """Kenwood-style tone model with the KG-UV8D CPS word layout."""

    def __init__(self):
        super().__init__(dcs_base=_DCS_NORMAL, pol_mask=0x2000,
                         tone_init=_NO_TONE)

    def _get_tone_val(self, tone_val):
        return decode_tone_word(tone_val)

    def _set_tone_val(self, code, pol):
        return encode_tone_word(code, pol)


def _representable(value):
    code, polarity = decode_tone_word(value)
    if code is None:
        return True
    if polarity is None:
        return code in chirp_common.TONES
    return code in chirp_common.ALL_DTCS_CODES


def _invalid_dcs_word(value):
    """True for a stored word CHIRP cannot show (kept name for callers)."""
    return not _representable(value)


def _invalid_tone_words(raw_memory):
    invalid = {}
    for field in ("txtone", "rxtone"):
        value = int(getattr(raw_memory, field))
        if not _representable(value):
            invalid[field] = value
            getattr(raw_memory, field).set_value(_NO_TONE)
    return invalid


def _restore_tone_words(raw_memory, invalid):
    for field, value in invalid.items():
        getattr(raw_memory, field).set_value(value)


def _init(self, *args, **kwargs):
    _ORIGINAL_INIT(self, *args, **kwargs)
    self.tone_model = WouxunCPSToneModel()


_init.newchirp_kg_uv8d_reserved_dcs = True


def _get_memory(self, number):
    raw_memory = self._memobj.memory[number]
    invalid = _invalid_tone_words(raw_memory)
    try:
        return _ORIGINAL_GET_MEMORY(self, number)
    finally:
        _restore_tone_words(raw_memory, invalid)


_get_memory.newchirp_kg_uv8d_reserved_dcs = True


def _tone_state(memory):
    return tuple(getattr(memory, field, None) for field in _TONE_FIELDS)


def _set_memory(self, memory):
    raw_memory = self._memobj.memory[memory.number]
    stored = {}
    baseline_state = None
    if not memory.empty:
        stored = {field: int(getattr(raw_memory, field))
                  for field in ("txtone", "rxtone")}
        baseline_state = _tone_state(_get_memory(self, memory.number))

    _ORIGINAL_SET_MEMORY(self, memory)

    if (
        not memory.empty
        and baseline_state is not None
        and _tone_state(memory) == baseline_state
    ):
        # Tones unchanged: keep the radio's own words, whatever their form.
        _restore_tone_words(raw_memory, stored)


_set_memory.newchirp_kg_uv8d_reserved_dcs = True


for _name, _patch in (("__init__", _init), ("get_memory", _get_memory),
                      ("set_memory", _set_memory)):
    if not getattr(getattr(kguv8d.KGUV8DRadio, _name),
                   "newchirp_kg_uv8d_reserved_dcs", False):
        setattr(kguv8d.KGUV8DRadio, _name, _patch)
