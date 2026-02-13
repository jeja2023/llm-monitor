import os
import sys
import io

# 强制设置 UTF-8 编码，解决 Windows 终端中文乱码问题
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    os.environ['PYTHONIOENCODING'] = 'utf-8'

# 补丁：确保脚本能找到项目根目录下的模块
root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if root_dir not in sys.path:
    sys.path.append(root_dir)

import time
import random
import requests
from logger.client import Monitor

def run_smoke_test(base_url="http://localhost:8000"):
    print(">>> [TEST] [Test] 正在启动系统一键冒烟测试 (Starting System Smoke Test)...")
    
    # 1. 登录
    try:
        login_resp = requests.post(f"{base_url}/token", data={"username": "admin", "password": "admin123"})
        if login_resp.status_code != 200:
            print(f"[ERROR] 登录失败 (Login Failed): {login_resp.text}")
            return
        token = login_resp.json()["access_token"]
        print("[SUCCESS] 身份验证通过 (Auth Success)")
    except Exception as e:
        print(f"[ERROR] 无法连接服务器 (Connection Failed): {e}")
        return

    # 2. 初始化监控（模拟一个真实的训练任务）
    exp_id = f"SMOKE-TEST-{int(time.time())}"
    monitor = Monitor(exp_id)
    # 这里我们手动设置 token 以跳过 SDK 内部可能的登录提示（因为我们已经有 token 了）
    # 但由于之前的 SDK 是自动处理登录的，我们这里直接运行它即可
    
    print(f"[START] 正在启动模拟实验 (Starting Demo Exp): {exp_id}")
    
    # 3. 模拟配置上报
    monitor.log_config({
        "test_mode": "Smoke Test",
        "duration": "10 Steps",
        "target": "Full System Verification"
    })

    # 4. 模拟数据上报循环
    for i in range(1, 11):
        loss = 1.0 / (i + 0.5) + random.uniform(0, 0.05)
        # 模拟吞吐量上报
        throughput = random.uniform(1500, 2000)
        monitor.log_step(step=i*100, loss=loss, throughput=throughput)
        
        # 模拟生成一条样本
        if i % 5 == 0:
            monitor.log_sample(step=i*100, prompt="Hello, test system!", output=f"System is working fine at step {i*100}")
            
        if i % 3 == 0:
            print(f"I am a log message from the smoke test process! Step {i*100}")
            
        print(f"   [Step {i*100}] Loss: {loss:.4f} - 已同步 (Synced)")
        sys.stdout.flush() # 强制刷新缓冲 ensure logs are sent immediately
        time.sleep(1)

    print(f"\n[DONE] 冒烟测试完成 (Smoke Test Finished)！您现在可以在看板中查看对应报告。")

if __name__ == "__main__":
    run_smoke_test()
