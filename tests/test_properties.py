"""Property-based checks: the round trip and the parser under random input.

Hand-written cases cover the shapes someone thought of; these look for the ones
nobody did. Hypothesis shrinks any failing input to a small example and
prints it in the failure message.
"""

import json

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from eclip.crypto import DecryptionError, decrypt, encrypt
from eclip.protocol import MAX_MESSAGE, VERSION, Error, parse

MAX_PAYLOAD = 64 * 1024

# `max_size` keeps generation bounded without narrowing what the test accepts:
# the issue asks for payloads up to 64 KB, and hypothesis would otherwise spend
# its time on multi-megabyte buffers that the relay refuses anyway.
payloads = st.binary(min_size=0, max_size=MAX_PAYLOAD)


@given(payloads)
@settings(max_examples=200, deadline=None, suppress_health_check=[HealthCheck.too_slow])
def test_round_trip_returns_the_exact_payload(payload: bytes) -> None:
    key = bytes(32)
    nameplate = "123"
    assert decrypt(key, encrypt(key, payload, nameplate), nameplate) == payload


@given(payloads, st.integers(min_value=1, max_value=10**6).map(str))
@settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.too_slow])
def test_round_trip_is_bound_to_its_nameplate(payload: bytes, other: str) -> None:
    """A payload encrypted for one room must not decrypt for another.

    The nameplate domain is a positive decimal string (`_associated_data`
    rejects anything else), so the strategy generates from that domain rather
    than from arbitrary text - otherwise the property fails on the validator
    instead of on the binding it is meant to check.
    """
    key = bytes(32)
    envelope = encrypt(key, payload, "123")
    if other == "123":
        return
    with pytest.raises(DecryptionError):
        decrypt(key, envelope, other)


@given(st.binary())
@settings(max_examples=300, deadline=None)
def test_parse_never_raises(raw: bytes) -> None:
    """Arbitrary bytes must yield a message or an Error, never an exception."""
    result = parse(raw)
    assert isinstance(result, dict) or isinstance(result, Error)


@given(st.text())
@settings(max_examples=300, deadline=None)
def test_parse_never_raises_on_text(raw: str) -> None:
    result = parse(raw)
    assert isinstance(result, dict) or isinstance(result, Error)


@given(
    st.dictionaries(
        st.text(),
        st.recursive(
            st.none() | st.booleans() | st.integers() | st.text(),
            lambda children: st.lists(children) | st.dictionaries(st.text(), children),
        ),
        max_size=5,
    )
)
@settings(max_examples=200, deadline=None)
def test_parse_never_raises_on_json_shapes(document: dict[str, object]) -> None:
    """Well-formed JSON of the wrong shape must be rejected, not crash."""
    result = parse(json.dumps(document))
    assert isinstance(result, dict) or isinstance(result, Error)


@given(st.text(min_size=1, max_size=2000))
@settings(max_examples=200, deadline=None)
def test_parse_never_raises_on_malformed_json(raw: str) -> None:
    broken = raw[: len(raw) // 2] + "{" + raw[len(raw) // 2 :]
    result = parse(broken)
    assert isinstance(result, dict) or isinstance(result, Error)


def test_a_valid_claim_round_trips_through_the_parser() -> None:
    """The counterweight: the properties above must not be satisfied by a
    parser that rejects everything."""
    message = parse(json.dumps({"action": "claim", "version": VERSION, "nameplate": None}))
    assert isinstance(message, dict)
    assert message["action"] == "claim"


# 28 bytes of envelope: a 12-byte nonce and a 16-byte tag.
@pytest.mark.parametrize("size", [0, 1, 1024, MAX_MESSAGE - 28, MAX_MESSAGE])
def test_round_trip_at_the_size_boundaries(size: int) -> None:
    """Hypothesis rarely lands on the exact limit, so pin it by hand.

    `MAX_MESSAGE` is the frame budget including the envelope, which is why the
    near-limit case subtracts the nonce and tag, so the whole envelope fits in
    one frame.
    """
    key = bytes(32)
    payload = b"x" * size
    assert decrypt(key, encrypt(key, payload, "1"), "1") == payload
