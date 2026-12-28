"""Platform-independent geometry and window types shared by the native backends."""
from __future__ import annotations

import os
from dataclasses import dataclass


def app_name(path: str) -> str:
    """Program name to display: ``chrome.exe`` on Windows, ``Safari`` for ``Safari.app``."""
    name = os.path.basename(path.rstrip("/")) if path else ""
    return name[:-4] if name.endswith(".app") else name


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    @property
    def center(self) -> tuple[int, int]:
        return (self.left + self.right) // 2, (self.top + self.bottom) // 2

    def is_empty(self) -> bool:
        return self.width <= 0 or self.height <= 0

    def contains(self, x: int, y: int) -> bool:
        return self.left <= x < self.right and self.top <= y < self.bottom

    def intersect(self, o: "Rect") -> "Rect":
        return Rect(max(self.left, o.left), max(self.top, o.top),
                    min(self.right, o.right), min(self.bottom, o.bottom))

    def intersects(self, o: "Rect") -> bool:
        return not self.intersect(o).is_empty()

    def translated(self, dx: int, dy: int) -> "Rect":
        return Rect(self.left + dx, self.top + dy, self.right + dx, self.bottom + dy)

    @staticmethod
    def from_points(x0: int, y0: int, x1: int, y1: int) -> "Rect":
        return Rect(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    title: str
    class_name: str
    pid: int
    exe_path: str
    rect: Rect

    @property
    def exe_name(self) -> str:
        return app_name(self.exe_path)


@dataclass(frozen=True)
class MonitorInfo:
    device: str
    rect: Rect
    work: Rect


def _area(r: Rect) -> int:
    return max(0, r.width) * max(0, r.height)


def clip_to_monitors(region: Rect, mons: list[MonitorInfo]) -> Rect:
    """Keep ``region`` as is when every pixel of it is on some monitor (a window
    spanning two monitors is captured whole). Otherwise - part of it is off-screen,
    where the grab would be black - clip it to the monitor holding most of it.
    """
    if not mons:
        return region
    covered = sum(_area(region.intersect(m.rect)) for m in mons)   # monitors never overlap
    if covered >= _area(region):
        return region
    best = max(mons, key=lambda m: _area(region.intersect(m.rect)))
    clipped = region.intersect(best.rect)
    return region if clipped.is_empty() else clipped
