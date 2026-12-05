"""Compatibility fixes for the Yaesu FT-817/FT-857 clone drivers.

These radios store AM and SSB tuning steps in bitfields that can represent
values beyond CHIRP's shorter lookup tables. Some live clone images contain
reserved values, which make CHIRP abort the entire download with an
``IndexError``. Pad the tables to the bitfield width so every value remains
readable and maps to a valid step.
"""

from chirp import errors as _errors
from chirp.drivers import ft817, ft857


_DEFAULT_STEP = 5.0


def _complete_steps(steps, width):
    size = 1 << width
    if len(steps) >= size:
        return list(steps)
    return list(steps) + [_DEFAULT_STEP] * (size - len(steps))


for _radio in (ft817.FT817Radio, ft857.FT857Radio):
    _radio.STEPSAM = _complete_steps(_radio.STEPSAM, 3)
    _radio.STEPSSSB = _complete_steps(_radio.STEPSSSB, 2)


# A US-model read of a non-US radio gets every block of the shorter
# international image and then silence where the US-only 60 m block would
# be. Stock CHIRP explains a short last block but reports this silence as
# "No response from radio", which sent an FT-897 owner back to the CLONE
# steps (mailbox UID 1268: 51 blocks read, then no 53rd).
from chirp import errors as _errors

_stock_read = ft817.FT817Radio._read


def _read(self, block, blocknum, lastblock):
    try:
        return _stock_read(self, block, blocknum, lastblock)
    except _errors.RadioNoResponse:
        if lastblock and getattr(self, "_US_model", False):
            other = self.MODEL.replace(" (US)", "").replace("US", "").strip()
            raise _errors.RadioError(
                "The radio sent a complete non-US memory image and stopped "
                "before the extra 60 m block that US models send. Select "
                "the %s %s model without \"US\" and read again." % (
                    self.VENDOR, other or self.MODEL)
            ) from None
        raise


ft817.FT817Radio._read = _read
