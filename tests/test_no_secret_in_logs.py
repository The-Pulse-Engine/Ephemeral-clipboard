"""Security requirement 12: never log or print payloads, keys or codes (#15).

Runs a full send and receive against the local relay with logging at DEBUG and
checks every captured record and every captured byte of stdout/stderr.
"""

import asyncio
import logging
from collections.abc import AsyncIterator

import pyperclip
import pytest
import pytest_asyncio

from eclip.client import receive_clipboard, send_clipboard
from eclip.relay import Relay, listen

SECRET = "correct horse battery staple"


@pytest_asyncio.fixture
async def local_relay() -> AsyncIterator[tuple[Relay, str]]:
    relay = Relay(ttl=30)
    async with listen(relay, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        yield relay, f"ws://127.0.0.1:{port}"


async def _wait_for_claim(relay: Relay) -> str:
    for _ in range(500):
        if relay.rooms:
            return next(iter(relay.rooms))
        await asyncio.sleep(0.01)
    raise AssertionError("sender did not claim a room")


def _captured_text(caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str]) -> str:
    out, err = capsys.readouterr()
    records = "\n".join(
        f"{record.name} {record.levelname} {record.getMessage()}" for record in caplog.records
    )
    return "\n".join((out, err, records))


@pytest.mark.asyncio
async def test_a_full_transfer_leaks_no_secret_key_or_code(
    local_relay: tuple[Relay, str],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    relay, url = local_relay
    copied: list[str] = []
    monkeypatch.setattr(pyperclip, "paste", lambda: SECRET)
    monkeypatch.setattr(pyperclip, "copy", copied.append)
    monkeypatch.setattr(
        "eclip.client.generate_code",
        lambda nameplate: f"{nameplate}-guitar-orbit",
    )

    caplog.set_level(logging.DEBUG)

    sender = asyncio.create_task(send_clipboard(url))
    nameplate = await _wait_for_claim(relay)
    code = f"{nameplate}-guitar-orbit"

    await asyncio.wait_for(receive_clipboard(code, url), timeout=10)
    await asyncio.wait_for(sender, timeout=10)

    assert copied == [SECRET]

    text = _captured_text(caplog, capsys)

    # The payload must never appear: not in stdout, stderr, or any log record.
    assert SECRET not in text
    # Nor any fragment long enough to reconstruct it.
    for start in range(0, len(SECRET) - 8):
        assert SECRET[start : start + 8] not in text, SECRET[start : start + 8]

    # The pairing code is shown to the user on purpose so it can be shared, but
    # it must not reach a log record. Requirement 12 says "never log or print
    # ... codes"; see the PR for that wording question.
    log_only = "\n".join(
        f"{record.name} {record.levelname} {record.getMessage()}" for record in caplog.records
    )
    assert code not in log_only


@pytest.mark.asyncio
async def test_the_code_is_printed_once_and_only_as_the_pairing_code(
    local_relay: tuple[Relay, str],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    relay, url = local_relay
    copy_calls: list[str] = []
    monkeypatch.setattr(pyperclip, "paste", lambda: "another secret")
    monkeypatch.setattr(pyperclip, "copy", copy_calls.append)
    monkeypatch.setattr(
        "eclip.client.generate_code",
        lambda nameplate: f"{nameplate}-guitar-orbit",
    )

    caplog.set_level(logging.DEBUG)

    sender = asyncio.create_task(send_clipboard(url))
    nameplate = await _wait_for_claim(relay)
    code = f"{nameplate}-guitar-orbit"
    await asyncio.wait_for(receive_clipboard(code, url), timeout=10)
    await asyncio.wait_for(sender, timeout=10)

    out, err = capsys.readouterr()
    assert code in out
    assert out.count(code) == 1
    assert f"Code: {code}" in out
    assert code not in err

    log_only = "\n".join(record.getMessage() for record in caplog.records)
    assert code not in log_only
