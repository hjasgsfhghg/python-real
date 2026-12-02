"""手势图片采集（model 层）。

从课程提供的 _class/data_collection.py 抽取核心逻辑：
- Camera：封装 cv2.VideoCapture 的开关与读帧
- Capture：手部区域裁剪、按标签与间隔存盘、计数

这一层只依赖 cv2 / numpy / pathlib / time，不认识 PySide6。
GUI 部分由 view 负责，presenter 负责把两者连起来。
"""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np


# 四类手势，顺序必须与 recognizer.GESTURES、dataset/<0..3> 文件夹一致
GESTURES = ("Fist Left", "Fist Right", "Palm Down", "None")
CAPTURE_INTERVAL = 0.5


class Camera:
    """摄像头开关与读帧，对应原代码的 open_camera / update_frame 读帧部分。"""

    def __init__(self, index: int = 0, mirror: bool = True) -> None:
        self.index = index
        self.mirror = mirror
        self._cap: cv2.VideoCapture | None = None

    @property
    def opened(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    def open(self) -> bool:
        self._cap = cv2.VideoCapture(self.index)
        if not self._cap.isOpened():
            self._cap = None
            return False
        return True

    def read(self) -> np.ndarray | None:
        """返回一帧 BGR；失败返回 None。"""
        if not self.opened:
            return None
        ok, frame = self._cap.read()
        if not ok:
            return None
        return cv2.flip(frame, 1) if self.mirror else frame

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def size(self) -> tuple[int, int]:
        """返回 (宽, 高)，用于显示。"""
        if not self.opened:
            return (0, 0)
        width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        return width, height


class Capture:
    """按标签存图与计数，对应原代码的 hand_area / save_photo。"""

    def __init__(self, data_dir: str | Path = "dataset",
                 interval: float = CAPTURE_INTERVAL) -> None:
        self.data_dir = Path(data_dir)
        self.interval = interval
        self.saved = 0
        self._recording = False
        self._label = 0
        self._last_capture = 0.0

    @property
    def recording(self) -> bool:
        return self._recording

    @property
    def label(self) -> int:
        return self._label

    def start(self, label: int) -> None:
        if not 0 <= label < len(GESTURES):
            raise ValueError(f"标签必须是 0..{len(GESTURES) - 1}")
        self._label = label
        self._recording = True
        self._last_capture = 0.0

    def stop(self) -> None:
        self._recording = False

    def hand_area(self, frame: np.ndarray) -> tuple[int, int, int, int]:
        """返回 (x, y, size, size)：画面右侧 3/5 的正方形区域。"""
        height, width = frame.shape[:2]
        size = min(height, width) * 3 // 5
        return width - size - 16, (height - size) // 2, size, size

    def crop_hand(self, frame: np.ndarray) -> np.ndarray:
        x, y, w, h = self.hand_area(frame)
        return frame[y:y + h, x:x + w]

    def save(self, frame: np.ndarray, label: int) -> bool:
        """存一张图到 dataset/<label>/，成功返回 True。"""
        folder = self.data_dir / str(label)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            # 带上序号：Windows 上 datetime 的 %f 分辨率不足，连续保存会撞名覆盖
            filename = (datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                        + f"_{self.saved:06d}.jpg")
            cv2.imwrite(str(folder / filename), self.crop_hand(frame))
        except (OSError, cv2.error) as exc:
            self._recording = False
            raise RuntimeError(f"保存失败: {exc}") from exc
        self.saved += 1
        return True

    def feed(self, frame: np.ndarray | None) -> bool:
        """presenter 每帧调用：录制中且到达间隔就存一张。"""
        if not self._recording or frame is None:
            return False
        if time.monotonic() - self._last_capture < self.interval:
            return False
        if self.save(frame, self._label):
            self._last_capture = time.monotonic()
            return True
        return False

    def status(self) -> dict:
        return {"saved": self.saved, "recording": self._recording,
                "label": self._label}
