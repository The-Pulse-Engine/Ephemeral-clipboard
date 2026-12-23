"""Unicode clipboard access and history-exclusion hints for Windows."""

from __future__ import annotations

import ctypes
import struct
import time
from ctypes import wintypes
from typing import Any

from . import ClipboardError

_CF_UNICODETEXT = 13
_GMEM_MOVEABLE = 0x0002
_HISTORY_FORMATS = (
    ("ExcludeClipboardContentFromMonitorProcessing", 1),
    ("CanIncludeInClipboardHistory", 0),
    ("CanUploadToCloudClipboard", 0),
)


def _apis() -> tuple[Any, Any]:
    win_dll = getattr(ctypes, "WinDLL", None)
    if win_dll is None:
        raise ClipboardError("The Windows clipboard API is unavailable.")
    try:
        user32 = win_dll("user32", use_last_error=True)
        kernel32 = win_dll("kernel32", use_last_error=True)
    except OSError:
        raise ClipboardError("The Windows clipboard API is unavailable.") from None

    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterClipboardFormatW.restype = wintypes.UINT
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL
    return user32, kernel32


def _open_clipboard(user32: Any) -> None:
    # Only one program can hold the clipboard, and others often hold it for a moment.
    for _ in range(20):
        if user32.OpenClipboard(None):
            return
        time.sleep(0.05)
    raise ClipboardError("Another program is using the Windows clipboard.")


def _set_data(user32: Any, kernel32: Any, clipboard_format: int, data: bytes) -> bool:
    handle = kernel32.GlobalAlloc(_GMEM_MOVEABLE, len(data))
    if not handle:
        return False
    pointer = kernel32.GlobalLock(handle)
    if not pointer:
        kernel32.GlobalFree(handle)
        return False
    try:
        ctypes.memmove(pointer, data, len(data))
    finally:
        kernel32.GlobalUnlock(handle)
    if not user32.SetClipboardData(clipboard_format, handle):
        kernel32.GlobalFree(handle)
        return False
    return True


def read_text() -> str:
    user32, kernel32 = _apis()
    _open_clipboard(user32)
    try:
        handle = user32.GetClipboardData(_CF_UNICODETEXT)
        if not handle:
            return ""
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            raise ClipboardError("Could not read Windows clipboard text.")
        try:
            value = ctypes.wstring_at(pointer)
        finally:
            kernel32.GlobalUnlock(handle)
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise ClipboardError("The Windows clipboard text is not valid Unicode.") from None
        return value
    finally:
        user32.CloseClipboard()


def write_text(value: str) -> None:
    user32, kernel32 = _apis()
    _open_clipboard(user32)
    try:
        if not user32.EmptyClipboard():
            raise ClipboardError("Could not clear the Windows clipboard.")

        try:
            for name, flag in _HISTORY_FORMATS:
                clipboard_format = user32.RegisterClipboardFormatW(name)
                if not clipboard_format or not _set_data(
                    user32,
                    kernel32,
                    clipboard_format,
                    struct.pack("<I", flag),
                ):
                    raise ClipboardError("Could not exclude the clipboard value from history.")

            if not _set_data(
                user32,
                kernel32,
                _CF_UNICODETEXT,
                value.encode("utf-16-le") + b"\0\0",
            ):
                raise ClipboardError("Could not write Windows clipboard text.")
        except ClipboardError:
            user32.EmptyClipboard()
            raise
    finally:
        user32.CloseClipboard()
