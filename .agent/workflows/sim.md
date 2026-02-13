---
description: 运行训练数据采集模拟器
---

启动模拟客户端，模拟产生 Loss 下降、GPU 波动以及模型文本采样的过程。

1. 环境确认
确保 `server/main.py` 已经处于运行状态。

2. 运行模拟脚本
// turbo
`python logger/client.py`

3. 观察面板
切换到浏览器控制台，您将看到名为 `test-run` 或时间戳命名的实验数据开始实时滚动。
