# 杀戮尖塔2 - 鸡煲桌宠顾问

这是一个本地桌宠项目。桌宠形象是鸡煲风格的大头机器人，但游戏指导目标是全角色覆盖：Ironclad、Silent、Regent、Necrobinder、Defect。

当前版本是可运行 MVP：默认只显示透明悬浮桌宠本体，不再是挂着一个大窗口。它会截图识别游戏画面，用 YOLO 定位 UI 元素，用 OCR 读取裁剪后的文字，并在你主动请求时调用 DeepSeek 给出建议。后台监控只低频观察状态和做必要提醒，不会持续轮询 AI。

## 重要文件

```text
桌宠/
├── main.py                    # 应用入口；支持 python main.py --check 自检
├── config.py                  # 读取本地配置
├── config_local.json          # 本地私密配置，已被 .gitignore 忽略
├── config_local.example.json  # 可提交的配置示例
├── requirements.txt           # Python 依赖
├── requirements-yolo.txt      # YOLO 推理/训练依赖
├── tools/train_yolo.py        # 训练 UI 检测模型
├── 启动桌宠.bat               # Windows 启动脚本，纯 ASCII，避免中文编码炸 cmd
├── 桌宠.py                    # 兼容旧启动方式，转到 main.py
├── assets/
│   ├── jibao_pet.png          # 当前桌宠正式形象，大头鸡煲透明 PNG
└── src/
    ├── advisor.py             # DeepSeek 调用、缓存、节流、全角色提示词
    ├── pet.py                 # tkinter 桌宠 UI
    ├── detector.py            # YOLO UI 元素检测包装层
    └── recognizer.py          # YOLO 定位 + OCR 裁剪读取 + 调试图保存
```

`项目总结.md` 已删除，后续项目说明只维护这个 README。

## 本机配置

`config_local.json` 是你的本地私密配置，不要提交到 git。当前格式如下：

```json
{
  "deepseek_api_key": "你的 DeepSeek API Key",
  "tesseract_cmd": "D:\\tesseract\\tesseract.exe"
}
```

说明：

- `deepseek_api_key`：DeepSeek API Key。
- `tesseract_cmd`：Tesseract OCR 可执行文件路径。你当前安装在 `D:\tesseract\tesseract.exe`。
- 如果同时设置了环境变量 `DEEPSEEK_API_KEY` 或 `TESSERACT_CMD`，环境变量优先。
- `config.py` 支持 UTF-8 和 UTF-8 BOM，手动用记事本/PowerShell 改配置也不容易报错。

## 安装依赖

```powershell
cd "C:\Users\hp\Desktop\桌宠"
python -m pip install -r requirements.txt
```

Tesseract OCR 已安装到 `D:\tesseract\tesseract.exe`。如果以后换路径，修改 `config_local.json` 的 `tesseract_cmd`。

YOLO 推理/训练依赖单独放在 `requirements-yolo.txt`。当前已经本地安装过一次：

```powershell
python -m pip install -r requirements-yolo.txt
```

这样设计是为了让桌宠启动不被大体积 AI 依赖拖死。没有训练好的模型时，程序会自动进入 fallback + 采集调试模式。

## 自检

推荐先跑自检，不打开桌宠窗口：

```powershell
cd "C:\Users\hp\Desktop\桌宠"
python main.py --check
```

也可以验证启动脚本本身：

```cmd
cd /d "C:\Users\hp\Desktop\桌宠"
启动桌宠.bat --check
```

自检会检查：Python 依赖、DeepSeek key、Tesseract 路径和版本、鸡煲 PNG 透明资产、OCR/YOLO 识别器样例。

## 启动

双击 `启动桌宠.bat`，或运行：

```powershell
cd "C:\Users\hp\Desktop\桌宠"
python main.py
```

## 使用方式

- 单击拖动：移动桌宠。
- 右键/双击：打开功能菜单。
- `开始监控`：低频识别屏幕，不持续调用 AI。
- `识别`：手动识别当前游戏画面。
- `建议`：识别当前画面后调用 DeepSeek 给建议。
- 菜单里的牌库、抽牌堆、弃牌堆：建议先在游戏里打开对应界面，再点桌宠请求识别。
- 菜单里的路线、商店、敲牌：会把当前状态和重点问题发给 AI。
- `保存训练截图`：保存当前屏幕到 `data/screenshots/raw`，用于后续 YOLO 标注。
- `打开调试面板`：查看识别状态和日志。
- `打开最近调试图`：打开最近一次识别保存的带框截图。

## YOLO + OCR 识别策略

现在的识别不再靠“全屏 OCR 硬读”。新流程是：

1. YOLO 检测 UI 元素位置。
2. 对检测框进行裁剪。
3. OCR 只读取裁剪后的标题/数字区域。
4. OCR 结果再用卡名库做模糊纠错。
5. 每次识别保存调试图，方便看它到底框到了哪里。

YOLO 类别在 `data/dataset.yaml` 里：

```text
hand_card
reward_card
shop_card
deck_button
draw_pile
discard_pile
relic
potion
map_node
hp_area
gold_area
energy_area
enemy_intent
```

模型默认位置：

```text
models/sts2_ui_yolo.pt
```

如果这个模型不存在，`src/detector.py` 会报告 `YOLO model not found`，识别器会使用 fallback 框位，并保存截图/调试图给你积累数据。也就是说，没有模型时不会假装精准，只会进入“采集训练材料”的状态。

## 数据集怎么做

先不要标卡名，只标 UI 元素框。

推荐第一批数据：

- 战斗界面：100 张
- 卡牌奖励：50 张
- 商店：50 张
- 地图：50 张
- 牌库/抽牌堆/弃牌堆：50 张
- 事件/休息/遗物奖励：50 张

操作流程：

1. 游戏运行时右键桌宠。
2. 点 `保存训练截图`。
3. 截图会保存到 `data/screenshots/raw`。
4. 用 LabelImg、CVAT、Label Studio 或 Roboflow 标成 YOLO 格式。
5. 按 YOLO 目录放置：

```text
data/
├── images/
│   ├── train/
│   └── val/
└── labels/
    ├── train/
    └── val/
```

训练：

```powershell
python tools/train_yolo.py
```

训练完成后脚本会把最优权重复制到：

```text
models/sts2_ui_yolo.pt
```

## AI 调用策略

为了避免浪费 token：

- 手动点击建议时才优先调用 AI。
- 后台监控默认 8 秒检查一次画面。
- 自动 AI 只在疑似卡牌奖励、商店、地图、休息点等关键场景低频触发。
- 同一局面会缓存 180 秒。
- 手动调用冷却 12 秒，自动调用冷却 120 秒。
- 每日调用上限在 `src/advisor.py` 里，当前为 80 次。

## 全角色策略范围

顾问不是只会鸡煲。鸡煲只是桌宠形象。提示词明确要求覆盖五个角色：Ironclad、Silent、Regent、Necrobinder、Defect。

如果 OCR 没识别出角色，AI 会根据手牌、遗物和 OCR 原文推断；仍不确定时会说明信息不完整。

## 桌宠形象

当前正式形象是 `assets/jibao_pet.png`。它是透明 PNG，参考了你给的几张鸡煲表情图：大头、黄金沙色面壳、两个蓝色发光圆孔、粗黑线条、小爪子。现在默认界面只显示这只宠物本体，调试信息不会常驻在屏幕上。

## Git 上传注意

`.gitignore` 已忽略：

```text
config_local.json
__pycache__/
*.py[cod]
.idea/
.venv/
venv/
tesseract_installer.exe
installer_help*.txt
*.bad
assets/*_chromakey.png
assets/jibao_pet_v*.png
assets/robot.svg
data/screenshots/raw/*.png
data/debug/*.png
data/debug/*.json
models/*.pt
runs/
.ultralytics/
```

上传仓库时应提交代码、README、requirements、config_local.example.json、assets/jibao_pet.png。不要提交 config_local.json、安装器、.venv、__pycache__。

## 目前限制

- 没有训练好的 `models/sts2_ui_yolo.pt` 之前，检测仍然只是 fallback 框位。
- 牌库详情、商店、地图、奖励界面要靠你的实际截图逐步训练 YOLO。
- 目前不会自动点击游戏，只做建议，避免误操作。
