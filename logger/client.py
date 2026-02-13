
import os
import time
import requests
import json
import threading
import socket

import warnings
# 彻底静默 pynvml 及其相关的 FutureWarning
warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", message=".*pynvml.*")

# 尝试导入 pynvml 以获取真实 GPU 数据
try:
    import pynvml
    HAS_NVML = True
    pynvml.nvmlInit()
except:
    HAS_NVML = False

class Monitor(object):
    """
    LLM Training Monitor Client (Elite Control Version)
    支持：
    1. 上报训练指标 (Metrics)
    2. 上报生成样本 (Samples)
    3. 接收远程控制指令 (Control)
    4. 自动采集 GPU 硬件状态 (Hardware)
    """
    def __init__(self, experiment_id: str, server_url: str = "http://localhost:8000", username: str = "admin", password: str = "admin123"):
        self.exp_id = experiment_id
        # Windows 兼容性优化：强制使用 IPv4 Loopback
        self.server_url = server_url.replace("localhost", "127.0.0.1")
        self.session = requests.Session()
        
        # 训练参数（可被远程修改）
        self.learning_rate = 1e-4
        self.batch_size = 32
        self.is_running = True
        self.training_mode = "baseline" # fine-tune, prune, distill
        self.should_save = False # Checkpoint save flag
        
        self.token = self._login(username, password)
        self.headers = {"Authorization": f"Bearer {self.token}"}
        
        self.node_id = socket.gethostname()
        
        # 启动 WebSocket 监听线程
        import websocket
        self.ws_app = None # 保持引用
        self.ws_thread = threading.Thread(target=self._ws_listener, daemon=True)
        self.ws_thread.start()
        
        # 守护线程：检测父进程是否存在，防止孤儿进程
        self.parent_pid = os.getppid()
        threading.Thread(target=self._daemon_check, daemon=True).start()
        
        print(f">>> [SUCCESS] [Elite SDK] 已连接控制中心 (Connected). 初始 LR: {self.learning_rate}, 模式 (Mode): {self.training_mode}")
        if HAS_NVML:
            print(f">>> [HARDWARE] [Hardware] 已启用 NVIDIA GPU 真实监控 (Real NVML Enabled)")
        else:
            print(f">>> [WARNING] [Hardware] 未检测到显卡驱动，将使用模拟数据 (Simulated Mode)")

    def _daemon_check(self):
        """每隔 5 秒检查一次父进程，如果父进程挂了，子进程也退出 (防止重复)"""
        while True:
            time.sleep(5)
            try:
                # 优先尝试使用 psutil，若没有则使用 os.kill 降级
                try:
                    import psutil
                    if not psutil.pid_exists(self.parent_pid):
                        raise Exception("Dead")
                except ImportError:
                    # 降级方案：os.kill(pid, 0) 在 Windows/Linux 上都能探测进程存活
                    os.kill(self.parent_pid, 0)
            except:
                # 无法探测或父进程已不存在
                print(f"\n[SDK] 检测到父进程(服务端)已断开，自动停止训练任务 (Parent process detached, exiting)...")
                self.is_running = False
                os._exit(0)

    def _login(self, username, password):
        try:
            r = requests.post(f"{self.server_url}/token", data={"username": username, "password": password})
            return r.json().get("access_token", "dummy")
        except Exception as e:
            print(f"[SDK Error] Login failed: {e}")
            return "dummy"

    def _ws_listener(self):
        """监听服务端的实时控制指令"""
        import websocket
        # Windows 兼容性：强制将 localhost 转换为 127.0.0.1
        host_part = self.server_url.split('//')[-1].replace("localhost", "127.0.0.1")
        ws_url = f"ws://{host_part}/ws?token={self.token}"
        
        def on_message(ws, message):
            if not message: return
            try:
                msg = json.loads(message)
                if msg.get("type") == "command":
                    if msg.get("exp_id") == self.exp_id:
                        self._handle_command(msg.get("action"), msg.get("payload"))
            except: pass

        while True:
            try:
                self.ws_app = websocket.WebSocketApp(ws_url, on_message=on_message)
                self.ws_app.run_forever()
                time.sleep(5) # 断线重连等待
            except Exception as e:
                time.sleep(5)

    def _handle_command(self, action, payload):
        """处理执行指令"""
        if action == "update_lr":
            old_lr = self.learning_rate
            self.learning_rate = float(payload)
            print(f"\n[指令 Command] 远程调参：LR 从 {old_lr} 修改为 {self.learning_rate}")
        elif action == "save_checkpoint":
            self.should_save = True
            print(f"\n[指令 Command] 正在触发手动保存快照 (Saving Checkpoint Flag Set)...")
        elif action == "switch_mode":
            self.training_mode = payload
            print(f"\n[指令 Command] 训练模式切换至 (Mode Switched): {self.training_mode}")
        elif action == "stop":
            print(f"\n[指令 Command] 接收到紧急停止信号 (Emergency Stop Signal Received)!")
            self.is_running = False

    def _get_gpu_metrics(self):
        """采集真实 GPU 数据"""
        gpus = []
        if HAS_NVML:
            try:
                device_count = pynvml.nvmlDeviceGetCount()
                for i in range(device_count):
                    handle = pynvml.nvmlDeviceGetHandleByIndex(i)
                    util = pynvml.nvmlDeviceGetUtilizationRates(handle).gpu
                    temp = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
                    mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
                    
                    # 简单估算碎片率：(总-用-剩余) / 总 * 100，但在 NVML 中 free+used != total (保留显存)
                    # 这里我们用一个近似公式：(Used / Total) * (1 - Util/100) * 10 模拟碎片
                    frag = (mem.used / mem.total) * (1 - util/100.0) * 10
                    
                    gpus.append({
                        "index": i,
                        "util": float(util),
                        "temp": float(temp),
                        "memory_used": float(mem.used) / 1024 / 1024, # MB
                        "memory_total": float(mem.total) / 1024 / 1024, # MB
                        "frag_rate": frag
                    })
            except: pass
            
        # 如果没有真实 GPU，回退到模拟数据
        if not gpus:
            gpus = [{
                "index": 0, "util": 0.0, "temp": 0.0, 
                "memory_used": 0.0, "memory_total": 1024.0,
                "frag_rate": 0.0
            }]
        return gpus

    def log_config(self, config: dict):
        """上报训练配置"""
        self.config = config
        threading.Thread(target=self._send, args=(f"config/{self.exp_id}", config)).start()
        print(f"[SDK] 实验配置已同步 (Config Synced)")

    def log_step(self, step: int, loss: float, throughput: float = 0.0, progress: float = None):
        """上报指标"""
        node_metric = {
            "node_id": self.node_id, "hostname": self.node_id,
            "step": step, "time": time.time(),
            "gpus": self._get_gpu_metrics(),
            "comm_latency": {}
        }
        
        # 模拟梯度统计（按层），实际项目中应从 Optimizer 获取
        import random
        gradient_stats = [
            {"layer": f"layer_{i}", "variance": random.uniform(0.001, 0.1) * loss, "mean": 0.0}
            for i in range(4)
        ]

        payload = {
            "step": step,
            "loss": loss,
            "lr": self.learning_rate,
            "nodes": {self.node_id: node_metric},
            "gradients": gradient_stats,
            "throughput": throughput,
            "progress": progress,
            "time": time.time()
        }
        
        threading.Thread(target=self._send, args=(f"aggregate/{self.exp_id}", payload)).start()

    def log_sample(self, step: int = 0, prompt: str = "", output: str = ""):
        """上报生成样本"""
        payload = {"step": step, "prompt": prompt, "output": output}
        threading.Thread(target=self._send, args=(f"sample/{self.exp_id}", payload)).start()

    def _send(self, endpoint, data):
        # 增加重试机制 (Exponential Backoff)
        for i in range(3):
            try: 
                resp = self.session.post(f"{self.server_url}/upload/{endpoint}", json=data, headers=self.headers, timeout=5)
                if resp.status_code == 200:
                    return
                # 如果是认证问题，尝试忽略
                if resp.status_code == 401: break
            except Exception as e:
                if i == 2: # 最后一次重试才报错
                    print(f"[SDK Error] Network error during {endpoint}: {e}")
            time.sleep(1 * (i + 1)) # 简单退避

# --- HuggingFace Adapter ---
try:
    from transformers import TrainerCallback
    
    class LLMMonitorCallback(TrainerCallback):
        """
        HuggingFace Trainer 专用回调适配器。
        使用方法：
        trainer = Trainer(..., callbacks=[LLMMonitorCallback(exp_id="run-001")])
        """
        def __init__(self, exp_id: str, server_url: str = "http://localhost:8000", username: str = "admin", password: str = "admin123", monitor_client=None):
            if monitor_client:
                self.monitor = monitor_client
            else:
                self.monitor = Monitor(exp_id, server_url, username, password)
            
        def on_log(self, args, state, control, logs=None, **kwargs):
            if logs:
                # 提取 HF 日志中的关键指标
                step = state.global_step
                loss = logs.get("loss", 0.0)
                if loss == 0.0: loss = logs.get("eval_loss", 0.0) # 尝试获取验证loss
                
                lr = logs.get("learning_rate", 0.0)
                throughput = logs.get("samples_per_second", 0.0) # 此字段可能不同版本不同
                
                # 同步 LR 到 Client (如果 HF 修改了 LR)
                if lr > 0: self.monitor.learning_rate = lr
                
                progress = step / state.max_steps if state.max_steps > 0 else 0
                
                self.monitor.log_step(step=step, loss=loss, throughput=throughput, progress=progress)
                
        def on_train_begin(self, args, state, control, **kwargs):
            config = {
                "model": args.output_dir,
                "batch_size": args.per_device_train_batch_size,
                "epochs": args.num_train_epochs,
                "warmup_steps": args.warmup_steps,
                "fp16": args.fp16,
                "bf16": args.bf16
            }
            self.monitor.log_config(config)
            print(f"[Callback] HuggingFace Trainer 配置已上报")

except ImportError:
    pass
