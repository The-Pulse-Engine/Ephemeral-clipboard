# Threat model

Ephemeral Clipboard transfers one secret between two computers through a relay. The target
`v1.0.0` design protects the secret with an end-to-end key established by SPAKE2. The relay
routes protocol messages but is not trusted with the code, derived keys, or plaintext.

This document describes the target design in the [project plan](project-plan.md). The project is
still in development, so the [security-requirement table](#security-requirements-and-tests)
separates protections that are tested on `main` from protections that are not implemented yet.

## Assets and trust boundaries

The assets are:

- the two secret words in the transfer code;
- the SPAKE2 shared secret and the keys derived from it;
- the plaintext copied by the sender and received by the receiver; and
- the encrypted payload while a transfer is in progress.

The sender and receiver computers are trusted endpoints. The user is responsible for reading the
code to the intended receiver through a separate channel. The relay and the network between each
client and the relay are outside the end-to-end trust boundary. A reverse proxy that terminates TLS
is part of the relay infrastructure, not a trusted endpoint.

The nameplate (the numeric part of a code such as `7-guitar-orbit`) is a routing identifier, not a
secret. The relay necessarily learns it.

## Attackers we handle

### Malicious relay

A malicious or compromised relay can record, delay, drop, replay, reorder, or alter messages. It
can also lie about room state and refuse service. It sees SPAKE2 messages, confirmation MACs, and
the encrypted payload, but these values do not reveal the code, derived keys, or plaintext:

- SPAKE2 does not expose a verifier that permits an offline dictionary attack.
- HKDF-SHA256 derives separate keys for confirmation and payload encryption. The protocol version
  and nameplate are included in the derivation context.
- Role-bound key-confirmation MACs detect a peer that did not derive the same key. The payload is
  not sent until confirmation succeeds.
- ChaCha20-Poly1305 authenticates the encrypted payload. The protocol version and nameplate are
  associated data, so moving or modifying an envelope causes decryption to fail.

End-to-end cryptography does not make the relay available or honest about delivery. A malicious
relay can prevent a transfer, and the endpoints cannot prove that it deleted a room. The three-try
limit is enforced by the relay, so it limits an online guesser only while the relay follows that
policy. A relay that deliberately ignores the limit can make more live guesses, although it still
cannot test recorded guesses offline.

### Network observer

A passive network observer must not learn the code words, key, or plaintext. End-to-end encryption
protects the payload, while a public deployment must use `wss://` so TLS also protects WebSocket
messages and routing metadata in transit. TLS does not hide the relay's IP address, connection
times, or approximate traffic volume, and the relay still sees the metadata listed below.

An active network attacker may block or disrupt a connection. With a correctly authenticated
`wss://` endpoint, it cannot silently impersonate the relay. Even if transport protection is
lost, PAKE confirmation and authenticated encryption prevent undetected plaintext substitution;
they do not prevent denial of service.

### Online code guesser

The two code words contain 16 bits of entropy. An attacker who knows a nameplate can join its room
and try a code, but SPAKE2 gives it only one guess per live exchange. A wrong code produces a
different key and fails key confirmation before the encrypted payload is sent. An honest relay
closes the room after three failed confirmations, giving a random guesser at most a 3 in 65,536
chance of success (about 0.0046 percent) for that room.

The code is therefore safe to read aloud, but it must not be posted publicly or reused. The
attempt limit is not a substitute for keeping the two words between the intended participants.

## Data lifetime

The target flow is:

1. The sender reads the secret from its clipboard and creates a room.
2. Both endpoints run SPAKE2 through the relay and confirm the derived key.
3. The sender encrypts one payload and sends only the authenticated envelope through the relay.
4. The relay forwards the payload once and deletes the room. A room that is not used expires after
   five minutes by default.
5. The receiver decrypts the payload and copies it to its clipboard. After 30 seconds, it clears
   the clipboard only if the same value is still present.
6. Each endpoint zeroes and unlocks its `SecureBuffer` after use.

Relay deletion and `SecureBuffer` are implemented. Clipboard handling describes the target
`v1.0.0` behavior; its implementation status is recorded below.

## Security requirements and tests

These are the 12 requirements from the [project plan](project-plan.md#4-security-requirements).
Test names are written out so that a reader can run an individual check with
`pytest path/to/file.py::test_name`. A **pending** row is not a current security guarantee; its
tracking issue must add the named behavior and tests before `v1.0.0` can claim the requirement.

| # | Requirement | Verification on `main` |
| --- | --- | --- |
| 1 | The relay only forwards messages and never receives the code or keys. | [`tests/test_relay.py::test_non_final_message_goes_both_ways_and_keeps_room`](../tests/test_relay.py) checks opaque bidirectional forwarding. [`tests/test_pake.py::test_matching_code_derives_keys_and_confirms_both_roles`](../tests/test_pake.py) checks that the endpoints, rather than the relay, derive matching keys. [`tests/test_malicious_relay.py::test_requirements_1_and_2_recording_relay_never_sees_secrets`](../tests/test_malicious_relay.py) records a complete transfer and checks that the relay never sees the code, keys, or plaintext. |
| 2 | SPAKE2 exposes no value that permits an offline code guess. | [`tests/test_pake.py::test_wrong_code_fails_key_confirmation`](../tests/test_pake.py) checks that a guessed code produces nonmatching confirmation. [`tests/test_malicious_relay.py::test_requirements_1_and_2_recording_relay_never_sees_secrets`](../tests/test_malicious_relay.py) checks that a recorded relay transcript contains no value that reveals the code or derived keys. |
| 3 | Confirm the key before sending the payload, and close the room after three failures. | [`tests/test_pake.py::test_wrong_code_fails_key_confirmation`](../tests/test_pake.py) checks rejection of a wrong code; [`tests/test_relay.py::test_third_failed_pake_attempt_closes_room`](../tests/test_relay.py) checks the attempt limit and room deletion. [`tests/test_client.py::test_send_and_receive_round_trip_through_local_relay`](../tests/test_client.py) checks the complete successful ordering, and [`tests/test_client.py::test_wrong_code_fails_without_sending_or_copying_payload`](../tests/test_client.py) checks that confirmation failure prevents payload transmission. |
| 4 | Encrypt one payload per key with ChaCha20-Poly1305 and reject tampering. | [`tests/test_crypto.py::test_encrypt_decrypt_round_trip`](../tests/test_crypto.py) checks authenticated round trips; [`tests/test_crypto.py::test_tampering_with_nonce_or_ciphertext_is_rejected`](../tests/test_crypto.py) checks every byte of the nonce, ciphertext, and tag. [`tests/test_malicious_relay.py::test_requirement_4_tampered_ciphertext_is_rejected`](../tests/test_malicious_relay.py) and [`tests/test_malicious_relay.py::test_requirement_4_replayed_ciphertext_is_rejected_in_new_session`](../tests/test_malicious_relay.py) check rejection of relay tampering and replay across sessions. |
| 5 | Keep relay rooms in RAM and delete a room after delivery. | [`tests/test_relay.py::test_payload_delivered_once_and_room_deleted`](../tests/test_relay.py) checks one delivery, deletion from the relay's in-memory maps, and refusal of a second receiver. |
| 6 | Expire rooms after five minutes by default. | [`tests/test_relay.py::test_connections_and_rooms_expire_after_ttl`](../tests/test_relay.py) checks that both clients are notified and the room and connection maps are emptied at the configured TTL. |
| 7 | Limit frame size, open rooms, and connections per IP address. | [`tests/test_relay.py::test_large_frame_closes_connection_and_relay_keeps_serving`](../tests/test_relay.py), [`tests/test_relay.py::test_claim_finds_last_free_nameplate_then_reports_full`](../tests/test_relay.py), and [`tests/test_relay.py::test_connections_per_ip_are_capped`](../tests/test_relay.py) check the three limits. |
| 8 | Require `wss://` for public relays. | **Pending:** the deployment and its transport test are tracked by [#19](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/issues/19). No public-relay TLS test exists on `main` yet. [`tests/test_relay_warning.py::test_warns_for_remote_ws_relay`](../tests/test_relay_warning.py) covers part of it: the client warns before it uses `ws://` with a remote relay. |
| 9 | Clear the received clipboard after 30 seconds, but only if it is unchanged. | **Pending:** implementation and its unchanged/value-replaced tests are tracked by [#18](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/issues/18). No clipboard auto-clear test exists on `main` yet. |
| 10 | Exclude the secret from clipboard history on Windows and KDE. | **Pending:** Windows coverage is tracked by [#16](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/issues/16) and KDE coverage by [#17](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/issues/17). No history-exclusion test exists on `main` yet. |
| 11 | Hold the derived key in a locked `SecureBuffer` and zero it after use. | [`tests/test_secure_mem.py::test_context_manager_zeroes_and_unlocks_buffer`](../tests/test_secure_mem.py) checks that leaving the context zeroes and unlocks the buffer. [`tests/test_secure_mem.py::test_lock_failure_warns_only_once_without_exposing_key`](../tests/test_secure_mem.py) checks safe fallback behavior without exposing key material. |
| 12 | Never log payloads, keys, or codes. Never print payloads or keys. Print a code only once, as the sender's `Code:` line. | [`tests/test_crypto.py::test_authentication_error_does_not_expose_plaintext_or_key`](../tests/test_crypto.py) and [`tests/test_crypto.py::test_malformed_envelope_fails_without_exposing_sensitive_values`](../tests/test_crypto.py) check cryptographic error messages. [`tests/test_no_secret_in_logs.py::test_a_full_transfer_leaks_no_secret_key_or_code`](../tests/test_no_secret_in_logs.py) checks that a complete transfer prints and logs no payload or key, and logs no code. [`tests/test_no_secret_in_logs.py::test_the_code_is_printed_once_and_only_as_the_pairing_code`](../tests/test_no_secret_in_logs.py) checks that the code appears only on the sender's `Code:` line. |

## Known limits and exclusions

Ephemeral Clipboard reduces how long a secret is exposed; it cannot remove every copy.

- **Python plaintext copies:** Python creates ordinary `str` and `bytes` objects while processing
  plaintext. The runtime may copy them, and those copies cannot be reliably located or zeroed.
  `SecureBuffer` protects derived key material only, not plaintext.
- **Clipboard and destination copies:** the operating system clipboard, a clipboard manager, and
  the application into which the user pastes may keep their own copies. History-exclusion hints
  are best effort and some clipboard managers may ignore them. Auto-clear does not erase a value
  that has already been pasted or copied elsewhere.
- **Relay metadata:** the relay sees client IP addresses, connection and transfer times, the
  nameplate, message types, and payload size. Ephemeral Clipboard does not provide anonymity or
  traffic-analysis resistance.

The following attackers are outside this model:

- malware or another process running as the user on either endpoint;
- an attacker with physical access to an unlocked endpoint;
- a compromised operating system, clipboard service, terminal, destination application, or
  separate channel used to communicate the code; and
- denial of service by the relay or the network.

These limits are not reasons to put sensitive values in logs or error messages. Vulnerabilities
that contradict a claimed and implemented guarantee should be reported privately as described in
[`SECURITY.md`](../SECURITY.md).
