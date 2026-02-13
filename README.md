# Elite Monitor Pro: 大模型分布式训练监控专家系统

<p align="center">
  <img src="https://img.shields.io/badge/Status-Production--Ready-success?style=for-the-badge" alt="Status">
  <img src="https://img.shields.io/badge/Backend-Python%20FastAPI-blue?style=for-the-badge" alt="Backend">
  <img src="https://img.shields.io/badge/Frontend-React%20Vite-61dafb?style=for-the-badge" alt="Frontend">
  <img src="https://img.shields.io/badge/Database-SQLite%20(Bcrypt)-lightgrey?style=for-the-badge" alt="Database">
</p>

**Elite Monitor Pro** 是一款专为大模型（LLM）分布式训练设计的轻量级、专家级监控观测平台。它不仅提供基础的训练指标可视化，更深入硬件底层与系统架构，帮助开发者实时洞察训练过程中的每一处异常。

---

## 🌟 核心特性 (Key Features)

- 🩺 **深度异常诊断**：内置梯度分析、损失函数震荡监测，助您秒级定位梯度爆炸或消失。
- ⚡ **NCCL 通信矩阵**：实时显示多节点间的通信延迟，精准捕捉分布式训练中的网络瓶颈。
- 🧊 **极致视觉体验**：高端暗黑系玻璃拟态设计，符合现代 AI 实验室审美，支持全屏监控模式。
- 🔒 **工业级安全性**：基于 SQLite + Bcrypt 的用户认证系统，支持多用户管理与权限隔离。
- 🎮 **远程干预中心**：无需 SSH 登录，直接通过 Web 端调整学习率、保存 Checkpoint 或紧急停止训练。
- 📊 **自动审计报告**：一键生成 PDF 格式的实验总结报告，支持 CSV 指标导出。

---

## 🚀 快速开始 (Quick Start)

### 1. 克隆并安装
```bash
git clone https://github.com/jeja2023/llm-monitor.git
cd llm-monitor
# 建议使用虚拟环境
python -m venv .venv
source .venv/Scripts/activate  # Windows: .venv\Scripts\activate
pip install -r server/requirements.txt
```

### 2. 一键启动
项目根目录下预置了全栈启动脚本：
```bash
# 自动通过 Python 拉起服务端 (端口: 8000) 与 前端控制台 (端口: 5173)
python 启动全栈系统.py
```
*或者直接运行 `一键启动项目.bat` (仅限 Windows)*

### 3. 登录认证
- **初始地址**：`http://localhost:5173`
- **默认账号**：`admin`
- **初始密码**：`admin123` *(请在登录后及时进入“用户管理”页面修改)*

---

## 🛠 开发与扩展 (Development & Extension)

本系统内置了 **AI 协同开发框架**，位于 `.agent/` 目录：
- **UI 规范**：请参考 `.agent/skills/ui_style_guide/SKILL.md` 以保持视觉一致性。
- **采集扩展**：需要添加新指标？阅读 `.agent/skills/monitor_extension/SKILL.md` 获取全链路开发模板。

---

## 📂 项目结构 (Structure)

```text
├── server/             # FastAPI 后端：异步处理、WebSocket 广播、SQLite 认证
├── dashboard/          # React 前端：ECharts 聚合看板、Glassmorphism 组件库
├── logger/             # Python SDK：轻量级训练逻辑挂载点 (Monitor)
├── examples/           # 示例代码：如何将您的模型训练接入监控
├── models/             # (Ignored) 存放 GGUF/PyTorch 模型权重
└── datasets/           # (Ignored) 存放训练数据集
```

---

## ⚖️ 开源协议 (License)

基于 MIT License 开源。欢迎所有 AI 开发者参与贡献！

---
<p align="right">—— 由 <b>jeja2023</b> 倾情打造</p>
