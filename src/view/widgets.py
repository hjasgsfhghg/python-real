from __future__ import annotations

from PySide6.QtCore import Qt, Signal, QPointF, QRectF, QSignalBlocker
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFrame, QGridLayout, QGroupBox, QHBoxLayout,
    QLabel, QProgressBar, QPushButton, QSizePolicy, QSpinBox, QWidget,
)

ROWS, COLS = 6, 7
GESTURES = ("Fist Left", "Fist Right", "Palm Down", "None")

# 左下角摄像头
class CameraView(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)

        self.left = QLabel("摄像头未打开")
        self.right = QLabel("mask未生成")
        for label in (self.left, self.right):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setMinimumSize(220, 160)
            label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.left)
        layout.addWidget(self.right)

        self._pixmaps: list[QPixmap | None] = [None, None]

    # crop: 采集区域 BGR 原图；mask: segment() 返回的单通道 0/255 掩膜。
    def set_frame(self, crop, mask) -> None:
        self._pixmaps[0] = self._to_pixmap(crop, QImage.Format.Format_BGR888)
        self._pixmaps[1] = self._to_pixmap(mask, QImage.Format.Format_Grayscale8)
        self._rescale()

    @staticmethod
    def _to_pixmap(image, fmt) -> QPixmap:
        height, width = image.shape[:2]
        # 裁片是切片时行跨度大于宽度，QImage 不接受非连续缓冲
        if not image.flags.c_contiguous:
            image = image.copy()
        # copy() 保证 QPixmap 不依赖 numpy 缓冲的生命周期
        return QPixmap.fromImage(
            QImage(image.data, width, height, image.strides[0], fmt).copy())

    def _rescale(self) -> None:
        for label, pixmap in zip((self.left, self.right), self._pixmaps):
            if pixmap is not None:
                label.setPixmap(pixmap.scaled(
                    label.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                ))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._rescale()

# 左上 6*7棋盘
class BoardView(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._snap = None

    def set_state(self, snapshot: dict) -> None:
        """snapshot 由 presenter 从 model 取出，包含 board/cursor/winner 等。"""
        self._snap = snapshot
        self.update()

    # 样式
    def paintEvent(self, event):
        painter = QPainter(self)

        area = self.rect().adjusted(12, 12, -12, -12)
        cell = min(area.width() / COLS, area.height() / ROWS)
        width, height = cell * COLS, cell * ROWS
        left = area.left() + (area.width() - width) / 2
        top = area.top() + (area.height() - height) / 2

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#2b6cb0"))
        painter.drawRoundedRect(
            QRectF(left - 8, top - 8, width + 16, height + 16), 10, 10)

        snap = self._snap
        board = snap["board"]
        cursor = snap["cursor"]
        winner = snap["winner"]

        # 候选列高亮
        if not winner:
            painter.setBrush(QColor(255, 255, 255, 45))
            painter.drawRoundedRect(
                QRectF(left + cursor * cell + 3, top + 3, cell - 6, height - 6), 6, 6)

        colors = {1: QColor("#e53e3e"), 2: QColor("#ecc94b")}
        for row in range(ROWS):
            for col in range(COLS):
                cx = left + col * cell + cell / 2
                cy = top + row * cell + cell / 2
                radius = cell * 0.38
                painter.setBrush(QColor("#0f2537"))
                painter.drawEllipse(QPointF(cx, cy), radius, radius)
                value = board[row][col]
                if value in colors:
                    painter.setBrush(colors[value])
                    painter.drawEllipse(QPointF(cx, cy), radius, radius)

# 右下
class CameraInfoPanel(QGroupBox):
    record_toggled = Signal(bool)
    recognize_toggled = Signal(bool)
    label_changed = Signal(int)
    threshold_changed = Signal(list)     # [Y下, Cr下, Cb下, Y上, Cr上, Cb上]

    def __init__(self, parent=None):
        super().__init__("摄像头 / 采集", parent)

        self.label_box = QComboBox()
        self.label_box.addItems(GESTURES)
        self.record_button = QPushButton("开始采集")
        self.record_button.setCheckable(True)
        self.recognize_button = QPushButton("开始识别")
        self.recognize_button.setCheckable(True)
        self.count_label = QLabel("已保存 0 张")
        self.gesture_label = QLabel("手势：—")
        self.camera_label = QLabel("画面：—")

        # YCrCb 肤色阈值：两行 × 三通道，初始值由 presenter 用 model 的默认值填
        self.threshold_spins = []
        for row in range(2):
            for col in range(3):
                spin = QSpinBox()
                spin.setRange(0, 255)
                spin.setToolTip(("下限" if row == 0 else "上限") + "（Y / Cr / Cb）")
                spin.valueChanged.connect(self._emit_thresholds)
                self.threshold_spins.append(spin)

        grid = QGridLayout()
        grid.addWidget(QLabel("标签"), 0, 0)
        grid.addWidget(self.label_box, 0, 1, 1, 3)
        grid.addWidget(self.record_button, 1, 0, 1, 4)
        grid.addWidget(self.recognize_button, 2, 0, 1, 4)
        grid.addWidget(QLabel("肤色阈值 Y / Cr / Cb"), 3, 0, 1, 4)
        grid.addWidget(QLabel("下限"), 4, 0)
        grid.addWidget(QLabel("上限"), 5, 0)
        for i, spin in enumerate(self.threshold_spins):
            grid.addWidget(spin, 4 + i // 3, 1 + i % 3)
        grid.addWidget(self.count_label, 6, 0, 1, 4)
        grid.addWidget(self.gesture_label, 7, 0, 1, 4)
        grid.addWidget(self.camera_label, 8, 0, 1, 4)
        grid.setRowStretch(9, 1)
        self.setLayout(grid)

        self.label_box.currentIndexChanged.connect(self.label_changed)
        self.record_button.toggled.connect(self._on_record_toggled)
        self.recognize_button.toggled.connect(self._on_recognize_toggled)

    def _on_record_toggled(self, checked: bool) -> None:
        self.record_button.setText("停止采集" if checked else "开始采集")
        self.record_toggled.emit(checked)

    def _on_recognize_toggled(self, checked: bool) -> None:
        self.recognize_button.setText("停止识别" if checked else "开始识别")
        self.recognize_toggled.emit(checked)

    def _emit_thresholds(self, _value: int = 0) -> None:
        self.threshold_changed.emit([spin.value() for spin in self.threshold_spins])

    # 以下方法给 presenter 用，程序化修改控件时不回头触发信号
    def set_recording(self, recording: bool) -> None:
        blocker = QSignalBlocker(self.record_button)
        self.record_button.setChecked(recording)
        self.record_button.setText("停止采集" if recording else "开始采集")

    def set_recognizing(self, recognizing: bool) -> None:
        blocker = QSignalBlocker(self.recognize_button)
        self.recognize_button.setChecked(recognizing)
        self.recognize_button.setText("停止识别" if recognizing else "开始识别")

    def set_thresholds(self, values: list) -> None:
        for spin, value in zip(self.threshold_spins, values):
            blocker = QSignalBlocker(spin)
            spin.setValue(int(value))

    # 锁阈值
    def set_busy(self, busy: bool) -> None:
        for widget in (*self.threshold_spins, self.record_button,
                       self.recognize_button, self.label_box):
            widget.setEnabled(not busy)

    def update_info(self, info: dict) -> None:
        if "saved" in info:
            self.count_label.setText(f"已保存 {info['saved']} 张")
        if "gesture" in info:
            text = f"手势：{info['gesture']}"
            if info.get("conf") is not None:
                text += f"（{info['conf']:.2f}）"
            self.gesture_label.setText(text)
        if "size" in info:
            width, height = info["size"]
            self.camera_label.setText(f"画面：{width} × {height}")

# 右上
class GameInfoPanel(QGroupBox):


    new_game_requested = Signal()
    train_requested = Signal()

    def __init__(self, parent=None):
        super().__init__("棋局 / 模型", parent)

        self.turn_label = QLabel("当前：—")
        self.cursor_label = QLabel("候选列：—")
        self.winner_label = QLabel("状态：进行中")
        self.model_label = QLabel("模型：未加载")
        self.new_game_button = QPushButton("新开一局")

        self.epoch_box = QSpinBox()
        self.epoch_box.setRange(1, 200)
        self.epoch_box.setValue(10)
        self.lr_box = QDoubleSpinBox()
        self.lr_box.setDecimals(4)
        self.lr_box.setRange(0.00001, 1.0)
        self.lr_box.setSingleStep(0.0001)
        self.lr_box.setValue(0.0001)
        self.bs_box = QSpinBox()
        self.bs_box.setRange(1, 128)
        self.bs_box.setValue(16)

        self.train_button = QPushButton("开始训练")
        self.train_button.setToolTip("采集、识别进行中会先被自动停掉")
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress_label = QLabel("未在训练")

        grid = QGridLayout()
        grid.addWidget(self.turn_label, 0, 0, 1, 2)
        grid.addWidget(self.cursor_label, 1, 0, 1, 2)
        grid.addWidget(self.winner_label, 2, 0, 1, 2)
        grid.addWidget(self.model_label, 3, 0, 1, 2)
        grid.addWidget(self.new_game_button, 4, 0, 1, 2)

        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        grid.addWidget(line, 5, 0, 1, 2)

        grid.addWidget(QLabel("epoch"), 6, 0)
        grid.addWidget(self.epoch_box, 6, 1)
        grid.addWidget(QLabel("学习率"), 7, 0)
        grid.addWidget(self.lr_box, 7, 1)
        grid.addWidget(QLabel("batch"), 8, 0)
        grid.addWidget(self.bs_box, 8, 1)
        grid.addWidget(self.train_button, 9, 0, 1, 2)
        grid.addWidget(self.progress, 10, 0, 1, 2)
        grid.addWidget(self.progress_label, 11, 0, 1, 2)
        grid.setRowStretch(12, 1)
        self.setLayout(grid)

        self.new_game_button.clicked.connect(self.new_game_requested)
        self.train_button.clicked.connect(self.train_requested)

    def train_config(self) -> dict:
        return {
            "epoch": self.epoch_box.value(),
            "lr": self.lr_box.value(),
            "bs": self.bs_box.value(),
        }

    def update_info(self, info: dict) -> None:
        if "current" in info:
            self.turn_label.setText(f"当前：玩家 {info['current']}")
        if "cursor" in info:
            self.cursor_label.setText(f"候选列：{info['cursor'] + 1} / {COLS}")
        if "winner" in info:
            winner = info["winner"]
            if winner == -1:
                self.winner_label.setText("状态：平局")
            elif winner:
                self.winner_label.setText(f"状态：玩家 {winner} 获胜")
            else:
                self.winner_label.setText("状态：进行中")
        if "model" in info:
            self.model_label.setText(f"模型：{info['model']}")

    def set_training(self, running: bool, epoch: int = 0, total: int = 0,
                     loss: float | None = None, acc: float | None = None) -> None:
        for widget in (self.train_button, self.epoch_box, self.lr_box, self.bs_box):
            widget.setEnabled(not running)
        if total:
            self.progress.setRange(0, total)
            self.progress.setValue(epoch)
        if running:
            text = f"训练中：{epoch}/{total} 轮"
            if loss is not None:
                text += f"，loss {loss:.4f}"
            if acc is not None:
                text += f"，acc {acc:.2%}"
            self.progress_label.setText(text)
        else:
            self.progress_label.setText("未在训练" if epoch == 0 else "训练结束")

