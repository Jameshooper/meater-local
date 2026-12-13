import pytest

from custom_components.meater_local.protocol import parse_temperature


def _pkt(tip: int, ra: int = 0, oa: int = 0, extra: int = 0) -> bytes:
    """8-byte temperature value: tip (int16 LE), ra, oa, unknown (uint16 LE)."""
    return (
        tip.to_bytes(2, "little", signed=True)
        + ra.to_bytes(2, "little")
        + oa.to_bytes(2, "little")
        + extra.to_bytes(2, "little")
    )


def test_tip_little_endian() -> None:
    # raw 376 -> (376 + 8) / 16 = 24.0 C
    assert parse_temperature(_pkt(376)).tip_c == 24.0


def test_tip_below_zero_is_signed() -> None:
    # raw -8 -> 0.0 C (ice water)
    assert parse_temperature(_pkt(-8)).tip_c == 0.0


def test_ambient_equals_tip_when_ra_not_above_oa() -> None:
    reading = parse_temperature(_pkt(376, ra=10, oa=48))
    assert reading.ambient_c == reading.tip_c


# PROVISIONAL: ambient formula is a hypothesis until validated against
# captures in docs/captures.md (Task 2).
def test_ambient_hotter_than_tip_provisional() -> None:
    reading = parse_temperature(_pkt(376, ra=148, oa=48))
    assert reading.ambient_c == pytest.approx(63.6, abs=0.1)


def test_short_data_raises() -> None:
    with pytest.raises(ValueError):
        parse_temperature(b"\x78")


def test_out_of_range_tip_raises() -> None:
    with pytest.raises(ValueError):
        parse_temperature(_pkt(30000))
