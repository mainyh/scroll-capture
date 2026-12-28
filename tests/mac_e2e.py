"""End-to-end check on a real macOS desktop (run by .github/workflows/macos.yml).

    python tests/mac_e2e.py OUTPUT_DIR

Needs screen recording and accessibility permission. It takes over mouse and
keyboard for about a minute, drives the real app (global hotkey, click on a
window, scroll, stitch, save) and compares the result with the known page.
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image

PAGE_W, PAGE_H, VIEW_H = 700, 3200, 560


def make_page() -> np.ndarray:
    """Gray 'text' (gray survives display color profiles) with blank gaps."""
    rng = np.random.default_rng(1)
    page = np.full((PAGE_H, PAGE_W), 255, np.uint8)
    y = 10
    while y < PAGE_H - 30:
        page[y:y + 14, 30:600] = np.repeat(rng.choice([0, 90, 255], (7, 285)), 2, 0).repeat(2, 1)
        y += 14 + int(rng.integers(6, 40))
    return page


def show_page(path: str) -> None:
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import QApplication, QLabel, QScrollArea
    app = QApplication([])
    label = QLabel()
    label.setPixmap(QPixmap(path))
    area = QScrollArea()
    area.setWindowTitle("e2e page")
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    area.setWidget(label)
    area.setGeometry(200, 120, PAGE_W + 20, VIEW_H)
    area.show()
    area.verticalScrollBar().setValue(700)      # the capture has to go back to the top
    app.exec()


def main(out: Path) -> None:
    os.environ["HOME"] = tempfile.mkdtemp()     # keep the runner's / user's settings untouched
    import Quartz
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox, QTabWidget

    from scrollcapture.controller import Controller
    from scrollcapture.core import capture, native
    from scrollcapture.core.region import detect_scroll_region
    from scrollcapture.i18n import set_language
    from scrollcapture.settings import Settings
    from scrollcapture.ui import theme

    failures: list[str] = []

    def check(name: str, ok: bool, info="") -> None:
        print(("ok    " if ok else "FAIL  ") + name, info, flush=True)
        if not ok:
            failures.append(name)

    def shot(name: str) -> None:
        subprocess.run(["screencapture", "-x", str(out / f"{name}.png")], check=False)

    print("permissions missing:", native.missing_permissions())
    print("monitors:", native.monitors())
    app = QApplication([])
    set_language("ko")
    theme.install(app)

    def spin(seconds: float, until=lambda: False) -> bool:
        end = time.monotonic() + seconds
        while time.monotonic() < end and not until():
            loop = QEventLoop()
            QTimer.singleShot(30, loop.quit)
            loop.exec()
        return until()

    def find(title: str):
        return next((w for w in native.enum_top_windows(os.getpid()) if title in w.title), None)

    page = make_page()
    page_png = Path(tempfile.mkdtemp()) / "page.png"
    Image.fromarray(page).save(page_png)
    child = subprocess.Popen([sys.executable, __file__, "--page", str(page_png)])
    procs = [child]

    def matches(img: np.ndarray) -> tuple[bool, str]:
        """The page must appear in the result unscaled, complete and in order."""
        scale = round(img.shape[1] / (PAGE_W + 20)) or 1
        g = img[::scale, ::scale, 1].astype(int)
        for y0 in range(max(1, g.shape[0] - PAGE_H + 1)):
            part = g[y0:y0 + PAGE_H, 30:600]
            if part.shape[0] == PAGE_H and np.abs(part[:60] - page[:60, 30:600]).mean() < 25:
                d = np.abs(part - page[:, 30:600])
                return bool((d > 60).mean() < 0.001), f"offset {y0} differing {(d > 60).mean():.5f} size {img.shape}"
        return False, f"page not found, size {img.shape}"

    try:
        check("page window listed", spin(20, lambda: find("e2e page") is not None))
        spin(1)
        win = find("e2e page")
        print("window:", win)

        # --- the whole app: hotkey -> pick by click -> detect -> capture -> save
        s = Settings()
        s.save_dir = str(out)
        s.save_instantly = True
        s.filename_pattern = "app_result"
        errors: list[str] = []
        QMessageBox.warning = lambda *a: errors.append(str(a[-1]))
        QMessageBox.information = lambda *a: errors.append(str(a[-1]))
        ctl = Controller(s)
        ctl.show()
        spin(1.5)
        shot("1_main")
        for down in (True, False):
            ev = Quartz.CGEventCreateKeyboardEvent(None, 1, down)
            Quartz.CGEventSetFlags(ev, Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskShift)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
        hot = spin(4, lambda: ctl._picker is not None and bool(ctl._picker._overlays))
        check("global hotkey opens the picker", hot, errors)
        if not hot:
            ctl.pick("window", then_capture=True)
            spin(4, lambda: ctl._picker is not None and bool(ctl._picker._overlays))
        native.set_cursor_pos(*win.rect.center)
        spin(1.2)
        shot("2_picker")
        hover = ctl._picker.hover if ctl._picker else None
        check("picker highlights the window", hover is not None and hover.hwnd == win.hwnd, hover)
        if ctl._picker:
            check("overlays cover the displays",
                  [native.own_window_rect(int(o.winId())) for o in ctl._picker._overlays]
                  == [m.rect for m in native.monitors()])
        x, y = win.rect.center
        for kind in (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp):
            ev = Quartz.CGEventCreateMouseEvent(None, kind, (x, y), 0)
            Quartz.CGEventSetFlags(ev, 0)       # Control from the hotkey would make it a right click
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
            spin(0.1)
        check("capture starts", spin(15, lambda: ctl.state == "capturing"), (ctl.state, errors))
        spin(1.5)
        shot("3_capturing")
        check("progress panel visible", ctl.hud.isVisible())
        result = out / "app_result.png"
        check("result saved", spin(60, result.exists), errors)
        spin(1)
        print("region:", ctl.target.region_rel if ctl.target else None)
        if result.exists():
            check("result is the complete page", *matches(np.asarray(Image.open(result).convert("RGB"))))

        # --- a native AppKit text view, normal and fast
        doc = Path(tempfile.mkdtemp()) / "e2e_text.txt"
        # digits only: the spelling checker would add underlines while capturing
        rng = np.random.default_rng(2)
        doc.write_text("\n".join(f"{i:04d}  " + " ".join(map(str, rng.integers(10, 99999, 1 + i % 7)))
                                 for i in range(260)))
        subprocess.run(["open", "-a", "TextEdit", str(doc)], check=True)
        spin(20, lambda: find("e2e_text") is not None)
        spin(2)
        win = find("e2e_text")
        check("TextEdit window listed", win is not None)
        if win:
            native.activate_window(win.hwnd)
            anchor = native.client_rect(win.hwnd).center
            t = time.monotonic()
            region = detect_scroll_region(win.hwnd, anchor)
            print("TextEdit", win.rect, "AX", native.child_rect_at(win.hwnd, *anchor), "region", region,
                  f"{time.monotonic() - t:.1f}s")
            imgs = []
            for fast in (False, True):
                t = time.monotonic()
                res = capture.CaptureEngine(region, anchor, capture.CaptureOptions(fast=fast)).run()
                Image.fromarray(res.image).save(out / f"textedit_fast{int(fast)}.png")
                check(f"TextEdit capture fast={fast}", res.gaps == 0 and res.reason == "end" and res.frames > 3,
                      (res.reason, res.frames, res.gaps, res.image.shape, f"{time.monotonic() - t:.1f}s"))
                imgs.append(res.image)
            check("fast result equals normal result", imgs[0].shape == imgs[1].shape
                  and (np.abs(imgs[0].astype(int) - imgs[1]) > 40).mean() < 0.001, [i.shape for i in imgs])
            # --- full screen: no title bar, nothing may be cut off at the top
            import ApplicationServices as AX

            from scrollcapture.core import macutils
            AX.AXUIElementSetAttributeValue(macutils._ax_window(win.hwnd), "AXFullScreen", True)
            spin(4)
            full = native.window_rect(win.hwnd)
            check("window is full screen", full.width == native.monitors()[0].rect.width, full)
            shot("8_fullscreen")
            check("full-screen window has no title bar", native.client_rect(win.hwnd) == full,
                  native.client_rect(win.hwnd))
            anchor = full.center
            ax, region = native.child_rect_at(win.hwnd, *anchor), detect_scroll_region(win.hwnd, anchor)
            check("full-screen region starts at the top of the document", ax is not None and region.top == ax.top,
                  (ax, region))
        shot("4_end")
        subprocess.run(["pkill", "-x", "TextEdit"], check=False)

        # --- look of the remaining windows
        from scrollcapture.ui.editor_window import EditorWindow
        from scrollcapture.ui.settings_dialog import SettingsDialog
        ed = EditorWindow(np.repeat(page[:, :, None], 3, 2), "e2e page", s, near=(100, 100))
        ed.show()
        ed.raise_()
        dlg = SettingsDialog(s, ctl.main)
        for i in range(dlg.findChild(QTabWidget).count()):
            spin(0.8)
            if i == 0:
                shot("6_editor")
                dlg.show()
                dlg.raise_()
            dlg.findChild(QTabWidget).setCurrentIndex(i)
            spin(0.5)
            shot(f"7_settings{i}")
    finally:
        for p in procs:
            p.kill()
        subprocess.run(["pkill", "-x", "TextEdit"], check=False)
    print("FAILED: " + ", ".join(failures) if failures else "all checks passed", flush=True)
    os._exit(1 if failures else 0)


if __name__ == "__main__":
    if sys.argv[1] == "--page":
        show_page(sys.argv[2])
    else:
        target = Path(sys.argv[1]).resolve()
        target.mkdir(parents=True, exist_ok=True)
        main(target)
