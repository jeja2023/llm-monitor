---
name: monitor_extension
description: 用于扩展 LLM Monitor 的监控指标、采样类型或硬件采集逻辑。
---

# 监控扩展技能 (Monitor Extension)

本技能提供了一套标准流程，用于向本项目添加新的监控维度或控制能力。

## 1. 扩展数据模型 (Backend)
在 `server/main.py` 中更新 Pydantic 模型：
- **节点级指标**：修改 `NodeMetric` 以增加字段（如 CPU/Disk），并在 `GpuMetric` 中增加单卡特有字段。
- **实验级聚合**：修改 `ExperimentMetrics` 增加全局指标（如 Throughput, Gradients）。
- **通信指标**：在 `comm_latency` 字典中添加新的链路类型。

## 2. 增强采集逻辑 (Logger)
在 `logger/client.py` 中：
- **实时采集**：在 `log_step` 中打包新字段，确保使用异步线程上报。
- **指令处理器**：若需增加新的远程控制项，在 `_handle_command` 中添加逻辑分支。

## 3. 可视化集成 (Dashboard)
在 `dashboard/src/App.jsx` 中：
- **实时流**：在 `onmessage` 中处理 `aggregate` 数据包。
- **看板组件**：在 `DisplayArea` 中增加对应的可视化 Card 或图表。

## 4. 最佳实践
- **集群一致性**：所有节点上报的字段 Key 必须完全一致。
- **协议闭环**：每增加一个控制命令，必须在前端 UI 建立触发器并在采集端实现逻辑。
- **数据压缩**：优先在采集端完成统计汇总，避免上传原始张量。
