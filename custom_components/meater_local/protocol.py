"""Decoder for the MEATER probe's temperature characteristic.

Layout (8 bytes, little endian): tip (int16), ra (uint16), oa (uint16),
unknown (uint16). Tip: C = (raw + 8) / 16. Ambient is derived from the tip
raw value plus a term from ra and oa. The ambient formula is a hypothesis
until validated against captures (docs/captures.md).
"""

from __future__ import annotations

from dataclasses import dataclass

TIP_MIN_C = -20.0
TIP_MAX_C = 150.0
AMBIENT_MIN_C = -20.0
AMBIENT_MAX_C = 400.0


@dataclass(frozen=True)
class ProbeReading:
    tip_c: float
    ambient_c: float | None


def _to_celsius(raw: float) -> float:
    return (raw + 8) / 16


def parse_temperature(data: bytes) -> ProbeReading:
    if len(data) < 2:
        raise ValueError("temperature data too short")
    tip_raw = int.from_bytes(data[0:2], "little", signed=True)
    tip_c = _to_celsius(tip_raw)
    if not TIP_MIN_C <= tip_c <= TIP_MAX_C:
        raise ValueError(f"tip temperature out of range: {tip_c}")

    ambient_c: float | None = None
    if len(data) >= 6:
        ra = int.from_bytes(data[2:4], "little")
        oa = int.from_bytes(data[4:6], "little")
        ambient_raw = tip_raw + max(0.0, (ra - min(48, oa)) * 16 * 589 / 1487)
        candidate = _to_celsius(ambient_raw)
        if AMBIENT_MIN_C <= candidate <= AMBIENT_MAX_C:
            ambient_c = candidate
    return ProbeReading(tip_c=tip_c, ambient_c=ambient_c)
