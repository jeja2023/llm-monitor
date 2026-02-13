import os
import sys
import time
import argparse
import random
import io

# 强制设置 UTF-8 编码，解决 Windows 终端中文乱码问题
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    os.environ['PYTHONIOENCODING'] = 'utf-8'

# --- 1. 环境准备 ---
# 将项目根目录加入路径，确保能导入 logger客户端
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from logger.client import Monitor
except ImportError:
    print("[ERROR] 错误 (Error): 无法导入 Monitor SDK，请检查路径。")
    sys.exit(1)

# 尝试导入 PyTorch (真实训练必需)
try:
    import torch
    import torch.nn as nn
    import torch.optim as optim
    HAS_TORCH = True
    print("[SUCCESS] 检测到 PyTorch 环境，准备执行真实训练内核 (PyTorch Detected)...")
except ImportError:
    HAS_TORCH = False
    print("[WARNING] 警告 (Warning): 未检测到 PyTorch，将回退到逻辑演示模式 (Fallback to Demo).")

# --- 2. 真实训练代码模板 ---

def real_training_logic(args):
    """
    这是一个标准的 PyTorch 训练循环接入示例。
    您可以将您的 Dataloader 和 Model 代码直接粘贴到此处。
    """
    
    # A. 初始化监控 (Monitor Initialization)
    # ---------------------------------------------------------
    print(f"[INFO] 连接监控服务器 (Connecting): {args.job_id}")
    monitor = Monitor(
        experiment_id=args.job_id,
        server_url="http://localhost:8000"
    )
    
    # B. 上报超参数 (Hyperparameters)
    # ---------------------------------------------------------
    config = {
        "model_architecture": args.model,  # 如 Llama-3
        "dataset_name": args.dataset,      # 如 Wikipedia
        "initial_lr": args.lr,
        "batch_size": args.batch_size,
        "optimizer": "AdamW",
        "optimizer": "AdamW",
        "device": "cuda" if HAS_TORCH and torch.cuda.is_available() else "cpu",
        "task_type": args.task_type
    }
    monitor.log_config(config)
    print(f"[SUCCESS] 实验配置已上传 (Config Uploaded) [Task: {args.task_type}]")

    # C. 准备模型与数据 (Model & Data Preparation)
    # ---------------------------------------------------------
    if HAS_TORCH:
        # 示例：构建一个简单的线性模型用于演示 (实际请替换为您的大模型)
        model = nn.Linear(10, 1)
        optimizer = optim.AdamW(model.parameters(), lr=args.lr)
        criterion = nn.MSELoss()
        
        criterion = nn.MSELoss()
        
        # --- 数据集路径解析 ---
        dataset_root = os.path.join(os.getcwd(), "datasets", args.dataset)
        
        if args.task_type == "LLM":
            # --- LLM 专属目录 (位于 LLM/ 子目录下) ---
            llm_root = os.path.join(dataset_root, "LLM")
            pretrain_path = os.path.join(llm_root, "pretrain")
            sft_path = os.path.join(llm_root, "sft_train")
            rlhf_path = os.path.join(llm_root, "rlhf")
            
            print(f"[DATA] LLM 模式探测: {llm_root}")
            if os.path.exists(pretrain_path):
                print(f"  ├── Pretrain Set: {pretrain_path} (已发现)")
            if os.path.exists(sft_path):
                print(f"  ├── SFT Set:      {sft_path} (已发现)")
            if os.path.exists(rlhf_path):
                print(f"  ├── RLHF Set:     {rlhf_path} (已发现)")
                
        else:
            # --- CV 专属目录 (位于 CV/ 子目录下) ---
            cv_root = os.path.join(dataset_root, "CV")
            train_path = os.path.join(cv_root, "train")
            val_path = os.path.join(cv_root, "val")
            test_path = os.path.join(cv_root, "test")
            error_path = os.path.join(cv_root, "bad_cases")

            print(f"[DATA] CV 模式探测 (CV Mode): {cv_root}")
            if os.path.exists(train_path):
                print(f"  ├── 训练集 (Train Set): {train_path} (已发现 Found)")
            if os.path.exists(val_path):
                print(f"  ├── 验证集 (Val Set):   {val_path} (已发现 Found)")
            if os.path.exists(test_path):
                print(f"  ├── 测试集 (Test Set):  {test_path} (已发现 Found)")
            if os.path.exists(error_path):
                print(f"  ├── 脏数据 (Bad Cases): {error_path} (已发现 Found)")
        
        # 模拟数据加载器
        # dataloader = ...
    else:
        print("[INFO] (无 PyTorch) 模拟模型初始化 (Demo Initialization)...")

    # D. 训练主循环 (Training Loop)
    # ---------------------------------------------------------
    monitor.is_running = True
    step = 0
    total_steps = 10000
    last_time = time.time()

    print("[START] 开始训练 (Starting Training)...")
    
    while monitor.is_running and step < total_steps:
        step += 1
        
        # 1. 获取动态参数 (Dynamic Control)
        #    从看板获取最新的学习率，并应用到优化器
        current_lr = monitor.learning_rate
        
        if HAS_TORCH:
            # 在 PyTorch 中应用动态 LR
            for param_group in optimizer.param_groups:
                if param_group['lr'] != current_lr:
                    param_group['lr'] = current_lr
                    # print(f"LR Updated to {current_lr}")

            # 2. 前向与反向传播 (Forward & Backward)
            # -------------------------------------
            # inputs, targets = next(dataloader)
            inputs = torch.randn(args.batch_size, 10) # 模拟输入
            targets = torch.randn(args.batch_size, 1) # 模拟标签
            
            optimizer.zero_grad()
            outputs = model(inputs)
            loss = criterion(outputs, targets)
            loss.backward()
            
            # --- Pruning / Distillation 模式响应 ---
            # if monitor.training_mode == 'prune': ...
            
            optimizer.step()
            
            current_loss = loss.item()
        else:
            # 模拟 Loss
            current_loss = 2.0 * (0.999 ** step) + (random.random() * 0.1)
            time.sleep(0.1) # 模拟计算耗时

        # 3. 上报指标 (Log Metrics)
        # -------------------------------------
        # 建议每 X 个 step 上报一次，避免网络拥塞
        if step % 5 == 0:
            # 计算吞吐量 (Throughput)
            now = time.time()
            dt = now - last_time
            # 吞吐量 = 处理的样本数 / 耗时 (Tokens/s 或 Samples/s)
            # 这里简单起见，每 5 步计算一次，包含 5 个 batch
            throughput = (args.batch_size * 5) / dt if dt > 0 else 0
            last_time = now

            monitor.log_step(step=step, loss=current_loss, throughput=throughput, progress=step/total_steps)
            
            # --- 实时进度条显示 ---
            # -------------------------------------
            progress = (step / total_steps) * 100
            bar_len = 20
            filled = int(bar_len * step / total_steps)
            bar = '#' * filled + '-' * (bar_len - filled)
            # 使用 \r 实现单行覆盖更新
            sys.stdout.write(f"\r[PROGRESS] 训练进度: [{bar}] {progress:>.1f}% | Step: {step}/{total_steps} | Loss: {current_loss:.4f}  ")
            sys.stdout.flush()

        # 4. 上报样本 (Log Samples) - 可选
        # -------------------------------------
        if step % 50 == 0:
            if args.task_type == "CV":
                # CV 任务：上报图像分类结果 (模拟)
                monitor.log_sample(
                    step=step,
                    prompt="[Image] batch_0.jpg",
                    output=f"Pred: Class_{random.randint(0, 999)} (Conf: {random.random():.2f})"
                )
            else:
                # LLM 任务：上报文本生成结果
                monitor.log_sample(
                    step=step, 
                    prompt="Explain Quantum Physics", 
                    output=f"Model output at step {step} (Loss: {current_loss:.4f})..."
                )

        # 5. 响应 Checkpoint保存指令
        # -------------------------------------
        if monitor.should_save:
            save_path = os.path.join("outputs", f"model_{args.job_id}_step_{step}.pt")
            print(f"\n[SAVE] [Command] 正在保存快照 (Saving Checkpoint) -> {save_path}")
            if HAS_TORCH:
                torch.save(model.state_dict(), save_path)
            else:
                # 模拟保存动作
                with open(save_path + ".dummy", "w") as f: f.write("dummy-weights")
            
            # 向看板发送一个事件记录
            monitor.log_sample(step=step, prompt="[SYSTEM]", output=f"SUCCESS: Checkpoint saved to {save_path}")
            monitor.should_save = False # 重置标志位

        # 6. 响应停止指令
        # -------------------------------------
        if not monitor.is_running:
            print("\n[STOP] [Command] 接收到紧急停止指令 (Stop Command)，正在安全退出...")
            break

    print(f"\n[DONE] 训练结束 (Finished)。最终模型已存放至 'outputs' 文件夹。")

if __name__ == "__main__":
    # 解析 Dashboard 传入的参数
    parser = argparse.ArgumentParser()
    parser.add_argument("--job_id", type=str, required=True)
    parser.add_argument("--model", type=str, default="DemoModel")
    parser.add_argument("--dataset", type=str, default="DemoData")
    # 注意：Dashboard 传来的 lr 是 float
    parser.add_argument("--lr", type=float, default=0.001)
    parser.add_argument("--batch_size", type=int, default=32)
    parser.add_argument("--task_type", type=str, default="LLM") # LLM or CV
    
    args = parser.parse_args()
    real_training_logic(args)
