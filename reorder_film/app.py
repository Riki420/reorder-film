"""Avvio dell'applicazione."""

from __future__ import annotations

import faulthandler
import logging
import os
import sys
import threading
import time
import traceback
from pathlib import Path

from PySide6.QtCore import Qt, QtMsgType, QTimer, qInstallMessageHandler
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMessageBox

from . import APP_NAME, APP_VERSION
from .config import Settings, app_data_dir
from .gui import theme
from .gui.main_window import MainWindow
from .gui.splash import Splash
from .gui.widgets import app_icon

CHECK_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 18 18">'
    '<path d="M4 9.5l3.2 3.2L14 5.8" fill="none" stroke="#1a1204" stroke-width="2.4" '
    'stroke-linecap="round" stroke-linejoin="round"/></svg>'
)


ARROW_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12">'
    f'<path d="M2.5 4.5L6 8l3.5-3.5" fill="none" stroke="{theme.GOLD}" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round"/></svg>'
)


def _stylesheet() -> str:
    check = app_data_dir() / "check.svg"
    arrow = app_data_dir() / "arrow.svg"
    check.write_text(CHECK_SVG, encoding="utf-8")
    arrow.write_text(ARROW_SVG, encoding="utf-8")
    return theme.STYLESHEET.replace("__CHECK__", check.as_posix()).replace("__ARROW__", arrow.as_posix())


_last_dialog = 0.0


def _setup_crash_log() -> Path:
    """Scrive errori Python, avvisi di Qt e crash nativi in %APPDATA%\\ReorderFilm\\errori.log."""
    path = app_data_dir() / "errori.log"
    try:
        if path.exists() and path.stat().st_size > 2 * 1024 * 1024:
            path.replace(path.with_suffix(".old.log"))
    except OSError:
        pass
    log_file = open(path, "a", encoding="utf-8", buffering=1)  # noqa: SIM115 - resta aperto per tutta l'esecuzione
    log_file.write(f"\n===== Avvio {APP_NAME} {APP_VERSION} - {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
    faulthandler.enable(log_file)
    # Nell'.exe senza console stdout/stderr non esistono: li mandiamo al registro
    if sys.stderr is None:
        sys.stderr = log_file
    if sys.stdout is None:
        sys.stdout = log_file
    logging.basicConfig(stream=log_file, level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    def excepthook(exc_type, exc, tb) -> None:
        global _last_dialog
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        log_file.write(f"{time.strftime('%H:%M:%S')} ERRORE NON GESTITO\n{text}\n")
        app = QApplication.instance()
        if app and threading.current_thread() is threading.main_thread() and time.time() - _last_dialog > 10:
            _last_dialog = time.time()
            QMessageBox.warning(
                None, APP_NAME,
                f"Si è verificato un errore imprevisto, ma puoi continuare a lavorare.\n\n{exc}\n\n"
                f"I dettagli sono stati salvati in:\n{path}",
            )

    def thread_hook(args) -> None:
        text = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
        log_file.write(f"{time.strftime('%H:%M:%S')} ERRORE NEL THREAD {args.thread.name if args.thread else ''}\n{text}\n")

    def qt_handler(mode, _context, message) -> None:
        if mode in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
            log_file.write(f"{time.strftime('%H:%M:%S')} Qt: {message}\n")
            log_file.flush()

    sys.excepthook = excepthook
    threading.excepthook = thread_hook
    qInstallMessageHandler(qt_handler)
    return path


STALL_S = 8.0  # la finestra ferma da così tanto: si annota dove è bloccata


def start_watchdog(log_path: Path, stall_s: float = STALL_S) -> QTimer:
    """Il «registratore di blocchi»: se la finestra smette di rispondere, scrive nel registro
    il punto in cui è ferma (tutti i thread), così si può correggere. Ritorna il battito,
    che va tenuto in vita."""
    beat = [time.monotonic()]
    heart = QTimer()
    heart.setInterval(500)
    heart.timeout.connect(lambda: beat.__setitem__(0, time.monotonic()))
    heart.start()

    def watch() -> None:
        reported = 0.0
        while True:
            time.sleep(1.0)
            stalled = time.monotonic() - beat[0]
            if stalled > stall_s and beat[0] != reported:
                reported = beat[0]  # un blocco si annota una volta sola
                try:
                    with open(log_path, "a", encoding="utf-8") as f:
                        f.write(f"{time.strftime('%H:%M:%S')} BLOCCO: la finestra non risponde da "
                                f"{stalled:.0f} s. Dove si trova:\n")
                        f.flush()
                        faulthandler.dump_traceback(file=f, all_threads=True)
                        f.write("\n")
                except OSError:
                    pass

    threading.Thread(target=watch, name="registratore-blocchi", daemon=True).start()
    return heart


def _apply_text_size() -> None:
    """«Dimensione del testo» delle Impostazioni: ingrandisce tutta la finestra (vale dall'avvio)."""
    try:
        scale = float(Settings.load().extra.get("scala_testo", 1.0))
    except Exception:  # noqa: BLE001 - impostazioni illeggibili: dimensione normale
        scale = 1.0
    if scale > 1.0 and "QT_SCALE_FACTOR" not in os.environ:
        os.environ["QT_SCALE_FACTOR"] = f"{min(scale, 1.5):.2f}"


def main() -> int:
    log_path = _setup_crash_log()
    if sys.platform == "win32":
        # Icona corretta nella barra delle applicazioni
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ReorderFilm.App")
        except (AttributeError, OSError):
            pass

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    _apply_text_size()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    theme.load_fonts()
    font = QFont(theme.text_family())
    font.setPointSize(10)
    app.setFont(font)
    app.setWindowIcon(app_icon())
    app.setStyleSheet(_stylesheet())
    app._watchdog = start_watchdog(log_path)  # noqa: SLF001 - resta in vita con l'app

    # la schermata di avvio, subito: intanto si prepara la finestra e si apre la collezione
    splash = Splash()
    splash.show()
    app.processEvents()
    window = MainWindow()
    try:
        window.setWindowOpacity(0.0)  # entra in dissolvenza quando lo splash sfuma
        window.show()
        splash.finish(window, lambda: not window.opening_collection or bool(window.model.movies)
                      or not window.busy)
    except Exception:  # noqa: BLE001 - lo splash è un di più: la finestra deve comparire comunque
        window.setWindowOpacity(1.0)
        window.show()
        splash.close()
    return app.exec()
