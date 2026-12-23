import asyncio
import sys
from collections.abc import AsyncIterator, Coroutine
from io import BytesIO
from typing import Any, cast

import pytest
import pytest_asyncio
import websockets
from websockets.asyncio.client import ClientConnection
from websockets.asyncio.server import ServerConnection

from eclip import protocol
from eclip.client import (
    ClientError,
    _max_secret_bytes,
    _payload_message_size,
    _wait_for_receiver,
    receive_clipboard,
    send_clipboard,
)
from eclip.clipboard import ClipboardError
from eclip.crypto import encrypt
from eclip.relay import Relay, listen


@pytest_asyncio.fixture
async def local_relay() -> AsyncIterator[tuple[Relay, str]]:
    relay = Relay(ttl=30)
    async with listen(relay, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        yield relay, f"ws://127.0.0.1:{port}"


async def wait_for_claim(relay: Relay) -> str:
    for _ in range(500):
        if relay.rooms:
            return next(iter(relay.rooms))
        await asyncio.sleep(0.01)
    raise AssertionError("sender did not claim a room")


@pytest.mark.asyncio
async def test_send_and_receive_round_trip_through_local_relay(
    local_relay: tuple[Relay, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    relay, url = local_relay
    secret = "clipboard secret"
    copied: list[str] = []
    monkeypatch.setattr("eclip.client.clipboard.read_text", lambda: secret)
    monkeypatch.setattr("eclip.client.clipboard.write_text", copied.append)
    monkeypatch.setattr(
        "eclip.client.generate_code",
        lambda nameplate: f"{nameplate}-guitar-orbit",
    )

    sender = asyncio.create_task(send_clipboard(url))
    nameplate = await wait_for_claim(relay)
    await receive_clipboard(f"{nameplate}-guitar-orbit", url)
    await asyncio.wait_for(sender, timeout=10)

    assert copied == [secret]
    assert relay.rooms == {}
    output = capsys.readouterr()
    assert secret not in output.out + output.err


@pytest.mark.asyncio
async def test_receiver_wait_uses_the_same_deadline_after_a_wrong_attempt(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    class FakeLoop:
        def time(self) -> float:
            return 100.0

    async def receiver_ready(_websocket: ClientConnection) -> dict[str, Any]:
        return {"type": "receiver-ready"}

    async def resolve_response(
        response: Coroutine[Any, Any, dict[str, Any]], timeout: float
    ) -> dict[str, Any]:
        assert timeout == 1
        return await response

    monkeypatch.setattr("eclip.client.asyncio.get_running_loop", lambda: FakeLoop())
    monkeypatch.setattr("eclip.client._receive_response", receiver_ready)
    monkeypatch.setattr("eclip.client.asyncio.wait_for", resolve_response)
    websocket = cast(ClientConnection, object())
    # A deadline 200 seconds away, as after a wrong attempt 100 seconds in.
    deadline = 300

    await _wait_for_receiver(websocket, deadline)
    await _wait_for_receiver(websocket, deadline)

    output = capsys.readouterr().out
    assert output.count("expires in 3:20") == 2
    assert "expires in 5:00" not in output


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("data", "message"),
    [
        pytest.param(b"", "Standard input is empty", id="empty"),
        pytest.param(b"\xff", "not valid UTF-8", id="invalid-utf8"),
        pytest.param(b"x" * (_max_secret_bytes() + 1), "Standard input is too large", id="size"),
    ],
)
async def test_rejects_invalid_stdin_before_connecting(
    data: bytes, message: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected_connect(*args: object, **kwargs: object) -> None:
        pytest.fail("invalid input must be rejected before connecting to the relay")

    monkeypatch.setattr("eclip.client.websockets.connect", unexpected_connect)
    with pytest.raises(ClientError, match=message):
        await send_clipboard(source=BytesIO(data))


@pytest.mark.asyncio
async def test_stdio_round_trip_through_local_relay(local_relay: tuple[Relay, str]) -> None:
    _, url = local_relay
    secret = "piped café\r\n".encode()
    command = [sys.executable, "-u", "-m", "eclip.cli"]
    sender = await asyncio.create_subprocess_exec(
        *command,
        "send",
        "--stdin",
        "--relay",
        url,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
    )
    try:
        assert sender.stdin is not None and sender.stdout is not None
        sender.stdin.write(secret)
        await sender.stdin.drain()
        sender.stdin.close()
        line = await asyncio.wait_for(sender.stdout.readline(), timeout=10)
        assert line.startswith(b"Code: ")
        code = line.removeprefix(b"Code: ").strip().decode()
        receiver = await asyncio.create_subprocess_exec(
            *command,
            "receive",
            "--stdout",
            code,
            "--relay",
            url,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            output, errors = await asyncio.wait_for(receiver.communicate(), timeout=10)
            assert receiver.returncode == 0, errors
            assert output == secret
            assert errors == b""
        finally:
            if receiver.returncode is None:
                receiver.kill()
                await receiver.wait()
        assert await asyncio.wait_for(sender.wait(), timeout=10) == 0
        assert secret not in await sender.stdout.read()
    finally:
        if sender.returncode is None:
            sender.kill()
            await sender.wait()


@pytest.mark.asyncio
async def test_wrong_code_fails_without_sending_or_copying_payload(
    local_relay: tuple[Relay, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One wrong code fails the receiver and leaves the transfer intact (#41).

    The receiver used to retry the same wrong code three times on its own, which
    burned every attempt and closed the room. It now stops after the first
    failure, and the relay keeps the room and the sender for a new receiver.
    """
    relay, url = local_relay
    copied: list[str] = []
    encrypted: list[bool] = []
    monkeypatch.setattr("eclip.client.clipboard.read_text", lambda: "do not send")
    monkeypatch.setattr("eclip.client.clipboard.write_text", copied.append)
    monkeypatch.setattr(
        "eclip.client.generate_code",
        lambda nameplate: f"{nameplate}-guitar-orbit",
    )

    original_encrypt = encrypt

    def record_encrypt(key: bytes, plaintext: bytes, nameplate: str) -> bytes:
        encrypted.append(True)
        return original_encrypt(key, plaintext, nameplate)

    monkeypatch.setattr("eclip.client.encrypt", record_encrypt)

    sender = asyncio.create_task(send_clipboard(url))
    nameplate = await wait_for_claim(relay)

    # A valid but wrong code: the receiver must stop after one failure.
    with pytest.raises(ClientError, match="Wrong pairing code"):
        await receive_clipboard(f"{nameplate}-orbit-guitar", url)

    assert not encrypted
    assert not copied
    # The sender and the room survive so the transfer can still be completed.
    # The receiver's socket close is processed by the relay asynchronously, so
    # wait for it rather than racing it.
    for _ in range(500):
        if nameplate in relay.rooms and relay.rooms[nameplate].receiver is None:
            break
        await asyncio.sleep(0.01)
    assert nameplate in relay.rooms
    assert not sender.done()
    assert relay.rooms[nameplate].failed_attempts == 1
    assert relay.rooms[nameplate].receiver is None

    sender.cancel()
    with pytest.raises(asyncio.CancelledError):
        await sender


@pytest.mark.asyncio
async def test_missing_room_and_expired_room_have_clear_errors(
    local_relay: tuple[Relay, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    relay, url = local_relay
    with pytest.raises(ClientError, match="not found or has expired"):
        await receive_clipboard("999-guitar-orbit", url)

    relay.ttl = 0.2
    monkeypatch.setattr("eclip.client.clipboard.read_text", lambda: "clipboard secret")
    monkeypatch.setattr(
        "eclip.client.generate_code",
        lambda nameplate: f"{nameplate}-guitar-orbit",
    )
    sender = asyncio.create_task(send_clipboard(url))
    await wait_for_claim(relay)
    with pytest.raises(ClientError, match="relay room expired"):
        await asyncio.wait_for(sender, timeout=3)


@pytest.mark.asyncio
async def test_oversized_secret_is_rejected_before_connecting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("eclip.client.clipboard.read_text", lambda: "a" * (70 * 1024))

    def unexpected_connect(*args: object, **kwargs: object) -> None:
        raise AssertionError("relay connection opened before size validation")

    monkeypatch.setattr("eclip.client.websockets.connect", unexpected_connect)

    with pytest.raises(ClientError, match="clipboard holds 70 KB.*at most"):
        await send_clipboard("ws://example.invalid:8765")


def test_payload_limit_accounts_for_base64_and_json_overhead() -> None:
    maximum = _max_secret_bytes()
    assert _payload_message_size(maximum) <= protocol.MAX_MESSAGE
    assert _payload_message_size(maximum + 1) > protocol.MAX_MESSAGE


@pytest.mark.asyncio
async def test_secret_just_below_limit_sends_through_local_relay(
    local_relay: tuple[Relay, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    relay, url = local_relay
    secret = "a" * (_max_secret_bytes() - 1)
    copied: list[str] = []
    monkeypatch.setattr("eclip.client.clipboard.read_text", lambda: secret)
    monkeypatch.setattr("eclip.client.clipboard.write_text", copied.append)
    monkeypatch.setattr(
        "eclip.client.generate_code",
        lambda nameplate: f"{nameplate}-guitar-orbit",
    )

    sender = asyncio.create_task(send_clipboard(url))
    nameplate = await wait_for_claim(relay)
    await receive_clipboard(f"{nameplate}-guitar-orbit", url)
    await asyncio.wait_for(sender, timeout=10)

    assert copied == [secret]
    assert relay.rooms == {}


@pytest.mark.asyncio
async def test_new_receiver_delivers_after_one_wrong_code(
    local_relay: tuple[Relay, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#41 Done when: one wrong code, then the right code from a new receiver."""
    relay, url = local_relay
    copied: list[str] = []
    monkeypatch.setattr("eclip.client.clipboard.read_text", lambda: "the secret")
    monkeypatch.setattr("eclip.client.clipboard.write_text", copied.append)
    monkeypatch.setattr(
        "eclip.client.generate_code",
        lambda nameplate: f"{nameplate}-guitar-orbit",
    )

    sender = asyncio.create_task(send_clipboard(url))
    nameplate = await wait_for_claim(relay)

    with pytest.raises(ClientError, match="Wrong pairing code"):
        await receive_clipboard(f"{nameplate}-orbit-guitar", url)

    # A second receiver with the correct code must still get the secret.
    await asyncio.wait_for(receive_clipboard(f"{nameplate}-guitar-orbit", url), timeout=10)
    await asyncio.wait_for(sender, timeout=10)

    assert copied == ["the secret"]
    assert relay.rooms == {}


@pytest.mark.asyncio
async def test_three_wrong_codes_in_total_close_the_room(
    local_relay: tuple[Relay, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#41 Done when: the three-guess limit spans receivers."""
    relay, url = local_relay
    monkeypatch.setattr("eclip.client.clipboard.read_text", lambda: "the secret")
    monkeypatch.setattr("eclip.client.clipboard.write_text", lambda value: None)
    monkeypatch.setattr(
        "eclip.client.generate_code",
        lambda nameplate: f"{nameplate}-guitar-orbit",
    )

    sender = asyncio.create_task(send_clipboard(url))
    nameplate = await wait_for_claim(relay)

    for attempt in range(1, 4):
        with pytest.raises(ClientError, match="Wrong pairing code"):
            await receive_clipboard(f"{nameplate}-orbit-guitar", url)
        for _ in range(500):
            room = relay.rooms.get(nameplate)
            if room is None or (room.receiver is None and room.failed_attempts >= attempt):
                break
            await asyncio.sleep(0.01)

    # The third failure closes the room and ends the sender.
    with pytest.raises(ClientError, match="Wrong pairing code"):
        await asyncio.wait_for(sender, timeout=10)
    assert relay.rooms == {}


@pytest.mark.asyncio
async def test_receive_checks_the_clipboard_before_connecting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing() -> None:
        raise ClipboardError("Install xclip.")

    def unexpected_connect(*args: object, **kwargs: object) -> None:
        pytest.fail("the relay hands over a secret only once, so check the clipboard first")

    monkeypatch.setattr("eclip.client.clipboard.check_available", missing)
    monkeypatch.setattr("eclip.client.websockets.connect", unexpected_connect)
    with pytest.raises(ClientError, match="Install xclip"):
        await receive_clipboard("1-guitar-orbit")


@pytest.mark.asyncio
@pytest.mark.parametrize("url", ["ws://[::1", "ws://localhost:abc", "ws://localhost:99999"])
async def test_a_bad_relay_url_is_a_client_error(url: str) -> None:
    with pytest.raises(ClientError, match="relay URL is not valid"):
        await receive_clipboard("1-guitar-orbit", url)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("reply", "message"),
    [
        pytest.param('{"type": ' + "9" * 5000 + "}", "invalid response", id="huge-number"),
        pytest.param(
            '{"type": "error", "error": "\\u001b[2J"}', r"'\\x1b\[2J'", id="terminal-escape"
        ),
    ],
)
async def test_hostile_relay_replies_are_client_errors(reply: str, message: str) -> None:
    async def handler(websocket: ServerConnection) -> None:
        await websocket.recv()
        await websocket.send(reply)

    async with websockets.serve(handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        with pytest.raises(ClientError, match=message):
            await receive_clipboard("1-guitar-orbit", f"ws://127.0.0.1:{port}")
