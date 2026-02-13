import React, { useState, useEffect, useRef, useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import {
  Activity, Cpu, MessageSquare, Layers, Shield, Zap,
  ChevronRight, Lock, User as UserIcon, LogOut, Maximize2, Minimize2, Trash2, Ban, Download, FileText, HelpCircle, X, Check
} from 'lucide-react';

import './index.css';
import './toast.css';
import './select.css';
import './timeline.css';
import './training.css';

// 热力颜色转换函数 (50C-90C)
const getTempColor = (temp) => {
  if (temp < 60) return '#3fb950'; // 绿
  if (temp < 75) return '#d29922'; // 橙
  return '#f85149'; // 红
};

// 辅助函数：获取分离的日期和时间
const getEventDateTime = (ts) => {
  if (!ts) return { date: '--', time: '--' };
  const d = new Date(ts * 1000);
  const dateStr = d.toLocaleDateString('zh-CN', {
    year: 'numeric', month: '2-digit', day: '2-digit'
  }).replace(/\//g, '-');
  const timeStr = d.toLocaleTimeString('zh-CN', {
    hour: '2-digit', minute: '2-digit', second: '2-digit',
    hour12: false
  });
  return { date: dateStr, time: timeStr };
};

// 辅助函数：本地化事件消息
const formatEventMsg = (msg) => {
  if (!msg) return '';
  let text = msg.replace('控制指令:', '').trim();

  // 映射表 (包含常见的指令和参数)
  const maps = {
    'switch_mode': '切换模式 (Switch Mode)',
    'update_lr': '调整学习率 (Update LR)',
    'save_checkpoint': '保存检查点 (Save Checkpoint)',
    'stop': '停止任务 (Stop Task)',
    'launched': '远程启动 (Remote Launch)',
    'fine-tune': 'SFT微调',
    'prune': '剪枝 (Pruning)',
    'distill': '蒸馏 (Distillation)',
    '(值: None)': '',
    'None': ''
  };

  // 专门处理 update_lr 的数值格式
  if (text.includes('update_lr') || text.includes('调整学习率')) {
    // 提取 Update LR (值(Value): 0.000325) 中的数值
    const match = text.match(/[\d\.]+/g);
    // 这里我们假设匹配到的最长的数字串可能是 LR (因为可能有 exp_id 数字)
    // 更安全的做法是正则匹配 (Value: xxxx)
    const valMatch = text.match(/Value:\s*([\d\.]+)/);
    if (valMatch) {
      const val = parseFloat(valMatch[1]);
      if (!isNaN(val)) {
        // 使用全精度小数展示
        const formatted = val === 0 ? '0' : val.toFixed(10).replace(/\.?0+$/, "");
        text = text.replace(valMatch[1], formatted);
      }
    }
  }

  Object.entries(maps).forEach(([k, v]) => {
    text = text.replace(k, v);
  });

  return text;
};

const STATUS_MAP = {
  'pending': '[WAIT] 等待中 (Pending)',
  'running': '[RUN] 正在训练 (Running)',
  'stopped': '[STOP] 已停止 (Stopped)',
  'completed': '[OK] 已完成 (Completed)',
  'failed': '[FAIL] 失败 (Failed)',
  '运行中': '[RUN] 正在训练 (Running)',
  '已停止': '[STOP] 已停止 (Stopped)',
  '初始化': '[INIT] 初始化 (Initializing)',
  '完成': '[DONE] 训练结束 (Finished)'
};

function App() {
  const [token, setToken] = useState(localStorage.getItem('token'));
  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [userRole, setUserRole] = useState(localStorage.getItem('userRole') || 'user');

  const [experiments, setExperiments] = useState([]);
  const [currentExp, setCurrentExp] = useState(null);
  const [metrics, setMetrics] = useState({}); // {exp: [metrics]}
  const [samples, setSamples] = useState({});
  const [events, setEvents] = useState({});
  const [logs, setLogs] = useState({}); // {exp_id: "log string\n"}
  const [activeTab, setActiveTab] = useState('dashboard');
  const [timelineTab, setTimelineTab] = useState('samples'); // 'samples' | 'events'
  const [jobs, setJobs] = useState([]);
  const [taskType, setTaskType] = useState('LLM'); // New State for Task Type
  const [resources, setResources] = useState({ models: [], datasets: [] });
  const [isLargeScreen, setIsLargeScreen] = useState(false);
  const [toast, setToast] = useState(null);
  const [showGuide, setShowGuide] = useState(false);
  const [tempLr, setTempLr] = useState(null); // 临时存储滑动条的值
  const [users, setUsers] = useState([]); // 用户列表
  const [newUser, setNewUser] = useState({ username: '', password: '', role: 'user' });

  const showToast = (message, type = 'info') => {
    setToast({ message, type });
    setTimeout(() => setToast(null), 3000);
  };

  const handleAuthError = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('userRole');
    setToken(null);
    setUserRole('user');
    setIsLoggedIn(false);
    showToast('登录状态已失效，请重新登录 (Session Expired, please login again)', 'error');
  };

  const deleteExp = async (e, expId) => {
    e.stopPropagation();
    if (!confirm(`确认删除实验记录 ${expId}? 此操作不可恢复。`)) return;

    try {
      const r = await fetch(`http://${window.location.hostname}:8000/experiment/${expId}`, {
        method: 'DELETE', headers: { 'Authorization': `Bearer ${token}` }
      });

      if (r.status === 401) {
        handleAuthError();
        return;
      }

      if (r.ok) {
        setExperiments(prev => prev.filter(ex => ex.id !== expId));
        if (currentExp === expId) setCurrentExp(null);
        showToast('实验记录已删除 (Experiment Deleted)', 'success');
      } else {
        showToast('删除失败 (Delete Failed)', 'error');
      }
    } catch (e) {
      showToast('网络请求失败 (Network Error)', 'error');
    }
  };

  const ws = useRef(null);

  useEffect(() => {
    if (token) {
      setIsLoggedIn(true);
      connect(token);
      fetchJobs();
      fetchExperiments();
      fetchResources();
    }
  }, [token]);

  const fetchJobs = async () => {
    try {
      const r = await fetch(`http://${window.location.hostname}:8000/jobs/list`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (r.status === 401) {
        handleAuthError();
        return;
      }
      if (r.ok) setJobs(await r.json());
    } catch (e) {
      console.error('获取任务列表失败 (Fetch Jobs Failed):', e);
      // 不要在这里弹 toast，可能是网络瞬时抖动
    }
  };

  const fetchExperiments = async () => {
    try {
      const r = await fetch(`http://${window.location.hostname}:8000/experiments/list`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (r.status === 401) {
        handleAuthError();
        return;
      }
      if (r.ok) {
        const list = await r.json();
        setExperiments(list);
      }
    } catch (e) { console.error('Fetch Experiments Failed:', e); }
  };

  const fetchResources = async () => {
    try {
      const res = await fetch(`http://${window.location.hostname}:8000/resources/list`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.status === 401) {
        handleAuthError();
        return;
      }
      if (res.ok) {
        const data = await res.json();
        setResources(data);
        showToast('资源列表已刷新 (Resources Refreshed)', 'success');
      }
    } catch (e) {
      console.error('获取资源列表失败 (Fetch Resources Failed):', e);
    }
  };

  const fetchUsers = async () => {
    try {
      const r = await fetch(`http://${window.location.hostname}:8000/users/all`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (r.ok) {
        const data = await r.json();
        setUsers(data);
      }
    } catch (e) {
      console.error('获取用户列表失败:', e);
    }
  };

  const addUser = async (e) => {
    e.preventDefault();
    try {
      const r = await fetch(`http://${window.location.hostname}:8000/users/add`, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify(newUser)
      });
      if (r.ok) {
        showToast('用户创建成功 (User Created)', 'success');
        setNewUser({ username: '', password: '', role: 'user' });
        fetchUsers();
      } else {
        const d = await r.json();
        showToast(d.detail || '创建失败', 'error');
      }
    } catch (e) {
      showToast('网络请求失败', 'error');
    }
  };

  const deleteUser = async (targetUsername) => {
    if (!confirm(`确认删除用户 ${targetUsername}?`)) return;
    try {
      const r = await fetch(`http://${window.location.hostname}:8000/users/${targetUsername}`, {
        method: 'DELETE',
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (r.ok) {
        showToast('用户已删除', 'success');
        fetchUsers();
      } else {
        const d = await r.json();
        showToast(d.detail || '删除失败', 'error');
      }
    } catch (e) {
      showToast('网络请求失败', 'error');
    }
  };

  const connect = (userToken) => {
    // 强制关闭旧连接，防止双重订阅导致的日志重复 (React StrictMode Fix)
    if (ws.current) {
      ws.current.onmessage = null;
      ws.current.onerror = null;
      ws.current.onclose = null; // 关键：关闭旧连接前必须取消重连回调，否则会陷入死循环
      ws.current.close();
    }

    ws.current = new WebSocket(`ws://${window.location.hostname}:8000/ws?token=${userToken}`);

    ws.current.onopen = () => {
      console.log("[WS] 控制中心连接成功 (Connected)");
      fetchExperiments(); // 连上后立即同步一次最新实验列表
    };

    ws.current.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      if (msg.type === 'init') {
        setExperiments(msg.experiments);
        setMetrics(Object.fromEntries(Object.entries(msg.current_data).map(([k, v]) => [k, v.metrics])));
        setSamples(Object.fromEntries(Object.entries(msg.current_data).map(([k, v]) => [k, v.samples])));
        setSamples(Object.fromEntries(Object.entries(msg.current_data).map(([k, v]) => [k, v.samples])));
        setEvents(Object.fromEntries(Object.entries(msg.current_data).map(([k, v]) => [k, v.events || []])));
        setLogs(Object.fromEntries(Object.entries(msg.current_data).map(([k, v]) => [k, (v.logs || []).join("")])));

        if (msg.experiments.length > 0 && !currentExp) setCurrentExp(msg.experiments[0].id);
      } else if (msg.type === 'aggregate') {
        const { exp_id, data } = msg;
        setMetrics(prev => ({
          ...prev,
          [exp_id]: [...(prev[exp_id] || []).slice(-199), data]
        }));
      } else if (msg.type === 'sample') {
        const { exp_id, data } = msg;
        setSamples(prev => ({
          ...prev,
          [exp_id]: [...(prev[exp_id] || []).slice(-19), data]
        }));
      } else if (msg.type === 'event') {
        const { exp_id, data } = msg;
        setEvents(prev => ({ ...prev, [exp_id]: [data, ...(prev[exp_id] || []).slice(0, 19)] }));
      } else if (msg.type === 'new_experiment') {
        const { data } = msg;
        setExperiments(prev => {
          if (prev.find(e => e.id === data.id)) return prev;
          return [data, ...prev];
        });
        if (data.id.includes('SMOKE-TEST') || !currentExp) {
          setCurrentExp(data.id);
          setActiveTab('dashboard');
          showToast(`[INFO] 新实验已接入 (New Experiment): ${data.id}`, 'success');
        }
      } else if (msg.type === 'new_job') {
        const { data } = msg;
        setJobs(prev => {
          if (prev.find(j => j.job_id === data.job_id)) return prev;
          return [data, ...prev];
        });
        showToast(`[JOB] 新训练任务已提交 (Job Submitted): ${data.job_id}`, 'success');
      } else if (msg.type === 'new_config') {
        const { exp_id, data } = msg;
        setExperiments(prev => prev.map(e => e.id === exp_id ? { ...e, config: data } : e));
        showToast(`[CONFIG] 实验协议快照已更新 (Config Updated)`, 'info');
      } else if (msg.type === 'info') {
        fetchJobs();
        fetchExperiments(); // 同时也刷新实验列表
      } else if (msg.type === 'log_stream') {
        const { exp_id, data } = msg;
        setLogs(prev => ({
          ...prev,
          [exp_id]: (prev[exp_id] || '') + data
        }));
      }
    };
    ws.current.onerror = (e) => {
      console.error('WebSocket Error:', e);
      // 如果握手失败（如 403），代表 Token 可能被拒绝
    };
    ws.current.onclose = (e) => {
      if (e.code === 1008) {
        handleAuthError();
      } else {
        // 只有在非鉴权失败的情况下才尝试重连
        setTimeout(() => {
          if (localStorage.getItem('token')) connect(localStorage.getItem('token'));
        }, 3000);
      }
    };
  };

  const handleLogin = async (e) => {
    e.preventDefault();
    const formData = new FormData();
    formData.append('username', username);
    formData.append('password', password);
    const r = await fetch(`http://${window.location.hostname}:8000/token`, { method: 'POST', body: formData });
    if (r.ok) {
      const d = await r.json();
      localStorage.setItem('token', d.access_token);
      localStorage.setItem('userRole', d.role);
      setToken(d.access_token);
      setUserRole(d.role);
    } else alert('登录失败 (Login Failed)');
  };

  // 生成聚合图表配置
  const getAggPlot = (title, dataKey, color) => {
    const hist = metrics[currentExp] || [];
    return {
      title: { text: title, textStyle: { color: '#8b949e', fontSize: 12 }, left: 'center' },
      tooltip: { trigger: 'axis' },
      xAxis: { type: 'category', data: hist.map(m => m.step), axisLine: { lineStyle: { color: '#30363d' } } },
      yAxis: { type: 'value', splitLine: { lineStyle: { color: '#30363d' } }, axisLabel: { color: '#8b949e' } },
      series: [{
        data: hist.map(m => m[dataKey]),
        type: 'line',
        smooth: true,
        color: color,
        symbol: 'none',
        areaStyle: { color: color, opacity: 0.05 }
      }],
      animation: false,
      grid: { left: '8%', right: '4%', bottom: '15%', top: '20%' }
    };
  };

  const handleExportCSV = () => {
    const hist = metrics[currentExp] || [];
    if (hist.length === 0) return;
    const headers = "step,loss,lr,throughput,time\n";
    const rows = hist.map(m => `${m.step},${m.loss},${m.lr},${m.throughput},${m.time}`).join("\n");
    const blob = new Blob([headers + rows], { type: 'text/csv' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `data_${currentExp}.csv`;
    a.click();
  };

  const downloadPDF = async () => {
    const r = await fetch(`http://localhost:8000/experiment/report/${currentExp}`, {
      headers: { 'Authorization': `Bearer ${token}` }
    });
    if (r.ok) {
      const b = await r.blob();
      const url = window.URL.createObjectURL(b);
      const a = document.createElement('a'); a.href = url; a.download = `report_${currentExp}.pdf`; a.click();
    }
  };

  const startJob = async (e) => {
    e.preventDefault();
    const formData = new FormData(e.target);
    const task_type = formData.get('task_type'); // Get task_type
    const task = {
      job_id: `JOB-${Date.now()}`,
      task_type: task_type, // Send task_type
      model_name: formData.get('model'),
      dataset: formData.get('dataset'),
      config: { lr: parseFloat(formData.get('lr')), batch_size: parseInt(formData.get('bs')) },
      status: 'pending', start_time: 0, user: ''
    };
    const r = await fetch(`http://${window.location.hostname}:8000/jobs/create`, {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` },
      body: JSON.stringify(task)
    });
    if (r.ok) fetchJobs();
  };

  const launchJob = async (jid) => {
    const r = await fetch(`http://${window.location.hostname}:8000/jobs/launch/${jid}`, {
      method: 'POST', headers: { 'Authorization': `Bearer ${token}` }
    });
    if (r.ok) {
      const d = await r.json();
      await fetchExperiments(); // 关键：先刷新列表，确保新实验存在于 state 中
      setActiveTab('dashboard');
      setCurrentExp(d.exp_id);
      showToast('任务已远程拉起 (Job Launched)', 'success');
    }
  };

  const stopJob = async (jid) => {
    if (!confirm('确认强制停止该训练任务 (Confirm Stop Job)？')) return;
    const r = await fetch(`http://${window.location.hostname}:8000/jobs/stop/${jid}`, {
      method: 'POST', headers: { 'Authorization': `Bearer ${token}` }
    });
    if (r.ok) {
      showToast('任务停止指令已发送 (Stop Command Sent)', 'info');
      fetchJobs(); // 刷新任务队列状态
      fetchExperiments(); // 同步刷新侧边栏实验状态
    }
  };

  const deleteJob = async (e, jid) => {
    e.stopPropagation();
    if (!confirm('确认删除该任务记录 (Confirm Delete Job)？')) return;
    const r = await fetch(`http://${window.location.hostname}:8000/jobs/${jid}`, {
      method: 'DELETE', headers: { 'Authorization': `Bearer ${token}` }
    });
    if (r.ok) {
      setJobs(prev => prev.filter(j => j.job_id !== jid));
      showToast('任务已从队列移除 (Job Removed)', 'success');
    }
  };

  const handleRunTest = async () => {
    const r = await fetch(`http://${window.location.hostname}:8000/test/launch`, {
      method: 'POST', headers: { 'Authorization': `Bearer ${token}` }
    });
    if (r.ok) showToast('冒烟测试指令已下发 (Smoke Test Sent)...');
    else showToast('启动失败 (Launch Failed)', 'error');
  };

  if (!isLoggedIn) {
    return (
      <div className="login-screen">
        <div className="login-box">
          <h1>Elite Monitor <span>Pro</span></h1>
          <p style={{ color: 'var(--accent-color)', marginBottom: '20px', fontSize: '0.9rem', fontWeight: 600 }}>控制台登录 (Console Login)</p>
          <form onSubmit={handleLogin}>
            <div className="input-group"><UserIcon size={18} /><input type="text" placeholder="用户名 (Username)" autoComplete="username" onChange={e => setUsername(e.target.value)} /></div>
            <div className="input-group"><Lock size={18} /><input type="password" placeholder="密码 (Password)" autoComplete="current-password" onChange={e => setPassword(e.target.value)} /></div>
            <button type="submit">身份验证 (Authenticate) <ChevronRight size={18} /></button>
          </form>
        </div>
      </div>
    );
  }

  const sendCommand = (action, payload) => {
    if (!currentExp) {
      showToast('⚠️ 未选择实验，无法下发指令 (No Experiment)', 'warning');
      return;
    }

    if (action === 'stop' && !confirm('[STOP] 确认下发【紧急停止】指令 (Confirm Emergency Stop)? 当前训练将立即中断并安全退出。')) {
      return;
    }

    if (ws.current && ws.current.readyState === WebSocket.OPEN) {
      ws.current.send(JSON.stringify({
        type: 'control',
        exp_id: currentExp,
        action,
        payload
      }));

      // 指令发出后，自动切换到事件选项卡，方便用户查看系统响应
      setTimelineTab('events');

      const actionName = {
        'stop': '紧急停止 (Stop)',
        'save_checkpoint': '保存快照 (Checkpoint)',
        'update_lr': '调整学习率 (Update LR)',
        'switch_mode': '切换运行模式 (Switch Mode)'
      }[action] || action;

      // 立即在本地模拟一个 Event，以此实现“即时响应”无需等待服务器广播
      const now = Date.now() / 1000;
      const localEvent = {
        type: 'param_change',
        message: `控制指令 (Control Command): ${action} (值 Value: ${payload})`,
        time: now
      };

      // 添加去重逻辑：如果已经有一个时间戳非常接近且内容相同的事件，则不添加
      setEvents(prev => {
        const list = prev[currentExp] || [];
        // 检查最近一条是否重复
        if (list.length > 0) {
          const last = list[0];
          // 模糊匹配消息内容(忽略细微格式差异)和时间(1秒内)
          if (last.message.includes(action) && last.message.includes(String(payload)) && Math.abs(last.time - localEvent.time) < 1.0) {
            return prev;
          }
        }
        return {
          ...prev,
          [currentExp]: [localEvent, ...list].slice(0, 50) // 限制长度
        };
      });

      showToast(`[CMD] 指令已下发 (Command Sent): ${actionName}`, 'success');
    } else {
      showToast('[ERROR] 下发失败 (Failed): 指令通道已断开，请检查网络或刷新页面', 'error');
    }
  };

  const lastMetric = (metrics[currentExp] || []).slice(-1)[0] || { step: 0, loss: 0, lr: 0, nodes: {} };

  return (
    <div className={`app-root ${isLargeScreen ? 'large-screen' : ''}`}>
      {!isLargeScreen && (
        <div className="sidebar">
          <div className="sidebar-brand" style={{ padding: '20px 24px' }}>
            <Activity color="var(--accent-color)" size={24} />
            <div style={{ display: 'flex', flexDirection: 'column', lineHeight: '1.2' }}>
              <span style={{ fontSize: '1rem', fontWeight: 800, letterSpacing: '0.5px' }}>LLM 监控控制</span>
              <span style={{ fontSize: '0.7rem', color: 'var(--text-dim)', fontWeight: 600, textTransform: 'uppercase' }}>LLM Control Center</span>
            </div>
          </div>
          <div className="exp-nav">
            {experiments.sort((a, b) => (b.created_at || 0) - (a.created_at || 0)).map(e =>
              <div
                key={e.id}
                className={`nav-item ${currentExp === e.id ? 'active' : ''}`}
                onClick={() => setCurrentExp(e.id)}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div className="exp-id" style={{ fontSize: '0.85rem', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '8px', width: '100%' }}>
                    <div style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis' }}>{e.id}</div>
                    <div className="del-btn"
                      onClick={(evt) => deleteExp(evt, e.id)}
                      title="删除记录 (Delete)"
                      style={{ opacity: 0.6, cursor: 'pointer', display: 'flex' }}
                    >
                      <Trash2 size={14} color="var(--loss-color)" />
                    </div>
                  </div>
                  {/* <div className={`status-dot ${e.status === '运行中' ? 'pulse' : ''}`} /> */}
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: '4px' }}>
                  <div className="exp-meta" style={{ fontSize: '0.7rem', color: 'var(--text-dim)' }}>
                    {STATUS_MAP[e.status] || e.status}
                  </div>
                  {e.id === currentExp && lastMetric.progress !== undefined && (
                    <span style={{ color: 'var(--accent-color)', fontSize: '0.7rem', fontWeight: 600 }}>
                      {Math.round(lastMetric.progress * 100)}%
                    </span>
                  )}
                </div>
              </div>
            )}
          </div>
          <div className="sidebar-foot" onClick={() => { localStorage.clear(); window.location.reload(); }}>
            <LogOut size={16} /> 登出系统 (Logout)
          </div>
        </div>
      )}

      {toast && (
        <div className={`toast-notification ${toast.type}`}>
          {toast.message}
        </div>
      )}

      <div className="main-panel">
        <div className="top-nav">
          <div className="tabs">
            <div className={`tab ${activeTab === 'dashboard' ? 'active' : ''}`} onClick={() => setActiveTab('dashboard')}>交互控制台 (Dashboard)</div>
            <div className={`tab ${activeTab === 'training' ? 'active' : ''}`} onClick={() => setActiveTab('training')}>模型训练 (Training)</div>
            <div className={`tab ${activeTab === 'logs' ? 'active' : ''}`} onClick={() => setActiveTab('logs')}>实时日志 (Logs)</div>
            <div className={`tab ${activeTab === 'gradients' ? 'active' : ''}`} onClick={() => setActiveTab('gradients')}>梯度分析 (Gradients)</div>
            <div className={`tab ${activeTab === 'comms' ? 'active' : ''}`} onClick={() => setActiveTab('comms')}>通信延迟 (Latency)</div>
            <div className={`tab ${activeTab === 'config' ? 'active' : ''}`} onClick={() => setActiveTab('config')}>参数配置 (Config)</div>
            {userRole === 'admin' && (
              <div className={`tab ${activeTab === 'users' ? 'active' : ''}`} onClick={() => { setActiveTab('users'); fetchUsers(); }}>用户管理 (Users)</div>
            )}

          </div>
          <div className="top-actions">
            <div onClick={() => setShowGuide(true)} style={{ display: 'flex', alignItems: 'center', cursor: 'pointer', marginRight: '20px', color: 'var(--accent-color)', fontSize: '0.85rem', fontWeight: 600 }}>
              <HelpCircle size={16} style={{ marginRight: 6 }} /> 新手指引 (Guide)
            </div>
            <div className="global-step">步数 (Step): <span>{lastMetric.step}</span></div>
            <div className="size-toggle" onClick={() => setIsLargeScreen(!isLargeScreen)}>
              {isLargeScreen ? <Minimize2 size={20} /> : <Maximize2 size={20} />}
            </div>
          </div>
        </div>

        <div className="display-area">
          {activeTab === 'dashboard' ? (
            <div className="dashboard-grid">
              {/* 核心指标行 - 置于最顶部以突出关键数据 */}
              <div className="metrics-row">
                <div className="m-card" title="衡量 AI 犯错程度的指标。数值越低，意味着 AI 学得越像人类/真理。">
                  <div className="m-label">损失函数 (LOSS) ↓</div>
                  <div className="m-value" style={{ color: 'var(--loss-color)' }}>{(lastMetric.loss || 0).toFixed(6)}</div>
                  <div style={{ fontSize: '0.6rem', color: 'var(--text-dim)', marginTop: '4px' }}>指标越低越好</div>
                </div>
                <div className="m-card" title="每秒钟模型阅读的文字（或处理的图像）数量。数值越大，计算效率越高。">
                  <div className="m-label">训练吞吐量 (Throughput)</div>
                  <div className="m-value" style={{ color: 'var(--lr-color)' }}>{(lastMetric.throughput || 0).toFixed(0)} <span style={{ fontSize: '1rem', color: 'var(--text-dim)' }}>Tokens/s</span></div>
                  <div style={{ fontSize: '0.6rem', color: 'var(--text-dim)', marginTop: '4px' }}>体现硬件运行效率 (Efficiency)</div>
                </div>
                <div className="m-card" title="当前的快进倍速。学习后期系统通常会自动减速，以进行微操微调。">
                  <div className="m-label">实时学习率 (Learning Rate)</div>
                  <div className="m-value" style={{ color: 'var(--accent-color)', fontSize: '1.5rem' }}>
                    {(() => {
                      const val = tempLr !== null ? tempLr : (lastMetric.lr || 0);
                      if (val === 0) return '0';
                      // 转换为 10 位精度的小数，并去掉末尾多余的零
                      return val.toFixed(10).replace(/\.?0+$/, "");
                    })()}
                  </div>
                  <div style={{ fontSize: '0.6rem', color: 'var(--text-dim)', marginTop: '4px' }}>决定知识吸收的步长 (Step Size)</div>
                </div>
                <div className="m-card">
                  <div className="m-label">训练进度 (Progress)</div>
                  <div className="m-value" style={{ color: 'var(--gpu-color)', display: 'flex', flexDirection: 'column', gap: '4px' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', width: '100%', fontSize: '0.9rem' }}>
                      <span>{((lastMetric.progress || 0) * 100).toFixed(1)}%</span>
                      <span style={{ color: 'var(--text-dim)', fontSize: '0.7rem' }}>Step: {lastMetric.step}</span>
                    </div>
                    <div className="progress-bg" style={{ width: '100%', height: '6px', background: 'rgba(255,255,255,0.05)', borderRadius: '3px', overflow: 'hidden' }}>
                      <div className="progress-fill" style={{ width: `${(lastMetric.progress || 0) * 100}%`, height: '100%', background: 'linear-gradient(90deg, var(--gpu-color), #d29922)', transition: 'width 0.5s ease' }}></div>
                    </div>
                  </div>
                </div>
              </div>

              {/* 交互控制面板 - 全宽展示 */}
              <div className="control-panel card">
                <div className="panel-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span>训练实时干预中心 (Interactive Control Center)</span>
                  <div style={{ display: 'flex', gap: '12px' }}>
                    <button className="btn-outline" onClick={handleExportCSV}>
                      <Download size={14} /> 导出 CSV (Export)
                    </button>
                    <button className="btn-outline" onClick={downloadPDF}>
                      <FileText size={14} /> 审计报告 (Report)
                    </button>
                  </div>
                </div>
                <div className="control-grid">
                  <div className="control-box">
                    <div className="label">学习率调节 (Learning Rate)</div>
                    <div className="range-group">
                      <input
                        type="range"
                        min="0" max="1000"
                        value={tempLr !== null ? tempLr * 1000000 : (lastMetric.lr || 0) * 1000000}
                        onChange={(e) => setTempLr(parseInt(e.target.value) / 1000000)}
                      />
                      <span className="val-preview" style={{ minWidth: '110px' }}>
                        {(() => {
                          const val = tempLr !== null ? tempLr : (lastMetric.lr || 0);
                          if (val === 0) return '0';
                          const formatted = val.toFixed(10).replace(/\.?0+$/, "");
                          return tempLr !== null
                            ? <span style={{ color: 'var(--accent-color)', fontWeight: 'bold' }}>{formatted}</span>
                            : formatted;
                        })()}
                      </span>

                      {tempLr !== null && (
                        <div style={{ display: 'flex', gap: '8px', marginLeft: '12px' }}>
                          <button
                            className="mini-action-btn confirm"
                            onClick={() => {
                              sendCommand('update_lr', tempLr.toFixed(6));
                              setTimeout(() => setTempLr(null), 500);
                            }}
                            title="Confirm Adjustment"
                          >
                            <Check size={14} strokeWidth={3} /> 确认 (Apply)
                          </button>

                          <button
                            className="mini-action-btn cancel"
                            onClick={() => setTempLr(null)}
                            title="Cancel Adjustment"
                            style={{ padding: '0 6px' }}
                          >
                            <X size={14} strokeWidth={3} />
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                  <div className="control-box">
                    <div className="label">手动算子触发 (Operator Trigger)</div>
                    <div className="btn-group">
                      <button className="ctrl-btn" onClick={() => sendCommand('save_checkpoint', null)}>保存快照 (Save Checkpoint)</button>
                      <button className="ctrl-btn stop" onClick={() => sendCommand('stop', null)}>紧急停止 (Emergency Stop)</button>
                    </div>
                  </div>
                  <div className="control-box">
                    <div className="label">训练模式切换 (Runtime Mode)</div>
                    <div className="select-group">
                      <select onChange={(e) => sendCommand('switch_mode', e.target.value)}>
                        <option value="baseline">标准预训练 (Baseline)</option>
                        <option value="fine-tune">指令微调 (SFT)</option>
                        <option value="prune">大模型剪枝 (Pruning)</option>
                        <option value="distill">逻辑蒸馏 (Distillation)</option>
                      </select>
                    </div>
                  </div>
                </div>
              </div>

              {/* 拆分布局：左侧监控与趋势，右侧事件时间轴 */}
              <div className="main-content-split">
                <div className="left-viz">
                  {/* 集群 GPU 热力图与状态 */}
                  <div className="cluster-panel card">
                    <div className="panel-header">集群 GPU 多节点实时看板 (Cluster Monitor)</div>
                    <div className="nodes-container">
                      {Object.values(lastMetric.nodes || {}).map(node => (
                        <div key={node.node_id} className="node-box">
                          <div className="node-host">计算节点 (Node): {node.hostname}</div>
                          <div className="gpu-grid">
                            {node.gpus.map(gpu => (
                              <div key={gpu.index} className="gpu-cell" style={{ borderLeft: `4px solid ${getTempColor(gpu.temp)}` }}>
                                <div className="gpu-top">
                                  <span>GPU {gpu.index}</span>
                                  <span style={{ color: getTempColor(gpu.temp) }}>{gpu.temp.toFixed(0)}°C</span>
                                </div>
                                <div className="gpu-bars">
                                  <div className="bar-label">利用率 (Util): {gpu.util.toFixed(0)}%</div>
                                  <div className="bar-bg"><div className="bar-fill" style={{ width: `${gpu.util}%`, background: 'var(--gpu-color)' }}></div></div>
                                  <div className="bar-label" style={{ display: 'flex', justifyContent: 'space-between', marginTop: '4px' }}>
                                    <span>显存 (VRAM): {(gpu.memory_used / 1024).toFixed(1)}GB</span>
                                    <span style={{ color: gpu.frag_rate > 20 ? 'var(--loss-color)' : 'var(--text-dim)', fontSize: '0.65rem' }}>
                                      碎片 (Frag): {gpu.frag_rate?.toFixed(1)}%
                                    </span>
                                  </div>
                                  <div className="bar-bg">
                                    <div className="bar-fill" style={{
                                      width: `${(gpu.memory_used / gpu.memory_total) * 100}%`,
                                      background: 'var(--accent-color)'
                                    }}></div>
                                  </div>
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      ))}
                      {Object.keys(lastMetric.nodes || {}).length === 0 && <div className="empty">等待集群节点心跳...</div>}
                    </div>
                  </div>

                  {/* 收敛趋势图 */}
                  <div className="card" style={{ minHeight: '300px', marginBottom: '16px' }}>
                    <ReactECharts option={getAggPlot('损失函数收敛趋势 (Loss Convergence)', 'loss', 'var(--loss-color)')} style={{ height: '300px' }} />
                  </div>

                  {/* 其它历史指标图 */}
                  <div className="historical-charts-internal" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
                    <div className="card"><ReactECharts option={getAggPlot('学习率调度 (LR Schedule)', 'lr', 'var(--lr-color)')} style={{ height: 260 }} /></div>
                    <div className="card"><ReactECharts option={getAggPlot('系统吞吐量 (Throughput)', 'throughput', '#d2a8ff')} style={{ height: 260 }} /></div>
                  </div>
                </div>

                {/* 右侧实时流 (Timeline/Samples) */}
                <div className="right-timeline">
                  <div className="card timeline-card">
                    <div className="timeline-header">
                      <div className={`t-tab ${timelineTab === 'samples' ? 'active' : ''}`} onClick={() => setTimelineTab('samples')}>预测样本 (Samples)</div>
                      <div className={`t-tab ${timelineTab === 'events' ? 'active' : ''}`} onClick={() => setTimelineTab('events')}>审计推理 (Events)</div>
                    </div>

                    <div className="timeline-body">
                      {timelineTab === 'samples' ? (
                        <div className="stream-container">
                          {(samples[currentExp] || []).slice().reverse().map((s, i) => (
                            <div key={i} className="sample-item">
                              <div className="s-meta">STEP {s.step}</div>
                              <div className="s-content">
                                <div className="prompt" title={s.prompt}>
                                  <span className="tag" style={{ background: '#30363d', padding: '2px 6px', borderRadius: '4px', fontSize: '0.65rem', marginRight: '6px', color: '#8b949e' }}>输入 (Input)</span>
                                  {s.prompt}
                                </div>
                                <div className="output" title={s.output}>
                                  <span className="tag" style={{ background: 'var(--accent-color)', padding: '2px 6px', borderRadius: '4px', fontSize: '0.65rem', marginRight: '6px', color: '#000', fontWeight: 600 }}>输出 (Output)</span>
                                  {s.output}
                                </div>
                              </div>
                            </div>
                          ))}
                          {(samples[currentExp] || []).length === 0 && <div className="empty">等待模型生成样本...</div>}
                        </div>
                      ) : (
                        <div className="stream-container">
                          {(events[currentExp] || []).slice().reverse().map((ev, i) => {
                            const { date, time } = getEventDateTime(ev.time);
                            return (
                              <div key={i} className={`event-item ${ev.type}`}>
                                <div className="e-time" style={{ minWidth: '90px', display: 'flex', flexDirection: 'column', lineHeight: '1.2', alignItems: 'flex-start' }}>
                                  <span style={{ fontSize: '0.65rem', opacity: 0.5 }}>{date}</span>
                                  <span style={{ fontSize: '0.75rem', fontWeight: 600 }}>{time}</span>
                                </div>
                                <div className="e-msg">
                                  {formatEventMsg(ev.message)}
                                </div>
                              </div>
                            );
                          })}
                          {(events[currentExp] || []).length === 0 && <div className="empty">无近期操作记录</div>}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            </div>

          ) : activeTab === 'training' ? (
            <div className="training-view">
              <div className="card" style={{ padding: '24px', marginBottom: '24px' }}>
                <div className="panel-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span>新建训练任务 (Create Training Job)</span>
                  <button className="btn-glow" onClick={handleRunTest}>
                    <Zap size={16} fill="currentColor" /> 一键启动冒烟测试 (Smoke Test)
                  </button>
                </div>
                <form className="training-form" onSubmit={startJob} style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '16px', marginTop: '16px' }}>
                  <div className="f-group">
                    <label>任务类型 (Task Domain)</label>
                    <select name="task_type" value={taskType} onChange={(e) => setTaskType(e.target.value)}>
                      <option value="LLM">大语言模型 (LLM)</option>
                      <option value="CV">计算机视觉 (CV)</option>
                    </select>
                    <div className="hint" style={{ fontSize: '0.65rem', color: 'var(--text-dim)', marginTop: '4px' }}>
                      <b>LLM</b> 用于文本生成、翻译和对话；<b>CV</b> 用于图像识别、生成和检测。
                    </div>
                  </div>

                  <div className="f-group">
                    <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                      <label>目标模型 (Target Model)</label>
                      <span className="refresh-btn" onClick={fetchResources} style={{ cursor: 'pointer', fontSize: '0.7rem', color: 'var(--accent-color)' }}>[R] 刷新列表 (Refresh)</span>
                    </div>
                    <select name="model" defaultValue={taskType === 'LLM' ? "Llama-3-8B" : "ResNet-50"}>
                      <optgroup label="本地路径 (Local Path)">
                        {resources.models.map(f => <option key={f} value={f}>{f}</option>)}
                      </optgroup>
                      <optgroup label="系统预置 (Presets)">
                        {taskType === 'LLM' ? (
                          <option value="Elite-LLM-Demo">Elite-LLM-Demo (演示模型)</option>
                        ) : (
                          <option value="Elite-CV-Demo">Elite-CV-Demo (演示模型)</option>
                        )}
                      </optgroup>
                    </select>
                    <div className="hint" style={{ fontSize: '0.65rem', color: 'var(--text-dim)', marginTop: '4px' }}>
                      模型是 AI 的“大脑”架构。本地文件支持 <code>.gguf / .pt</code> 等格式。
                    </div>
                  </div>

                  <div className="f-group">
                    <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                      <label>训练数据集 (Training Dataset)</label>
                      <span className="refresh-btn" onClick={fetchResources} style={{ cursor: 'pointer', fontSize: '0.7rem', color: 'var(--accent-color)' }}>[R] 刷新列表 (Refresh)</span>
                    </div>
                    <select name="dataset" defaultValue={taskType === 'LLM' ? "Elite-Dataset-Demo" : "Elite-Image-Demo"}>
                      <optgroup label="本地路径 (Local Path)">
                        {resources.datasets.map(f => <option key={f} value={f}>{f}</option>)}
                      </optgroup>
                      <optgroup label="系统预置 (Presets)">
                        {taskType === 'LLM' ? (
                          <option value="Elite-Dataset-Demo">Elite-Dataset-Demo (演示数据)</option>
                        ) : (
                          <option value="Elite-Image-Demo">Elite-Image-Demo (演示图像)</option>
                        )}
                      </optgroup>
                    </select>
                    <div className="hint" style={{ fontSize: '0.65rem', color: 'var(--text-dim)', marginTop: '4px' }}>
                      数据集是模型的“学习教材”。数据越多，AI 掌握的知识越全面。
                    </div>
                  </div>
                  <div className="f-group">
                    <label>初始学习率 (LR)</label>
                    <input name="lr" defaultValue="0.0001" />
                    <div className="hint" style={{ fontSize: '0.65rem', color: 'var(--text-dim)', marginTop: '4px' }}>
                      AI 学习的速度。太快（如0.1）容易学废，太慢（如0.000001）效率低。
                    </div>
                  </div>
                  <div className="f-group">
                    <label>Batch Size (BS)</label>
                    <input name="bs" defaultValue="32" />
                    <div className="hint" style={{ fontSize: '0.65rem', color: 'var(--text-dim)', marginTop: '4px' }}>
                      一次看多少道题。大 BS 训练更稳但消耗显存多，小 BS 较灵活。
                    </div>
                  </div>
                  <button type="submit" className="ctrl-btn" style={{ gridColumn: 'span 5', background: 'var(--accent-color)', color: '#000', fontWeight: 'bold' }}>创建任务记录 (Create Task)</button>

                </form>
              </div>

              <div className="card" style={{ padding: '24px' }}>
                <div className="panel-header">任务管理队列 (Job Queue)</div>
                <div className="job-list">
                  {jobs.map(j => (
                    <div key={j.job_id} className="job-item">
                      <div className="job-info">
                        <div className="job-info-primary">
                          <span className="job-model">{j.model_name}</span>
                          <span className="job-id">#{j.job_id.slice(-8)}</span>
                        </div>
                        <div className="job-meta">
                          <div className="meta-tag">数据集 (DS): <span>{j.dataset}</span></div>
                          <div className="meta-tag">学习率 (LR): <span>{j.config.lr}</span></div>
                          <div className="meta-tag">批大小 (BS): <span>{j.config.bs}</span></div>
                        </div>
                      </div>

                      <div className="job-actions">
                        <span className={`status-badge ${j.status}`}>
                          {STATUS_MAP[j.status] || j.status}
                        </span>

                        {j.status === 'pending' && (
                          <button className="btn-launch" onClick={() => launchJob(j.job_id)}>
                            <Activity size={14} style={{ marginRight: 6 }} /> 远程拉起 (Launch)
                          </button>
                        )}

                        {j.status === 'running' && (
                          <button className="btn-stop" onClick={() => stopJob(j.job_id)}>
                            <Ban size={14} /> 强行停止 (Stop)
                          </button>
                        )}

                        <button className="btn-trash" onClick={(e) => deleteJob(e, j.job_id)} title="删除记录">
                          <Trash2 size={16} />
                        </button>
                      </div>
                    </div>
                  ))}
                  {jobs.length === 0 && <div className="empty">暂无待处理任务</div>}
                </div>
              </div>
            </div>
          ) : activeTab === 'gradients' ? (
            <div className="gradients-view">
              <div className="card" style={{ padding: '24px', marginBottom: '24px' }}>
                <div className="panel-header">各层梯度方差分布 (Gradients Variance)</div>
                <ReactECharts option={{
                  tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
                  grid: { top: '15%', bottom: '15%', left: '10%', right: '5%' },
                  xAxis: {
                    type: 'category',
                    data: (lastMetric.gradients || []).map(g => g.layer),
                    axisLabel: { color: '#8b949e', rotate: 15 },
                    axisLine: { lineStyle: { color: '#30363d' } }
                  },
                  yAxis: {
                    type: 'log', // 使用对数轴处理可能的跨量级变动
                    name: '方差 (Variance)',
                    splitLine: { lineStyle: { color: '#30363d' } },
                    axisLabel: { color: '#8b949e' }
                  },
                  series: [{
                    name: '方差 (Variance)',
                    type: 'bar',
                    data: (lastMetric.gradients || []).map(g => ({
                      value: g.variance,
                      itemStyle: { color: g.variance > 0.1 ? 'var(--loss-color)' : 'var(--accent-color)' }
                    })),
                    barWidth: '40%'
                  }]
                }} style={{ height: '400px' }} />
              </div>
              <div className="gradient-tip card" style={{ padding: '20px', fontSize: '0.85rem', color: 'var(--text-dim)' }}>
                <p>[INFO] <b>收敛调试指引 (Convergence Guide):</b></p>
                <ul style={{ paddingLeft: '20px', marginTop: '10px' }}>
                  <li>若某层方差过大（柱状图变红），可能存在<b>梯度爆炸 (Exploding Gradients)</b>，建议降低学习率或调大 Clipping。</li>
                  <li>若所有层方差极小且 Loss 不动，可能存在<b>梯度消失 (Vanishing Gradients)</b>，请检查激活函数或权重初始化。</li>
                </ul>
              </div>
            </div>
          ) : activeTab === 'comms' ? (
            <div className="comms-view card">
              <div className="panel-header">NCCL 节点间通信延迟矩阵 (Latency Matrix)</div>
              <div className="latency-matrix">
                <table>
                  <thead>
                    <tr>
                      <th>发送 \ 接收 (From \ To)</th>
                      {Object.keys(lastMetric.nodes).map(nid => <th key={nid}>节点 ({nid}) </th>)}
                      {/* 模拟一些目标节点 */}
                      <th>节点-1 (Worker-1)</th><th>节点-2 (Worker-2)</th><th>节点-3 (Worker-3)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(lastMetric.nodes).map(([srcId, node]) => (
                      <tr key={srcId}>
                        <td className="src-node">节点 ({srcId})</td>
                        {Object.keys(lastMetric.nodes).map(dstId => (
                          <td key={dstId} className="latency-cell" style={{
                            background: srcId === dstId ? 'rgba(88, 166, 255, 0.05)' : (node.comm_latency[dstId] > 5 ? 'rgba(248,81,73,0.2)' : 'rgba(63,185,80,0.1)'),
                            border: srcId === dstId ? '1px solid rgba(88, 166, 255, 0.2)' : '1px solid var(--border)'
                          }}>
                            {srcId === dstId ? <span style={{ color: 'var(--accent-color)', fontWeight: 'bold' }}>0.00 (Local)</span> : (node.comm_latency[dstId]?.toFixed(2) || 'N/A')}
                          </td>
                        ))}
                        {/* 模拟目标节点数据 */}
                        <td className="latency-cell" style={{ background: 'rgba(63,185,80,0.1)' }}>{(node.comm_latency['Worker-1'] || 0.45).toFixed(2)}</td>
                        <td className="latency-cell" style={{ background: 'rgba(210,153,34,0.1)' }}>{(node.comm_latency['Worker-2'] || 2.1).toFixed(2)}</td>
                        <td className="latency-cell" style={{ background: 'rgba(248,81,73,0.2)' }}>{(node.comm_latency['Worker-3'] || 45.2).toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="comms-legend">
                <span>(*) &lt; 1ms (高性能 - NVLink/RoCE)</span>
                <span>(!) 1-10ms (标准 - 10G/40G Eth)</span>
                <span>(X) &gt; 10ms (跨区/拥塞 - Cross-Region/Congested)</span>
              </div>
            </div>

          ) : activeTab === 'logs' ? (
            <div className="logs-view card" style={{ height: 'calc(100vh - 120px)', padding: '24px', display: 'flex', flexDirection: 'column' }}>
              <div className="panel-header" style={{ marginBottom: '16px', display: 'flex', justifyContent: 'space-between' }}>
                <span>训练实时日志流 (Live Training Logs)</span>
                <span className="mono" style={{ fontSize: '0.8rem', color: 'var(--text-dim)' }}>
                  {logs[currentExp] ? `${logs[currentExp].split('\n').length} lines` : 'No Logs'}
                </span>
              </div>
              <div
                className="terminal-window"
                style={{
                  flex: 1, background: '#0d1117', borderRadius: '8px', padding: '16px',
                  fontFamily: '"JetBrains Mono", Consolas, monospace', fontSize: '0.85rem',
                  color: '#c9d1d9', overflowY: 'auto', whiteSpace: 'pre-wrap', lineHeight: 1.5
                }}
              >
                {logs[currentExp] || <span style={{ color: 'var(--text-dim)' }}>Waiting for log stream... (等待日志流接入)</span>}
              </div>
            </div>
          ) : activeTab === 'config' ? (
            <div className="config-view card" style={{ padding: '24px' }}>
              <div className="panel-header">训练超参数与环境配置 (Hyperparameters & Config)</div>

              <div className="config-guide" style={{ marginBottom: '20px', padding: '16px', background: 'rgba(56, 189, 248, 0.1)', borderRadius: '8px', border: '1px solid rgba(56, 189, 248, 0.2)' }}>
                <p style={{ fontWeight: 600, color: 'var(--accent-color)', marginBottom: '8px' }}>[INFO] 如何设置此页面参数？</p>
                <p style={{ fontSize: '0.85rem', color: 'var(--text-dim)', lineHeight: 1.6 }}>
                  此页面展示的是您在 Python 训练脚本中通过 SDK 上报的只读配置快照。
                  <br />
                  您需要在初始化 Monitor 后，调用一次 <code>monitor.log_config(config_dict)</code> 方法。
                </p>
                <div style={{ background: '#0d1117', padding: '12px', borderRadius: '6px', marginTop: '10px', fontFamily: 'JetBrains Mono', fontSize: '0.8rem' }}>
                  <span style={{ color: '#d2a8ff' }}>config</span> = {'{'} <br />
                  &nbsp;&nbsp;"model_name": "Llama-3-8B", <br />
                  &nbsp;&nbsp;"optimizer": "AdamW", <br />
                  &nbsp;&nbsp;"lr_scheduler": "CosineAnnealing" <br />
                  {'}'} <br />
                  <span style={{ color: '#7ee787' }}>monitor</span>.log_config(<span style={{ color: '#d2a8ff' }}>config</span>)
                </div>
              </div>

              <div className="config-content" style={{ background: '#010409', padding: '20px', borderRadius: '8px', border: '1px solid var(--border)', fontFamily: 'JetBrains Mono, monospace', fontSize: '0.85rem' }}>
                {Object.keys(experiments.find(e => e.id === currentExp)?.config || {}).length > 0 ? (
                  <pre style={{ color: 'var(--accent-color)' }}>{JSON.stringify(experiments.find(e => e.id === currentExp)?.config, null, 2)}</pre>
                ) : (
                  <div className="empty" style={{ color: 'var(--text-dim)' }}>
                    <p>暂无配置数据 (No Config Logged)</p>
                  </div>
                )}
              </div>
            </div>
          ) : activeTab === 'users' ? (
            <div className="users-view card" style={{ padding: '24px' }}>
              <div className="panel-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '24px' }}>
                <span>系统用户管理 (User Management)</span>
                <span style={{ fontSize: '0.8rem', color: 'var(--text-dim)' }}>管理当前系统的访问凭据与角色限制</span>
              </div>

              <div className="main-content-split" style={{ gridTemplateColumns: '1fr 350px' }}>
                <div className="user-list">
                  <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                    <thead>
                      <tr style={{ textAlign: 'left', borderBottom: '1px solid var(--border)' }}>
                        <th style={{ padding: '12px' }}>用户名 (Username)</th>
                        <th style={{ padding: '12px' }}>角色 (Role)</th>
                        <th style={{ padding: '12px' }}>创建、时间 (Created)</th>
                        <th style={{ padding: '12px' }}>操作 (Actions)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {users.map(u => (
                        <tr key={u.username} style={{ borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                          <td style={{ padding: '12px', fontWeight: 600 }}>{u.username}</td>
                          <td style={{ padding: '12px' }}>
                            <span style={{
                              padding: '2px 8px', borderRadius: '4px', fontSize: '0.7rem',
                              background: u.role === 'admin' ? 'rgba(88, 166, 255, 0.2)' : 'rgba(255,255,255,0.05)',
                              color: u.role === 'admin' ? 'var(--accent-color)' : 'var(--text-dim)'
                            }}>
                              {u.role.toUpperCase()}
                            </span>
                          </td>
                          <td style={{ padding: '12px', color: 'var(--text-dim)', fontSize: '0.8rem' }}>{u.created_at}</td>
                          <td style={{ padding: '12px' }}>
                            {u.username !== 'admin' && (
                              <button onClick={() => deleteUser(u.username)} className="mini-action-btn stop" style={{ padding: '4px 12px', background: 'rgba(248, 81, 73, 0.1)', border: '1px solid rgba(248, 81, 73, 0.2)' }}>
                                <Trash2 size={12} /> 删除
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="add-user-panel card" style={{ padding: '24px', background: 'linear-gradient(145deg, #0d1117, #161b22)' }}>
                  <div style={{ fontWeight: 700, marginBottom: '20px', fontSize: '1rem', borderBottom: '1px solid var(--border)', paddingBottom: '12px' }}>
                    新增系统用户 (Add New User)
                  </div>
                  <form onSubmit={addUser} style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
                    <div className="input-field">
                      <label style={{ fontSize: '0.75rem', color: 'var(--text-dim)', fontWeight: 600 }}>用户名 (Username)</label>
                      <input
                        type="text"
                        required
                        value={newUser.username}
                        onChange={e => setNewUser(prev => ({ ...prev, username: e.target.value }))}
                        placeholder="输入用户名..."
                        style={{ width: '100%', padding: '10px', marginTop: '6px', background: '#010409', border: '1px solid var(--border)', borderRadius: '6px', color: '#fff' }}
                      />
                    </div>
                    <div className="input-field">
                      <label style={{ fontSize: '0.75rem', color: 'var(--text-dim)', fontWeight: 600 }}>初始密码 (Password)</label>
                      <input
                        type="password"
                        required
                        value={newUser.password}
                        onChange={e => setNewUser(prev => ({ ...prev, password: e.target.value }))}
                        placeholder="设置登录密码..."
                        style={{ width: '100%', padding: '10px', marginTop: '6px', background: '#010409', border: '1px solid var(--border)', borderRadius: '6px', color: '#fff' }}
                      />
                    </div>
                    <div className="input-field">
                      <label style={{ fontSize: '0.75rem', color: 'var(--text-dim)', fontWeight: 600 }}>用户角色 (Access Role)</label>
                      <select
                        value={newUser.role}
                        onChange={e => setNewUser(prev => ({ ...prev, role: e.target.value }))}
                        style={{ width: '100%', padding: '10px', marginTop: '6px', background: '#010409', border: '1px solid var(--border)', borderRadius: '6px', color: '#fff' }}
                      >
                        <option value="user">普通用户 (Standard User)</option>
                        <option value="admin">系统管理员 (System Admin)</option>
                      </select>
                    </div>
                    <button type="submit" className="btn-glow" style={{ width: '100%', marginTop: '10px', justifyContent: 'center', height: '42px' }}>
                      确认创建 (Create User)
                    </button>
                  </form>
                </div>
              </div>
            </div>
          ) : null}
        </div>
      </div >

      {/* 新手指引弹窗 (Bilingual Guide Modal) */}
      {
        showGuide && (
          <div style={{
            position: 'fixed', top: 0, left: 0, width: '100%', height: '100%',
            background: 'rgba(0,0,0,0.85)', backdropFilter: 'blur(8px)',
            zIndex: 9999, display: 'flex', alignItems: 'center', justifyContent: 'center'
          }}>
            <div className="card" style={{ width: '600px', maxWidth: '90%', padding: '32px', position: 'relative' }}>
              <div style={{ position: 'absolute', top: 20, right: 20, cursor: 'pointer', color: 'var(--text-dim)' }} onClick={() => setShowGuide(false)}>
                <X size={24} />
              </div>
              <div style={{ fontSize: '1.5rem', fontWeight: 'bold', color: 'var(--accent-color)', marginBottom: '24px', display: 'flex', alignItems: 'center', gap: '12px' }}>
                <HelpCircle size={28} /> 系统操作手册 (System Manual)
              </div>
              <div style={{ color: '#fff', fontSize: '0.95rem', lineHeight: 1.8 }}>
                <p style={{ marginBottom: '16px' }}>欢迎使用 <b>Elite Monitor Pro</b>！无论您是否具备深度学习背景，以下三条核心法则是您训练模型的“航海图” (Welcome! Here are three core rules to guide your training journey):</p>

                <div style={{ background: 'rgba(255,255,255,0.03)', padding: '16px', borderRadius: '8px', marginBottom: '12px' }}>
                  <b style={{ color: 'var(--loss-color)' }}>[1] 减少损失函数 (Minimize Loss)</b>
                  <p style={{ color: 'var(--text-dim)', fontSize: '0.85rem' }}>这是模型的“犯错率”。如果趋势图在震荡下行，说明 AI 正在变聪明 (This is the error rate. A downward trend means AI is learning).</p>
                </div>

                <div style={{ background: 'rgba(255,255,255,0.03)', padding: '16px', borderRadius: '8px', marginBottom: '12px' }}>
                  <b style={{ color: 'var(--accent-color)' }}>[2] 观察硬件效率 (Monitor Throughput)</b>
                  <p style={{ color: 'var(--text-dim)', fontSize: '0.85rem' }}>Tokens/s 越高速度越快。如果这个值暴跌，请检查网络或显存 (Higher Tokens/s means faster training. Check network/memory if it drops).</p>
                </div>

                <div style={{ background: 'rgba(255,255,255,0.03)', padding: '16px', borderRadius: '8px', marginBottom: '12px' }}>
                  <b style={{ color: '#3fb950' }}>[3] 灵活调整策略 (Adjust Strategy)</b>
                  <p style={{ color: 'var(--text-dim)', fontSize: '0.85rem' }}>如果 Loss 停滞，可以尝试在控制台调大学习率再观察 (If loss plateaus, try increasing the Learning Rate to observe).</p>
                </div>

                <p style={{ marginTop: '20px', textAlign: 'center' }}>
                  <button className="ctrl-btn" style={{ padding: '10px 40px', background: 'var(--accent-color)', color: '#000', fontWeight: 'bold' }} onClick={() => setShowGuide(false)}>我明白了 (Got it)</button>
                </p>
              </div>
            </div>
          </div>
        )
      }
    </div >
  );
}

export default App;
