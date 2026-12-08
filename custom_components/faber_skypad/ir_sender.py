"""Zentrale Sendefunktion für Faber Skypad: remote.* (Broadlink) oder infrared.*.

Home-Assistant-Module werden erst beim Senden importiert, damit die Integration
auch ohne Infrarot-Plattform (HA < 2026.4) läuft und die Umrechnung ohne HA
testbar bleibt.
"""
from __future__ import annotations

import base64
import binascii
import functools
import logging
from typing import Any, Optional, Sequence

from .const import (
    CMD_HOLD_SECS,
    IR_CARRIER_FREQUENCY,
    IR_RAW_TIMINGS,
    IR_REPEATS,
    IR_REPEAT_GAP_US,
    SENDER_DOMAIN_INFRARED,
    SENDER_DOMAIN_REMOTE,
)

_LOGGER = logging.getLogger(__name__)

# Broadlink: eine Einheit = 269/8192 ms
BROADLINK_UNIT_US = 269 / 8192 * 1000
BROADLINK_IR = 0x26

# Fehler-Keys für Config-/Options-Flow (siehe translations/*.json)
ERROR_INFRARED_UNAVAILABLE = "infrared_unavailable"
ERROR_NOT_AN_EMITTER = "not_an_emitter"


def sender_domain(entity_id: str) -> str:
    """Liefert die Domain der Sender-Entität (z. B. "remote" oder "infrared")."""
    return entity_id.split(".", 1)[0]


def broadlink_b64_to_raw(code: str) -> list[int]:
    """Rechnet einen Broadlink-IR-Code (Base64) in Rohzeiten um.

    Ergebnis in µs, positiv = Puls, negativ = Pause. Die Schluss-Pause
    (0x0d05, Trennung zwischen Wiederholungen) wird weggelassen, die Folge
    endet also immer mit einem Puls.
    """
    if code.startswith("b64:"):
        code = code[4:]
    try:
        data = base64.b64decode(code, validate=True)
    except (binascii.Error, ValueError) as err:
        raise ValueError(f"Ungültiger Base64-Code: {code!r}") from err
    if len(data) < 4 or data[0] != BROADLINK_IR:
        raise ValueError("Kein Broadlink-IR-Code (erwartet Typ 0x26)")

    length = int.from_bytes(data[2:4], "little")
    payload = data[4:4 + length]

    units: list[int] = []
    i = 0
    while i < len(payload):
        value = payload[i]
        i += 1
        if value == 0:
            # Lange Werte: 0x00 gefolgt von 2 Bytes Big-Endian
            if i + 2 > len(payload):
                break
            value = int.from_bytes(payload[i:i + 2], "big")
            i += 2
        units.append(value)

    timings = [
        round(unit * BROADLINK_UNIT_US) * (1 if index % 2 == 0 else -1)
        for index, unit in enumerate(units)
    ]
    # Schluss-Pause entfernen
    if timings and timings[-1] < 0:
        timings.pop()
    return timings


def build_repeated_timings(
    timings: Sequence[int], repeats: int = IR_REPEATS, gap_us: int = IR_REPEAT_GAP_US
) -> list[int]:
    """Wiederholt eine Zeitfolge, getrennt durch eine Pause (negativer Wert)."""
    if not timings:
        return []
    result = list(timings)
    for _ in range(max(repeats, 1) - 1):
        result.append(-abs(gap_us))
        result.extend(timings)
    return result


def raw_timings_for(command: str) -> list[int]:
    """Rohzeiten (einfach, ohne Wiederholung) für einen Befehl aus const.py."""
    key = command[4:] if command.startswith("b64:") else command
    if key in IR_RAW_TIMINGS:
        return list(IR_RAW_TIMINGS[key])
    # Unbekannter Code: direkt aus dem Broadlink-Format umrechnen
    return broadlink_b64_to_raw(key)


def _legacy_timing_class() -> Any:
    """Timing-Klasse von infrared-protocols 1.x (HA 2026.4), sonst None.

    infrared-protocols 1.x erwartet get_raw_timings() -> list[Timing(high_us, low_us)],
    ab 2.0 eine Liste von vorzeichenbehafteten µs-Werten.
    """
    try:
        from infrared_protocols import Timing  # pylint: disable=import-outside-toplevel
    except ImportError:
        return None
    return Timing


def to_timing_pairs(timings: Sequence[int], timing_cls: Any) -> list[Any]:
    """Wandelt Puls/Pause-Werte in Timing(high_us, low_us)-Paare um."""
    pairs = []
    for i in range(0, len(timings), 2):
        high = timings[i]
        low = -timings[i + 1] if i + 1 < len(timings) else 0
        pairs.append(timing_cls(high_us=high, low_us=low))
    return pairs


@functools.lru_cache(maxsize=None)
def _command_class(base_cls: type) -> type:
    """Erzeugt die eigene Befehlsklasse auf Basis von InfraredCommand."""

    class FaberInfraredCommand(base_cls):  # type: ignore[misc, valid-type]
        """IR-Befehl aus festen Rohzeiten (Wiederholungen bereits enthalten)."""

        def __init__(self, timings: Sequence[int], modulation: int) -> None:
            # repeat_count bleibt 0: Wiederholungen stecken schon in den Zeiten,
            # die HA-Sender (z. B. ESPHome) werten repeat_count nicht aus.
            super().__init__(modulation=modulation, repeat_count=0)
            self.timings = list(timings)

        def get_raw_timings(self):  # noqa: D401
            """Rohzeiten im Format der installierten infrared-protocols-Version."""
            timing_cls = _legacy_timing_class()
            if timing_cls is not None:
                return to_timing_pairs(self.timings, timing_cls)
            return list(self.timings)

        def __repr__(self) -> str:
            return f"FaberInfraredCommand(modulation={self.modulation}, timings={self.timings})"

    return FaberInfraredCommand


def build_infrared_command(base_cls: type, command: str) -> Any:
    """Baut den InfraredCommand für einen Befehl aus const.py (inkl. Wiederholungen)."""
    timings = build_repeated_timings(raw_timings_for(command))
    return _command_class(base_cls)(timings, IR_CARRIER_FREQUENCY)


def _import_infrared():
    """Importiert die HA-Infrarot-Plattform (None, wenn nicht vorhanden)."""
    try:
        from homeassistant.components import infrared  # pylint: disable=import-outside-toplevel
    except ImportError:
        return None
    return infrared


def validate_sender(hass, entity_id: str) -> Optional[str]:
    """Prüft die gewählte Sender-Entität, liefert einen Fehler-Key oder None.

    Für infrared.* muss es ein Sender (Emitter) sein; reine Empfänger werden
    abgelehnt. async_get_emitters() liefert ab HA 2026.5 nur Emitter.
    """
    if sender_domain(entity_id) != SENDER_DOMAIN_INFRARED:
        return None
    infrared = _import_infrared()
    if infrared is None or not hasattr(infrared, "async_get_emitters"):
        return ERROR_INFRARED_UNAVAILABLE
    if entity_id not in infrared.async_get_emitters(hass):
        return ERROR_NOT_AN_EMITTER
    return None


async def async_send_ir(
    hass,
    entity_id: str,
    command: str,
    *,
    context=None,
    blocking: bool = True,
) -> None:
    """Sendet einen Befehl (Broadlink-Code aus const.py) über die gewählte Entität.

    - remote.*   -> remote.send_command mit Base64-Code und hold_secs (wie bisher)
    - infrared.* -> infrared.async_send_command mit Rohzeiten, 38 kHz, 3x wiederholt
    """
    domain = sender_domain(entity_id)

    if domain == SENDER_DOMAIN_INFRARED:
        infrared = _import_infrared()
        if infrared is None:
            from homeassistant.exceptions import HomeAssistantError  # pylint: disable=import-outside-toplevel

            raise HomeAssistantError(
                f"Infrarot-Plattform nicht verfügbar, {entity_id} kann nicht senden (HA >= 2026.4 nötig)"
            )
        ir_command = build_infrared_command(infrared.InfraredCommand, command)
        _LOGGER.debug("Sende IR-Befehl über %s: %s", entity_id, ir_command)
        await infrared.async_send_command(hass, entity_id, ir_command, context=context)
        return

    if domain != SENDER_DOMAIN_REMOTE:
        _LOGGER.warning("Unbekannte Sender-Domain %s (%s), sende per remote.send_command", domain, entity_id)

    cmd_formatted = command if command.startswith("b64:") else f"b64:{command}"
    _LOGGER.debug("Sende Befehl an %s: %s (Hold: %ss)", entity_id, cmd_formatted, CMD_HOLD_SECS)
    await hass.services.async_call(
        "remote",
        "send_command",
        {
            "entity_id": entity_id,
            "command": [cmd_formatted],
            "hold_secs": CMD_HOLD_SECS,
        },
        blocking=blocking,
    )
