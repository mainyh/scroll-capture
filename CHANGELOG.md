# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.11.2] - 2027-01-02

### Changed
- The downloads now include the full license texts of all bundled components (`licenses/`), and the third-party
  notices also list OpenSSL, libffi, bzip2, ncurses, Mesa, LLVM and the sources of two icons.

## [0.11.1] - 2026-12-28

### Fixed
- macOS: a capture could end too early, without a warning, on pages where a whole screen changes only near
  the right edge (for example a right-aligned column of numbers).
- macOS: the top 28 points of full-screen and borderless windows were left out of the capture.
- macOS: the app could fail to start on macOS 13.0-13.2 because it bundled a numpy built for macOS 14.
  Other bundled libraries (PySide6, X11) were also built for macOS 14 or 15; they are replaced or removed, and the
  build now checks that every bundled binary supports macOS 13. Not tested on a real macOS 13 or 14 system.
- macOS: the Accessibility request now shows the system prompt, and the message explains how to add the app
  when it is missing from the list.

## [0.11.0] - 2026-12-28

### Added
- macOS port (beta) for Apple Silicon and Intel, macOS 13 or later: same picker, scroll-area detection,
  stitching and editor. Needs the Screen Recording and Accessibility permissions. Not yet tested on Retina or
  multi-display Macs.

## [0.10.0] - 2026-12-28

### Added
- "Fast capture" setting (off by default): takes each frame as soon as the content has moved
  and settled instead of always waiting the full frame delay. Speeds up apps that scroll
  without animation; results may be misaligned in apps that draw content late.

### Changed
- Faster stitching: overlap search scores every shift at once instead of looping per row
  offset, frame signatures computed while capturing are reused, and frame comparison and
  floating-element detection do less work (stitching time roughly halved).
- Multi-monitor: a window spanning two monitors is captured whole; the region is clipped
  to one monitor only when part of it is off-screen.
- Multi-monitor: the progress panel moves to another monitor when the capture region fills
  its own monitor, and the result editor opens on the monitor the capture came from.
- Picker: only the monitors whose highlight changed are repainted, and the window list is
  cached briefly instead of being re-enumerated on every mouse move.

## [0.9.2] - 2026-11-11

### Changed
- Main window hint now reads "Press Start Capture, then pick a window".
- Release workflow can sign `ScrollCapture.exe` through SignPath (SignPath Foundation OSS program);
  added `CODE_SIGNING_POLICY.md` and the SignPath artifact configuration.

## [0.9.1] - 2026-11-11

### Fixed
- Multi-monitor (especially mixed DPI): the window highlight in the picker could be drawn at
  the wrong position/size. Each overlay is now created on its own monitor, pinned to the
  monitor's exact physical rectangle, and maps coordinates from its actual native window rect.
  Monitors are matched to Qt screens by device name or position instead of list order.

### Changed
- Clearer picker highlight: thicker border with a dark halo, light tint inside the selected
  window, and the hint shown only on the monitor under the cursor.

## [0.9.0] - 2026-11-11

First public beta.

### Added
- Scrolling capture of any Windows app: pick a window by clicking, or drag a custom area.
- Automatic scroll-area detection (child window under the cursor + test scroll).
- Seamless stitching: per-row band hashing with tolerant fallback, sticky header/footer removal,
  floating-element handling, scrollbar trimming.
- Progress panel (excluded from capture) with Stop (`Esc`) and Cancel.
- Result editor with crop (8 handles), undo, original, fit/100% zoom, save, save as, copy.
- PNG (default) and JPG export; PNG capture metadata; JPG height limit handling (save as PNG or split).
- Global hotkey `Ctrl+Shift+S` (configurable), settings dialog, Korean/English UI.
- Pretendard UI font (bundled, SIL OFL 1.1), consistent light/dark design tokens and line icons.
- Single-instance app, log file in `%APPDATA%\ScrollCapture`.
- Portable single-file `ScrollCapture.exe` built with PyInstaller; GitHub Actions CI and release workflow.

[0.11.2]: https://github.com/mainyh/scroll-capture/releases/tag/v0.11.2
[0.11.1]: https://github.com/mainyh/scroll-capture/releases/tag/v0.11.1
[0.11.0]: https://github.com/mainyh/scroll-capture/releases/tag/v0.11.0
[0.10.0]: https://github.com/mainyh/scroll-capture/releases/tag/v0.10.0
[0.9.2]: https://github.com/mainyh/scroll-capture/releases/tag/v0.9.2
[0.9.1]: https://github.com/mainyh/scroll-capture/releases/tag/v0.9.1
[0.9.0]: https://github.com/mainyh/scroll-capture/releases/tag/v0.9.0
