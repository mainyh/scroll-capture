"""Fail when a binary inside a macOS app needs a newer macOS than the app declares.

    python tools/check_macos_min.py dist/ScrollCapture.app
"""
import platform
import plistlib
import sys
from pathlib import Path

from macholib.mach_o import CPU_TYPE_NAMES, LC_BUILD_VERSION, LC_VERSION_MIN_MACOSX
from macholib.MachO import MachO


MAGICS = {bytes.fromhex(m) for m in ("cffaedfe", "cefaedfe", "feedfacf", "feedface", "cafebabe", "cafebabf")}


def min_versions(path: Path):
    for header in MachO(str(path)).headers:
        if CPU_TYPE_NAMES.get(header.header.cputype) not in (platform.machine(), platform.machine().upper()):
            continue        # other half of a universal binary
        for load, cmd, _ in header.commands:
            if load.cmd in (LC_BUILD_VERSION, LC_VERSION_MIN_MACOSX):
                v = int(cmd.minos if load.cmd == LC_BUILD_VERSION else cmd.version)
                yield v >> 16, (v >> 8) & 0xFF


def main(app: Path) -> int:
    with open(app / "Contents" / "Info.plist", "rb") as f:
        declared = tuple(map(int, plistlib.load(f)["LSMinimumSystemVersion"].split(".")))[:2]
    checked, bad = 0, []
    for p in sorted(app.rglob("*")):
        if p.is_symlink() or not p.is_file():
            continue
        with open(p, "rb") as f:
            if f.read(4) not in MAGICS:
                continue
        versions = list(min_versions(p))
        checked += bool(versions)
        bad += [f"{p.relative_to(app)} needs macOS {a}.{b}" for a, b in versions if (a, b) > declared]
    print(f"{checked} binaries checked, declared minimum {declared}")
    print("\n".join(bad))
    return 1 if bad or not checked else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
