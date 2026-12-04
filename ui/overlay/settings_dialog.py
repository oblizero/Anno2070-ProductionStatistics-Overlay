"""Anno 2070-themed Settings dialog launched from the system tray icon."""

from __future__ import annotations

from dataclasses import replace
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.config import AppConfig
from ui.overlay.hotkey import parse_hotkey

_QT_KEY_NAMES = {
    Qt.Key.Key_Insert: "Insert",
    Qt.Key.Key_Delete: "Delete",
    Qt.Key.Key_Home: "Home",
    Qt.Key.Key_End: "End",
    Qt.Key.Key_PageUp: "PageUp",
    Qt.Key.Key_PageDown: "PageDown",
    Qt.Key.Key_Pause: "Pause",
    Qt.Key.Key_ScrollLock: "ScrollLock",
    Qt.Key.Key_Tab: "Tab",
    Qt.Key.Key_Space: "Space",
    Qt.Key.Key_Backspace: "Backspace",
}

_MODIFIER_KEYS = {
    Qt.Key.Key_Control,
    Qt.Key.Key_Shift,
    Qt.Key.Key_Alt,
    Qt.Key.Key_AltGr,
    Qt.Key.Key_Meta,
}


class HotkeyCaptureEdit(QLineEdit):
    """Click-to-capture input accepting 1-key ('F9', 'Insert') or 2-key combos ('Ctrl+Q')."""

    def __init__(self, initial: str = "Ctrl+Q", parent: QWidget | None = None) -> None:
        super().__init__(initial, parent)
        self.setReadOnly(True)
        self.setPlaceholderText("Click and press 1 key or 2-key combo...")
        self.setToolTip("Click here and press a single key (e.g. F9, Insert) or a 2-key combo (e.g. Ctrl+Q, Alt+P).")

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.clearFocus()
            return
        if key in _MODIFIER_KEYS:
            return

        # Resolve key name
        key_name = ""
        if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F12:
            key_name = f"F{key - Qt.Key.Key_F1 + 1}"
        elif Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
            key_name = chr(ord("A") + (key - Qt.Key.Key_A))
        elif Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
            key_name = chr(ord("0") + (key - Qt.Key.Key_0))
        elif key in _QT_KEY_NAMES:
            key_name = _QT_KEY_NAMES[key]
        else:
            return

        mods = event.modifiers()
        # Allow at most 1 modifier so users can bind 1-key ('F9') or 2-key combo ('Ctrl+Q')
        mod_prefix = ""
        if mods & Qt.KeyboardModifier.ControlModifier:
            mod_prefix = "Ctrl+"
        elif mods & Qt.KeyboardModifier.AltModifier:
            mod_prefix = "Alt+"
        elif mods & Qt.KeyboardModifier.ShiftModifier:
            mod_prefix = "Shift+"

        candidate = f"{mod_prefix}{key_name}"
        try:
            parse_hotkey(candidate)
            self.setText(candidate)
        except ValueError:
            pass


class SettingsDialog(QDialog):
    """Configuration dialog editing all user-facing config.json options."""

    def __init__(
        self,
        config: AppConfig,
        parent: QWidget | None = None,
        on_preview: Callable[[AppConfig], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._orig = config
        self._on_preview = on_preview
        self._result_config: AppConfig | None = None
        self.setWindowTitle("Anno 2070 Overlay — Settings")
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.WindowCloseButtonHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setFixedWidth(440)
        self._build_ui()
        self._apply_styles()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(14)

        title = QLabel("OVERLAY SETTINGS")
        title.setObjectName("SettingsTitle")
        root.addWidget(title)

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        # Hotkey
        self.hotkey_edit = HotkeyCaptureEdit(self._orig.hotkey, self)
        self.hotkey_edit.textChanged.connect(self._emit_preview)
        form.addRow("Global Hotkey:", self.hotkey_edit)

        hint = QLabel("Click field and press 1 key (e.g. F9) or 2-key combo (e.g. Ctrl+Q)")
        hint.setObjectName("HintLabel")
        form.addRow("", hint)

        # Refresh interval
        self.refresh_spin = QSpinBox(self)
        self.refresh_spin.setRange(500, 10000)
        self.refresh_spin.setSingleStep(250)
        self.refresh_spin.setSuffix(" ms")
        self.refresh_spin.setValue(self._orig.refresh_interval_ms)
        self.refresh_spin.valueChanged.connect(self._emit_preview)
        form.addRow("Refresh Interval:", self.refresh_spin)

        # Opacity slider
        op_row = QHBoxLayout()
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.opacity_slider.setRange(50, 100)
        self.opacity_slider.setValue(int(round(self._orig.opacity * 100)))
        self.opacity_val = QLabel(f"{self.opacity_slider.value()}%", self)
        self.opacity_val.setFixedWidth(42)
        self.opacity_slider.valueChanged.connect(self._on_opacity_changed)
        op_row.addWidget(self.opacity_slider, 1)
        op_row.addWidget(self.opacity_val)
        form.addRow("Window Opacity:", op_row)

        # Screen coverage slider
        cov_row = QHBoxLayout()
        self.coverage_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.coverage_slider.setRange(50, 100)
        self.coverage_slider.setValue(int(round(self._orig.screen_coverage * 100)))
        self.coverage_val = QLabel(f"{self.coverage_slider.value()}%", self)
        self.coverage_val.setFixedWidth(42)
        self.coverage_slider.valueChanged.connect(self._on_coverage_changed)
        cov_row.addWidget(self.coverage_slider, 1)
        cov_row.addWidget(self.coverage_val)
        form.addRow("Window Size:", cov_row)

        # Target process
        self.process_edit = QLineEdit(self._orig.target_process, self)
        form.addRow("Target Process:", self.process_edit)

        root.addLayout(form)

        # Buttons
        btn_row = QHBoxLayout()
        self.btn_reset = QPushButton("Reset Defaults", self)
        self.btn_reset.clicked.connect(self._on_reset_defaults)
        self.btn_cancel = QPushButton("Cancel", self)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_save = QPushButton("Save & Apply", self)
        self.btn_save.setObjectName("PrimaryButton")
        self.btn_save.clicked.connect(self._on_save)

        btn_row.addWidget(self.btn_reset)
        btn_row.addStretch()
        btn_row.addWidget(self.btn_cancel)
        btn_row.addWidget(self.btn_save)
        root.addLayout(btn_row)

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            QDialog {
                background-color: #0b1829;
                color: #e2e8f0;
                font-family: "Bahnschrift", "Segoe UI", sans-serif;
            }
            #SettingsTitle {
                font-size: 16px;
                font-weight: 700;
                letter-spacing: 1.4px;
                color: #38bdf8;
                padding-bottom: 4px;
                border-bottom: 1px solid rgba(56, 189, 248, 90);
            }
            #HintLabel {
                font-size: 11px;
                color: #94a3b8;
            }
            QLabel {
                color: #cbd5e1;
                font-size: 13px;
            }
            QLineEdit, QSpinBox {
                background-color: #0f2238;
                color: #f8fafc;
                border: 1px solid rgba(56, 189, 248, 110);
                border-radius: 5px;
                padding: 5px 8px;
                font-size: 13px;
            }
            QLineEdit:focus, QSpinBox:focus {
                border-color: #38bdf8;
            }
            QPushButton {
                background-color: #162c46;
                color: #e2e8f0;
                border: 1px solid rgba(56, 189, 248, 85);
                border-radius: 5px;
                padding: 6px 14px;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton:hover {
                border-color: #38bdf8;
                color: #ffffff;
            }
            #PrimaryButton {
                background-color: #0e7490;
                border-color: #38bdf8;
                color: #ffffff;
            }
            #PrimaryButton:hover {
                background-color: #0891b2;
            }
            """
        )

    def _on_opacity_changed(self, value: int) -> None:
        self.opacity_val.setText(f"{value}%")
        self._emit_preview()

    def _on_coverage_changed(self, value: int) -> None:
        self.coverage_val.setText(f"{value}%")
        self._emit_preview()

    def _build_current_config(self, keep_orig_process: bool = False) -> AppConfig:
        hotkey_txt = self.hotkey_edit.text().strip() or self._orig.hotkey
        try:
            parse_hotkey(hotkey_txt)
        except ValueError:
            hotkey_txt = self._orig.hotkey
        proc_txt = (
            self._orig.target_process
            if keep_orig_process
            else (self.process_edit.text().strip() or self._orig.target_process)
        )
        return replace(
            self._orig,
            hotkey=hotkey_txt,
            refresh_interval_ms=int(self.refresh_spin.value()),
            opacity=round(self.opacity_slider.value() / 100.0, 2),
            screen_coverage=round(self.coverage_slider.value() / 100.0, 2),
            target_process=proc_txt,
        )

    def _emit_preview(self) -> None:
        if self._on_preview is not None:
            self._on_preview(self._build_current_config(keep_orig_process=True))

    def _on_reset_defaults(self) -> None:
        defaults = AppConfig()
        self.hotkey_edit.setText(defaults.hotkey)
        self.refresh_spin.setValue(defaults.refresh_interval_ms)
        self.opacity_slider.setValue(int(round(defaults.opacity * 100)))
        self.coverage_slider.setValue(int(round(defaults.screen_coverage * 100)))
        self.process_edit.setText(defaults.target_process)
        self._emit_preview()

    def _on_save(self) -> None:
        self._result_config = self._build_current_config(keep_orig_process=False)
        self.accept()

    def result_config(self) -> AppConfig | None:
        return self._result_config
