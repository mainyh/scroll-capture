import time

import numpy as np
import pytest

from scrollcapture.core import capture, region
from scrollcapture.core.geometry import MonitorInfo, Rect, clip_to_monitors


class FakeGrab:
    """Returns ``before`` until ``switch_s`` has passed, then ``after``."""

    def __init__(self, before, after, switch_s):
        self.before, self.after = before, after
        self.t0 = time.monotonic()
        self.switch_s = switch_s

    def grab(self, rect):
        return self.after if time.monotonic() - self.t0 >= self.switch_s else self.before


def _frames():
    a = np.zeros((50, 60, 3), np.uint8)
    b = a.copy()
    b[10:40] = 200
    return a, b


def test_wait_returns_early_once_view_settles():
    a, b = _frames()
    g = FakeGrab(a, b, 0.05)
    t = time.monotonic()
    out = capture.wait_stable(g, Rect(0, 0, 60, 50), delay_ms=1500, settle_ms=1000, ref=a)
    assert np.array_equal(out, b)
    assert time.monotonic() - t < 0.8


def test_wait_without_movement_keeps_full_delay():
    a, _ = _frames()
    g = FakeGrab(a, a, 0)
    t = time.monotonic()
    out = capture.wait_stable(g, Rect(0, 0, 60, 50), delay_ms=400, settle_ms=200, ref=a)
    assert np.array_equal(out, a)
    assert time.monotonic() - t >= 0.4


class FakeApp:
    """Simulated app and clock: the scrollbar moves at once, the content is repainted late."""

    def __init__(self, page, view_h, paint_s):
        self.page, self.view_h, self.paint_s = page, view_h, paint_s
        self.now = 0.0
        self.pos = self.old = 0
        self.changed = -10.0

    def monotonic(self):
        return self.now

    def sleep(self, s):
        self.now += s

    def wheel(self, delta):
        new = max(0, min(self.page.shape[0] - self.view_h, self.pos - delta))
        if new != self.pos:
            self.old, self.pos, self.changed = self.pos, new, self.now

    def grab(self, _rect):
        top = self.pos if self.now - self.changed >= self.paint_s else self.old
        f = self.page[top:top + self.view_h].copy()
        f[:, -16:] = 240
        thumb = int(self.pos / self.page.shape[0] * self.view_h)
        f[thumb:thumb + 60, -14:-2] = 120
        return f

    def close(self):
        pass


@pytest.mark.parametrize("fast", [False, True])
@pytest.mark.parametrize("paint_s", [0.0, 0.1, 0.2, 0.24])
def test_capture_is_exact_when_content_paints_after_scrollbar(monkeypatch, fast, paint_s):
    page = np.random.default_rng(5).integers(0, 255, (2500, 600, 3), dtype=np.uint8)
    app = FakeApp(page, 500, paint_s)
    monkeypatch.setattr(capture, "time", app)
    monkeypatch.setattr(capture, "Grabber", lambda: app)
    monkeypatch.setattr(capture, "send_wheel", app.wheel)
    monkeypatch.setattr(capture, "set_cursor_pos", lambda *a: None)
    monkeypatch.setattr(capture, "get_cursor_pos", lambda: (0, 0))
    out = capture.CaptureEngine(Rect(0, 0, 600, 500), (300, 250),
                                capture.CaptureOptions(fast=fast)).run()
    assert out.gaps == 0 and out.reason == "end"
    assert out.image.shape[0] == page.shape[0]
    assert np.array_equal(out.image[:, :560], page[:, :560])


def test_default_capture_never_returns_before_the_frame_delay(monkeypatch):
    app = FakeApp(np.random.default_rng(5).integers(0, 255, (2500, 600, 3), dtype=np.uint8), 500, 0.0)
    monkeypatch.setattr(capture, "time", app)
    rect = Rect(0, 0, 600, 500)
    for fast in (False, True):
        eng = capture.CaptureEngine(rect, (0, 0), capture.CaptureOptions(fast=fast))
        ref, t = app.grab(rect), app.now
        app.wheel(-120)
        eng._stable(app, ref=ref)
        assert (app.now - t >= 0.25) is not fast


class FakeOverlayApp(FakeApp):
    """macOS-like: a translucent thumb over the content that fades out after a while."""
    fade_s = 0.3
    flash_at_end = False        # show the thumb on every wheel event, moved or not
    ticker = False              # something at the right edge that never stops changing
    on_wheel = None

    def wheel(self, delta):
        super().wheel(delta)
        if self.flash_at_end:
            self.changed = self.now
        if self.on_wheel:
            self.on_wheel(self)

    def grab(self, _rect):
        f = self.page[self.pos:self.pos + self.view_h].copy()
        alpha = 0.5 * float(np.clip((self.now - self.changed - 0.6) / -self.fade_s + 1, 0, 1))
        top = int(self.pos / self.page.shape[0] * self.view_h)
        bar = f[top:top + 100, -18:-4]
        bar[:] = (bar * (1 - alpha)).astype(np.uint8)
        if self.ticker:
            f[200:240, -40:-10] = int(self.now * 40) % 256
        return f


def _capture_overlay(monkeypatch, page, view_h=500, control=None, options=None, **attrs):
    app = FakeOverlayApp(page, view_h, 0.0)
    for name, value in attrs.items():
        setattr(app, name, value)
    monkeypatch.setattr(capture, "time", app)
    monkeypatch.setattr(capture, "Grabber", lambda: app)
    monkeypatch.setattr(capture, "send_wheel", app.wheel)
    monkeypatch.setattr(capture, "set_cursor_pos", lambda *a: None)
    monkeypatch.setattr(capture, "get_cursor_pos", lambda: (0, 0))
    monkeypatch.setattr(capture, "OVERLAY_SCROLLBARS", True)
    return capture.CaptureEngine(Rect(0, 0, page.shape[1], view_h), (5, 5),
                                 options or capture.CaptureOptions(), control).run()


def test_overlay_capture_continues_when_only_the_right_edge_moves(monkeypatch):
    page = np.random.default_rng(1).integers(0, 255, (4000, 1600, 3), dtype=np.uint8)
    page[1000:2500, :1560] = 255            # three screens with content only at the right edge
    out = _capture_overlay(monkeypatch, page)
    assert out.reason == "end" and out.gaps == 0
    assert out.image.shape[0] == page.shape[0]
    assert np.array_equal(out.image[:, :1560], page[:, :1560])


def _edge_page(kind, h=2500):
    rng = np.random.default_rng(3)
    page = rng.integers(0, 255, (h, 600, 3), dtype=np.uint8)
    if kind == "white":
        page[:, -60:] = 255
    elif kind == "dark":
        page[:, -60:] = 60
    elif kind == "black-white":                 # black does not change under a black thumb
        page[:, -60:] = rng.choice([0, 255], (h, 60, 1))
    return page


@pytest.mark.parametrize("kind", ["white", "dark", "noise", "black-white"])
@pytest.mark.parametrize("height", [2500, 2513, 2700, 2791])
def test_overlay_capture_does_not_repeat_the_end_when_the_thumb_fades(monkeypatch, kind, height):
    page = _edge_page(kind, height)
    out = _capture_overlay(monkeypatch, page)
    assert out.reason == "end" and out.gaps == 0
    assert out.image.shape[0] == page.shape[0]


@pytest.mark.parametrize("kind", ["white", "noise"])
@pytest.mark.parametrize("attrs", [{"fade_s": 4.0}, {"flash_at_end": True}, {"ticker": True}])
def test_overlay_capture_with_slow_or_restless_edge(monkeypatch, kind, attrs):
    page = _edge_page(kind, 2513)
    out = _capture_overlay(monkeypatch, page, **attrs)
    assert out.reason == "end"
    assert out.image.shape[0] == page.shape[0]


def test_table_repeating_at_the_scroll_step_is_not_the_end(monkeypatch):
    row = np.random.default_rng(8).integers(0, 255, (20, 600, 3), dtype=np.uint8)
    page = np.concatenate([np.tile(row, (50, 1, 1)), _edge_page("noise", 500)])
    out = _capture_overlay(monkeypatch, page)
    assert out.reason == "end"
    assert np.array_equal(out.image[-450:, :500], page[-450:, :500])


@pytest.mark.parametrize("flag", ["stop", "cancel"])
def test_stop_and_cancel_end_the_edge_check_at_once(monkeypatch, flag):
    control = capture.CaptureControl()
    wheels_after = []
    orig = capture.CaptureEngine._idle

    def idle(self, grab):
        setattr(control, flag, True)            # the user clicks while the check is waiting
        self_wheel = self._wheel
        monkeypatch.setattr(capture.CaptureEngine, "_wheel", lambda s, n: wheels_after.append(n) or self_wheel(n))
        return orig(self, grab)

    monkeypatch.setattr(capture.CaptureEngine, "_idle", idle)
    out = _capture_overlay(monkeypatch, _edge_page("white"), control=control,
                           options=capture.CaptureOptions(start_from_top=False))
    assert out.reason == {"stop": "stopped", "cancel": "cancelled"}[flag]
    assert wheels_after == []


def test_smooth_gradient_at_the_right_edge_is_not_a_fading_scrollbar(monkeypatch):
    """A scrolled gradient looks exactly like a translucent overlay."""
    page = np.random.default_rng(6).integers(0, 255, (3600, 600, 3), dtype=np.uint8)
    page[600:2400] = 255
    page[600:2400, -34:-4] = np.linspace(250, 10, 1800).astype(np.uint8)[:, None, None]
    seen = []
    orig = capture.CaptureEngine._resolve_edge

    def spy(self, *args):
        seen.append(orig(self, *args))
        return seen[-1]

    monkeypatch.setattr(capture.CaptureEngine, "_resolve_edge", spy)
    out = _capture_overlay(monkeypatch, page)
    assert seen and not seen[0][1]                 # recognized as scrolling
    assert out.reason == "end"
    assert np.array_equal(out.image[-500:, :500], page[-500:, :500])    # got to the real end


def test_scroll_to_top_passes_a_screen_with_content_only_at_the_edge(monkeypatch):
    page = np.random.default_rng(7).integers(0, 255, (6000, 600, 3), dtype=np.uint8)
    page[500:5000, :560] = 255
    app = FakeOverlayApp(page, 500, 0.0)
    app.pos = app.old = 5400
    monkeypatch.setattr(capture, "time", app)
    monkeypatch.setattr(capture, "send_wheel", app.wheel)
    monkeypatch.setattr(capture, "set_cursor_pos", lambda *a: None)
    monkeypatch.setattr(capture, "OVERLAY_SCROLLBARS", True)
    capture.CaptureEngine(Rect(0, 0, 600, 500), (5, 5), capture.CaptureOptions())._scroll_to_top(app)
    assert app.pos == 0


def _mon(l, t, r, b):
    return MonitorInfo("m", Rect(l, t, r, b), Rect(l, t, r, b))


def test_region_spanning_two_monitors_is_kept_whole():
    mons = [_mon(0, 0, 1920, 1080), _mon(1920, 0, 4480, 1440)]
    r = Rect(1500, 100, 2500, 900)
    assert clip_to_monitors(r, mons) == r


def test_partly_offscreen_region_is_clipped_to_main_monitor():
    mons = [_mon(0, 0, 1920, 1080), _mon(1920, 0, 4480, 1440)]
    r = Rect(1800, 1000, 2600, 1600)        # bottom part below both monitors
    assert clip_to_monitors(r, mons) == Rect(1920, 1000, 2600, 1440)



def test_detected_region_is_in_screen_units_on_retina(monkeypatch):
    """Frames have 2 pixels per screen point on Retina displays."""
    before = np.zeros((1200, 1600, 3), np.uint8)
    after = before.copy()
    after[300:1000, 200:1500] = 255
    frames = iter([before, after, before])
    monkeypatch.setattr(region, "wait_stable", lambda *a, **k: next(frames))
    monkeypatch.setattr(region, "base_rect", lambda *a: Rect(100, 50, 900, 650))
    monkeypatch.setattr(region, "send_wheel", lambda *a: None)
    monkeypatch.setattr(region, "set_cursor_pos", lambda *a: None)
    monkeypatch.setattr(region, "get_cursor_pos", lambda: (0, 0))
    assert region.detect_scroll_region(1, (400, 300)) == Rect(100, 200, 900, 550)


def test_only_edge_differs_needs_overlay_scrollbars(monkeypatch):
    a = np.full((600, 800, 3), 255, np.uint8)
    b = a.copy()
    b[100:400, 780:794] = 120
    monkeypatch.setattr(capture, "OVERLAY_SCROLLBARS", True)
    assert capture.CaptureEngine._only_edge_differs(a, b)
    assert not capture.CaptureEngine._only_edge_differs(a, a)
    monkeypatch.setattr(capture, "OVERLAY_SCROLLBARS", False)
    assert not capture.CaptureEngine._only_edge_differs(a, b)
