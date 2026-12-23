import ctypes
import struct

import pytest

from eclip.clipboard import ClipboardError
from eclip.clipboard import windows as windows_clipboard


class FakeUser32:
    def __init__(self) -> None:
        self.formats: dict[int, str] = {}
        self.data: dict[int, bytes] = {}
        self.opened = False
        self.empty_calls = 0
        self.closed = False
        self.fail_format: int | None = None
        self.sizes: dict[int, int] = {}

    def OpenClipboard(self, owner: object) -> bool:
        self.opened = True
        return True

    def EmptyClipboard(self) -> bool:
        self.empty_calls += 1
        self.data.clear()
        return True

    def RegisterClipboardFormatW(self, name: str) -> int:
        format_id = len(self.formats) + 100
        self.formats[format_id] = name
        return format_id

    def SetClipboardData(self, format_id: int, handle: int) -> int:
        if format_id == self.fail_format:
            return 0
        self.data[format_id] = ctypes.string_at(handle, self.sizes[handle])
        return handle

    def CloseClipboard(self) -> bool:
        self.closed = True
        return True


class FakeKernel32:
    def __init__(self, user32: FakeUser32) -> None:
        self.user32 = user32
        self.buffers: list[ctypes.Array[ctypes.c_char]] = []
        self.sizes: dict[int, int] = {}
        user32.sizes = self.sizes

    def GlobalAlloc(self, flags: int, size: int) -> int:
        buffer = ctypes.create_string_buffer(size)
        self.buffers.append(buffer)
        address = ctypes.addressof(buffer)
        self.sizes[address] = size
        return address

    def GlobalLock(self, handle: int) -> int:
        return handle

    def GlobalUnlock(self, handle: int) -> bool:
        return True

    def GlobalFree(self, handle: int) -> int:
        return 0


def test_write_sets_unicode_text_and_history_exclusion_formats(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user32 = FakeUser32()
    kernel32 = FakeKernel32(user32)
    monkeypatch.setattr(windows_clipboard, "_apis", lambda: (user32, kernel32))

    windows_clipboard.write_text("sëcret")

    expected_names = {
        "ExcludeClipboardContentFromMonitorProcessing": 1,
        "CanIncludeInClipboardHistory": 0,
        "CanUploadToCloudClipboard": 0,
    }
    for format_id, name in user32.formats.items():
        assert struct.unpack("<I", user32.data[format_id]) == (expected_names[name],)
    assert user32.data[13] == "sëcret".encode("utf-16-le") + b"\0\0"
    assert user32.empty_calls == 1
    assert user32.closed


def test_write_clears_partial_clipboard_if_history_hint_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user32 = FakeUser32()
    kernel32 = FakeKernel32(user32)
    user32.fail_format = 100
    monkeypatch.setattr(windows_clipboard, "_apis", lambda: (user32, kernel32))

    with pytest.raises(ClipboardError, match="exclude the clipboard value"):
        windows_clipboard.write_text("secret")

    assert user32.empty_calls == 2
    assert not user32.data
    assert user32.closed


def test_write_failure_is_not_reported_as_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user32 = FakeUser32()
    kernel32 = FakeKernel32(user32)
    user32.fail_format = 13
    monkeypatch.setattr(windows_clipboard, "_apis", lambda: (user32, kernel32))

    with pytest.raises(ClipboardError, match="write Windows clipboard text"):
        windows_clipboard.write_text("secret")

    assert not user32.data


def test_waits_for_a_clipboard_that_another_program_holds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user32 = FakeUser32()
    kernel32 = FakeKernel32(user32)
    results = iter([False, False, True])
    monkeypatch.setattr(user32, "OpenClipboard", lambda owner: next(results))
    monkeypatch.setattr(windows_clipboard, "_apis", lambda: (user32, kernel32))
    monkeypatch.setattr("eclip.clipboard.windows.time.sleep", lambda seconds: None)

    windows_clipboard.write_text("secret")

    assert user32.data[13] == "secret".encode("utf-16-le") + b"\0\0"


def test_gives_up_on_a_clipboard_that_stays_busy(monkeypatch: pytest.MonkeyPatch) -> None:
    user32 = FakeUser32()
    monkeypatch.setattr(user32, "OpenClipboard", lambda owner: False)
    monkeypatch.setattr(windows_clipboard, "_apis", lambda: (user32, FakeKernel32(user32)))
    monkeypatch.setattr("eclip.clipboard.windows.time.sleep", lambda seconds: None)

    with pytest.raises(ClipboardError, match="Another program"):
        windows_clipboard.write_text("secret")
