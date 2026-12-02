from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QGridLayout, QMainWindow, QMessageBox, QWidget,
)

from view.widgets import CameraView, BoardView, CameraInfoPanel, GameInfoPanel

class MainWindow(QMainWindow):
    # View 门面：presenter 只和这个类打交道。

    record_toggled = Signal(bool)
    recognize_toggled = Signal(bool)
    label_changed = Signal(int)
    threshold_changed = Signal(list)     # [Y下, Cr下, Cb下, Y上, Cr上, Cb上]
    train_requested = Signal()
    new_game_requested = Signal()
    column_clicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("四子棋 · 手势识别")
        self.resize(900, 600)

        self.camera_view = CameraView()
        self.board_view = BoardView()
        self.camera_info = CameraInfoPanel()
        self.game_info = GameInfoPanel()

        layout = QGridLayout()
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.addWidget(self.camera_view, 1, 0)
        layout.addWidget(self.board_view, 0, 0)
        layout.addWidget(self.camera_info, 1, 1)
        layout.addWidget(self.game_info, 0, 1)
        layout.setColumnStretch(0, 3)
        layout.setColumnStretch(1, 2)
        layout.setRowStretch(0, 3)
        layout.setRowStretch(1, 2)

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

        self.setStyleSheet(
            "QMainWindow, QWidget { background:#0d1117; color:#e6edf3; }"
            "QGroupBox { border:1px solid #30363d; border-radius:6px; margin-top:10px; }"
            "QGroupBox::title { subcontrol-origin: margin; left:10px; padding:0 4px; }"
            "QPushButton { padding:6px 10px; }"
        )

        # 子控件信号 → 窗口信号（冒泡，presenter 不需要认识子控件）
        self.camera_info.record_toggled.connect(self.record_toggled)
        self.camera_info.recognize_toggled.connect(self.recognize_toggled)
        self.camera_info.label_changed.connect(self.label_changed)
        self.camera_info.threshold_changed.connect(self.threshold_changed)
        self.game_info.train_requested.connect(self.train_requested)
        self.game_info.new_game_requested.connect(self.new_game_requested)
        self.board_view.column_clicked.connect(self.column_clicked)

        # Space / R 等同于点“开始采集/停止采集”。用 WindowShortcut 是为了在
        # 焦点落在任何按钮/下拉框上时都能触发；训练期间由 set_training 统一禁用。
        self.record_shortcuts = []
        for key in (Qt.Key.Key_Space, Qt.Key.Key_R):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(self._toggle_recording)
            self.record_shortcuts.append(shortcut)

    # ---------- presenter -> view ----------

    def show_frame(self, crop, mask) -> None:
        """crop: 采集区域 BGR 原图；mask: segment() 返回的单通道掩膜。"""
        self.camera_view.set_frame(crop, mask)

    def show_board(self, snapshot: dict) -> None:
        self.board_view.set_state(snapshot)

    def show_camera_info(self, info: dict) -> None:
        self.camera_info.update_info(info)

    def show_game_info(self, info: dict) -> None:
        self.game_info.update_info(info)

    def set_recording(self, recording: bool) -> None:
        self.camera_info.set_recording(recording)

    def _toggle_recording(self) -> None:
        """Space/R：等价于点一次“开始采集/停止采集”。"""
        button = self.camera_info.record_button
        if button.isEnabled():
            button.toggle()

    def set_recognizing(self, recognizing: bool) -> None:
        self.camera_info.set_recognizing(recognizing)

    def set_thresholds(self, values: list) -> None:
        self.camera_info.set_thresholds(values)

    def set_training(self, running: bool, epoch: int = 0, total: int = 0,
                     loss: float | None = None, acc: float | None = None) -> None:
        self.game_info.set_training(running, epoch, total, loss, acc)
        # 训练与采集/识别互斥：训练期间禁用这两个开关和快捷键
        self.camera_info.set_busy(running)
        for shortcut in self.record_shortcuts:
            shortcut.setEnabled(not running)

    def train_config(self) -> dict:
        return self.game_info.train_config()

    def show_error(self, message: str) -> None:
        QMessageBox.warning(self, "错误", message)
