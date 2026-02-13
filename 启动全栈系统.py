import subprocess
import os
import sys
import time
import io
import webbrowser

# 强制设置 UTF-8 编码，解决 Windows 终端中文乱码问题
if sys.platform == 'win32':
    os.system('chcp 65001 > nul')
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    os.environ['PYTHONIOENCODING'] = 'utf-8'

def start_project():
    print("="*60)
    print("   LLM MONITOR ELITE PRO - 虚拟环境全栈启动脚本")
    print("="*60)

    root_dir = os.path.dirname(os.path.abspath(__file__))
    
    # 尝试检测多种常见的虚拟环境目录名
    possible_venv_names = [".venv", "venv", "env", ".env"]
    venv_dir = None
    
    for name in possible_venv_names:
        candidate = os.path.join(root_dir, name)
        # 预判 Python 解释器路径
        if sys.platform == "win32":
            py_path = os.path.join(candidate, "Scripts", "python.exe")
        else:
            py_path = os.path.join(candidate, "bin", "python")
        
        if os.path.exists(py_path):
            venv_dir = candidate
            venv_python = py_path
            print(f"[SUCCESS] 检测到现有的虚拟环境: {name}")
            break

    # 如果没检测到，则默认使用 .venv 并准备创建
    if not venv_dir:
        venv_dir = os.path.join(root_dir, ".venv")
        if sys.platform == "win32":
            venv_python = os.path.join(venv_dir, "Scripts", "python.exe")
        else:
            venv_python = os.path.join(venv_dir, "bin", "python")

    # 根据系统确定 pip 路径
    if sys.platform == "win32":
        venv_pip = os.path.join(venv_dir, "Scripts", "pip.exe")
    else:
        venv_pip = os.path.join(venv_dir, "bin", "pip")

    # 1. 如果最终确定的解释器不存在，则创建
    is_new_venv = False
    if not os.path.exists(venv_python):
        print(f"\n[WAIT] 未检测到有效的虚拟环境，正在创建 (.venv)...")
        subprocess.run([sys.executable, "-m", "venv", venv_dir], check=True)
        print("[SUCCESS] 虚拟环境创建成功")
        is_new_venv = True

    # 2. 智能安装/更新依赖（仅在必要时）
    req_file = os.path.join(root_dir, "server", "requirements.txt")
    marker_file = os.path.join(venv_dir, ".last_install")
    
    should_install = is_new_venv
    if os.path.exists(req_file):
        if not os.path.exists(marker_file) or os.path.getmtime(req_file) > os.path.getmtime(marker_file):
            should_install = True

    if should_install and os.path.exists(req_file):
        print("\n>>> 检测到依赖变更或新环境，正在验证项目依赖...")
        try:
            subprocess.run([venv_pip, "install", "-r", req_file], check=True)
            # 更新标记文件时间
            with open(marker_file, "w") as f: f.write(str(time.time()))
            print("[SUCCESS] 依赖库同步完毕")
        except Exception as e:
            print(f"[ERROR] 依赖安装失败，请检查网络或配置: {e}")
    else:
        print("\n>>> 依赖库已是最新，跳过验证阶段提升启动速度。")

    # 3. 启动后端 (使用虚拟环境 Python)
    # 启动时加载已由 lifespan 处理
    # load_db()
    server_script = os.path.join(root_dir, "server", "main.py")
    server_cmd = [venv_python, server_script]
    
    # 使用 CREATE_NEW_CONSOLE 在 Windows 上打开新窗口以便观察日志 (可选)
    # 这里我们保持在后台运行但增加健康检查
    server_proc = subprocess.Popen(server_cmd, cwd=root_dir)
    
    # 增强：循环检查后端是否真正可用
    print("[WAIT] 等待后端服务就绪 (Waiting for backend)", end="", flush=True)
    backend_ready = False
    for count in range(15): # 最多等待 15 秒
        time.sleep(1)
        print(f"\r[WAIT] 等待后端服务就绪 (Waiting for backend){'.' * (count % 6)}", end="", flush=True)
        try:
            # 尝试连接后端心跳或简单接口
            import urllib.request
            import urllib.error
            
            with urllib.request.urlopen("http://127.0.0.1:8000/jobs/list", timeout=1) as response:
                if response.status == 200:
                    backend_ready = True
                    break
        except urllib.error.HTTPError as e:
            # 401 说明服务已启动但需要鉴权，也视为就绪
            if e.code == 401:
                backend_ready = True
                break
        except:
            pass
        
        # 检查进程是否已退出
        if server_proc.poll() is not None:
            print("\n❌ 后端进程启动失败或已崩溃 (Backend crashed).")
            break
            
    if backend_ready:
        print("\n[SUCCESS] 后端服务已就绪 (Backend is Ready)")
    else:
        print("\n[WARNING] 后端响应超时，请手动检查 server/main.py 运行日志。")
    
    # 4. 启动前端
    print("\n>>> [2/2] 正在启动 Vite 前端看板...")
    frontend_dir = os.path.join(root_dir, "dashboard")
    node_modules = os.path.join(frontend_dir, "node_modules")
    if not os.path.exists(node_modules):
        print("🚩 正在安装前端 NPM 依赖...")
        subprocess.run(["npm", "install"], cwd=frontend_dir, shell=True)

    frontend_cmd = ["npm", "run", "dev"]
    frontend_proc = subprocess.Popen(frontend_cmd, cwd=frontend_dir, shell=True)

    print("\n" + "="*60)
    print("[SUCCESS] 全栈系统启动成功！")
    print("[LINK] 访问地址: http://127.0.0.1:5173")
    print("="*60)
    
    # 自动打开浏览器
    time.sleep(2)
    webbrowser.open("http://127.0.0.1:5173")

    print("\n提示: 保持此窗口运行以维持服务。按 Ctrl+C 停止。")
    
    try:
        while True:
            # 定期检查进程状态
            if server_proc.poll() is not None:
                print("\n[STOP] 后端服务意外停止。")
                break
            if frontend_proc.poll() is not None:
                print("\n[STOP] 前端服务意外停止。")
                break
            time.sleep(2)
    except KeyboardInterrupt:
        print("\n>>> 正在安全关闭服务...")
    finally:
        server_proc.terminate()
        frontend_proc.terminate()
        print("[DONE] 服务已关闭。")

if __name__ == "__main__":
    try:
        start_project()
    except Exception as e:
        print(f"\n[ERROR] 启动脚本发生错误: {e}")
        input("按回车键退出...")

