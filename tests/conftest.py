import pytest


@pytest.fixture(autouse=True)
def avoid_clipboard_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("eclip.client._CLIPBOARD_CLEAR_SECONDS", 0)
    monkeypatch.setattr("eclip.client.clipboard.clear_text", lambda: None)
    # CI on Linux has no display or clipboard tool.
    monkeypatch.setattr("eclip.client.clipboard.check_available", lambda: None)
