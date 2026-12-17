"""TD-H3 compatibility fixes backed by the official TIDRADIO CPS."""

import logging

from chirp import chirp_common, directory, errors
from chirp.drivers import tdh8


LOG = logging.getLogger(__name__)
_IDENT_ATTEMPTS = 5


def _sanitize_brightness(radio):
    """Keep 0xFF from becoming an invalid list index in the settings UI."""
    settings = radio._memobj.settings
    if int(settings.brightness) not in range(5):
        # The UI reverses the stored levels. Zero is the brightest setting and
        # guarantees that an unset value does not leave the screen invisible.
        settings.brightness = 0


def _reset_input_if_supported(pipe):
    reset_input = getattr(pipe, "reset_input_buffer", None)
    if reset_input is not None:
        reset_input()


_TDH3_EXPERIMENTAL = (
    "NewChirp's TD-H3 profile repeats the identity probe like the TIDRADIO "
    "CPS and repairs an invalid stored brightness. These changes have not "
    "yet been confirmed with a full read and write on a physical radio. "
    "Keep an unedited read as a backup before writing."
)


def _tdh3_prompts(prompts):
    prompts.experimental = _TDH3_EXPERIMENTAL
    return prompts


def _valid_bcd(raw):
    return all((byte >> 4) <= 9 and (byte & 0x0F) <= 9 for byte in raw)


class _CorruptRecordTolerance:
    """Read a damaged channel record instead of failing the whole channel.

    A reporter's TD-H3 held one record with a byte missing after the RX
    frequency, so the TX frequency ended in FF and the TX tone decoded as
    476.5 Hz. CHIRP rejected the channel outright. The RX frequency is still
    good, so keep it, drop tones that no radio can use, and turn TX off when
    the stored TX frequency is not valid BCD, so a later write can never
    transmit on a garbage frequency.
    """

    def _decode_tone(self, val):
        mode, value, polarity = super()._decode_tone(val)
        if mode == "Tone" and value not in chirp_common.TONES:
            LOG.warning("Ignoring invalid stored CTCSS value %r", val)
            return "", None, None
        if mode == "DTCS" and value not in chirp_common.ALL_DTCS_CODES:
            LOG.warning("Ignoring invalid stored DCS value %r", val)
            return "", None, None
        return mode, value, polarity

    def get_memory(self, number):
        mem = super().get_memory(number)
        if mem.empty:
            return mem
        raw_tx = self._get_mem(number).txfreq.get_raw()
        if raw_tx != b"\xff\xff\xff\xff" and not _valid_bcd(raw_tx):
            LOG.warning("Channel %s has an invalid stored TX frequency %s; "
                        "showing it with TX off", number, raw_tx.hex())
            mem.duplex = "off"
            mem.offset = 0
        return mem


@directory.register
class TDH3(_CorruptRecordTolerance, tdh8.TDH3):
    @classmethod
    def get_prompts(cls):
        return _tdh3_prompts(super().get_prompts())

    @classmethod
    def detect_from_serial(cls, pipe):
        # The TIDRADIO CPS sends the same probe up to five times before it
        # reports a connection failure. CHIRP previously sent it only once.
        _reset_input_if_supported(pipe)
        for attempt in range(_IDENT_ATTEMPTS):
            try:
                ident = tdh8._do_ident(pipe, tdh8.TD_H3)
                break
            except errors.RadioNoResponse:
                if attempt + 1 == _IDENT_ATTEMPTS:
                    raise

        for radio_class in (TDH3, TDH3_HAM, TDH3_GMRS):
            if radio_class.ident_mode == ident:
                return radio_class
        raise errors.RadioError("Unsupported model")

    def get_settings(self):
        _sanitize_brightness(self)
        return super().get_settings()


@directory.register
class TDH3_HAM(_CorruptRecordTolerance, tdh8.TDH3_HAM):
    @classmethod
    def get_prompts(cls):
        return _tdh3_prompts(super().get_prompts())

    @classmethod
    def detect_from_serial(cls, pipe):
        return TDH3.detect_from_serial(pipe)

    def get_settings(self):
        _sanitize_brightness(self)
        return super().get_settings()


@directory.register
class TDH3_GMRS(_CorruptRecordTolerance, tdh8.TDH3_GMRS):
    @classmethod
    def get_prompts(cls):
        return _tdh3_prompts(super().get_prompts())

    @classmethod
    def detect_from_serial(cls, pipe):
        return TDH3.detect_from_serial(pipe)

    def get_settings(self):
        _sanitize_brightness(self)
        return super().get_settings()


# Ensure family detection resolves NewChirp's registered classes rather than
# the upstream TD-H3 variants inherited through tdh8. The reporter's radio
# identifies as the generic P31183 variant even when a TIDRADIO HAM or GMRS
# catalog entry was selected.
TDH3.DETECTED_MODELS_TDH3 = [TDH3, TDH3_HAM, TDH3_GMRS]
