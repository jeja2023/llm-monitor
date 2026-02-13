"""
[Elite Pro] 真实模型训练接入示例

本脚本展示如何将 LLM Monitor 监控 SDK 集成到您的 PyTorch/TensorFlow 训练代码中。
支持功能：
- loss/lr 实时上报
- 远程动态调整学习率
- 远程触发剪枝(Pruning)、蒸馏(Distillation)逻辑
- 文本生成效果实时回传
"""

import time
import random
import os
import sys
import argparse
import io

# 强制设置 UTF-8 编码，解决 Windows 终端中文乱码问题
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    os.environ['PYTHONIOENCODING'] = 'utf-8'

# --- 1. 环境准备 ---
# 将项目根目录加入路径，确保能导入 logger客户端
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from logger.client import Monitor

def real_training_loop(args):
    print(">>> [Training] 初始化训练环境...")
    print(f">>> [Config] Job ID: {args.job_id}")
    print(f">>> [Config] Model: {args.model}")
    print(f">>> [Config] Dataset: {args.dataset}")
    print(f">>> [Config] LR: {args.lr}")
    
    # --- 1. 模型来源说明 (Model Source) ---
    # 在真实场景中，您的模型通常来自 HuggingFace 或 ModelScope 下载到本地的权重
    # 例如：
    # from transformers import AutoModelForCausalLM, AutoTokenizer
    #
    # model_path = "./models/Llama-3-8B"  # <--- 本地路径
    # model = AutoModelForCausalLM.from_pretrained(model_path, device_map="auto")
    # tokenizer = AutoTokenizer.from_pretrained(model_path)
    
    # 这里为了演示方便，我们使用变量模拟一个 "Virtual Model"
    model_name = f"{args.model}-SFT (Simulation)"
    print(f">>> [Model] 已加载本地权重: {model_name}")

    dataset_size = 10000
    current_epoch = 0
    total_epochs = 3
    total_steps = total_epochs * 100
    last_time = time.time()
    
    # 2. 初始化监控客户端
    # 使用传入的 Job ID 作为 experiment_id，以便 Server 能够关联
    monitor = Monitor(
        experiment_id=args.job_id, 
        server_url="http://localhost:8000"
    )
    
    # 3. 上报初始配置 (Hyperparameters)
    config = {
        "model": args.model,
        "dataset": args.dataset,
        "precision": "bf16",
        "max_seq_len": 2048,
        "optimizer": {
            "type": "AdamW_8bit",
            "lr": args.lr, # 使用命令行传入的初始 LR
            "weight_decay": 0.05
        },
        "batch_size": args.batch_size,
        "hardware": "A100-80G x 8 (Simulated)"
    }
    monitor.log_config(config)
    print(f">>> [Monitor] 实验已注册: {monitor.exp_id}")

    # --- 训练主循环 ---
    step = 0
    try:
        while current_epoch < total_epochs and monitor.is_running:
            for batch in range(100): # 模拟每个 Epoch 100 个 Step
                if not monitor.is_running: break
                
                step += 1
                
                # --- A. 核心训练逻辑 (模拟) ---
                # 在真实代码中：
                # outputs = model(batch)
                # loss = criterion(outputs, targets)
                # loss.backward()
                
                # 模拟 Loss 曲线：受学习率和训练进度影响
                base_loss = 2.0 / (1 + step * 0.01) 
                noise = random.uniform(-0.1, 0.1)
                
                # --- B. 响应远程控制 (关键) ---
                # 场景 1：动态调参 (Dynamic LR)
                # 用户在看板拖动滑块后，monitor.learning_rate 会自动更新
                current_lr = monitor.learning_rate
                # optimizer.param_groups[0]['lr'] = current_lr (真实 PyTorch 写法)
                
                # 场景 2：模式切换 (Mode Switching)
                # 用户在看板切换 "Pruning" 或 "Distillation" 模式
                if monitor.training_mode == "prune":
                    # 执行剪枝特定逻辑，例如增加稀疏性正则惩罚
                    loss_penalty = 0.5 
                    if step % 10 == 0:
                         print(f"[Pruning] 正在计算稀疏掩码... Target Sparsity: 50%")
                elif monitor.training_mode == "distill":
                    # 执行蒸馏逻辑，计算 Student-Teacher KL 散度
                    loss_penalty = 0.2
                    if step % 10 == 0:
                        print(f"[Distill] 同步 Teacher 模型 Logits...")
                else:
                    loss_penalty = 0.0
                
                # 场景 3：响应 Checkpoint 保存指令
                if monitor.should_save:
                    print(f">>> [Checkpoint] 已捕获保存信号！正在将模型权重写入磁盘: checkpoint_{step}.pt")
                    # torch.save(model.state_dict(), f"checkpoint_{step}.pt")
                    monitor.should_save = False # 重置信号

                final_loss = base_loss + loss_penalty + noise

                # --- C. 上报实时指标 ---
                # 建议每 1-10 个 step 上报一次
                if step % 5 == 0:
                    # 计算吞吐量 (Throughput)
                    now = time.time()
                    dt = now - last_time
                    # 吞吐量 = 处理的样本数 / 耗时 (Tokens/s 或 Samples/s)
                    throughput = (args.batch_size * 5) / dt if dt > 0 else 0
                    last_time = now
                    
                    progress = step / total_steps
                    monitor.log_step(step=step, loss=final_loss, throughput=throughput, progress=progress)
                
                # --- D. 上报生成效果 (Text Generation) ---
                # 可以在训练中途进行 eval，查看模型当前的生成能力
                if step % 20 == 0:
                    # 模拟生成
                    prompts = ["Hello, who are you?", "Explain Quantum Physics.", "写一首关于春天的诗。"]
                    prompt = random.choice(prompts)
                    
                    if final_loss > 1.0:
                        output = "I... am... model... (training not finished)"
                    else:
                        output = f"I am {model_name}, capable of helping you. (Mode: {monitor.training_mode})"
                        
                    monitor.log_sample(step=step, prompt=prompt, output=output)
                    print(f"   [Sample] {prompt} -> {output}")

                time.sleep(0.5) # 模拟计算耗时
            
            current_epoch += 1
            # Checkpoint 保存逻辑
            # torch.save(model.state_dict(), f"epoch_{current_epoch}.pt")
            
    except KeyboardInterrupt:
        print("\n>>> 训练被手动中断")

    print(">>> 训练结束")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run LLM Training with Monitor")
    parser.add_argument("--job_id", type=str, default=f"JOB-MANUAL-{int(time.time())}", help="Job ID")
    parser.add_argument("--model", type=str, default="Llama-3-8B", help="Model Name")
    parser.add_argument("--dataset", type=str, default="Wikipedia-ZH", help="Dataset Name")
    parser.add_argument("--lr", type=float, default=0.0001, help="Learning Rate")
    parser.add_argument("--batch_size", type=int, default=32, help="Batch Size")
    
    args = parser.parse_args()
    real_training_loop(args)
