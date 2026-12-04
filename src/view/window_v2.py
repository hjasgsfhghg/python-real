from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QGridLayout, QMainWindow, QMessageBox, QWidget,
)

from view.widgets import CameraView, BoardView

class SimpleWindow(QMainWindow):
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
        self.setWindowTitle("四子棋 · 按空格开启识别")
        self.resize(800, 800)

        self.camera_view = CameraView()
        self.board_view = BoardView()

        layout = QGridLayout()
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.addWidget(self.board_view, 0, 0)
        layout.addWidget(self.camera_view, 1, 0)
        layout.setRowStretch(0, 3)
        layout.setRowStretch(1, 2)

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

        self._is_recognizing = False
        # 按空格开始/停止识别
        self.rec_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        self.rec_shortcut.activated.connect(self._toggle_recognize)

        self.setStyleSheet(
            "QMainWindow, QWidget { background:#0d1117; color:#e6edf3; }"
            "QGroupBox { border:1px solid #30363d; border-radius:6px; margin-top:10px; }"
            "QGroupBox::title { subcontrol-origin: margin; left:10px; padding:0 4px; }"
            "QPushButton { padding:6px 10px; }"
        )

        # 子控件信号 → 窗口信号（冒泡，presenter 不需要认识子控件）
        self.board_view.column_clicked.connect(self.column_clicked)

    # ---------- presenter -> view ----------

    def show_frame(self, crop, mask) -> None:
        """crop: 采集区域 BGR 原图；mask: segment() 返回的单通道掩膜。"""
        self.camera_view.set_frame(crop, mask)

    def show_board(self, snapshot: dict) -> None:
        self.board_view.set_state(snapshot)

    def show_camera_info(self, info: dict) -> None:
        pass

    def show_game_info(self, info: dict) -> None:
        pass

    def set_recording(self, recording: bool) -> None:
        pass

    def set_recognizing(self, recognizing: bool) -> None:
        self._is_recognizing = recognizing  # 同步内部状态
        if recognizing:
            self.setWindowTitle("四子棋 · 识别中...")
        else:
            self.setWindowTitle("四子棋 · 按空格开启识别")

    def _toggle_recognize(self):
        self.recognize_toggled.emit(not self._is_recognizing)
        self.set_recognizing(not self._is_recognizing)

    def set_thresholds(self, values: list) -> None:
        pass

    def set_training(self, running: bool, epoch: int = 0, total: int = 0,
                     loss: float | None = None, acc: float | None = None) -> None:
        pass

    def train_config(self) -> dict:
        return {"epoch": 10, "lr": 0.0001, "bs": 16} # 给个默认值防止报错

    def show_error(self, message: str) -> None:
        QMessageBox.warning(self, "错误", message)