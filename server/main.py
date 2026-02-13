# 兼容性补丁：修复 passlib 与新版 bcrypt 的冲突
import bcrypt
import sys
import os
import io

# 强制设置 UTF-8 编码，解决 Windows 终端中文乱码问题
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    os.environ['PYTHONIOENCODING'] = 'utf-8'

try:
    if not hasattr(bcrypt, "__about__"):
        class About: __version__ = bcrypt.__version__
        bcrypt.__about__ = About
except: pass

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Depends, status, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel
from typing import List, Dict, Optional, Any
from datetime import datetime, timedelta, timezone
from jose import JWTError, jwt
from passlib.context import CryptContext
import json
import time
import os
import threading
import requests

import io
import subprocess
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# 加密配置
SECRET_KEY = "llm-monitor-secret-key-pro"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 600

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

# 接入 SQLite 用户数据库 (Integrated SQLite User DB)
from auth_db import AuthDB
auth_db = AuthDB()

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时加载数据库
    load_db()
    yield
    # 关闭时执行持久化
    print(">>> [SYSTEM] [系统] 正在准备关机 (Preparing for shutdown)...")
    # 1. 安全关闭所有正在运行的训练子进程
    for jid, proc in list(running_processes.items()):
        if proc.poll() is None:
            print(f">>> [SYSTEM] [停机] 正在强制关闭子进程 (Force killing child process): {jid}")
            try:
                # Windows 下 terminate 有时不够彻底，改用 kill
                proc.kill() 
                proc.wait(timeout=1)
            except: pass
    running_processes.clear()
    
    # 2. 保存数据库
    save_db()
    print(">>> [SYSTEM] [系统] 关机持久化保存完成 (Shutdown cleanup complete).")

app = FastAPI(title="LLM Training Monitor Aggregate Pro", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 增强的数据模型：支持多卡多节点
class GpuMetric(BaseModel):
    index: int
    util: float
    temp: float
    memory_used: float
    memory_total: float
    frag_rate: float # 显存碎片率 (%)

class NodeMetric(BaseModel):
    node_id: str
    hostname: str
    step: int
    gpus: List[GpuMetric]
    comm_latency: Dict[str, float] # 目标 node_id -> 延迟(ms)
    time: float

class ExperimentMetrics(BaseModel):
    step: int
    loss: float
    lr: float
    nodes: Dict[str, NodeMetric] # node_id -> metrics
    gradients: Optional[List[Dict[str, Any]]] = None # List of { "layer": str, "variance": float, "mean": float }
    throughput: Optional[float] = 0.0 # Tokens per second
    progress: Optional[float] = None # 0.0-1.0
    time: float

class Sample(BaseModel):
    step: int
    prompt: str
    output: str

class ExperimentEvent(BaseModel):
    type: str # 'param_change', 'info', 'warning', 'error', 'start', 'stop'
    message: str
    time: float

class Evaluation(BaseModel):
    step: int
    metric_name: str # 'PPL', 'Acc', 'BLEU'
    value: float
    time: float

class TrainingTask(BaseModel):
    job_id: str
    model_name: str
    dataset: str
    task_type: str = "LLM" # LLM or CV
    config: Dict[str, Any]
    status: str # 'pending', 'running', 'completed', 'failed'
    start_time: float
    user: str

class ExperimentData:
    def __init__(self, name: str, owner: str, job_id: str = None):
        self.name = name
        self.owner = owner
        self.job_id = job_id
        self.created_at = time.time()
        self.metrics: List[Dict] = []
        self.samples: List[Dict] = []
        self.events: List[Dict] = []
        self.evals: List[Dict] = []
        self.config: Dict[str, Any] = {}
        self.status = "初始化"
        self.status = "初始化"
        self.health = "健康"
        self.logs: List[str] = [] # 存储最新日志行
        self.pid: Optional[int] = None # 记录启动此实验的子进程 PID

training_tasks: Dict[str, TrainingTask] = {}

experiments: Dict[str, ExperimentData] = {}
# 追踪正在运行的子进程，防止重复启动和孤儿进程
running_processes: Dict[str, subprocess.Popen] = {}

# JWT 工具
def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

async def get_current_user(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None: raise HTTPException(status_code=401)
        return username
    except JWTError: raise HTTPException(status_code=401)

# API 路由
@app.post("/token")
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    user = auth_db.get_user(form_data.username)
    if not user or not pwd_context.verify(form_data.password, user["password_hash"]):
        raise HTTPException(status_code=400, detail="用户名或密码错误 (Invalid username or password)")
    return {
        "access_token": create_access_token({"sub": form_data.username}), 
        "token_type": "bearer",
        "role": user["role"]
    }

# --- 用户管理接口 (User Management CRUD) ---

@app.get("/users/all")
async def list_users(user: str = Depends(get_current_user)):
    # 仅允许 admin 查看用户列表
    current_user = auth_db.get_user(user)
    if not current_user or current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="权限不足 (Permission denied)")
    return auth_db.list_users()

@app.post("/users/add")
async def add_user(data: Dict[str, str], user: str = Depends(get_current_user)):
    current_user = auth_db.get_user(user)
    if not current_user or current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="权限不足 (Permission denied)")
    
    username = data.get("username")
    password = data.get("password")
    role = data.get("role", "user")
    
    if not username or not password:
        raise HTTPException(status_code=400, detail="用户名和密码不能为空")
        
    if auth_db.add_user(username, password, role):
        return {"status": "success", "message": f"用户 {username} 创建成功"}
    else:
        raise HTTPException(status_code=400, detail="用户已存在 (User already exists)")

@app.delete("/users/{target_username}")
async def delete_user(target_username: str, user: str = Depends(get_current_user)):
    current_user = auth_db.get_user(user)
    if not current_user or current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="权限不足 (Permission denied)")
    
    if auth_db.delete_user(target_username):
        return {"status": "success", "message": f"用户 {target_username} 已删除"}
    else:
        raise HTTPException(status_code=400, detail="删除失败，用户不存在或禁止删除 admin")

@app.get("/jobs/list")
async def list_jobs(user: str = Depends(get_current_user)):
    return [t for t in training_tasks.values() if t.user == user]

@app.get("/experiments/list")
async def list_experiments(user: str = Depends(get_current_user)):
    return [{
        "id": k, 
        "status": v.status, 
        "health": v.health, 
        "name": v.name, 
        "owner": v.owner, 
        "config": v.config,
        "created_at": v.created_at # 增加创建时间字段
    } for k, v in experiments.items() if v.owner == user]

# 资源列表 Endpoint
@app.get("/resources/list")
async def list_resources_files(user: str = Depends(get_current_user)):
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    models_dir = os.path.join(root_dir, "models")
    datasets_dir = os.path.join(root_dir, "datasets")
    
    # helper: list files
    def get_files(path):
        if not os.path.exists(path):
            os.makedirs(path, exist_ok=True)
            return []
        # Return only directories or files
        return [f for f in os.listdir(path) if not f.startswith('.')]
        
    return {
        "models": get_files(models_dir),
        "datasets": get_files(datasets_dir)
    }

@app.post("/jobs/create")
async def create_job(task: TrainingTask, user: str = Depends(get_current_user)):
    task.user = user
    task.status = "pending"
    task.start_time = 0.0
    training_tasks[task.job_id] = task
    save_db()
    # 广播新任务事件，实现前端即时刷新
    await manager.broadcast({"type": "new_job", "data": task.dict()}, user)
    return {"status": "created", "job_id": task.job_id}

@app.post("/jobs/launch/{job_id}")
async def launch_job(job_id: str, user: str = Depends(get_current_user)):
    if job_id not in training_tasks or training_tasks[job_id].user != user:
        raise HTTPException(status_code=404, detail="未找到指定的记录 (Record not found)")
    
    task = training_tasks[job_id]
    task.status = "running"
    task.start_time = time.time()
    
    # --- 真实拉起训练脚本 ---
    # 构建启动命令
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script_path = os.path.join(root_dir, "examples", "template_pytorch.py")
    
    # 我们使用 EXP-{job_id} 作为实验 ID，以保持与旧逻辑一致（或者直接用 job_id 也行，这里为了区分加上前缀）
    exp_id = f"EXP-{job_id}"
    
    cmd = [
        sys.executable, script_path,
        "--job_id", exp_id,
        "--model", task.model_name,
        "--dataset", task.dataset,
        "--task_type", task.task_type,
        "--lr", str(task.config.get("lr", 0.0001)),
        "--batch_size", str(task.config.get("batch_size", 32))
    ]
    
    # fix: 立即创建实验记录，确保前端能立即看到
    if exp_id not in experiments:
        experiments[exp_id] = ExperimentData(exp_id, user, job_id=job_id)
        experiments[exp_id].status = "初始化"
        experiments[exp_id].config = {
            "model": task.model_name,
            "dataset": task.dataset,
            "task_type": task.task_type,
            "lr": task.config.get("lr"),
            "batch_size": task.config.get("batch_size")
        }

    # 防重复启动：
    # 1. 内存检查
    if job_id in running_processes:
        if running_processes[job_id].poll() is None:
            print(f">>> [WARNING] 任务 {job_id} 正在内存活跃中，跳过。")
            return
            
    # 2. 操作系统层级检查 (解决服务端重启后的孤儿进程冲突)
    if exp_id in experiments and experiments[exp_id].pid:
        import psutil
        old_pid = experiments[exp_id].pid
        if psutil.pid_exists(old_pid):
            try:
                p = psutil.Process(old_pid)
                # 检查进程名或启动命令，确保它真的是我们的训练任务
                if "python" in p.name().lower():
                    print(f">>> [WARNING] 任务 {job_id} 对应的旧进程 ({old_pid}) 仍在运行，拒绝重复启动。")
                    return
            except: pass

    # 异步执行，不等待结束
    # 使用 Popen 接管 stdout/stderr
    proc = subprocess.Popen(
        cmd, 
        cwd=root_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,            # 行缓冲
        encoding='utf-8', 
        errors='replace',     # 防止中文乱码崩溃
        env=os.environ.copy() # 确保环境变量传递（如 PYTHONIOENCODING）
    )
    # 追踪进程
    running_processes[job_id] = proc
    if exp_id in experiments:
        experiments[exp_id].pid = proc.pid
    
    # 内部日志处理函数，避免 HTTP 回环
    async def _handle_log_internal(line: str):
        if exp_id in experiments:
            experiments[exp_id].logs.append(line)
            if len(experiments[exp_id].logs) > 1000:
                experiments[exp_id].logs.pop(0)
            await manager.broadcast({"type": "log_stream", "exp_id": exp_id, "data": line}, user)

    # 启动后台线程读取日志
    def log_reader(p, eid, usr_id):
        import asyncio
        # 创建新的事件循环以处理异步广播
        loop = asyncio.new_event_loop()
        try:
            for line in iter(p.stdout.readline, ''):
                if not line: break
                # 直接调用内部处理，不再通过 HTTP
                loop.run_until_complete(_handle_log_internal(line))
                time.sleep(0.01) # 稍微增加延时，防止日志过快导致 UI 渲染压力过大从而重复显示
        finally:
            p.stdout.close()
            if job_id in running_processes:
                del running_processes[job_id]
            loop.close()
            
    threading.Thread(target=log_reader, args=(proc, exp_id, user), daemon=True).start()
    
    save_db()
    # 广播事件
    await manager.broadcast({"type": "info", "message": f"任务 {job_id} 已成功调起后台进程 (Job process launched successfully)"}, user)
    return {"status": "launched", "exp_id": exp_id}

@app.post("/jobs/stop/{job_id}")
async def stop_job(job_id: str, user: str = Depends(get_current_user)):
    if job_id not in training_tasks or training_tasks[job_id].user != user:
        raise HTTPException(status_code=404, detail="未找到指定的记录 (Record not found)")
    
    task = training_tasks[job_id]
    task.status = "stopped"
    
    # 将停止指令下发给可能的在线实验
    exp_id = f"EXP-{job_id}"
    if exp_id in experiments:
        experiments[exp_id].status = "已停止"
        await manager.send_to_user(user, {
            "type": "command",
            "exp_id": exp_id,
            "action": "stop",
            "payload": None
        })

    save_db()
    await manager.broadcast({"type": "info", "message": f"任务 {job_id} 已成功停止 (Job stopped successfully)"}, user)
    return {"status": "stopped"}

@app.delete("/jobs/{job_id}")
async def delete_job(job_id: str, user: str = Depends(get_current_user)):
    job_id = job_id.strip()
    
    # 尝试重新加载以防内存不同步
    if job_id not in training_tasks:
        load_db()
        
    if job_id in training_tasks:
        task = training_tasks[job_id]
        if task.user == user:
            del training_tasks[job_id]
            
            # 级联删除关联的实验数据
            exp_id = f"EXP-{job_id}"
            if exp_id in experiments:
                del experiments[exp_id]
                
            save_db()
            await manager.broadcast({"type": "info", "message": f"任务 {job_id} 及关联数据已删除"}, user)
            return {"status": "deleted"}
            
    raise HTTPException(status_code=404)

# 持久化文件
DB_FILE = "experiments_db.json"

def save_db():
    data = {
        "experiments": {},
        "tasks": {k: v.dict() for k, v in training_tasks.items()}
    }
    for eid, exp in experiments.items():
        data["experiments"][eid] = {
            "name": exp.name, "owner": exp.owner, "job_id": exp.job_id, "created_at": exp.created_at,
            "metrics": exp.metrics, "samples": exp.samples, "events": exp.events,
            "evals": exp.evals, "config": exp.config, "status": exp.status, "health": exp.health,
            "logs": exp.logs[-200:] # 只持久化最后200行以节省空间
        }
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)

def load_db():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
                if isinstance(raw, dict) and "tasks" in raw:
                    for jid, d in raw["tasks"].items():
                        training_tasks[jid] = TrainingTask(**d)
                    exps = raw.get("experiments", {})
                else:
                    exps = raw
                
                for eid, d in exps.items():
                    exp = ExperimentData(d["name"], d["owner"], d.get("job_id"))
                    exp.created_at = d.get("created_at", time.time())
                    exp.metrics = d.get("metrics", []); exp.samples = d.get("samples", [])
                    exp.events = d.get("events", []); exp.evals = d.get("evals", [])
                    exp.config = d.get("config", {}); exp.status = d.get("status", "完成"); exp.health = d.get("health", "健康")
                    exp.logs = d.get("logs", [])
                    experiments[eid] = exp
        except Exception as e: 
            print(f">>> [ERROR] [错误] 数据库加载失败 (Database load error): {e}")

# 启动与关闭已由 lifespan 统一管理
# load_db()



@app.post("/test/launch")
async def trigger_smoke_test(user: str = Depends(get_current_user)):
    # 异步启动冒烟测试脚本，确保使用当前虚拟环境的 Python 解释器
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script_path = os.path.join(root_dir, "tests", "one_click_test.py")
    try:
        # 使用 sys.executable 保证环境一致性，设置 cwd 保证模块导入路径正确
        subprocess.Popen([sys.executable, script_path], cwd=root_dir)
        return {"status": "started", "message": "冒烟测试程序已在后台拉起 (Smoke Test Started)"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/upload/evaluation/{exp_id}")
async def upload_evaluation(exp_id: str, data: Evaluation, user: str = Depends(get_current_user)):
    if exp_id in experiments:
        eval_dict = data.dict()
        experiments[exp_id].evals.append(eval_dict)
        await manager.broadcast({"type": "evaluation", "exp_id": exp_id, "data": eval_dict}, user)
        return {"status": "成功 (Success)"}
    raise HTTPException(status_code=404)

@app.post("/upload/config/{exp_id}")
async def upload_config(exp_id: str, data: Dict[str, Any], user: str = Depends(get_current_user)):
    is_new = exp_id not in experiments
    if is_new:
        experiments[exp_id] = ExperimentData(exp_id, user)
    experiments[exp_id].config = data
    if is_new:
        await manager.broadcast({"type": "new_experiment", "data": {"id": exp_id, "status": "初始化", "health": "健康", "created_at": experiments[exp_id].created_at}}, user)
    
    # 广播配置更新，确保前端即时看到“快照”
    await manager.broadcast({"type": "new_config", "exp_id": exp_id, "data": data}, user)
    return {"status": "成功 (Success)"}

@app.post("/upload/aggregate/{exp_id}")
async def upload_aggregate(exp_id: str, data: ExperimentMetrics, user: str = Depends(get_current_user)):
    is_new = exp_id not in experiments
    if is_new:
        experiments[exp_id] = ExperimentData(exp_id, user)
        await manager.broadcast({"type": "new_experiment", "data": {"id": exp_id, "status": "运行中", "health": "健康", "created_at": experiments[exp_id].created_at}}, user)
    
    if experiments[exp_id].owner != user:
        raise HTTPException(status_code=403)
        
    # 状态自动流转：初始化 -> 运行中
    if experiments[exp_id].status == "初始化":
        experiments[exp_id].status = "运行中"

    metric_dict = data.dict()
    experiments[exp_id].metrics.append(metric_dict)
    
    # 自动诊断健康度
    if len(experiments[exp_id].metrics) > 1:
        last = experiments[exp_id].metrics[-1]
        if last.get("loss", 0) > 10.0: experiments[exp_id].health = "错误"
        elif last.get("throughput", 0) < 100.0: experiments[exp_id].health = "警告"
        else: experiments[exp_id].health = "健康"

    if len(experiments[exp_id].metrics) % 50 == 0: save_db() # 定期持久化
    
    await manager.broadcast({"type": "aggregate", "exp_id": exp_id, "data": metric_dict}, user)
    return {"status": "成功 (Success)"}

@app.delete("/experiment/{exp_id}")
async def delete_experiment(exp_id: str, user: str = Depends(get_current_user)):
    if exp_id in experiments and experiments[exp_id].owner == user:
        # 级联删除关联的任务
        job_id = experiments[exp_id].job_id
        if job_id and job_id in training_tasks:
            del training_tasks[job_id]
            
        del experiments[exp_id]
        save_db()
        await manager.broadcast({"type": "info", "message": f"实验 {exp_id} 及关联任务已删除 (Experiment & Job Deleted)"}, user)
        return {"status": "deleted"}
    raise HTTPException(status_code=404)

@app.get("/experiment/report/{exp_id}")
async def generate_pdf_report(exp_id: str, user: str = Depends(get_current_user)):
    if exp_id not in experiments or experiments[exp_id].owner != user:
        raise HTTPException(status_code=404)
    
    exp = experiments[exp_id]
    buffer = io.BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)
    w, h = A4

    # 绘制封面
    p.setFont("Helvetica-Bold", 24)
    p.drawString(50, h - 50, "LLM MONITOR ELITE REPORT")
    p.setFont("Helvetica", 12)
    p.drawString(50, h - 70, f"Experiment ID: {exp_id} | Export Path: {exp.owner}")
    p.drawString(50, h - 85, f"Final Status: {exp.status} | Health: {exp.health}")
    p.line(50, h - 95, w - 50, h - 95)

    # 绘制表格摘要
    p.setFont("Helvetica-Bold", 14)
    p.drawString(50, h - 120, "1. Final Statistics Summary")
    if exp.metrics:
        last = exp.metrics[-1]
        p.setFont("Helvetica", 10)
        p.drawString(60, h - 140, f"- Final Loss: {last.get('loss', 0):.6f}")
        p.drawString(60, h - 155, f"- Peak Throughput: {last.get('throughput', 0):.0f} TK/S")
        p.drawString(60, h - 170, f"- Total Training Steps: {last.get('step', 0)}")

    # 绘制梯度健康审计
    p.setFont("Helvetica-Bold", 14)
    p.drawString(50, h - 200, "2. Gradients Variance Audit")
    if exp.metrics and exp.metrics[-1].get("gradients"):
        y = h - 220
        for g in exp.metrics[-1]["gradients"]:
            risk = "HIGH" if g["variance"] > 0.1 else "OK"
            p.drawString(60, y, f"- {g['layer']}: Var={g['variance']:.2e} | Status={risk}")
            y -= 15

    # 绘制操作审计流水
    p.setFont("Helvetica-Bold", 14)
    p.drawString(50, y - 20, "3. Manual Intervention History")
    y -= 40
    for ev in exp.events[-10:]:
        t_str = datetime.fromtimestamp(ev["time"]).strftime("%H:%M:%S")
        p.drawString(60, y, f"[{t_str}] {ev['message']}")
        y -= 15

    p.showPage()
    p.save()
    
    buffer.seek(0)
    return Response(content=buffer.getvalue(), media_type="application/pdf", headers={
        "Content-Disposition": f"attachment; filename=report_{exp_id}.pdf"
    })

@app.post("/upload/sample/{exp_id}")
async def upload_sample(exp_id: str, sample: Sample, user: str = Depends(get_current_user)):
    if exp_id in experiments:
        experiments[exp_id].samples.append(sample.dict())
        await manager.broadcast({"type": "sample", "exp_id": exp_id, "data": sample.dict()}, user)
    return {"status": "成功"}



@app.post("/upload/log/{exp_id}")
async def upload_log(exp_id: str, data: Dict[str, str], user: str = Depends(get_current_user)):
    """接收来自 SDK 或 Runner 的实时日志流"""
    if exp_id in experiments:
        line = data.get("line", "")
        if line:
            # 追加并保持最大长度
            experiments[exp_id].logs.append(line)
            if len(experiments[exp_id].logs) > 1000:
                experiments[exp_id].logs.pop(0)
                
            await manager.broadcast({"type": "log_stream", "exp_id": exp_id, "data": line}, user)
            return {"status": "ok"}
    raise HTTPException(status_code=404)
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {} # user -> connections

    async def connect(self, websocket: WebSocket, user: str):
        await websocket.accept()
        if user not in self.active_connections:
            self.active_connections[user] = []
        self.active_connections[user].append(websocket)

    def disconnect(self, websocket: WebSocket, user: str):
        if user in self.active_connections:
            self.active_connections[user].remove(websocket)

    async def broadcast(self, message: dict, user: str):
        if user in self.active_connections:
            str_data = json.dumps(message)
            for conn in self.active_connections[user]:
                try:
                    await conn.send_text(str_data)
                except:
                    pass

    async def send_to_user(self, user: str, message: dict):
        """发送指令给特定用户的所有连接（包括记录器）"""
        if user in self.active_connections:
            str_data = json.dumps(message)
            for conn in self.active_connections[user]:
                try:
                    await conn.send_text(str_data)
                except:
                    pass

manager = ConnectionManager()

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = None):
    if not token:
        await websocket.close(code=1008)
        return
    try:
        user = await get_current_user(token)
    except:
        await websocket.close(code=1008)
        return
        
    await manager.connect(websocket, user)
    # 发送该用户的所有实验历史数据
    sync_data = {
        "type": "init",
        "experiments": [{"id": k, "status": v.status, "health": v.health, "config": v.config, "job_id": v.job_id} for k, v in experiments.items() if v.owner == user],
        "current_data": {
            eid: {
                "metrics": exp.metrics[-100:],
                "samples": exp.samples[-20:],
                "events": exp.events[-20:],
                "evals": exp.evals[-50:],
                "config": exp.config,
                "logs": exp.logs[-50:] # 同步最近50条日志
            } for eid, exp in experiments.items() if exp.owner == user
        }
    }
    await websocket.send_text(json.dumps(sync_data))
    
    try:
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)
            # 处理来自前端的控制命令
            if msg.get("type") == "control":
                exp_id = msg.get("exp_id")
                action = msg.get("action")
                payload = msg.get("payload")
                print(f">>> [COMMAND] [指令] 用户 {user} 下发控制: {action} (实验 Exp: {exp_id})")
                
                # 记录事件到历史
                if exp_id in experiments:
                    event = {
                        "type": "param_change",
                        "message": f"控制指令 (Control Command): {action} (值 Value: {payload})",
                        "time": time.time()
                    }
                    experiments[exp_id].events.append(event)
                    
                    # 如果是停止指令，同步更新关联任务及其在线实验状态
                    if action == "stop":
                        job_id = exp_id.replace("EXP-", "")
                        # 1. 更新任务记录状态
                        if job_id in training_tasks:
                            training_tasks[job_id].status = "stopped"
                        
                        # 2. 更新实验视图状态码
                        experiments[exp_id].status = "已停止"
                        
                        # 3. 持久化并通知
                        save_db()
                        await manager.broadcast({"type": "info", "message": f"任务 {job_id} 已从看板紧急停止 (Emergency Stopped via Dashboard)"}, user)

                    # 广播该事件给前端以展示 Timeline（排除发送者自己，因为前端已经乐观更新了）
                    # await manager.broadcast({"type": "event", "exp_id": exp_id, "data": event}, user)
                    # 修正：我们不仅要广播给其他人，也要确保持久化。但在前端已经有“乐观更新”的情况下，
                    # 我们可以选择不广播给 sender，只广播给 others。
                    # 或者，前后端约定一个 client_id。
                    # 简单起见，我们在前端做去重。但如果后端不再广播给 user，那么逻辑更清晰。
                    
                    # 方案：使用 manager.broadcast 但排除 user
                    if exp_id in experiments:
                        for u, conns in manager.active_connections.items():
                            for connection in conns:
                                # 如果是当前用户，跳过（防止UI重复），除非用户开启了多窗口
                                # 但为了简单，我们让前端全权负责“自己触发的事件”的显示
                                if u == user: continue 
                                try:
                                    await connection.send_text(json.dumps({"type": "event", "exp_id": exp_id, "data": event}))
                                except: pass

                # 将控制指令转发给对应用户的采集器 / 客户端
                await manager.send_to_user(user, {
                    "type": "command",
                    "exp_id": exp_id,
                    "action": action,
                    "payload": payload
                })
    except WebSocketDisconnect:
        manager.disconnect(websocket, user)

if __name__ == "__main__":
    import uvicorn
    # 获取当前文件的绝对路径，确保 uvicorn 能够正确找到 app
    file_path = os.path.abspath(__file__)
    dir_path = os.path.dirname(file_path)
    sys.path.append(dir_path)
    
    print("\n" + "="*60)
    print("[SYSTEM] [LLM Monitor Elite Pro] 监控服务端正在启动...")
    print(f"[HOST] 监听地址 (Host): http://0.0.0.0:8000")
    print(f"[CWD] 运行目录 (CWD): {os.getcwd()}")
    print("="*60 + "\n")
    
    # 使用 0.0.0.0 允许更多连接方式，并确保 reload 正常工作
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True, log_level="info")

