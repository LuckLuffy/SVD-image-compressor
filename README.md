# SVD/QR 图像压缩系统

基于奇异值分解（SVD）和 QR 分解的图像有损压缩全栈 Web 应用。

## 功能

- 拖拽上传图片，支持 PNG/JPG/BMP/GIF/WEBP
- SVD 和 QR 两种压缩算法可选
- 滑块调节截断参数 k，实时查看 PSNR/MSE/压缩率/耗时
- 原图与压缩图并排对比
- 压缩历史记录（分页、删除）
- 一键下载压缩图

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | React 19 + TypeScript + Vite |
| 后端 | Python + FastAPI |
| 算法 | NumPy（SVD / QR 分解） |
| 数据库 | SQLite + SQLAlchemy 2.0（异步） |

## 快速启动

```bash
# 安装后端依赖
cd backend
pip install -r requirements.txt

# 安装前端依赖
cd ../frontend
npm install

# 回到项目根目录，一键启动
cd ..
python run.py
```

浏览器自动打开 `http://localhost:5173`，后端 API 文档在 `http://localhost:8000/docs`。

## 项目结构

```
├── run.py                  # 一键启动脚本
├── backend/
│   ├── main.py             # FastAPI 入口 + API 路由
│   ├── core/compressor.py  # SVD/QR 压缩算法核心
│   ├── models.py           # SQLAlchemy 数据模型
│   ├── schemas.py          # Pydantic 请求/响应模型
│   ├── config.py           # 配置
│   └── database.py         # 数据库连接
├── frontend/
│   └── src/
│       ├── App.tsx          # 前端主组件
│       ├── api.ts           # API 调用封装
│       └── types.ts         # TypeScript 类型
├── 项目复盘.md
├── 技术要点.md
└── 阅读路径.md
```

## 算法原理

**SVD 压缩**：对图像每个颜色通道做奇异值分解 A = U·Σ·V^T，保留前 k 个最大奇异值，丢弃其余信息。k 越小压缩越强。

**QR 压缩**：对每个通道做 QR 分解 A = Q·R，保留前 k 列和前 k 行。

**质量指标**：PSNR（峰值信噪比）、MSE（均方误差）、理论压缩率。
