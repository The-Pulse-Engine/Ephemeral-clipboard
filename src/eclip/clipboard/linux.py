"""Clipboard access through the standard Wayland and X11 command-line tools."""

from __future__ import annotations

import os
import shutil
import subprocess

from . import ClipboardError

_COMMAND_TIMEOUT = 5


def _install_hint(tool: str) -> str:
    package = "wl-clipboard" if tool.startswith("wl-") else "xclip"
    return (
        f"Install {package}: `sudo apt install {package}`, "
        f"`sudo dnf install {package}`, or `sudo pacman -S {package}`."
    )


def _command(tool: str) -> str:
    executable = shutil.which(tool)
    if executable is None:
        raise ClipboardError(f"{tool} is required for this session. {_install_hint(tool)}")
    return executable


def _run(
    args: list[str],
    *,
    input_data: bytes | None = None,
    capture_output: bool = True,
) -> bytes:
    try:
        result = subprocess.run(
            args,
            input=input_data,
            stdout=subprocess.PIPE if capture_output else subprocess.DEVNULL,
            stderr=subprocess.PIPE if capture_output else subprocess.DEVNULL,
            check=True,
            timeout=_COMMAND_TIMEOUT,
        )
    except FileNotFoundError:
        raise ClipboardError(f"{args[0]} was not found. {_install_hint(args[0])}") from None
    except subprocess.TimeoutExpired:
        raise ClipboardError("The clipboard command timed out.") from None
    except subprocess.CalledProcessError:
        raise ClipboardError("The Linux clipboard command failed.") from None
    return result.stdout or b""


def _session_tool() -> str:
    if os.environ.get("WAYLAND_DISPLAY"):
        return "wl-copy"
    if os.environ.get("DISPLAY"):
        return "xclip"
    raise ClipboardError("No Wayland or X11 display is available.")


def check_available() -> None:
    _command(_session_tool())


def _is_kde_session() -> bool:
    desktops = os.environ.get("XDG_CURRENT_DESKTOP", "").lower().split(":")
    return "kde" in desktops or "plasma" in desktops or bool(os.environ.get("KDE_SESSION_VERSION"))


def read_text() -> str:
    tool = _session_tool()
    if tool == "wl-copy":
        raw = _run([_command("wl-paste"), "--no-newline"])
    else:
        raw = _run(
            [
                _command("xclip"),
                "-selection",
                "clipboard",
                "-out",
                "-target",
                "UTF8_STRING",
            ]
        )
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ClipboardError("The clipboard does not contain valid UTF-8 text.") from None


def write_text(value: str) -> None:
    tool = _session_tool()
    if tool == "wl-copy":
        # wl-copy forks a server that keeps its stdout open, so capturing it hangs
        # until the timeout. wl-copy has no way to add the KDE hint (X11 only).
        _run(
            [_command("wl-copy"), "--type", "text/plain;charset=utf-8"],
            input_data=value.encode("utf-8"),
            capture_output=False,
        )
    elif _is_kde_session():
        from .x11 import write_text as write_kde_x11

        write_kde_x11(value)
    else:
        _run(
            [_command("xclip"), "-selection", "clipboard", "-in"],
            input_data=value.encode("utf-8"),
            capture_output=False,
        )


def clear_text() -> None:
    if _session_tool() == "xclip" and _is_kde_session():
        from .x11 import stop_owner

        stop_owner()
        _run(
            [_command("xclip"), "-selection", "clipboard", "-in"],
            input_data=b"",
            capture_output=False,
        )
        return
    write_text("")
