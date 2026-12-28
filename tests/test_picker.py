import pytest
from PySide6.QtCore import QCoreApplication

from scrollcapture.core.win32utils import Rect, WindowInfo
from scrollcapture.ui import picker_overlay as po


def _win(hwnd, rect):
    return WindowInfo(hwnd, f"w{hwnd}", "cls", 0, "", rect)


A = _win(1, Rect(0, 0, 500, 500))
B = _win(2, Rect(0, 0, 900, 900))


class Desktop:
    def __init__(self):
        self.windows, self.cursor, self.now, self.enums = [A, B], (100, 100), 100.0, 0

    def monotonic(self):
        return self.now

    def enum(self, *_a, **_k):
        self.enums += 1
        return list(self.windows)


@pytest.fixture
def desk(monkeypatch):
    d = Desktop()
    monkeypatch.setattr(po, "time", d)
    monkeypatch.setattr(po, "enum_top_windows", d.enum)
    monkeypatch.setattr(po, "process_path", lambda pid: "")
    monkeypatch.setattr(po, "get_cursor_pos", lambda: d.cursor)
    return d


@pytest.fixture
def session(desk):
    app = QCoreApplication.instance() or QCoreApplication([])
    s = po.PickerSession()
    s.results = []
    s._finish = s.results.append
    s.poll(force=True)
    assert s.hover.hwnd == A.hwnd
    yield s
    s.deleteLater()
    del app


def test_hover_uses_the_cached_window_list(desk, session):
    n = desk.enums
    for x in range(101, 120):
        desk.cursor = (x, 100)
        session.poll()
    assert desk.enums == n


@pytest.mark.parametrize("windows", [
    [_win(1, Rect(600, 600, 900, 900)), B],     # A moved away
    [B],                                        # A closed
    [B, A],                                     # B raised above A
])
def test_click_picks_the_window_that_is_there_now(desk, session, windows):
    desk.windows = windows
    desk.now += 0.2                             # snapshot still valid
    desk.cursor = (110, 110)
    session.poll()
    session.press()
    session.release()
    assert [r.window.hwnd for r in session.results] == [B.hwnd]


def test_window_change_between_press_and_release(desk, session):
    session.press()
    desk.windows = [B]
    session.release()
    assert [r.window.hwnd for r in session.results] == [B.hwnd]


def test_drag_belongs_to_the_window_under_the_press(desk, session):
    desk.windows = [B]
    session.press()
    desk.cursor = (300, 300)
    session.poll()
    session.release()
    res = session.results[0]
    assert res.window.hwnd == B.hwnd and res.region == Rect(100, 100, 300, 300)


def test_highlight_refreshes_while_the_cursor_rests(desk, session):
    desk.windows = [B]
    desk.now += po.WINDOWS_TTL_S + 0.1
    session.poll()
    assert session.hover.hwnd == B.hwnd
