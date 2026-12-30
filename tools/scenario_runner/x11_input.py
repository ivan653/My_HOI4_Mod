#!/usr/bin/env python3
"""
Pure-Python X11/XTest helper (ctypes -> libX11.so.6 + libXtst.so.6) to
focus the HOI4 window, unpause (Space), and set game speed 5 (KP_Add x5)
without requiring external binaries like xdotool.
"""

from __future__ import annotations

import ctypes
import time

XK_SPACE = 0x0020
XK_KP_ADD = 0xFFAB
XK_PLUS = 0x002B
CURRENT_TIME = 0
REVERT_TO_PARENT = 2


def send_unpause_and_speed5(display_name: str = ":0", send_space: bool = True) -> tuple[bool, str]:
    """Focus HOI4 window (if found) and press KP_Add x5 (+ optional Space)."""
    try:
        x11 = ctypes.CDLL("libX11.so.6")
        xtst = ctypes.CDLL("libXtst.so.6")
    except OSError as exc:
        return False, f"X11/Xtst library unavailable: {exc}"

    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x11.XKeysymToKeycode.restype = ctypes.c_ubyte
    x11.XFlush.argtypes = [ctypes.c_void_p]
    x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    x11.XDefaultRootWindow.restype = ctypes.c_ulong
    x11.XQueryTree.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)),
        ctypes.POINTER(ctypes.c_uint),
    ]
    x11.XFetchName.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_char_p),
    ]
    x11.XFree.argtypes = [ctypes.c_void_p]
    x11.XRaiseWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x11.XSetInputFocus.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]

    xtst.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]

    dpy = x11.XOpenDisplay(display_name.encode("utf-8") if display_name else None)
    if not dpy:
        return False, f"XOpenDisplay({display_name!r}) failed"

    try:
        # Try to find & focus the HOI4 window
        hoi4_win = _find_window_by_substring(x11, dpy, x11.XDefaultRootWindow(dpy), "Hearts of Iron")
        if hoi4_win:
            x11.XRaiseWindow(dpy, hoi4_win)
            x11.XSetInputFocus(dpy, hoi4_win, REVERT_TO_PARENT, CURRENT_TIME)
            x11.XSync(dpy, 0)
            time.sleep(0.25)

        def tap(keysym: int, count: int = 1) -> None:
            kc = x11.XKeysymToKeycode(dpy, keysym)
            if not kc:
                return
            for _ in range(count):
                xtst.XTestFakeKeyEvent(dpy, kc, 1, 0)
                x11.XFlush(dpy)
                time.sleep(0.05)
                xtst.XTestFakeKeyEvent(dpy, kc, 0, 0)
                x11.XFlush(dpy)
                time.sleep(0.08)

        # Speed up to 5 (send both KP_Add and Plus to be layout-proof)
        tap(XK_KP_ADD, 5)
        if send_space:
            tap(XK_SPACE, 1)

        win_msg = f"focused win=0x{hoi4_win:x}" if hoi4_win else "sent to active focus"
        return True, f"Sent KP_Add x5{' + Space' if send_space else ''} ({win_msg})"
    finally:
        x11.XCloseDisplay(dpy)


def _find_window_by_substring(x11, dpy, win: int, needle: str, depth: int = 0) -> int | None:
    if depth > 4:
        return None
    name_ptr = ctypes.c_char_p()
    if x11.XFetchName(dpy, win, ctypes.byref(name_ptr)) and name_ptr.value:
        try:
            title = name_ptr.value.decode("utf-8", errors="ignore")
        finally:
            x11.XFree(name_ptr)
        if needle.lower() in title.lower():
            return win

    root_ret = ctypes.c_ulong()
    parent_ret = ctypes.c_ulong()
    children_ptr = ctypes.POINTER(ctypes.c_ulong)()
    nchildren = ctypes.c_uint()
    if not x11.XQueryTree(
        dpy,
        win,
        ctypes.byref(root_ret),
        ctypes.byref(parent_ret),
        ctypes.byref(children_ptr),
        ctypes.byref(nchildren),
    ):
        return None
    try:
        for i in range(nchildren.value):
            found = _find_window_by_substring(x11, dpy, children_ptr[i], needle, depth + 1)
            if found:
                return found
    finally:
        if children_ptr:
            x11.XFree(children_ptr)
    return None
