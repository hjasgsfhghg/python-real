# 采集图片：打开摄像头，按标签把右边的手部区域存成 jpg
import time
from datetime import datetime
from pathlib import Path

import cv2

# 四类手势，顺序跟 dataset/<0..3> 文件夹一致
GESTURES = ("Fist Left", "Fist Right", "Palm Down", "None")


class Camera:
    def __init__(self):
        self.cap = None

    def open(self):
        self.cap = cv2.VideoCapture(0)
        return self.cap.isOpened()

    def read(self):
        if self.cap is None:
            return None
        ok, frame = self.cap.read()
        if ok:
            return cv2.flip(frame, 1)  # 镜像，跟老师代码一样
        return None

    def size(self):
        if self.cap is None:
            return (0, 0)
        w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        return (w, h)

    def close(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None


class Capture:
    def __init__(self, data_dir="dataset"):
        self.data_dir = Path(data_dir)
        self.saved = 0
        self.recording = False
        self.label = 0
        self.last_time = 0

    def start(self, label):
        self.label = label
        self.recording = True
        self.last_time = 0

    def stop(self):
        self.recording = False

    def hand_area(self, frame):
        h, w = frame.shape[:2]
        size = min(h, w) * 3 // 5
        return w - size - 16, (h - size) // 2, size, size

    def crop_hand(self, frame):
        x, y, w, h = self.hand_area(frame)
        return frame[y:y + h, x:x + w]

    def feed(self, frame):
        # 录制中且离上次超过 0.5 秒就存一张
        if not self.recording or frame is None:
            return False
        if time.monotonic() - self.last_time < 0.5:
            return False
        folder = self.data_dir / str(self.label)
        folder.mkdir(parents=True, exist_ok=True)
        name = datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".jpg"
        cv2.imwrite(str(folder / name), self.crop_hand(frame))
        self.saved += 1
        self.last_time = time.monotonic()
        return True

    def status(self):
        return {"saved": self.saved, "recording": self.recording, "label": self.label}
