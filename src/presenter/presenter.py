"""Presenter：唯一的胶水层，同时认识 view 和 model，两者互不 import。

职责：
1. 把 view 的 6 个信号翻译成 model 的调用（采集 / 识别 / 训练三者互斥）；
2. 用 QTimer(33ms) 驱动摄像头主循环，把画面、棋盘、状态推回 view；
3. 训练放到 QThread 里跑，进度通过信号回主线程刷界面。

用法：由 main.py 构造 AppPresenter(window)，再调用 start()。
依赖：PySide6、model 层的 capture / connect_four / recognizer / train。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, Signal, Slot

from model.capture import Camera, Capture
from model.connect_four import ConnectFourGame
from model.segment import get_thresholds, segment, set_thresholds

# 数据与训练产物都归 model 层：dataset 由 capture 写、dataset.py 读，
# model.pth 由 train 写、recognizer 读，所以和 model 代码放在一起。
# 以 src/ 为锚点，避免从不同目录启动时读错。
SRC_DIR = Path(__file__).resolve().parent.parent
MODEL_DIR = SRC_DIR / "model"
DATASET_DIR = MODEL_DIR / "dataset"
MODEL_PATH = MODEL_DIR / "model.pth"

FRAME_INTERVAL_MS = 33          # ≈30fps
MIN_TRAIN_SAMPLES = 8           # 少于这个数量训练没有意义
MAX_READ_FAILURES = 30          # 连续读帧失败上限


class TrainWorker(QObject):
    """在子线程里跑一次完整训练。

    torch 的训练循环是阻塞的，直接放主线程会让界面假死；
    这里只负责调用 model.train.train()，并把每个 epoch 的结果发回主线程。
    """

    progress = Signal(int, int, float, float, float)   # epoch, total, loss, acc, val_acc
    finished = Signal(str)                             # 模型保存路径
    failed = Signal(str)                               # 错误信息

    def __init__(self, data_path: Path, model_path: Path, cfg: dict) -> None:
        super().__init__()
        self.data_path = data_path
        self.model_path = model_path
        self.cfg = cfg

    @Slot()
    def run(self) -> None:
        try:
            from model.train import train

            train(
                data_path=str(self.data_path),
                model_path=str(self.model_path),
                epoch=int(self.cfg["epoch"]),
                lr=float(self.cfg["lr"]),
                bs=int(self.cfg["bs"]),
                callback=lambda e, t, l, a, v: self.progress.emit(
                    int(e), int(t), float(l), float(a), float(v)),
            )
        except Exception as exc:  # 训练异常不能让子线程直接炸掉
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        self.finished.emit(str(self.model_path))


class AppPresenter(QObject):
    """把 MainWindow 和 model 层接起来。"""

    def __init__(self, window, parent=None) -> None:
        super().__init__(parent)
        self.window = window

        self.game = ConnectFourGame()
        self.camera = Camera()
        self.capture = Capture(data_dir=DATASET_DIR)

        self.recognizer = None          # 懒加载：没有 model.pth 时也能用采集功能
        self.controller = None

        self.recognizing = False        # 识别开关，与采集、训练互斥
        self.label = 0
        self._read_failures = 0
        self._train_thread: QThread | None = None
        self._train_worker: TrainWorker | None = None

        self.timer = QTimer(self)
        self.timer.setInterval(FRAME_INTERVAL_MS)
        self.timer.timeout.connect(self._on_frame)

        self._connect_view()
        self._refresh_board()
        self._refresh_model_state()

        # 阈值默认值只在 model 里定义一份，启动时推给 view 的六个输入框
        lower, upper = get_thresholds()
        self.window.set_thresholds(lower + upper)

    # ---------- 生命周期 ----------

    def start(self) -> None:
        """打开摄像头并启动主循环。摄像头不可用时界面仍然可用。"""
        if not self.camera.open():
            self.window.show_error("无法打开摄像头：请检查设备是否被占用，或在系统设置里允许应用访问摄像头。")
            return
        self.window.show_camera_info({"size": self.camera.size(), "saved": 0})
        self.timer.start()

    def shutdown(self) -> None:
        """退出前收干净：停定时器、停采集、关摄像头、等训练线程。"""
        self.timer.stop()
        if self.capture.recording:
            self.capture.stop()
        self.camera.close()
        thread = self._train_thread
        if thread is not None and thread.isRunning():
            thread.quit()
            thread.wait(3000)

    # ---------- view 信号 → model ----------

    def _connect_view(self) -> None:
        w = self.window
        w.record_toggled.connect(self._on_record_toggled)
        w.recognize_toggled.connect(self._on_recognize_toggled)
        w.label_changed.connect(self._on_label_changed)
        w.threshold_changed.connect(self._on_threshold_changed)
        w.train_requested.connect(self._on_train_requested)
        w.new_game_requested.connect(self._on_new_game_requested)
        w.column_clicked.connect(self._on_column_clicked)

    @Slot(bool)
    def _on_record_toggled(self, checked: bool) -> None:
        """开始/停止采集。采集与识别、训练互斥。"""
        if not checked:
            self.capture.stop()
            return
        if self._train_thread is not None:
            self.window.set_recording(False)
            return
        # 打开采集就先关掉识别
        if self.recognizing:
            self.recognizing = False
            self.window.set_recognizing(False)
        self.capture.start(self.label)
        self.window.show_camera_info({"gesture": "—", "conf": None})

    @Slot(bool)
    def _on_recognize_toggled(self, checked: bool) -> None:
        """开始/停止识别。识别与采集、训练互斥，且必须先有可用模型。"""
        if not checked:
            self.recognizing = False
            self.window.show_camera_info({"gesture": "—", "conf": None})
            return
        if self._train_thread is not None:
            self.window.set_recognizing(False)
            return
        if not self._ensure_recognizer():
            self.window.set_recognizing(False)
            return
        # 打开识别就先关掉采集
        if self.capture.recording:
            self.capture.stop()
            self.window.set_recording(False)
        self.recognizing = True

    @Slot(int)
    def _on_label_changed(self, index: int) -> None:
        self.label = index
        # 录制中切标签：立刻按新标签继续存，不打断录制
        if self.capture.recording:
            self.capture.start(index)

    @Slot(list)
    def _on_threshold_changed(self, values: list) -> None:
        """view 改阈值 → 写回 model.segment，下一帧预览/采集立即生效。"""
        set_thresholds(values[:3], values[3:])

    @Slot()
    def _on_new_game_requested(self) -> None:
        self.game.reset()
        if self.controller is not None:
            self.controller.reset()
        self._refresh_board()

    @Slot(int)
    def _on_column_clicked(self, col: int) -> None:
        if self.game.play_column(col):
            self._refresh_board()

    # ---------- 摄像头主循环 ----------

    @Slot()
    def _on_frame(self) -> None:
        frame = self.camera.read()
        if frame is None:
            self._read_failures += 1
            if self._read_failures == MAX_READ_FAILURES:
                self.timer.stop()
                self.window.show_error("摄像头连续读帧失败，已停止预览。请检查设备后重启程序。")
            return
        self._read_failures = 0

        # 左侧预览：裁片原图 + 当前阈值下的 mask（裁剪规则仍只在 model 层）
        crop = self.capture.crop_hand(frame)
        self.window.show_frame(crop, segment(crop))

        info = self.capture.status()        # 已保存张数 / 录制状态
        info["size"] = self.camera.size()

        if self.capture.recording:
            self.capture.feed(frame)
        elif self.recognizing and self.controller is not None:
            # 分出胜负后不再识别，避免光标继续乱跑/无效落子
            if not self.game.winner:
                self.controller.feed_frame(frame)
            info.update(self.controller.status())

        self.window.show_camera_info(info)
        self._refresh_board()

    def _refresh_board(self) -> None:
        snap = self.game.snapshot()
        self.window.show_board(snap)
        self.window.show_game_info({
            "current": snap["current"],
            "cursor": snap["cursor"],
            "winner": snap["winner"],
        })

    # ---------- 模型 ----------

    def _ensure_recognizer(self) -> bool:
        """按需加载 model.pth；失败时提示用户并返回 False。"""
        if self.controller is not None:
            return True
        if not MODEL_PATH.exists():
            self.window.show_error(
                "还没有模型文件。请先在「采集」模式收集图片，再切到「训练」模式训练。")
            return False
        try:
            from model.recognizer import GestureController, GestureRecognizer

            self.recognizer = GestureRecognizer(str(MODEL_PATH))
            self.controller = GestureController(self.game, self.recognizer)
        except Exception as exc:
            self.recognizer = None
            self.controller = None
            self.window.show_error(f"模型加载失败：{type(exc).__name__}: {exc}")
            return False
        self._refresh_model_state()
        return True

    def _refresh_model_state(self) -> None:
        if self.controller is not None:
            text = f"{MODEL_PATH.name}（已加载）"
        elif MODEL_PATH.exists():
            text = f"{MODEL_PATH.name}（待加载）"
        else:
            text = "未训练"
        self.window.show_game_info({"model": text})

    # ---------- 训练（QThread） ----------

    @Slot()
    def _on_train_requested(self) -> None:
        if self._train_thread is not None:
            return      # 训练中再按 Space/R 直接忽略；按钮此时也已禁用

        if not DATASET_DIR.exists():
            self.window.show_error(f"找不到数据集目录：{DATASET_DIR}")
            return
        samples = sum(1 for _ in DATASET_DIR.glob("**/*.jpg"))
        if samples < MIN_TRAIN_SAMPLES:
            self.window.show_error(
                f"训练图片只有 {samples} 张，至少需要 {MIN_TRAIN_SAMPLES} 张。"
                "先在「采集」模式多录一些。")
            return

        # 三个动作互斥：开训前先停掉采集和识别
        if self.capture.recording:
            self.capture.stop()
        self.recognizing = False
        self.window.set_recording(False)
        self.window.set_recognizing(False)

        cfg = self.window.train_config()
        self.window.set_training(True, 0, cfg["epoch"])

        thread = QThread(self)
        worker = TrainWorker(DATASET_DIR, MODEL_PATH, cfg)
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.progress.connect(self._on_train_progress)
        worker.finished.connect(self._on_train_finished)
        worker.failed.connect(self._on_train_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(self._on_train_thread_finished)

        self._train_thread = thread
        self._train_worker = worker
        thread.start()

    @Slot(int, int, float, float, float)
    def _on_train_progress(self, epoch: int, total: int, loss: float,
                           acc: float, val_acc: float) -> None:
        self.window.set_training(True, epoch, total, loss, acc)

    @Slot(str)
    def _on_train_finished(self, model_path: str) -> None:
        self.window.set_training(False, 1, 1)
        # 训练完成必须换掉旧模型，否则识别还在用上一版权重
        self.recognizer = None
        self.controller = None
        self._ensure_recognizer()

    @Slot(str)
    def _on_train_failed(self, message: str) -> None:
        self.window.set_training(False, 0, 0)
        self.window.show_error(f"训练失败：{message}")

    @Slot()
    def _on_train_thread_finished(self) -> None:
        worker, thread = self._train_worker, self._train_thread
        self._train_worker = None
        self._train_thread = None
        if worker is not None:
            worker.deleteLater()
        if thread is not None:
            thread.deleteLater()
