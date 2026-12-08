"""Tests für die Broadlink-Umrechnung und die Sendeauswahl (remote vs. infrared).

Laufen ohne Home-Assistant-Installation: ir_sender.py importiert HA erst beim
Senden, die Infrarot-Plattform wird hier per Stub-Modul ersetzt.

Ausführen:  python -m unittest discover -s tests   (oder: pytest tests)
"""
import abc
import importlib
import sys
import types
import unittest
from dataclasses import dataclass
from pathlib import Path
from unittest import mock

# Komponentenordner als Paket "faber_skypad" laden, ohne __init__.py auszuführen
# (die importiert Home Assistant).
_COMPONENT_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "faber_skypad"
_pkg = types.ModuleType("faber_skypad")
_pkg.__path__ = [str(_COMPONENT_DIR)]
sys.modules.setdefault("faber_skypad", _pkg)

const = importlib.import_module("faber_skypad.const")
ir_sender = importlib.import_module("faber_skypad.ir_sender")

# Erwartete Rohzeiten (Vorgabe, µs)
EXPECTED = {
    "ein_aus": (const.CMD_TURN_ON_OFF, [788, -788, 755, -1478, 1543, -755, 788, -755, 722, -1510, 1543, -2200, 788, -1445, 788, -755, 1543]),
    "staerker": (const.CMD_INCREASE, [821, -755, 2331, -755, 755, -755, 755, -788, 2299, -755, 788, -2200, 2331, -1478, 1576]),
    "schwaecher": (const.CMD_DECREASE, [788, -1478, 1576, -722, 755, -755, 788, -1478, 1543, -755, 755, -2955, 1543, -1478, 1543]),
    "boost": (const.CMD_BOOST, [788, -788, 1543, -1478, 755, -755, 788, -722, 1543, -1510, 755, -2200, 1576, -2200, 1543]),
    "licht": (const.CMD_LIGHT, [821, -755, 755, -722, 1576, -1478, 788, -722, 755, -755, 1576, -2922, 788, -722, 755, -755, 2364]),
}


class _Command(abc.ABC):
    """Nachbau von infrared_protocols.commands.Command."""

    def __init__(self, *, modulation, repeat_count=0):
        self.modulation = modulation
        self.repeat_count = repeat_count

    @abc.abstractmethod
    def get_raw_timings(self):
        """Rohzeiten."""


@dataclass(frozen=True)
class _Timing:
    """Nachbau von infrared_protocols.Timing (Version 1.x)."""

    high_us: int
    low_us: int


def _infrared_stub(emitters=("infrared.og_kuche_ir_ir_sender",)):
    """Stub für homeassistant.components.infrared."""
    stub = types.ModuleType("homeassistant.components.infrared")
    stub.InfraredCommand = _Command
    stub.async_send_command = mock.AsyncMock()
    stub.async_get_emitters = mock.Mock(return_value=list(emitters))
    return stub


class BroadlinkConversionTest(unittest.TestCase):
    def test_codes_match_expected_timings(self):
        for name, (code, expected) in EXPECTED.items():
            with self.subTest(name):
                self.assertEqual(ir_sender.broadlink_b64_to_raw(code), expected)

    def test_constants_match_conversion(self):
        for code, timings in const.IR_RAW_TIMINGS.items():
            self.assertEqual(list(timings), ir_sender.broadlink_b64_to_raw(code))

    def test_b64_prefix_accepted(self):
        code, expected = EXPECTED["licht"]
        self.assertEqual(ir_sender.broadlink_b64_to_raw("b64:" + code), expected)

    def test_invalid_code_rejected(self):
        with self.assertRaises(ValueError):
            ir_sender.broadlink_b64_to_raw("kein base64!")
        with self.assertRaises(ValueError):
            ir_sender.broadlink_b64_to_raw("sgAEAAEC")  # RF-Code (0xb2), kein IR

    def test_repeated_timings(self):
        base = [100, -200, 300]
        self.assertEqual(
            ir_sender.build_repeated_timings(base, 3, 110000),
            [100, -200, 300, -110000, 100, -200, 300, -110000, 100, -200, 300],
        )
        self.assertEqual(ir_sender.build_repeated_timings(base, 1, 110000), base)
        self.assertEqual(ir_sender.build_repeated_timings([], 3, 110000), [])

    def test_timing_pairs_for_legacy_library(self):
        pairs = ir_sender.to_timing_pairs([100, -200, 300], _Timing)
        self.assertEqual(pairs, [_Timing(100, 200), _Timing(300, 0)])


class SendSelectionTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.hass = mock.Mock()
        self.hass.services.async_call = mock.AsyncMock()

    async def test_remote_uses_send_command_unchanged(self):
        await ir_sender.async_send_ir(self.hass, "remote.broadlink", const.CMD_LIGHT)
        self.hass.services.async_call.assert_awaited_once_with(
            "remote",
            "send_command",
            {
                "entity_id": "remote.broadlink",
                "command": [f"b64:{const.CMD_LIGHT}"],
                "hold_secs": const.CMD_HOLD_SECS,
            },
            blocking=True,
        )

    async def test_remote_non_blocking(self):
        await ir_sender.async_send_ir(self.hass, "remote.broadlink", const.CMD_BOOST, blocking=False)
        self.assertFalse(self.hass.services.async_call.await_args.kwargs["blocking"])

    async def test_infrared_uses_infrared_api(self):
        stub = _infrared_stub()
        context = object()
        with mock.patch.object(ir_sender, "_import_infrared", return_value=stub), \
             mock.patch.object(ir_sender, "_legacy_timing_class", return_value=None):
            await ir_sender.async_send_ir(
                self.hass, "infrared.og_kuche_ir_ir_sender", const.CMD_TURN_ON_OFF, context=context
            )

        self.hass.services.async_call.assert_not_awaited()
        stub.async_send_command.assert_awaited_once()
        args, kwargs = stub.async_send_command.await_args
        self.assertIs(args[0], self.hass)
        self.assertEqual(args[1], "infrared.og_kuche_ir_ir_sender")
        self.assertIs(kwargs["context"], context)

        command = args[2]
        self.assertIsInstance(command, _Command)
        self.assertEqual(command.modulation, 38000)
        self.assertEqual(command.repeat_count, 0)
        single = EXPECTED["ein_aus"][1]
        gap = -const.IR_REPEAT_GAP_US
        with mock.patch.object(ir_sender, "_legacy_timing_class", return_value=None):
            self.assertEqual(command.get_raw_timings(), single + [gap] + single + [gap] + single)

    async def test_infrared_legacy_timing_format(self):
        stub = _infrared_stub()
        with mock.patch.object(ir_sender, "_import_infrared", return_value=stub):
            await ir_sender.async_send_ir(self.hass, "infrared.og_kuche_ir_ir_sender", const.CMD_LIGHT)
        command = stub.async_send_command.await_args.args[2]
        with mock.patch.object(ir_sender, "_legacy_timing_class", return_value=_Timing):
            pairs = command.get_raw_timings()
        single = EXPECTED["licht"][1]
        self.assertEqual(pairs[0], _Timing(single[0], -single[1]))
        # Ende der ersten Sendung: letzter Puls + Wiederholungspause
        self.assertEqual(pairs[len(single) // 2], _Timing(single[-1], const.IR_REPEAT_GAP_US))
        self.assertEqual(pairs[-1], _Timing(single[-1], 0))
        self.assertEqual(len(pairs), 3 * (len(single) + 1) // 2)

    async def test_infrared_missing_platform_raises(self):
        exceptions = types.ModuleType("homeassistant.exceptions")
        exceptions.HomeAssistantError = type("HomeAssistantError", (Exception,), {})
        ha = types.ModuleType("homeassistant")
        ha.exceptions = exceptions
        with mock.patch.object(ir_sender, "_import_infrared", return_value=None), \
             mock.patch.dict(sys.modules, {"homeassistant": ha, "homeassistant.exceptions": exceptions}):
            with self.assertRaises(exceptions.HomeAssistantError):
                await ir_sender.async_send_ir(self.hass, "infrared.x", const.CMD_LIGHT)
        self.hass.services.async_call.assert_not_awaited()


class ValidateSenderTest(unittest.TestCase):
    def test_remote_always_valid(self):
        with mock.patch.object(ir_sender, "_import_infrared", return_value=None):
            self.assertIsNone(ir_sender.validate_sender(mock.Mock(), "remote.broadlink"))

    def test_infrared_emitter_valid(self):
        with mock.patch.object(ir_sender, "_import_infrared", return_value=_infrared_stub()):
            self.assertIsNone(ir_sender.validate_sender(mock.Mock(), "infrared.og_kuche_ir_ir_sender"))

    def test_infrared_receiver_rejected(self):
        with mock.patch.object(ir_sender, "_import_infrared", return_value=_infrared_stub()):
            self.assertEqual(
                ir_sender.validate_sender(mock.Mock(), "infrared.og_kuche_ir_ir_receiver"),
                ir_sender.ERROR_NOT_AN_EMITTER,
            )

    def test_infrared_platform_missing(self):
        with mock.patch.object(ir_sender, "_import_infrared", return_value=None):
            self.assertEqual(
                ir_sender.validate_sender(mock.Mock(), "infrared.og_kuche_ir_ir_sender"),
                ir_sender.ERROR_INFRARED_UNAVAILABLE,
            )


if __name__ == "__main__":
    unittest.main()
