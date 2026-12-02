# 识别手势：加载训练好的模型，认出类别，翻译成棋局动作
import cv2
import numpy as np
import torch

from model.capture import Capture
from model.classifier import GestureClassifier
from model.segment import segment

GESTURES = ("Fist Left", "Fist Right", "Palm Down", "None")
LEFT, RIGHT, DROP, NONE = 0, 1, 2, 3


class GestureRecognizer:
    def __init__(self, model_path="model.pth"):
        if torch.cuda.is_available():
            self.device = torch.device("cuda")
        else:
            self.device = torch.device("cpu")
        self.model = torch.load(model_path, map_location=self.device,
                                weights_only=False).to(self.device)
        self.model.eval()
        self.capture = Capture()

    def predict(self, frame):
        # 跟 dataset.py 里一样：裁剪 -> 分割 -> 缩放 -> 归一化
        mask = segment(self.capture.crop_hand(frame))
        mask = cv2.resize(mask, (128, 128), interpolation=cv2.INTER_AREA)
        x = mask.astype(np.float32) / 255
        x = x.reshape(1, 1, 128, 128)
        x = torch.from_numpy(x).to(self.device)
        with torch.no_grad():
            out = self.model(x)
        probs = torch.softmax(out, dim=1)[0]
        conf, pred = torch.max(probs, 0)
        return int(pred), float(conf)


class GestureController:
    def __init__(self, game, recognizer, threshold=0.7):
        self.game = game
        self.recognizer = recognizer
        self.threshold = threshold
        self.last = NONE  # 上一次的手势，防止一直触发
        self.last_label = NONE
        self.last_conf = 0
        self.last_action = None

    def feed_frame(self, frame):
        label, conf = self.recognizer.predict(frame)
        return self.feed(label, conf)

    def feed(self, label, conf):
        self.last_label = label
        self.last_conf = conf
        if conf < self.threshold:
            label = NONE
        # 跟上次一样就什么都不做，避免光标乱跑
        if label == self.last:
            self.last_action = None
            return None
        self.last = label
        self.last_action = None
        if label == LEFT:
            self.game.move_cursor(-1)
            self.last_action = "left"
        elif label == RIGHT:
            self.game.move_cursor(1)
            self.last_action = "right"
        elif label == DROP:
            self.game.play_column(self.game.cursor)
            self.last_action = "drop"
        return self.last_action

    def reset(self):
        self.last = NONE
        self.last_action = None

    def status(self):
        return {
            "gesture": GESTURES[self.last_label],
            "conf": self.last_conf,
            "action": self.last_action,
            "cursor": self.game.cursor,
        }
