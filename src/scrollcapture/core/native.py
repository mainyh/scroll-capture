"""Selects the native backend: Win32 on Windows, Quartz/Accessibility on macOS.

Screen coordinates are the backend's native units: physical pixels on Windows,
points on macOS (where Qt uses the same coordinate system). Captured frames are
always in pixels, so on Retina displays a frame is larger than its rectangle.
"""
import sys

if sys.platform == "darwin":
    from .macutils import *  # noqa: F401,F403
else:
    from .win32utils import *  # noqa: F401,F403
