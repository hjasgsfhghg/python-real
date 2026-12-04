#!/usr/bin/env python3
"""程序入口：组装 model / presenter / view 三层。

model 层不认识 Qt，view 层不认识 model，只有 presenter 同时 import 两边。
用法：
    cd src && python main.py
    python src/main.py          # 两种都行，下面会把 src/ 放进 sys.path
依赖：PySide6、opencv-python、numpy、torch、tqdm
"""

import sys
from pathlib import Path

# 允许从任意工作目录启动：保证 `from view...` / `from model...` 能找到
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from PySide6.QtWidgets import QApplication  # noqa: E402

from view.window import MainWindow  # noqa: E402
from view.window_v2 import SimpleWindow # noqa: E402
from presenter.presenter import AppPresenter  # noqa: E402


def main() -> int:
    app = QApplication(sys.argv)

    mode = sys.argv[1] if len(sys.argv) > 1 else "default"

    if mode == "simple":
        window = SimpleWindow()
    else:
        window = MainWindow()
    
    presenter = AppPresenter(window)
    # 退出时停定时器、关摄像头、收拾训练线程
    app.aboutToQuit.connect(presenter.shutdown)

    window.show()
    presenter.start()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
