"""PeriCharge desktop UI, system tray and background polling."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from dataclasses import dataclass

from PySide6.QtCore import QSettings, Qt, QThread, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .autostart import repair_autostart_if_registered, set_autostart
from .mouse import BatteryStabilizer, read_m602ks_battery

POLL_INTERVAL_SECONDS = 45
LOGGER = logging.getLogger(__name__)


def configure_logging() -> None:
    """Write a small rotating diagnostic log without requiring a console window."""
    try:
        log_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PeriCharge" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            log_dir / "PeriCharge.log", maxBytes=512_000, backupCount=2, encoding="utf-8"
        )
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            handlers=[handler],
            force=True,
        )
    except OSError:
        # Diagnostics must never prevent the battery monitor from starting.
        logging.basicConfig(level=logging.WARNING)


@dataclass(frozen=True, slots=True)
class MouseStatus:
    percent: int | None
    charging: bool = False
    fresh: bool = False
    detected: bool = False
    usb_connected: bool = False
    error: str | None = None


class BatteryWorker(QThread):
    updated = Signal(object)

    def __init__(self, interval: int = POLL_INTERVAL_SECONDS, parent=None):
        super().__init__(parent)
        self.interval = interval
        self._stop_event = threading.Event()
        self._last_percent: int | None = None
        self._stabilizer = BatteryStabilizer()

    def stop(self) -> None:
        self._stop_event.set()
        self.wait(2500)

    def run(self) -> None:
        while not self._stop_event.is_set():
            try:
                reading = read_m602ks_battery()
                if reading is not None:
                    self._last_percent = self._stabilizer.update(reading.percent)
                    LOGGER.info(
                        "UI accepted battery: cycle median=%d%%; 3-cycle median=%d%%; inliers=%d/%d; raw=%s",
                        reading.percent,
                        self._last_percent,
                        reading.confirmed_samples,
                        len(reading.sample_values),
                        reading.sample_values,
                    )
                    status = MouseStatus(
                        percent=self._last_percent,
                        charging=reading.charging,
                        fresh=True,
                        detected=True,
                        usb_connected=reading.usb_connected,
                    )
                else:
                    status = MouseStatus(
                        percent=self._last_percent,
                        fresh=False,
                        detected=False,
                        error="Мышь спит, приёмник не ответил или показание не прошло проверку совпадения.",
                    )
            except Exception as exc:  # Keep the UI alive if the USB reader fails.
                status = MouseStatus(
                    percent=self._last_percent,
                    fresh=False,
                    detected=False,
                    error=str(exc),
                )

            self.updated.emit(status)
            self._stop_event.wait(self.interval)


class MainWindow(QMainWindow):
    def __init__(self, start_minimized: bool = False):
        super().__init__()
        self.settings = QSettings("MrBrein", "PeriCharge")
        self._allow_close = False
        self._mouse_status = MouseStatus(percent=None)
        self._mouse_is_on_cable = False
        self._build_ui()
        self._build_tray()

        self.worker = BatteryWorker()
        self.worker.updated.connect(self._on_mouse_update)
        self.worker.start()

        try:
            autostart_enabled = repair_autostart_if_registered()
            LOGGER.info("Autostart registry entry checked/repaired: %s", autostart_enabled)
        except OSError:
            autostart_enabled = False
            LOGGER.exception("Could not verify or repair the Windows autostart entry")
        self.autostart_checkbox.setChecked(autostart_enabled)
        self.autostart_checkbox.toggled.connect(self._on_autostart_toggled)
        if start_minimized:
            self.hide()
        else:
            self.show()

    def _build_ui(self) -> None:
        self.setWindowTitle("PeriCharge — Redragon M602-KS")
        self.setWindowIcon(create_app_icon())
        self.setMinimumSize(430, 230)
        self.resize(500, 290)

        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(14)

        heading = QLabel("PeriCharge")
        heading.setStyleSheet("font-size: 23px; font-weight: 700;")
        subtitle = QLabel("Мониторинг заряда Redragon M602-KS")
        subtitle.setStyleSheet("color: #777; font-size: 12px;")
        layout.addWidget(heading)
        layout.addWidget(subtitle)

        mouse_card = QFrame()
        mouse_card.setFrameShape(QFrame.Shape.StyledPanel)
        mouse_card.setStyleSheet("QFrame { border: 1px solid #bdbdbd; border-radius: 9px; }")
        mouse_layout = QVBoxLayout(mouse_card)
        mouse_layout.setContentsMargins(16, 14, 16, 14)
        title_row = QHBoxLayout()
        mouse_title = QLabel("Redragon M602-KS")
        mouse_title.setStyleSheet("font-size: 15px; font-weight: 600; border: none;")
        self.mouse_percent = QLabel("— %")
        self.mouse_percent.setStyleSheet("font-size: 25px; font-weight: 700; border: none;")
        title_row.addWidget(mouse_title)
        title_row.addStretch(1)
        title_row.addWidget(self.mouse_percent)
        mouse_layout.addLayout(title_row)
        self.mouse_detail = QLabel("Ожидание данных от USB-приёмника…")
        self.mouse_detail.setStyleSheet("color: #777; border: none;")
        mouse_layout.addWidget(self.mouse_detail)
        layout.addWidget(mouse_card)

        self.autostart_checkbox = QCheckBox("Автоматический запуск при старте системы")
        layout.addWidget(self.autostart_checkbox)
        note = QLabel(
            "Закрытие окна сворачивает приложение в системный трей. Для завершения используйте меню значка."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #777; font-size: 11px;")
        layout.addWidget(note)
        layout.addStretch(1)

        version = QLabel(f"PeriCharge {__version__}")
        version.setAlignment(Qt.AlignmentFlag.AlignRight)
        version.setStyleSheet("color: #888; font-size: 10px;")
        layout.addWidget(version)
        self.setCentralWidget(root)

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(create_app_icon(), self)
        self.tray.setToolTip("PeriCharge\nМышь: поиск устройства…")

        menu = QMenu()
        open_action = QAction("Открыть PeriCharge", self)
        settings_action = QAction("Настройки", self)
        exit_action = QAction("Выход", self)
        open_action.triggered.connect(self.show_and_activate)
        settings_action.triggered.connect(self.show_settings)
        exit_action.triggered.connect(self.exit_application)
        menu.addAction(open_action)
        menu.addAction(settings_action)
        menu.addSeparator()
        menu.addAction(exit_action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_mouse_update(self, status: MouseStatus) -> None:
        self._mouse_status = status
        # Charging is false at 100%, but the receiver still reports USB mode.
        self._mouse_is_on_cable = bool(status.usb_connected)
        if status.percent is None:
            self.mouse_percent.setText("— %")
            self.mouse_detail.setText(
                status.error or "Мышь пока не ответила. Проверьте приёмник и разбудите мышь."
            )
            tooltip = "PeriCharge\nRedragon M602-KS: нет данных"
        else:
            self.mouse_percent.setText(f"{status.percent} %")
            if status.fresh:
                if status.charging:
                    detail = "Подключена кабелем; идёт зарядка"
                elif status.detected and self._mouse_is_on_cable:
                    detail = "Подключена кабелем; заряд 100%"
                else:
                    detail = "Подключена по радиоканалу 2.4 GHz"
                tooltip_state = "Подтверждённое значение · медиана 3 циклов"
            else:
                detail = "Последнее подтверждённое значение; новый ответ не прошёл проверку"
                tooltip_state = "Последнее значение"
            self.mouse_detail.setText(detail)
            tooltip = f"PeriCharge\nRedragon M602-KS: {status.percent}%\n{tooltip_state}"
            if status.charging:
                tooltip += " · зарядка"
        self.tray.setToolTip(tooltip[:127])

    def _on_autostart_toggled(self, enabled: bool) -> None:
        try:
            set_autostart(enabled)
            self.settings.setValue("autostart", enabled)
        except Exception as exc:
            QMessageBox.warning(self, "PeriCharge", f"Не удалось изменить автозапуск:\n{exc}")
            self.autostart_checkbox.blockSignals(True)
            self.autostart_checkbox.setChecked(not enabled)
            self.autostart_checkbox.blockSignals(False)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_and_activate()

    def show_and_activate(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def show_settings(self) -> None:
        self.show_and_activate()
        self.autostart_checkbox.setFocus()

    def exit_application(self) -> None:
        self._allow_close = True
        self.worker.stop()
        self.tray.hide()
        QApplication.quit()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._allow_close:
            event.accept()
        else:
            self.hide()
            event.ignore()


def create_app_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#333333"), 4))
    painter.setBrush(QColor("#4C9A65"))
    painter.drawRoundedRect(9, 17, 42, 30, 6, 6)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#333333"))
    painter.drawRoundedRect(51, 25, 5, 14, 2, 2)
    painter.setBrush(QColor("white"))
    painter.drawRoundedRect(15, 23, 7, 18, 2, 2)
    painter.end()
    return QIcon(pixmap)


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--minimized", action="store_true")
    args, qt_args = parser.parse_known_args()

    configure_logging()
    LOGGER.info("Starting PeriCharge %s", __version__)
    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName("PeriCharge")
    app.setOrganizationName("MrBrein")
    app.setQuitOnLastWindowClosed(False)

    if not QSystemTrayIcon.isSystemTrayAvailable():
        QMessageBox.critical(
            None,
            "PeriCharge",
            "Системный трей недоступен. Приложение не может работать в фоновом режиме.",
        )
        return 2

    window = MainWindow(start_minimized=args.minimized)
    exit_code = app.exec()
    LOGGER.info("PeriCharge stopped with exit code %d", exit_code)
    return exit_code
