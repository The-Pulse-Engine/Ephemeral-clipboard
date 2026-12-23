# Changelog

Notable changes to Ephemeral Clipboard are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-23

### Added

- Add native Windows, Wayland, and X11 clipboard support, guarded auto-clear,
  pipx CI, and tagged Windows/Linux binary builds ([#66](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/66)).
- Add the relay health endpoint, container deployment, and Caddy TLS example
  ([#37](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/37),
  [#63](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/63)).
- Add standard-input and standard-output transfer modes
  ([#54](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/54)).
- Add a hidden-text check for pull requests
  ([#58](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/58),
  [#60](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/60)).
- Add pairing words, SPAKE2 key exchange and confirmation, authenticated payload
  encryption, and locked key memory
  ([#29](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/29),
  [#30](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/30),
  [#31](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/31),
  [#33](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/33),
  [#36](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/36)).
- Add end-to-end send and receive, retry handling, and safer receive-code prompting
  ([#39](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/39),
  [#52](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/52),
  [#56](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/56),
  [#75](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/75)).
- Add property-based and malicious-relay tests, WSS transport tests, and the
  threat model
  ([#38](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/38),
  [#40](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/40),
  [#64](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/64),
  [#75](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/75)).

### Changed

- Warn when using an unencrypted remote relay, support `ECLIP_RELAY`, and reject
  oversized input before creating a room
  ([#50](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/50),
  [#53](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/53),
  [#59](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/59)).
- Improve relay/client security coverage and relay deployment health checks
  ([#57](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/57),
  [#63](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/63)).
- Update repository automation and contribution guidance
  ([#32](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/32),
  [#35](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/35),
  [#49](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/49),
  [#55](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/55),
  [#61](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/61),
  [#65](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/65)).

### Fixed

- Keep a received secret when the clipboard is busy or no clipboard tool is
  installed, and print clear errors for bad relay URLs, relay replies, and busy ports
  ([#79](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/79)).
- Fix protocol documentation, clipboard/client behavior, CLI cancellation,
  sender timeout handling, and project layout
  ([#34](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/34),
  [#51](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/51),
  [#62](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/62),
  [#75](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/75)).

## [0.1.0] - 2026-11-26

### Added

- Add the `eclip` package and CLI scaffold
  ([#24](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/24)).
- Add the in-memory relay with one-read rooms, message forwarding, TTL, and
  connection and room limits
  ([#25](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/25),
  [#26](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/26)).
- Specify protocol v1 and add cross-platform CI
  ([#27](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/27),
  [#28](https://github.com/The-Pulse-Engine/Ephemeral-clipboard/pull/28)).
