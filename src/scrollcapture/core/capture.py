"""Scroll-and-grab loop: drives the target window with mouse-wheel input and
collects overlapping frames, then stitches them."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from . import stitcher
from .grabber import Grabber
from .native import OVERLAY_SCROLLBARS, Rect, WHEEL_DELTA, get_cursor_pos, send_wheel, set_cursor_pos

log = logging.getLogger(__name__)

MAX_FRAMES = 600
MAX_NOTCHES = 40


@dataclass
class CaptureOptions:
    start_from_top: bool = True
    frame_delay_ms: int = 250
    settle_timeout_ms: int = 1000
    max_height: int = 30000
    notches: int = 0            # 0 = automatic
    remove_sticky: bool = True
    fast: bool = False          # take a frame before the full delay once it looks settled


@dataclass
class CaptureControl:
    """Shared flags the UI thread flips to stop or cancel a running capture."""
    stop: bool = False
    cancel: bool = False


@dataclass
class CaptureOutcome:
    image: np.ndarray | None
    reason: str                 # end | stopped | max_height | cancelled | max_frames
    frames: int = 0
    gaps: int = 0
    info: dict = field(default_factory=dict)


ProgressFn = Callable[[int, int], None]   # (frames, height_px)


POLL_S = 0.03            # screen polling interval while waiting for the view to settle
EARLY_STABLE_S = 0.09    # unchanged this long after moving -> accept before the full delay


EDGE_PX = 48             # right edge where a scrollbar can be
THUMB_PX = 36            # widest overlay scrollbar thumb (12 pt at 2 px per pt, plus margin)


def _content_moved(a: np.ndarray, b: np.ndarray) -> bool:
    """Whether the page itself changed, ignoring the right edge: a scrollbar thumb
    can move well before the content is repainted."""
    w = a.shape[1]
    keep = w - min(EDGE_PX, w // 4)
    return not stitcher.nearly_identical(a[:, :keep], b[:, :keep])


def _only_scrollbar_faded(a: np.ndarray, b: np.ndarray) -> bool:
    """Whether the frames differ just by an overlay scrollbar fading in or out in place.

    The thumb is one translucent gray bar at the right edge, so every pixel under it
    changes by the same linear blend. Scrolled content does not: some of its pixels get
    lighter while others get darker, or it changes in several separate pieces. A thumb
    that moved also counts as a difference, because then the page did scroll.
    """
    if a.shape != b.shape or _content_moved(a, b):
        return False
    edge = min(EDGE_PX, a.shape[1] // 4)
    if edge == 0:
        return False
    sa, sb = a[:, -edge:].astype(np.float32), b[:, -edge:].astype(np.float32)
    diff = (np.abs(sa - sb) > 4).any(axis=2)
    if not diff.any():
        return True
    rows, cols = np.flatnonzero(diff.any(axis=1)), np.flatnonzero(diff.any(axis=0))
    y0, y1, x0, x1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    if x1 - x0 > THUMB_PX or y1 - y0 < x1 - x0 or diff[y0:y1, x0:x1].mean() < 0.8:
        return False
    va, vb = sa[y0:y1, x0:x1][diff[y0:y1, x0:x1]].ravel(), sb[y0:y1, x0:x1][diff[y0:y1, x0:x1]].ravel()
    # Median-based levels: the antialiased rim of the thumb must not spoil the fit.
    if np.percentile(va, 90) - np.percentile(va, 10) <= 10:
        gain = 1.0
    else:
        gain = float(np.polyfit(va, vb, 1)[0])
        if not 0.15 <= gain <= 7:
            return False
    rest = vb - gain * va
    return float((np.abs(rest - np.median(rest)) <= 12 * max(1.0, gain)).mean()) >= 0.8


def wait_stable(grab: Grabber, rect: Rect, delay_ms: int, settle_ms: int,
                ref: np.ndarray | None = None) -> np.ndarray:
    """Wait for the view to settle after a scroll and return a stable frame.

    Without ``ref``: wait ``delay_ms``, then grab until two consecutive frames match.
    With ``ref`` (the frame before the scroll; fast capture only): poll during the
    delay and return as soon as the content has moved away from ``ref`` and stayed
    unchanged for ``EARLY_STABLE_S``. If the content does not move or keeps changing,
    the full delay applies. This can miss content that is painted in several steps,
    so it must stay opt-in.
    """
    delay_s = delay_ms / 1000
    if ref is None or delay_s <= POLL_S + EARLY_STABLE_S:
        time.sleep(delay_s)
        a = grab.grab(rect)
    else:
        delay_end = time.monotonic() + delay_s
        time.sleep(POLL_S)
        a = grab.grab(rect)
        since = time.monotonic()
        moved = _content_moved(a, ref)
        while True:
            now = time.monotonic()
            if now >= delay_end:
                break
            time.sleep(min(POLL_S, delay_end - now))
            b = grab.grab(rect)
            now = time.monotonic()
            if stitcher.nearly_identical(a, b, tol=0.0002):
                if moved and now - since >= EARLY_STABLE_S:
                    return b
            else:
                since = now
                moved = _content_moved(b, ref)
            a = b
    deadline = time.monotonic() + settle_ms / 1000
    while time.monotonic() < deadline:
        time.sleep(0.06)
        b = grab.grab(rect)
        if stitcher.nearly_identical(a, b, tol=0.0002):
            return b
        a = b
    return a


class CaptureEngine:
    def __init__(self, region: Rect, anchor: tuple[int, int], options: CaptureOptions,
                 control: CaptureControl | None = None, on_progress: ProgressFn | None = None):
        self.region = region
        self.anchor = anchor
        self.opt = options
        self.control = control or CaptureControl()
        self.on_progress = on_progress or (lambda f, h: None)

    # ------------------------------------------------------------------ helpers
    def _wheel(self, notches: int) -> None:
        """notches > 0 scrolls down."""
        set_cursor_pos(*self.anchor)
        send_wheel(-notches * WHEEL_DELTA)

    def _stable(self, grab: Grabber, ref: np.ndarray | None = None) -> np.ndarray:
        return wait_stable(grab, self.region, self.opt.frame_delay_ms, self.opt.settle_timeout_ms,
                           ref if self.opt.fast else None)

    @staticmethod
    def _unchanged(a: np.ndarray, b: np.ndarray) -> bool:
        # Overlay scrollbars fade in and out without anything having scrolled.
        return stitcher.nearly_identical(a, b) or (OVERLAY_SCROLLBARS and _only_scrollbar_faded(a, b))

    def _scroll_to_top(self, grab: Grabber) -> None:
        prev = grab.grab(self.region)
        unchanged = 0
        for _ in range(120):
            if self.control.cancel or self.control.stop:
                return
            # Several normal-sized wheel events: some apps ignore or throttle huge deltas.
            for _ in range(8):
                self._wheel(-3)
                time.sleep(0.01)
            cur = self._stable(grab, ref=prev)
            if self._unchanged(prev, cur):
                unchanged += 1
                if unchanged >= 2:
                    return
            else:
                unchanged = 0
            prev = cur

    # ------------------------------------------------------------------ main
    def run(self) -> CaptureOutcome:
        ctl, opt = self.control, self.opt
        orig_cursor = get_cursor_pos()
        grab = Grabber()
        try:
            set_cursor_pos(*self.anchor)
            if opt.start_from_top:
                self._scroll_to_top(grab)
            if ctl.cancel:
                return CaptureOutcome(None, "cancelled")

            frames = [self._stable(grab)]
            h = frames[0].shape[0]
            sig_prev = stitcher.signature(frames[0])
            sigs = [sig_prev]
            auto = opt.notches <= 0
            notches = 1 if auto else opt.notches
            px_per_notch: float | None = None
            last_dy: int | None = None
            total = h
            same = 0
            reason = "end"
            self.on_progress(1, total)

            while True:
                if ctl.cancel:
                    return CaptureOutcome(None, "cancelled", len(frames))
                if ctl.stop:
                    reason = "stopped"
                    break
                if total >= opt.max_height:
                    reason = "max_height"
                    break
                if len(frames) >= MAX_FRAMES:
                    reason = "max_frames"
                    break

                self._wheel(notches)
                cur = self._stable(grab, ref=frames[-1])
                if self._unchanged(cur, frames[-1]):
                    same += 1
                    if same >= (3 if OVERLAY_SCROLLBARS else 2):      # nothing moved twice in a row -> bottom reached
                        break
                    continue
                same = 0

                sig = stitcher.signature(cur)
                header, footer = (stitcher.sticky_bounds(sig_prev, sig, h)
                                  if opt.remove_sticky else (0, 0))
                body = h - header - footer
                dy = stitcher.find_offset(sig_prev, sig, header, h - footer, last_dy)
                if dy is None and notches > 1:
                    # Scrolled past the overlap: go back and use a smaller step.
                    log.debug("no overlap at %d notches, backing off", notches)
                    self._wheel(-notches)
                    self._stable(grab, ref=cur)
                    notches = max(1, notches // 2)
                    if px_per_notch:
                        px_per_notch = body / (notches + 1)
                    continue
                if dy is None:
                    dy = last_dy if last_dy and last_dy < body else body

                frames.append(cur)
                sigs.append(sig)
                sig_prev = sig
                total += dy
                last_dy = dy
                if auto:
                    step = dy / notches
                    if px_per_notch is None or step > px_per_notch:
                        px_per_notch = step
                    notches = int(max(1, min(MAX_NOTCHES, (0.55 * body) // px_per_notch)))
                self.on_progress(len(frames), total)

            res = stitcher.stitch(frames, remove_sticky=opt.remove_sticky, sigs=sigs)
            img = res.image
            if img.shape[0] > opt.max_height:
                img = np.ascontiguousarray(img[: opt.max_height])
            log.info("capture %s: frames=%d -> %dx%d gaps=%d header=%d footer=%d trim=%d",
                     reason, res.frames_used, img.shape[1], img.shape[0], res.gaps,
                     res.header, res.footer, res.trim)
            return CaptureOutcome(img, reason, res.frames_used, res.gaps,
                                  {"header": res.header, "footer": res.footer, "trim": res.trim})
        finally:
            grab.close()
            set_cursor_pos(*orig_cursor)
