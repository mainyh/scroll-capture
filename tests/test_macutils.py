import sys

import pytest

if sys.platform != "darwin":
    pytest.skip("macOS only", allow_module_level=True)

from scrollcapture.core import macutils
from scrollcapture.core.geometry import Rect

SCREEN = Rect(0, -1080, 1920, 0)        # a display above the main one
WINDOW = Rect(100, -900, 900, -300)


def _client(monkeypatch, rect, attrs):
    monkeypatch.setattr(macutils, "window_rect", lambda _h: rect)
    monkeypatch.setattr(macutils, "_ax_window", lambda _h: attrs)
    monkeypatch.setattr(macutils, "_ax_get", lambda el, name: el.get(name))
    return macutils.client_rect(1)


def test_title_bar_is_only_removed_when_there_is_one(monkeypatch):
    normal = Rect(WINDOW.left, WINDOW.top + macutils.TITLE_BAR, WINDOW.right, WINDOW.bottom)
    assert _client(monkeypatch, WINDOW, {"AXCloseButton": object(), "AXFullScreen": False}) == normal
    assert _client(monkeypatch, WINDOW, {}) == WINDOW                       # borderless
    assert _client(monkeypatch, SCREEN, {"AXCloseButton": object(), "AXFullScreen": True}) == SCREEN
    assert _client(monkeypatch, WINDOW, None) == WINDOW                     # unknown: cut nothing


def test_window_is_matched_by_its_whole_frame(monkeypatch):
    other = Rect(WINDOW.left, WINDOW.top, WINDOW.right, WINDOW.bottom - 100)
    monkeypatch.setattr(macutils, "window_rect", lambda _h: WINDOW)
    monkeypatch.setattr(macutils, "_ax_app", lambda _h: object())
    monkeypatch.setattr(macutils, "_ax_get", lambda _el, _name: [other, WINDOW])
    monkeypatch.setattr(macutils, "_ax_rect", lambda w: w)
    assert macutils._ax_window(1) is WINDOW


def test_accessibility_request_shows_the_system_prompt(monkeypatch):
    asked = []
    monkeypatch.setattr(macutils.AX, "AXIsProcessTrustedWithOptions", asked.append)

    class Workspace:
        @staticmethod
        def sharedWorkspace():
            return Workspace()

        def openURL_(self, url):
            asked.append(str(url))

    monkeypatch.setattr(macutils.AppKit, "NSWorkspace", Workspace)
    macutils.request_permission("input")
    assert asked[0] == {macutils.AX.kAXTrustedCheckOptionPrompt: True}
    assert asked[1].endswith("Privacy_Accessibility")
