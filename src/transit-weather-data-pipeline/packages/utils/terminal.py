"""How the pipeline's output is shown: colour and box-drawing characters where the terminal has them.

Colour is used only on an interactive terminal, so output redirected to a file or
captured by another script stays plain text; setting NO_COLOR turns it off. Box
drawing falls back to ASCII on consoles whose encoding can't print it.
"""

import functools
import io
import os
import sys

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[31m"
GREEN = "\033[32m"
CYAN = "\033[36m"


ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004


@functools.cache
def _windows_console_shows_colour(handle):
    """Switch on colour codes for a Windows console handle; False if it can't show them."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetConsoleMode.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.SetConsoleMode.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    mode = wintypes.DWORD()
    if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
        return False
    if mode.value & ENABLE_VIRTUAL_TERMINAL_PROCESSING:
        return True
    return bool(kernel32.SetConsoleMode(handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING))


def _shows_colour(stream):
    """The Windows console shows colour codes only once virtual terminal processing is on.

    Consoles that can't switch it on (before Windows 10) get plain text. A
    terminal without an OS handle is not the Windows console, so it is trusted.
    """
    if os.name != "nt":
        return True
    try:
        import msvcrt

        handle = msvcrt.get_osfhandle(stream.fileno())
    except (AttributeError, OSError, ValueError, io.UnsupportedOperation):
        return True
    return _windows_console_shows_colour(handle)


def colour_enabled(stream=None):
    stream = stream or sys.stdout
    if os.environ.get("NO_COLOR"):
        return False
    isatty = getattr(stream, "isatty", None)
    if not (isatty and isatty()):
        return False
    return _shows_colour(stream)


def paint(text, *styles, stream=None):
    if not styles or not colour_enabled(stream):
        return text
    return "".join(styles) + text + RESET


def can_print(text, stream=None):
    encoding = getattr(stream or sys.stdout, "encoding", None) or "ascii"
    try:
        text.encode(encoding)
    except (UnicodeEncodeError, LookupError):
        return False
    return True
