/**
 * ============================================================================
 * App.tsx — SVD/QR 图像压缩工作台（前端主组件）
 * ============================================================================
 *
 * 这是整个前端应用唯一的页面组件（单页应用）。
 *
 * 页面布局：
 *   ┌──────────────────────────────────────────────┐
 *   │             Header（标题 + 描述）              │
 *   ├────────────┬─────────────────────────────────┤
 *   │  左侧面板   │         右侧面板                 │
 *   │  上传区     │       压缩结果                   │
 *   │  参数设置   │    指标卡片 + 图片对比             │
 *   │  开始按钮   │                                  │
 *   ├────────────┴─────────────────────────────────┤
 *   │             历史记录表格 + 分页                 │
 *   └──────────────────────────────────────────────┘
 *
 * 状态管理：
 *   使用 React 内置的 useState + useCallback（未引入 Redux/Zustand 等库）。
 *   对于单页应用这种规模，useState 完全够用，保持简单。
 *
 * 数据流：
 *   User Action → State Change → API Call → State Update → Re-render
 *   用户操作   → 状态变化    → API 调用  → 状态更新    → 重新渲染
 */
import { useState, useCallback, useEffect, useRef } from 'react';
import { compressImage, getImageUrl, getHistory, deleteRecord } from './api';
import type { CompressResult, HistoryItem } from './types';
import './App.css';


function App() {
  // ==========================================================================
  // 状态定义 — 每个 useState 管理一个独立的状态变量
  // ==========================================================================

  /** 用户选择的图片文件（File 对象，来自 input 或拖拽） */
  const [file, setFile] = useState<File | null>(null);
  /** 图片的 Data URL（base64），用于在上传区预览 */
  const [preview, setPreview] = useState<string>('');
  /** 压缩算法选择: 'svd' 或 'qr' */
  const [algorithm, setAlgorithm] = useState<'svd' | 'qr'>('svd');
  /** 截断参数 k（1~300），通过滑块调节 */
  const [k, setK] = useState(50);
  /** 是否正在执行压缩（控制按钮 loading 状态和禁用） */
  const [loading, setLoading] = useState(false);
  /** 压缩结果，null 表示尚未压缩 */
  const [result, setResult] = useState<CompressResult | null>(null);
  /** 错误消息，空字符串表示无错误 */
  const [error, setError] = useState('');
  /** 历史记录列表 */
  const [history, setHistory] = useState<HistoryItem[]>([]);
  /** 当前历史记录页码 */
  const [historyPage, setHistoryPage] = useState(1);
  /** 历史记录总数 */
  const [historyTotal, setHistoryTotal] = useState(0);

  /** 隐藏的文件 input 引用，用于点击上传区时触发文件选择 */
  const fileInputRef = useRef<HTMLInputElement>(null);


  // ==========================================================================
  // 历史记录 — 组件挂载时自动加载
  // ==========================================================================

  /**
   * 加载历史记录
   *
   * 使用 useCallback 缓存函数引用，避免每次渲染都创建新函数，
   * 这样作为 useEffect 的依赖时不会导致无限循环。
   *
   * page 参数有默认值 1，不传参时加载第一页。
   */
  const loadHistory = useCallback(async (page = 1) => {
    try {
      const data = await getHistory(page, 10);
      setHistory(data.items);
      setHistoryTotal(data.total);
      setHistoryPage(page);
    } catch {
      // 静默处理：历史加载失败不影响主要功能（压缩）
      // 生产环境可以在这里上报错误到监控系统
    }
  }, []); // 空依赖数组 → 函数引用永不变化

  // 组件首次渲染后加载历史
  // loadHistory 引用稳定，所以这个 effect 只执行一次
  useEffect(() => {
    loadHistory();
  }, [loadHistory]);


  // ==========================================================================
  // 文件处理 — 支持点击选择和拖拽上传两种方式
  // ==========================================================================

  /**
   * 处理文件选择
   *
   * 触发时机：
   *   - 用户点击上传区 → 打开文件对话框 → 选择文件
   *   - 用户拖拽文件到上传区
   *
   * 处理流程：
   *   1. 验证文件类型是否为图片
   *   2. 保存 File 对象到状态
   *   3. 使用 FileReader 将文件转为 Data URL（base64），用于 img 标签预览
   *   4. 清空之前的错误和结果
   */
  const handleFile = useCallback((f: File) => {
    // MIME type 校验：所有图片格式的 MIME 都以 "image/" 开头
    if (!f.type.startsWith('image/')) {
      setError('请选择图片文件');
      return;
    }
    setFile(f);
    setError('');
    setResult(null); // 选择了新文件，清空旧结果

    // FileReader 异步读取文件内容为 base64 Data URL
    const reader = new FileReader();
    reader.onload = (e) => setPreview(e.target?.result as string);
    reader.readAsDataURL(f); // 读取完成触发 onload
  }, []);


  /**
   * 处理拖拽放下事件
   *
   * 浏览器的默认行为是打开拖入的文件，这里用 preventDefault 阻止。
   * 取 dataTransfer.files 的第一个文件（不支持多文件）。
   */
  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault(); // 阻止浏览器默认打开文件
      const f = e.dataTransfer.files[0];
      if (f) handleFile(f);
    },
    [handleFile]
  );

  /** 处理拖拽悬停 — 必须调用 preventDefault 才能触发 drop 事件 */
  const handleDragOver = (e: React.DragEvent) => e.preventDefault();


  // ==========================================================================
  // 压缩操作 — 核心功能
  // ==========================================================================

  /**
   * 执行压缩
   *
   * 流程：
   *   1. 防御性检查：如果没有文件则直接返回
   *   2. 设置 loading 状态，禁用按钮防止重复提交
   *   3. 调用 API
   *   4. 更新结果 / 显示错误
   *   5. 刷新历史记录列表
   *   6. 无论成功或失败，恢复 loading 状态
   */
  const handleCompress = async () => {
    if (!file) return; // 没有文件，不执行

    setLoading(true);
    setError('');

    try {
      const res = await compressImage(file, algorithm, k);
      setResult(res);           // 展示压缩结果
      loadHistory();            // 刷新历史列表（新记录在最前面）
    } catch (e: any) {
      setError(e.message || '压缩失败');
    } finally {
      setLoading(false);        // 无论成功失败都恢复按钮
    }
  };


  // ==========================================================================
  // 格式化工具函数
  // ==========================================================================

  /**
   * 格式化文件大小
   *
   * 根据字节数自动选择合适单位：
   *   < 1024          → "512 B"
   *   < 1024*1024     → "45.3 KB"
   *   >= 1024*1024    → "2.15 MB"
   */
  const fmtSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  };

  /**
   * 格式化 ISO 时间字符串为本地化显示
   *
   * toLocaleString('zh-CN') 输出例如 "2026/6/27 20:03:32"
   */
  const fmtTime = (iso: string) => {
    const d = new Date(iso);
    return d.toLocaleString('zh-CN');
  };


  // ==========================================================================
  // JSX 渲染 — 这里开始是 DOM 结构
  // ==========================================================================

  return (
    <div className="app">
      {/* ===== Header ===== */}
      <header className="header">
        <h1>🖼️ SVD/QR 图像压缩工作台</h1>
        <p>基于奇异值分解和 QR 分解的图像有损压缩 — 上传图片，调整参数，实时对比</p>
      </header>

      {/* ===== 主内容区：左（控制面板）+ 右（结果展示）===== */}
      <main className="main">

        {/* ---- 左侧面板：上传 + 参数 ---- */}
        <section className="panel panel-left">
          <h2>📤 上传图片</h2>

          {/* 上传区域 — 点击或拖拽 */}
          <div
            className="upload-zone"
            onDrop={handleDrop}
            onDragOver={handleDragOver}
            onClick={() => fileInputRef.current?.click()}
          >
            {preview ? (
              /* 已选择文件时显示预览图 */
              <img src={preview} alt="Preview" className="preview-img" />
            ) : (
              /* 未选择文件时显示引导提示 */
              <div className="upload-hint">
                <span className="upload-icon">📁</span>
                <p>拖拽图片到此处</p>
                <p className="sub">或点击选择文件</p>
              </div>
            )}
            {/* 隐藏的原生文件 input，点击上传区时通过 ref 触发 */}
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              hidden
              onChange={(e) => e.target.files?.[0] && handleFile(e.target.files[0])}
            />
          </div>

          {/* 已选文件信息 */}
          {file && (
            <p className="file-info">
              已选择: {file.name} ({fmtSize(file.size)})
            </p>
          )}

          <h2>⚙️ 压缩参数</h2>

          {/* 算法选择 — 两个切换按钮 */}
          <div className="param-group">
            <label className="param-label">算法:</label>
            <div className="algo-btns">
              <button
                className={`algo-btn ${algorithm === 'svd' ? 'active' : ''}`}
                onClick={() => setAlgorithm('svd')}
              >
                SVD 分解
              </button>
              <button
                className={`algo-btn ${algorithm === 'qr' ? 'active' : ''}`}
                onClick={() => setAlgorithm('qr')}
              >
                QR 分解
              </button>
            </div>
          </div>

          {/* k 值滑块 — 控制压缩强度的核心参数 */}
          <div className="param-group">
            <label className="param-label">
              k 值（截断参数）: <strong>{k}</strong>
            </label>
            <input
              type="range"
              min={1}
              max={300}
              value={k}
              onChange={(e) => setK(Number(e.target.value))}
              className="slider"
            />
            <div className="slider-range">
              <span>1 (高压缩)</span>
              <span>300 (高质量)</span>
            </div>
          </div>

          {/* 开始压缩按钮 */}
          <button
            className="btn-compress"
            disabled={!file || loading}  // 无文件或正在压缩时禁用
            onClick={handleCompress}
          >
            {loading ? '⏳ 压缩中...' : '🚀 开始压缩'}
          </button>

          {/* 错误提示 */}
          {error && <p className="error-msg">{error}</p>}
        </section>

        {/* ---- 右侧面板：结果展示 ---- */}
        <section className="panel panel-right">
          {result ? (
            /* 有结果时展示 */
            <>
              <h2>📊 压缩结果</h2>

              {/* 四张指标卡片 — 用渐变色区分 */}
              <div className="metrics">
                <div className="metric-card">
                  <span className="metric-label">PSNR</span>
                  <span className="metric-value">{result.psnr} dB</span>
                </div>
                <div className="metric-card">
                  <span className="metric-label">MSE</span>
                  <span className="metric-value">{result.mse}</span>
                </div>
                <div className="metric-card">
                  <span className="metric-label">Ratio</span>
                  <span className="metric-value">
                    {(result.compression_ratio * 100).toFixed(1)}%
                  </span>
                </div>
                <div className="metric-card">
                  <span className="metric-label">Time</span>
                  <span className="metric-value">{result.compute_time_ms} ms</span>
                </div>
              </div>

              {/* 原图 vs 压缩图并排对比 */}
              <h2>🔍 原图 vs 压缩图</h2>
              <div className="image-compare">
                <div className="image-box">
                  <h3>原图 ({fmtSize(result.original_size)})</h3>
                  <img
                    src={getImageUrl(result.id, 'original')}
                    alt="原图"
                  />
                </div>
                <div className="image-box">
                  <h3>压缩图 ({fmtSize(result.compressed_size)})</h3>
                  <img
                    src={getImageUrl(result.id, 'compressed')}
                    alt="压缩图"
                  />
                </div>
              </div>

              {/* 下载按钮 — 使用 <a> 标签 + download 属性实现 */}
              <a
                className="btn-download"
                href={getImageUrl(result.id, 'compressed')}
                download={`compressed_${result.original_name}`}
              >
                💾 下载压缩图
              </a>
            </>
          ) : (
            /* 无结果时的空状态 */
            <div className="empty-state">
              <span className="empty-icon">📷</span>
              <p>上传图片并点击压缩，查看结果</p>
            </div>
          )}
        </section>
      </main>

      {/* ===== 底部：压缩历史记录表格 ===== */}
      <section className="history-section">
        <h2>📋 压缩历史 ({historyTotal} 条)</h2>

        {history.length > 0 ? (
          <>
            <table className="history-table">
              <thead>
                <tr>
                  <th>文件名</th>
                  <th>算法</th>
                  <th>k 值</th>
                  <th>PSNR</th>
                  <th>压缩率</th>
                  <th>耗时</th>
                  <th>时间</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {history.map((item) => (
                  <tr key={item.id}>
                    <td>{item.original_name}</td>
                    <td>
                      <span className="badge">
                        {item.algorithm.toUpperCase()}
                      </span>
                    </td>
                    <td>{item.k_value}</td>
                    <td>{item.psnr} dB</td>
                    <td>{(item.compression_ratio * 100).toFixed(1)}%</td>
                    <td>{item.compute_time_ms} ms</td>
                    <td>{fmtTime(item.created_at)}</td>
                    <td>
                      {/* 删除按钮 — 点击后删除记录并刷新列表 */}
                      <button
                        className="btn-small btn-delete"
                        onClick={async () => {
                          await deleteRecord(item.id);
                          // 删除后留在当前页（如果当前页只剩这一条，会显示空页）
                          loadHistory(historyPage);
                        }}
                      >
                        删除
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            {/* 分页控件 — 仅在超过一页时显示 */}
            {historyTotal > 10 && (
              <div className="pagination">
                <button
                  disabled={historyPage <= 1}
                  onClick={() => loadHistory(historyPage - 1)}
                >
                  上一页
                </button>
                <span>
                  {historyPage} / {Math.ceil(historyTotal / 10)}
                </span>
                <button
                  disabled={historyPage >= Math.ceil(historyTotal / 10)}
                  onClick={() => loadHistory(historyPage + 1)}
                >
                  下一页
                </button>
              </div>
            )}
          </>
        ) : (
          <p className="empty-hint">暂无压缩记录</p>
        )}
      </section>
    </div>
  );
}

export default App;
