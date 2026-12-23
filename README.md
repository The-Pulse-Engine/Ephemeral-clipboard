<p align="center">
  <img src="assets/logo.png" alt="Ephemeral Clipboard logo" width="160">
</p>

<h1 align="center">Ephemeral Clipboard</h1>

<p align="center">
  <img src="assets/demo.gif" alt="Ephemeral Clipboard sending and receiving a secret in two terminals" width="720">
</p>

<p align="center">
  Send a secret from one computer to another. Read once, then gone.<br>
  End-to-end encrypted. The relay never sees your data.
</p>

<p align="center">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg">
  <img alt="Platforms" src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux-lightgrey.svg">
  <img alt="Python" src="https://img.shields.io/badge/python-3.11%2B-blue.svg">
  <img alt="Status" src="https://img.shields.io/badge/status-in%20development-orange.svg">
</p>

---

> **Status:** Version 1.0.0. The end-to-end flow, native clipboard support, and 30-second auto-clear are available. Binaries for Windows and Linux are on [GitHub Releases](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/releases). The package is not on PyPI yet. See the [changelog](CHANGELOG.md) and [`docs/project-plan.md`](docs/project-plan.md).

## Why

You need a password or an API key on another computer. Chat apps and email keep a copy forever. Cloud clipboards sync it to a server. A shared note stays open.

Ephemeral Clipboard sends the secret once, encrypted from end to end, and then deletes it everywhere it can.

## How to use it

On the first computer:

```text
$ eclip send
Code: 7-guitar-orbit
Waiting for receiver... (expires in 4:59)
```

On the second computer:

```text
$ eclip receive 7-guitar-orbit
# or, to keep the code out of your shell history and the process list:
$ eclip receive
Pairing code: 
Received. Copied to the clipboard; it will be cleared in 30 seconds if unchanged.
```

`eclip receive` waits 30 seconds, then clears the clipboard only if it still
contains the received value. Copying anything else during that time leaves the
new clipboard value untouched.

## Features

- **Short, safe codes.** The code (`7-guitar-orbit`) is easy to read out. SPAKE2 key exchange makes a short code safe: each guess needs a live connection, and the room closes after 3 wrong codes.
- **Zero-knowledge relay.** The relay forwards encrypted messages and keeps them in RAM only. It never gets the code, the key or the plaintext.
- **Burn after reading.** The relay deletes the room after delivery, or after 5 minutes if nobody receives it.
- **Clipboard hygiene.** The received value is cleared after 30 seconds, but only if it is still on the clipboard. On Windows and on KDE under X11, it is kept out of clipboard history.
- **Key protection.** The derived key is held in locked memory and zeroed after use.
- **Self-hostable relay.** Run `eclip serve`, or use the Docker image.

## How it works

```mermaid
sequenceDiagram
    participant S as Sender
    participant R as Relay
    participant C as Receiver
    S->>R: claim nameplate
    C->>R: join nameplate
    S->>C: SPAKE2 exchange (through relay)
    Note over S,C: same key only if the code matches
    S->>C: key confirmation (through relay)
    S->>C: encrypted payload (through relay)
    Note over R: room deleted
```

The full protocol is in [`docs/PROTOCOL.md`](docs/PROTOCOL.md).

## Install

The project is not published on PyPI yet. To install from a checkout:

```sh
python -m pip install build
python -m build --wheel
pipx install dist/ephemeral_clipboard-*.whl
```

Once published, install with:

```sh
pipx install ephemeral-clipboard
```

Or download a binary from GitHub Releases.

**Linux:** install `wl-clipboard` (Wayland) or `xclip` (X11).

## Commands

| Command | Description |
| --- | --- |
| `eclip send` | Send the clipboard contents and show a code |
| `eclip receive [code]` | Receive a secret into the clipboard. Leave the code out to be asked at a prompt instead |
| `eclip send --stdin` | Read UTF-8 text from standard input |
| `eclip receive --stdout <code>` | Write only the received text to standard output |
| `eclip serve` | Run your own relay |

Clipboard auto-clear applies only when receiving into the system clipboard;
`--stdout` intentionally writes the value to the selected output stream instead.

Use these flags for pipes or SSH sessions without a clipboard. For example,
`cat secret.txt | eclip send --stdin` sends the file's text, and
`eclip receive --stdout <code>` writes the received text as UTF-8 without adding
a newline. Use `--stdout` only when you intend to expose the secret to the
terminal or the program receiving the pipe.

Use `--relay wss://your-relay.example` to select a relay.

Set `ECLIP_RELAY` to make that the default, so you do not have to pass `--relay`
every time:

```bash
export ECLIP_RELAY=wss://your-relay.example
eclip send          # uses the variable
eclip send --relay wss://other-relay.example   # the flag still wins
```

## Run your own relay

You need a public domain whose DNS points to the server, with inbound TCP ports 80 and 443
open. Caddy uses the domain to obtain and renew a TLS certificate automatically.

From the repository root, build the relay image and create a private Docker network:

```sh
docker build -f deploy/Dockerfile -t eclip-relay .
docker network create eclip
docker run -d \
  --name eclip-relay \
  --network eclip \
  --restart unless-stopped \
  eclip-relay serve --trust-proxy
```

The relay container publishes no host port and mounts no volume. It keeps rooms in memory,
and only Caddy can reach it over the private Docker network.

The image has a health check that calls `GET /healthz` on the relay every 30 seconds. After
the relay starts, `docker ps` shows the container as `(healthy)`. An uptime monitor can call
`GET https://relay.example.com/healthz` through Caddy, and the relay answers `ok`.

Start Caddy after replacing the example domain with your own:

```sh
docker run -d \
  --name eclip-caddy \
  --network eclip \
  --restart unless-stopped \
  -p 80:80 \
  -p 443:443 \
  -p 443:443/udp \
  -e ECLIP_DOMAIN=relay.example.com \
  -v "$PWD/deploy/Caddyfile:/etc/caddy/Caddyfile:ro" \
  -v eclip-caddy-data:/data \
  -v eclip-caddy-config:/config \
  caddy:2
```

Caddy terminates TLS and forwards WebSocket connections to the relay, so clients connect to
`wss://relay.example.com`. The two named volumes belong to Caddy and hold its certificates and
configuration; the relay itself still has no persistent storage. The image leaves `--trust-proxy`
off by default; the command above enables it because only Caddy can reach the relay. Do not publish
port 8765 directly while that option is enabled, because it accepts client addresses only from a
trusted reverse proxy.

## Compared with magic-wormhole

[magic-wormhole](https://github.com/magic-wormhole/magic-wormhole) uses the same SPAKE2 idea and is the main inspiration. Ephemeral Clipboard is smaller and has a different focus:

| | Ephemeral Clipboard | magic-wormhole |
| --- | --- | --- |
| Main use | Clipboard secrets | Files, folders and text |
| Clipboard read and write | Built in | Not built in |
| Auto-clear and history exclusion | Yes | No |
| Relay storage | RAM only, one read, TTL | Mailbox server |

## Security

- The relay never gets the code, the key or the plaintext.
- A short code cannot be cracked offline (SPAKE2).
- A changed ciphertext fails to decrypt (ChaCha20-Poly1305).
- Payloads, keys and codes are never logged.

**Known limits:**

- Python makes copies of the plaintext in normal memory. These copies cannot be zeroed. Locked memory protects the key, not the plaintext.
- The OS clipboard and the app you paste into keep their own copies.
- The relay can see metadata: IP addresses, times and payload size.

Read [`docs/threat-model.md`](docs/threat-model.md) for details. To report a vulnerability, read [`SECURITY.md`](SECURITY.md).

## Contributing

Read [`CONTRIBUTING.md`](CONTRIBUTING.md). To claim an issue or ask a question, join the [PulseEngine Discord](https://discord.gg/VU8RUByEeG).

## License

[MIT](LICENSE) © 2026 PulseEngine
