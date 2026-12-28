"""macOS counterpart of ``win32utils`` (Quartz, Accessibility and Carbon hotkeys).

Coordinates are global display points with the origin at the top-left of the main
display - the system Quartz events, Accessibility and Qt all use. ``hwnd`` is a
Quartz window number for other apps' windows. For our own windows the functions
taking a ``view`` get ``QWidget.winId()``, which is an NSView pointer.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import logging
import math
import time

import AppKit
import ApplicationServices as AX
import numpy as np
import objc
import Quartz

from .geometry import MonitorInfo, Rect, WindowInfo, clip_to_monitors  # noqa: F401 - re-exported

log = logging.getLogger(__name__)

WHEEL_DELTA = 120
NOTCH_POINTS = 80               # scroll distance of one wheel notch
TITLE_BAR = 28                  # standard title bar height
OVERLAY_SCROLLBARS = True       # scrollbars fade in and out over the content

VK_ESCAPE = 0x1B
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002            # Qt's ControlModifier, i.e. the Command key
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008                # Qt's MetaModifier, i.e. the Control key

_SKIP_OWNERS = {"Window Server", "Dock", "Control Center", "Notification Center", "SystemUIServer"}


def ensure_dpi_awareness() -> None:
    pass


# --------------------------------------------------------------------------- windows
def _cg_rect(b) -> Rect:
    x, y = float(b["X"]), float(b["Y"])
    return Rect(round(x), round(y), round(x + float(b["Width"])), round(y + float(b["Height"])))


def _entry(hwnd: int):
    if not hwnd:
        return None
    for e in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionIncludingWindow, hwnd) or []:
        if int(e.get(Quartz.kCGWindowNumber, 0)) == hwnd:
            return e
    return None


def process_path(pid: int) -> str:
    app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if app is None:
        return ""
    url = app.bundleURL() or app.executableURL()
    return str(url.path()) if url is not None else ""


def _info(e, resolve_exe: bool = True) -> WindowInfo:
    pid = int(e.get(Quartz.kCGWindowOwnerPID, 0))
    owner = str(e.get(Quartz.kCGWindowOwnerName, "") or "")
    # the window name is only available with the screen recording permission
    title = str(e.get(Quartz.kCGWindowName, "") or "") or owner
    return WindowInfo(int(e[Quartz.kCGWindowNumber]), title, owner, pid,
                      process_path(pid) if resolve_exe else "", _cg_rect(e[Quartz.kCGWindowBounds]))


def enum_top_windows(exclude_pid: int | None = None, *, include_minimized: bool = False,
                     require_title: bool = False, resolve_exe: bool = True) -> list[WindowInfo]:
    """Normal on-screen windows, front to back. Minimized windows cannot be listed reliably."""
    options = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
    out = []
    for e in Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID) or []:
        if int(e.get(Quartz.kCGWindowLayer, 0)) != 0 or float(e.get(Quartz.kCGWindowAlpha, 1)) <= 0:
            continue
        if exclude_pid is not None and int(e.get(Quartz.kCGWindowOwnerPID, 0)) == exclude_pid:
            continue
        if str(e.get(Quartz.kCGWindowOwnerName, "")) in _SKIP_OWNERS:
            continue
        w = _info(e, resolve_exe=False)
        if w.rect.width < 40 or w.rect.height < 40:
            continue
        out.append(_info(e) if resolve_exe else w)
    return out


def window_info(hwnd: int) -> WindowInfo:
    e = _entry(hwnd)
    return _info(e) if e is not None else WindowInfo(hwnd, "", "", 0, "", Rect(0, 0, 0, 0))


def is_window(hwnd: int) -> bool:
    return _entry(hwnd) is not None


def window_rect(hwnd: int) -> Rect:
    e = _entry(hwnd)
    return _cg_rect(e[Quartz.kCGWindowBounds]) if e is not None else Rect(0, 0, 0, 0)


raw_window_rect = window_rect


def client_rect(hwnd: int) -> Rect:
    r = window_rect(hwnd)
    return Rect(r.left, min(r.top + _title_bar_height(hwnd), r.bottom), r.right, r.bottom)


def _title_bar_height(hwnd: int) -> int:
    """0 for full-screen and borderless windows, whose content starts at the very top."""
    w = _ax_window(hwnd)
    # Unknown counts as "none": a title bar in the region does no harm, lost content does.
    if w is None or _ax_get(w, "AXFullScreen") or _ax_get(w, "AXCloseButton") is None:
        return 0
    return TITLE_BAR


def is_process_elevated(_pid: int) -> bool | None:
    return False


def current_process_elevated() -> bool:
    return False


# --------------------------------------------------------------------------- accessibility
def _ax_get(el, name: str):
    err, value = AX.AXUIElementCopyAttributeValue(el, name, None)
    return value if err == 0 else None


def _ax_rect(el) -> Rect | None:
    pos, size = _ax_get(el, "AXPosition"), _ax_get(el, "AXSize")
    if pos is None or size is None:
        return None
    ok1, p = AX.AXValueGetValue(pos, AX.kAXValueCGPointType, None)
    ok2, s = AX.AXValueGetValue(size, AX.kAXValueCGSizeType, None)
    if not (ok1 and ok2):
        return None
    return Rect(math.floor(p.x), math.floor(p.y), math.ceil(p.x + s.width), math.ceil(p.y + s.height))


def _ax_app(hwnd: int):
    e = _entry(hwnd)
    if e is None:
        return None
    app = AX.AXUIElementCreateApplication(int(e[Quartz.kCGWindowOwnerPID]))
    AX.AXUIElementSetMessagingTimeout(app, 1.0)
    return app


def _ax_window(hwnd: int):
    """Accessibility element of a window, matched by its frame (None if unknown)."""
    app = _ax_app(hwnd)
    if app is None:
        return None
    rect = window_rect(hwnd)
    for w in _ax_get(app, "AXWindows") or []:
        r = _ax_rect(w)
        if r and max(abs(r.left - rect.left), abs(r.top - rect.top),
                     abs(r.right - rect.right), abs(r.bottom - rect.bottom)) <= 2:
            return w
    return None


def child_rect_at(hwnd: int, x: int, y: int, min_size: int = 80) -> Rect | None:
    """Rect of the innermost scrollable element at a screen point (None if unknown)."""
    app = _ax_app(hwnd)
    if app is None:
        return None
    err, el = AX.AXUIElementCopyElementAtPosition(app, float(x), float(y), None)
    if err != 0:
        return None
    for _ in range(64):
        if el is None:
            return None
        if _ax_get(el, "AXRole") in ("AXScrollArea", "AXWebArea"):
            r = _ax_rect(el)
            if r is not None and r.width >= min_size and r.height >= min_size and r.contains(x, y):
                return r
        el = _ax_get(el, "AXParent")
    return None


def restore_window(_hwnd: int) -> None:
    pass        # only on-screen windows are listed


def activate_window(hwnd: int) -> bool:
    """Bring the window to the foreground (best effort)."""
    e = _entry(hwnd)
    if e is None:
        return False
    pid = int(e[Quartz.kCGWindowOwnerPID])
    w = _ax_window(hwnd)
    if w is not None:
        AX.AXUIElementPerformAction(w, "AXRaise")
    app = _ax_app(hwnd)
    if app is not None:
        AX.AXUIElementSetAttributeValue(app, "AXFrontmost", True)
    running = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if running is not None:
        running.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps)
    time.sleep(0.15)
    return True


# --------------------------------------------------------------------------- our own windows
def _ns_window(view: int):
    return objc.objc_object(c_void_p=int(view)).window()


def _main_height() -> float:
    return Quartz.CGDisplayBounds(Quartz.CGMainDisplayID()).size.height


def own_window_rect(view: int) -> Rect:
    f = _ns_window(view).frame()
    top = _main_height() - (f.origin.y + f.size.height)      # Cocoa's origin is the bottom-left
    return Rect(round(f.origin.x), round(top), round(f.origin.x + f.size.width), round(top + f.size.height))


def _show_everywhere(win) -> None:
    """Show above the menu bar and also over apps that are in full-screen mode."""
    win.setLevel_(AppKit.NSScreenSaverWindowLevel)
    win.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
                               | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary)


def prepare_overlay(view: int) -> None:
    """Cover the menu bar and the Dock too."""
    _show_everywhere(_ns_window(view))


def set_own_window_rect(view: int, r: Rect, topmost: bool = True) -> bool:
    win = _ns_window(view)
    if topmost:
        _show_everywhere(win)
    win.setFrame_display_(((r.left, _main_height() - r.bottom), (r.width, r.height)), True)
    return True


_excluded_window = 0


def set_exclude_from_capture(view: int, exclude: bool = True) -> bool:
    """Keep the progress panel out of the grabs: it sits above every other window and
    the grabber only composes the windows below it."""
    global _excluded_window
    win = _ns_window(view)
    _show_everywhere(win)
    win.setSharingType_(AppKit.NSWindowSharingNone if exclude else AppKit.NSWindowSharingReadOnly)
    _excluded_window = int(win.windowNumber()) if exclude else 0
    return True


# --------------------------------------------------------------------------- screen capture
class MacGrabber:
    """Grabs a rectangle at full display resolution, converted to sRGB."""

    def __init__(self) -> None:
        self._space = Quartz.CGColorSpaceCreateWithName(Quartz.kCGColorSpaceSRGB)

    def grab(self, rect: Rect) -> np.ndarray:
        """Return an RGB ``uint8`` array; on Retina displays it has 2 pixels per point."""
        with objc.autorelease_pool():
            area = Quartz.CGRectMake(rect.left, rect.top, rect.width, rect.height)
            img = None
            if _excluded_window:
                img = Quartz.CGWindowListCreateImage(area, Quartz.kCGWindowListOptionOnScreenBelowWindow,
                                                     _excluded_window, Quartz.kCGWindowImageBestResolution)
            if img is None:
                img = Quartz.CGWindowListCreateImage(area, Quartz.kCGWindowListOptionOnScreenOnly,
                                                     Quartz.kCGNullWindowID, Quartz.kCGWindowImageBestResolution)
            if img is None:
                raise RuntimeError("screen capture failed (is screen recording allowed?)")
            w, h = Quartz.CGImageGetWidth(img), Quartz.CGImageGetHeight(img)
            buf = np.zeros((h, w, 4), np.uint8)
            ctx = Quartz.CGBitmapContextCreate(buf, w, h, 8, w * 4, self._space,
                                               Quartz.kCGImageAlphaNoneSkipLast | Quartz.kCGBitmapByteOrder32Big)
            Quartz.CGContextDrawImage(ctx, Quartz.CGRectMake(0, 0, w, h), img)
            Quartz.CGContextFlush(ctx)
            del ctx
            return np.ascontiguousarray(buf[:, :, :3])

    def close(self) -> None:
        pass

    def __enter__(self) -> "MacGrabber":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


# --------------------------------------------------------------------------- input
def get_cursor_pos() -> tuple[int, int]:
    p = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    return int(p.x), int(p.y)


def set_cursor_pos(x: int, y: int) -> None:
    Quartz.CGWarpMouseCursorPosition((float(x), float(y)))
    # without this the real mouse stays frozen for 0.25 s after a warp
    Quartz.CGAssociateMouseAndMouseCursorPosition(True)
    # tell the app under the cursor that the mouse is there now
    ev = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventMouseMoved, (float(x), float(y)), 0)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)


def send_wheel(delta: int) -> None:
    """Scroll at the cursor position. Positive ``delta`` scrolls up, negative down."""
    points = round(delta / WHEEL_DELTA * NOTCH_POINTS)
    ev = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitPixel, 1, points)
    Quartz.CGEventSetFlags(ev, 0)       # a held Shift would turn it into horizontal scrolling
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)


# --------------------------------------------------------------------------- monitors
def monitors() -> list[MonitorInfo]:
    err, ids, n = Quartz.CGGetActiveDisplayList(32, None, None)
    out = []
    for d in list(ids or [])[:n] if err == 0 else []:
        b = Quartz.CGDisplayBounds(d)
        r = Rect(round(b.origin.x), round(b.origin.y),
                 round(b.origin.x + b.size.width), round(b.origin.y + b.size.height))
        out.append(MonitorInfo(str(d), r, r))
    return out


# --------------------------------------------------------------------------- permissions
_SETTINGS_URL = "x-apple.systempreferences:com.apple.preference.security?"


def missing_permissions() -> list[str]:
    out = []
    if not Quartz.CGPreflightScreenCaptureAccess():
        out.append("screen")
    if not AX.AXIsProcessTrusted():
        out.append("input")
    return out


def request_permission(name: str) -> None:
    if name == "screen":
        Quartz.CGRequestScreenCaptureAccess()
        page = "Privacy_ScreenCapture"
    else:
        # True shows the system's own request
        AX.AXIsProcessTrustedWithOptions({AX.kAXTrustedCheckOptionPrompt: True})
        page = "Privacy_Accessibility"
    url = AppKit.NSURL.URLWithString_(_SETTINGS_URL + page)
    AppKit.NSWorkspace.sharedWorkspace().openURL_(url)


# --------------------------------------------------------------------------- hotkeys (Carbon)
# RegisterEventHotKey needs no permission, unlike global key event monitors.
_carbon = ctypes.CDLL(ctypes.util.find_library("Carbon"))


class _HotKeyID(ctypes.Structure):
    _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]


class _EventType(ctypes.Structure):
    _fields_ = [("cls", ctypes.c_uint32), ("kind", ctypes.c_uint32)]


_HANDLER = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
_carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
_carbon.InstallEventHandler.argtypes = [ctypes.c_void_p, _HANDLER, ctypes.c_ulong, ctypes.POINTER(_EventType),
                                        ctypes.c_void_p, ctypes.c_void_p]
_carbon.RegisterEventHotKey.argtypes = [ctypes.c_uint32, ctypes.c_uint32, _HotKeyID, ctypes.c_void_p,
                                        ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
_carbon.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
_carbon.GetEventParameter.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                      ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]


def _fourcc(s: str) -> int:
    return int.from_bytes(s.encode("ascii"), "big")


_CARBON_MODS = {MOD_CONTROL: 0x0100, MOD_SHIFT: 0x0200, MOD_ALT: 0x0800, MOD_WIN: 0x1000}
# Windows virtual key -> macOS virtual key code (position on an ANSI keyboard)
_KEYCODES = {ord(c): k for c, k in zip(
    "ASDFHGZXCVBQWERYT123465978OUIPLJKNM",
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 25, 26, 28,
     31, 32, 34, 35, 37, 38, 40, 45, 46])}
_KEYCODES[ord("0")] = 29
_KEYCODES[VK_ESCAPE] = 53
_KEYCODES.update({0x70 + i: k for i, k in enumerate(
    [122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111, 105, 107, 113, 106, 64, 79, 80, 90])})

_hotkeys: dict[int, ctypes.c_void_p] = {}
_callback = None
_handler = None


def _on_hotkey(_call, event, _data) -> int:
    hk = _HotKeyID()
    _carbon.GetEventParameter(event, _fourcc("----"), _fourcc("hkid"), None, ctypes.sizeof(hk), None,
                              ctypes.byref(hk))
    if _callback is not None:
        try:
            _callback(int(hk.id))
        except Exception:
            log.exception("hotkey handler failed")
    return 0


def set_hotkey_callback(fn) -> None:
    """``fn(hotkey_id)`` is called on the main thread when a registered hotkey is pressed."""
    global _callback, _handler
    _callback = fn
    if _handler is None:
        _handler = _HANDLER(_on_hotkey)
        spec = _EventType(_fourcc("keyb"), 5)       # kEventClassKeyboard, kEventHotKeyPressed
        _carbon.InstallEventHandler(_carbon.GetApplicationEventTarget(), _handler, 1, ctypes.byref(spec), None, None)


def hotkey_from_message(_event_type, _message) -> int | None:
    return None


def register_hotkey(_view: int, hotkey_id: int, modifiers: int, vk: int) -> bool:
    code = _KEYCODES.get(vk)
    if code is None:
        return False
    mods = sum(c for m, c in _CARBON_MODS.items() if modifiers & m)
    ref = ctypes.c_void_p()
    err = _carbon.RegisterEventHotKey(code, mods, _HotKeyID(_fourcc("ScCp"), hotkey_id),
                                      _carbon.GetApplicationEventTarget(), 0, ctypes.byref(ref))
    if err != 0:
        return False
    _hotkeys[hotkey_id] = ref
    return True


def unregister_hotkey(_view: int, hotkey_id: int) -> None:
    ref = _hotkeys.pop(hotkey_id, None)
    if ref is not None:
        _carbon.UnregisterEventHotKey(ref)
