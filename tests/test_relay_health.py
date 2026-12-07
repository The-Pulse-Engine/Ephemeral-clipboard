"""The relay answers a plain HTTP health check without disturbing WebSocket clients."""

import asyncio
import json
import urllib.error
import urllib.request
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
import websockets

from eclip.protocol import VERSION
from eclip.relay import Relay, listen


@pytest_asyncio.fixture
async def relay_url() -> AsyncIterator[tuple[Relay, str, str]]:
    relay = Relay(ttl=30)
    async with listen(relay, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        yield relay, f"ws://127.0.0.1:{port}", f"http://127.0.0.1:{port}"


def _get(url: str) -> tuple[int, bytes]:
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.status, response.read()


@pytest.mark.asyncio
async def test_healthz_returns_200(relay_url: tuple[Relay, str, str]) -> None:
    _relay, _ws_url, http_url = relay_url
    status, body = await asyncio.to_thread(_get, f"{http_url}/healthz")
    assert status == 200
    assert body.strip() == b"ok"


@pytest.mark.asyncio
async def test_healthz_does_not_disturb_a_websocket_client(
    relay_url: tuple[Relay, str, str],
) -> None:
    """The hook only answers /healthz; the upgrade path must be untouched."""
    _relay, ws_url, http_url = relay_url
    async with websockets.connect(ws_url) as sender:
        await sender.send(json.dumps({"action": "claim", "version": VERSION}))
        # Read the reply and take the nameplate from it. Asserting on
        # `relay.rooms` here raced the relay storing the room, and a `join`
        # without a nameplate answers `room-not-found` - an error, which a
        # looser assertion like `"type" in reply` would have accepted.
        claimed = json.loads(await asyncio.wait_for(sender.recv(), timeout=5))
        assert claimed["type"] == "claimed", claimed
        nameplate = claimed["nameplate"]

        # a health probe between the WebSocket messages changes nothing
        status, _body = await asyncio.to_thread(_get, f"{http_url}/healthz")
        assert status == 200

        # the room is still usable: a receiver joins with that nameplate and is
        # actually joined, not merely answered with something
        async with websockets.connect(ws_url) as receiver:
            await receiver.send(
                json.dumps({"action": "join", "version": VERSION, "nameplate": nameplate})
            )
            reply = json.loads(await asyncio.wait_for(receiver.recv(), timeout=5))
            assert reply["type"] == "joined", reply


@pytest.mark.asyncio
async def test_other_paths_are_not_answered_by_the_health_hook(
    relay_url: tuple[Relay, str, str],
) -> None:
    """A plain HTTP GET on another path must not claim to be healthy."""
    _relay, _ws_url, http_url = relay_url
    with pytest.raises(urllib.error.HTTPError) as caught:
        await asyncio.to_thread(_get, f"{http_url}/not-healthz")
    # 426 means websockets itself refused the request, so the hook passed it through.
    assert caught.value.code == 426
