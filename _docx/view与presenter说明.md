# View 与 Presenter 说明

> 适用范围：`src/view/`、`src/presenter/`、`src/main.py`

## 1. 分层与职责

项目按 MVP 拆分，三层之间只允许单向依赖：

| 层 | 目录 | 允许依赖 | 职责 |
|---|---|---|---|
| model | `src/model/` | numpy / cv2 / torch | 棋局规则、摄像头读帧、肤色分割、数据集、CNN、训练、手势识别 |
| view | `src/view/` | PySide6 | 只负责画界面、收集用户操作，**不 import model** |
| presenter | `src/presenter/` | PySide6 + model | 唯一同时认识 view 和 model 的胶水层 |

两条硬约束：

1. view 里出现的 `ROWS`、`COLS`、`GESTURES` 是**故意重复定义**的，不能改成从 model 导入。
2. presenter 只通过 `MainWindow` 的门面方法和信号与界面交互，不直接操作 `CameraView` / `BoardView` 等子控件。

文件分工：

| 文件 | 内容 |
|---|---|
| `src/main.py` | 组装三层，建立 `QApplication`，把 `aboutToQuit` 接到 `shutdown()` |
| `src/view/window.py` | `MainWindow`：窗口布局、信号冒泡、presenter 调用入口 |
| `src/view/widgets.py` | 四个子控件：`CameraView`、`BoardView`、`CameraInfoPanel`、`GameInfoPanel` |
| `src/presenter/presenter.py` | `AppPresenter` + `TrainWorker`：信号翻译、帧循环、识别调度、训练线程 |

## 2. 启动顺序

```text
QApplication(sys.argv)
  → MainWindow()                 # 创建四个子控件，建立 layout
  → AppPresenter(window)         # 连接信号、注入初始棋盘/模型/阈值状态
  → app.aboutToQuit → shutdown
  → window.show()
  → presenter.start()            # 打开摄像头，启动 33ms 定时器
  → app.exec()
```

`AppPresenter.__init__` 内会立刻调用 `_refresh_board()` 和 `_refresh_model_state()`，所以在 `window.show()` 之前 `BoardView` 就已经拿到第一份 snapshot，`paintEvent` 里可以安全地直接索引 `self._snap["board"]`。

## 3. View 层

### 3.1 MainWindow（门面）

`MainWindow` 本身不画任何东西，只做三件事：摆布局、把子控件信号转发成窗口信号、给 presenter 提供显示方法。

**对外信号**（子控件 → 窗口 → presenter）：

| 信号 | 参数 | 来源控件 | 含义 |
|---|---|---|---|
| `record_toggled` | `bool` | `CameraInfoPanel` | 开始 / 停止采集 |
| `recognize_toggled` | `bool` | `CameraInfoPanel` | 开始 / 停止识别 |
| `label_changed` | `int` | `CameraInfoPanel` | 采集标签切换（0..3） |
| `threshold_changed` | `list` | `CameraInfoPanel` | 六个肤色阈值 `[Y下, Cr下, Cb下, Y上, Cr上, Cb上]` |
| `train_requested` | — | `GameInfoPanel` | 点击“开始训练” |
| `new_game_requested` | — | `GameInfoPanel` | 点击“新开一局” |

**presenter → view 的方法**：

| 方法 | 落到哪个控件 | 说明 |
|---|---|---|
| `show_frame(crop, mask)` | `CameraView` | 左半 BGR 裁片，右半单通道 mask |
| `show_board(snapshot)` | `BoardView` | 整个棋盘快照 |
| `show_camera_info(info)` | `CameraInfoPanel` | 已保存张数 / 手势 / 置信度 / 画面尺寸 |
| `show_game_info(info)` | `GameInfoPanel` | 当前玩家 / 候选列 / 胜负 / 模型状态 |
| `set_recording(bool)` | `CameraInfoPanel` | 程序化同步按钮状态 |
| `set_recognizing(bool)` | `CameraInfoPanel` | 程序化同步按钮状态 |
| `set_thresholds(list)` | `CameraInfoPanel` | 启动时写入 model 的默认阈值 |
| `set_training(running, epoch, total, loss, acc)` | `GameInfoPanel` + `CameraInfoPanel` | 训练进度、控件禁用 |
| `train_config()` | `GameInfoPanel` | 取 epoch / lr / batch |

**快捷键**：`Space` 和 `R` 都等价于点一次“开始采集 / 停止采集”。用 `WindowShortcut`，焦点在按钮或下拉框上也能触发；`set_training(True)` 时统一禁用，训练结束再恢复。

**布局**：2×2 网格，左上棋盘、左下摄像头、右上棋局信息、右下采集面板；列宽 3:2、行高 3:2。

当前窗口**没有**样式表，使用 Qt 系统默认主题；`QMessageBox` 与 `show_error()` 已移除。

### 3.2 BoardView

只读棋盘，负责把 `snapshot` 画出来：

```python
{
    "board": [[0]*7 for _ in range(6)],  # 0 空 / 1 红 / 2 黄
    "current": 1,                        # 当前玩家
    "cursor": 3,                         # 候选列 0..6
    "winner": 0,                         # 0 进行中 / 1 / 2 / -1 平局
    "win_line": {...} | None,
    "moves": 0,
}
```

绘制流程：

1. 四周留 12px，按 `min(宽/7, 高/6)` 算格子边长并居中；
2. 画一块深蓝圆角底板；
3. 无胜者时，在候选列位置画一条半透明白色竖条；
4. 6×7 画深色圆孔，有棋子的孔再叠一层红/黄圆。

**鼠标点击落子已删除**：`BoardView` 不再有 `column_clicked` 信号、不再保存 `_cell/_left/_top` 命中测试字段、不再重写 `mousePressEvent`。落子现在只有一条路径——手势 `Palm Down`（`recognizer.py` 的 `GestureController`）。棋盘仍然每帧重绘，胜者信息只在右侧 `GameInfoPanel` 显示。

注意：`paintEvent` 直接索引 `self._snap`，依赖 presenter 在窗口显示前调用 `set_state()`；如果单独构造 `MainWindow` 而不构造 presenter 就 `show()`，会因 `_snap is None` 报错。这是有意的取舍，用 4 行兜底代码换来的简化。

### 3.3 CameraView

左下预览，两个 `QLabel` 并排：

- 左：采集区域 BGR 原图（`QImage.Format_BGR888`）；
- 右：`segment()` 输出的 0/255 单通道 mask（`Grayscale8`）。

`set_frame()` 把 numpy 数组转成 `QPixmap`：

- 切片得到的 `crop` 行跨度大于宽度，不是连续内存，先 `image.copy()`，否则 `QImage` 会读错行；
- `QImage(...).copy()` 再拷一次，保证 `QPixmap` 不依赖 numpy 缓冲的生命周期；
- 保存两份 pixmap，`resizeEvent` 时按 `KeepAspectRatio + SmoothTransformation` 重新缩放。

`set_frame` 不再检查 `crop/mask is None`，因为唯一调用方 `_on_frame` 已经保证帧有效。

### 3.4 CameraInfoPanel（采集面板）

控件：

| 控件 | 作用 |
|---|---|
| `label_box` | 四个采集标签，顺序与 `model/dataset/0..3` 一致 |
| `record_button` | 可勾选，“开始采集 / 停止采集” |
| `recognize_button` | 可勾选，“开始识别 / 停止识别” |
| 6 个 `QSpinBox` | YCrCb 上下限，范围 0..255，任一改动即发 `threshold_changed` |
| `count_label` | 已保存张数 |
| `gesture_label` | 手势名 + 置信度 |
| `camera_label` | 摄像头分辨率 |

信号处理：

- 按钮 `toggled` → 先改文字，再发 `record_toggled` / `recognize_toggled`；
- presenter 反向设置状态时用 `QSignalBlocker` 包住按钮，避免“程序设置 → 再发信号 → presenter 再设置”的循环；
- `set_busy(True)` 在训练期间禁用全部输入（阈值、两个按钮、标签下拉框）。

`update_info` 采用“有哪个 key 就更新哪个 label”的增量方式，因为 presenter 会在不同时机只推部分字段（例如启动时只推 `size`，开始采集时只推 `gesture`）。

### 3.5 GameInfoPanel（棋局 / 训练面板）

显示：当前玩家、候选列（显示为 1..7）、胜负状态、模型状态（`未训练` / `待加载` / `已加载`）。

训练参数：`epoch`（1..200，默认 10）、学习率（默认 0.0001）、`batch`（默认 16）。

`set_training` 是一个小状态机：

| 调用 | 效果 |
|---|---|
| `set_training(True, 0, total)` | 禁用参数控件，进度条 0..total，文字“训练中：0/total 轮” |
| `set_training(True, epoch, total, loss, acc)` | 更新进度与文字，附 loss / acc |
| `set_training(False, 1, 1)` | 进度拉满，文字“训练结束” |
| `set_training(False, 0, 0)` | 恢复参数控件，文字“未在训练” |

### 3.6 信号流

```text
CameraInfoPanel.record_toggled ─┐
CameraInfoPanel.recognize_toggled ├─→ MainWindow.<同名信号> ─→ AppPresenter._on_xxx
CameraInfoPanel.label_changed    │
CameraInfoPanel.threshold_changed┘
GameInfoPanel.train_requested ─────→ MainWindow.train_requested ─→ AppPresenter._on_train_requested
GameInfoPanel.new_game_requested ──→ MainWindow.new_game_requested ─→ AppPresenter._on_new_game_requested

AppPresenter ─→ MainWindow.show_frame / show_board / show_* / set_* ─→ 具体子控件
```

## 4. Presenter 层

### 4.1 持有的对象

| 字段 | 类型 | 说明 |
|---|---|---|
| `game` | `ConnectFourGame` | 棋局本体，view 拿到的 snapshot 来自它 |
| `camera` | `Camera` | 摄像头开关与读帧 |
| `capture` | `Capture` | 手部裁剪、按标签存图、已保存计数 |
| `recognizer` | `GestureRecognizer \| None` | 懒加载，没有 `model.pth` 也能用采集功能 |
| `controller` | `GestureController \| None` | 手势 → 棋局动作，内置防抖 |
| `recognizing` | `bool` | 识别开关；采集、识别、训练三者互斥 |
| `timer` | `QTimer(33ms)` | 摄像头主循环，约 30fps |
| `_train_thread` / `_train_worker` | `QThread` / `TrainWorker` | 一次训练的生命周期 |

路径以 `src/` 为锚点，不依赖启动目录：

```text
SRC_DIR     = src/
DATASET_DIR = src/model/dataset
MODEL_PATH  = src/model/model.pth
```

### 4.2 生命周期

- `start()`：`camera.open()` 失败时向 stderr 打一条警告并直接返回（定时器不启动，界面停在“摄像头未打开”）；成功则推送分辨率并 `timer.start()`。
- `shutdown()`：停定时器 → 停采集 → 关摄像头 → 若训练线程还在跑，`quit()` + `wait(3000)`。`Capture.stop()` 本身幂等，所以不再判断 `recording`。

### 4.3 view 信号 → model 操作

| 信号 | 处理 | 互斥逻辑 |
|---|---|---|
| `record_toggled(False)` | `capture.stop()` | — |
| `record_toggled(True)` | `capture.start(label)` | 先关识别；把“手势：—”重置 |
| `recognize_toggled(False)` | `recognizing = False` | 清空手势文字 |
| `recognize_toggled(True)` | `_ensure_recognizer()` | 加载失败则按钮弹回；成功先停采集，再 `recognizing = True` |
| `label_changed(i)` | `self.label = i` | 录制中切标签会以新标签重新 `start()`，不打断录制 |
| `threshold_changed(v)` | `set_thresholds(v[:3], v[3:])` | 直接改 `model.segment` 的全局阈值，下一帧生效 |
| `new_game_requested` | `game.reset()` + `controller.reset()` | 刷新棋盘 |
| `train_requested` | 见 4.6 | 开训前停掉采集和识别 |

训练期间按钮和快捷键都被 `set_busy` / `set_training` 禁用，所以 `_on_record_toggled` / `_on_recognize_toggled` 里原本“训练中则拒绝”的分支已经删除。

### 4.4 摄像头主循环（`_on_frame`，33ms）

```text
frame = camera.read()
  ├─ None → 直接 return（不再计数、不再停表）
  └─ 有效 →
       crop = capture.crop_hand(frame)
       window.show_frame(crop, segment(crop))     # 主线程做一次分割
       info = capture.status() + size
       if 正在采集: capture.feed(frame)           # 内部限频 0.5s/张
       elif 正在识别:
           if 未分胜负: controller.feed_frame(frame)
           info += controller.status()
       window.show_camera_info(info)
       _refresh_board()
```

设计要点：

- 分割放在 presenter 而不是 view，view 只接收成品图；
- 分出胜负后停止喂帧，避免光标继续移动或重复落子；
- 棋盘每帧都重推一次完整 snapshot，逻辑简单，代价是每帧重绘 6×7 个圆。

### 4.5 识别器的懒加载

`_ensure_recognizer()` 只在第一次点“开始识别”或训练完成时加载：

1. 已有 `controller` 直接返回 True；
2. 否则在 `try` 里 import `GestureRecognizer` / `GestureController` 并加载 `model.pth`；
3. 任何异常（文件不存在、权重损坏、torch 版本不匹配）都只 `_warn(...)` 并向 stderr 打一行，返回 False，界面不弹窗。

### 4.6 训练线程

```text
_on_train_requested
  ├─ 训练线程已存在 → 忽略（防重复）
  ├─ dataset 里 jpg 少于 8 张 → stderr 警告并返回
  ├─ 停采集 / 关识别 / 同步按钮
  ├─ window.set_training(True, 0, epoch)     # 锁住所有训练参数与采集开关
  ├─ new QThread + TrainWorker，worker.moveToThread(thread)
  ├─ thread.started → worker.run
  ├─ worker.progress → _on_train_progress     # 跨线程排队回主线程
  ├─ worker.finished / failed → thread.quit
  └─ thread.finished → _on_train_thread_finished（deleteLater + 清空引用）
```

`TrainWorker.run()` 里包了 `try/except`，异常通过 `failed` 信号回主线程；否则子线程异常会让界面永远停在“训练中”。

训练结束：

- 成功：`set_training(False, 1, 1)` → 丢弃旧 `recognizer/controller` → 立即加载新模型；
- 失败：`set_training(False, 0, 0)` → stderr 打印 `训练失败：类型: 信息`。

## 5. 如何验证

```powershell
cd src
python main.py
```

无摄像头时窗口仍能启动，但终端会看到：

```text
[warn] 无法打开摄像头：请检查设备是否被占用，或在系统设置里允许应用访问摄像头。
```

无界面冒烟测试（需要 PySide6）：

```powershell
$env:QT_QPA_PLATFORM='offscreen'
python -c "
import sys; sys.path.insert(0, '.')
from PySide6.QtWidgets import QApplication
from view.window import MainWindow
from presenter.presenter import AppPresenter
app = QApplication([]); w = MainWindow(); p = AppPresenter(w)
w.show(); w.resize(900, 600); app.processEvents()
p.game.play_column(3); p._refresh_board(); app.processEvents()
p.shutdown(); print('smoke OK')
"
```
