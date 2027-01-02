# Third-Party Notices

ScrollCapture is licensed under the MIT License (see `LICENSE`).
The release builds bundle the following third-party components, each under its own license.
The full license texts are in the [`licenses/`](licenses) folder, which is included in the source
repository, the Windows `.zip`, the macOS `.dmg` and inside the program itself.

| Component | License | License text | Project |
|---|---|---|---|
| Qt 6 / PySide6 / Shiboken6 (Qt for Python) | LGPL-3.0 | `LGPL-3.0.txt`, `GPL-3.0.txt` | https://www.qt.io/qt-for-python |
| Python | PSF License 2.0 | `Python.txt` | https://www.python.org/ |
| NumPy | BSD-3-Clause | `NumPy-windows.txt`, `NumPy-macos.txt` | https://numpy.org/ |
| Pillow | MIT-CMU (HPND) | `Pillow-windows.txt`, `Pillow-macos.txt` | https://python-pillow.org/ |
| python-mss | MIT | `python-mss.txt` | https://github.com/BoboTiG/python-mss |
| PyObjC (macOS) | MIT | `PyObjC.txt` | https://github.com/ronaldoussoren/pyobjc |
| OpenSSL 3 | Apache-2.0 | `OpenSSL.txt` | https://www.openssl.org/ |
| libffi | MIT | `libffi.txt` | https://github.com/libffi/libffi |
| bzip2 | bzip2 license | `bzip2.txt` | https://sourceware.org/bzip2/ |
| ncurses (macOS) | MIT-style (X11) | `ncurses.txt` | https://invisible-island.net/ncurses/ |
| Mesa (Windows, `opengl32sw.dll`) | MIT | `Mesa.txt` | https://www.mesa3d.org/ |
| LLVM (Windows, part of `opengl32sw.dll`) | Apache-2.0 with LLVM exceptions | `LLVM.txt` | https://llvm.org/ |
| Pretendard (font) | SIL Open Font License 1.1 | `OFL.txt` next to the fonts | https://github.com/orioncactus/pretendard |
| Tabler Icons (GitHub icon) | MIT | `Tabler.txt` | https://github.com/tabler/tabler-icons |
| Lucide (undo icon) | ISC | `Lucide.txt` | https://github.com/lucide-icons/lucide |
| PyInstaller bootloader | GPL-2.0 with bootloader exception | `PyInstaller.txt` | https://pyinstaller.org/ |

## Qt / PySide6 (LGPL-3.0)

ScrollCapture uses the Qt libraries through PySide6. Qt, PySide6 and Shiboken6 are
Copyright (C) The Qt Company Ltd. and other contributors, and are used unmodified under the GNU Lesser
General Public License v3 (`licenses/LGPL-3.0.txt`), which supplements the GNU General Public License v3
(`licenses/GPL-3.0.txt`).

- **Versions:** 6.10.1 (Windows) and 6.9.3 (macOS), as pinned in `requirements.txt`.
- **Source code:** Qt [6.10.1](https://download.qt.io/archive/qt/6.10/6.10.1/single/) and
  [6.9.3](https://download.qt.io/archive/qt/6.9/6.9.3/single/);
  PySide6 and Shiboken6 at https://download.qt.io/official_releases/QtForPython/pyside6/.
- **Using a modified Qt:** Qt is linked dynamically. In the macOS app the libraries are in
  `ScrollCapture.app/Contents/Frameworks/PySide6`; re-sign the app after replacing them. The Windows
  `.exe` is a single file that unpacks its DLLs to a temporary folder at startup, so rebuild it with your own
  Qt/PySide6: the complete source code and build steps are in this repository (see "Build from source" in
  `README.md`). You may modify ScrollCapture and reverse engineer it to debug such changes.
- Qt itself contains third-party code under permissive licenses:
  https://doc.qt.io/qt-6/licenses-used-in-qt.html

## Pretendard

Copyright (c) 2021, Kil Hyung-jin (https://github.com/orioncactus/pretendard),
with Reserved Font Name Pretendard. Licensed under the SIL Open Font License, Version 1.1.
The unmodified font files are bundled in `src/scrollcapture/resources/fonts/` together with
the full license text (`OFL.txt`).

## Icons

- The GitHub icon is based on `brand-github` from Tabler Icons, Copyright (c) 2020-2026 Paweł Kuna. MIT License.
- The undo icon is based on `undo-2` from Lucide, Copyright (c) 2026 Lucide Icons and Contributors. ISC License.

## PyInstaller

The executable is produced with PyInstaller. Its bootloader is GPL-2.0 licensed with an
exception that allows distributing the resulting executable under any license.

## NumPy

Copyright (c) 2005-2025, NumPy Developers. BSD-3-Clause.
NumPy wheels bundle OpenBLAS (BSD-3-Clause), LAPACK and the GCC runtime libraries (GPL-3.0 with the GCC
Runtime Library Exception); their licenses are part of the NumPy license files.

## Pillow

Copyright © 1997-2011 by Secret Labs AB, © 1995-2011 by Fredrik Lundh and contributors,
© 2010 by Jeffrey A. Clark and contributors. MIT-CMU License.
Pillow wheels bundle libjpeg-turbo, libpng, zlib and other libraries under their own
permissive licenses; these are part of the Pillow license files.

## python-mss

Copyright (c) 2013-2026, Mickaël 'Tiger-222' Schoentgen. MIT License.

## PyObjC

Copyright 2002, 2003 - Bill Bumgarner, Ronald Oussoren, Steve Majewski, Lele Gaifax, et.al.
Copyright 2003-2025 - Ronald Oussoren. MIT License.

## Python

Copyright © 2001 Python Software Foundation. PSF License Agreement.
Licenses of the software included in Python: https://docs.python.org/3.11/license.html
