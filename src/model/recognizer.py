"""实时手势识别 + 防抖状态机（model 层，不依赖 Qt）。

GestureRecognizer：加载训练好的 model.pth，从摄像头帧识别手势类别和置信度。
GestureController：把识别结果翻译成棋局动作，内置边沿触发防抖。

识别预处理和训练时 CustomDataset 做的完全一致：
    裁剪手部区域 → segment 去背景 → 缩放 128x128 → float32/255 → (1,1,128,128)
"""

import cv2
import numpy as np
import torch

from model.capture import Capture
from model.classifier import GestureClassifier
from model.segment import segment

# 四类手势：序号与训练时的文件夹名 0/1/2/3 一致
GESTURES = ("Fist Left", "Fist Right", "Palm Down", "None")
LEFT, RIGHT, DROP, NONE = 0, 1, 2, 3


class GestureRecognizer:
    """加载模型，对一帧画面做推理。"""

    def __init__(self, model_path="model.pth", device=None):
        self.device = device or torch.device(
            "cuda" if torch.cuda.is_available() else "cpu")
        # 老师用 torch.save(model) 保存的是整个模型对象，所以这里加载整个对象
        self.model = torch.load(model_path, map_location=self.device,
                                weights_only=False).to(self.device)
        self.model.eval()
        self.model_path = model_path
        self._capture = Capture()  # 只用它算手部裁剪区域

    def _preprocess(self, frame):
        """和 dataset.py 的 __getitem__ 同样的预处理。"""
        mask = segment(self._capture.crop_hand(frame))
        resized = cv2.resize(mask, (128, 128), interpolation=cv2.INTER_AREA)
        tensor = resized.astype(np.float32) / 255
        return tensor[np.newaxis, np.newaxis, :, :]  # (1, 1, 128, 128)

    @torch.no_grad()
    def predict(self, frame):
        """输入完整摄像头帧，返回 (类别序号, 置信度)。"""
        x = torch.from_numpy(self._preprocess(frame)).to(self.device)
        probs = torch.softmax(self.model(x), dim=1)[0]
        conf, pred = torch.max(probs, dim=0)
        return int(pred.item()), float(conf.item())

    @torch.no_grad()
    def predict_probs(self, frame):
        """返回四类概率数组，给界面显示用。"""
        x = torch.from_numpy(self._preprocess(frame)).to(self.device)
        probs = torch.softmax(self.model(x), dim=1)[0]
        return probs.cpu().numpy()


class GestureController:
    """把识别结果转成棋局动作，带防抖。

    防抖规则：
    1. 置信度低于 threshold → 当作 None（待机）。
    2. 连续 stable_frames 帧一致才承认手势切换。
    3. 同一手势只触发一次动作；必须切回 None 再切回来才能再次触发。
       这样一直握拳不会让光标一路跑到底，一次挥手也不会连下好几颗。
    """

    def __init__(self, game, recognizer=None, threshold=0.70, stable_frames=3):
        self.game = game
        self.recognizer = recognizer
        self.threshold = threshold
        self.stable_frames = max(1, stable_frames)

        self._pending = NONE
        self._pending_count = 0
        self._current = NONE
        self._fired = False
        self.last_label = NONE
        self.last_conf = 0.0
        self.last_action = None

    def feed_frame(self, frame):
        """presenter 每帧调用：识别 + 防抖 + 执行动作，返回动作名或 None。"""
        if self.recognizer is None:
            return None
        label, conf = self.recognizer.predict(frame)
        return self.feed(label, conf)

    def feed(self, label, conf):
        """喂识别结果（便于测试或 presenter 自己控制识别节奏）。"""
        self.last_label = label
        self.last_conf = conf
        effective = label if conf >= self.threshold else NONE

        if effective == self._pending:
            self._pending_count += 1
        else:
            self._pending = effective
            self._pending_count = 1

        action = None
        if self._pending_count >= self.stable_frames:
            if effective != self._current:
                self._current = effective
                self._fired = False
            if not self._fired and self._current != NONE:
                action = self._apply(self._current)
                self._fired = True

        self.last_action = action
        return action

    def _apply(self, label):
        if label == LEFT:
            self.game.move_cursor(-1)
            return "left"
        if label == RIGHT:
            self.game.move_cursor(+1)
            return "right"
        if label == DROP:
            self.game.play_column(self.game.cursor)
            return "drop"
        return None

    def reset(self):
        """新开一局时重置状态机（棋盘由调用方自己 reset）。"""
        self._pending = NONE
        self._pending_count = 0
        self._current = NONE
        self._fired = False
        self.last_action = None

    def status(self):
        """给 presenter 更新界面用。"""
        return {
            "gesture": GESTURES[self.last_label] if 0 <= self.last_label < 4 else "Unknown",
            "conf": self.last_conf,
            "action": self.last_action,
            "cursor": self.game.cursor,
        }


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("用法: python recognizer.py <model.pth> <图片路径>")
    else:
        rec = GestureRecognizer(sys.argv[1])
        if len(sys.argv) > 2:
            img = cv2.imread(sys.argv[2])
            if img is None:
                print("无法读取图片")
            else:
                print("类别:", GESTURES[rec.predict(img)[0]], "置信度:", round(rec.predict(img)[1], 3))
        else:
            print("模型已加载:", sys.argv[1])
