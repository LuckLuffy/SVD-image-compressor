"""
=============================================================================
图像压缩系统 — FastAPI 后端入口
=============================================================================

本文件是后端应用的主入口，负责：
  1. 创建 FastAPI 应用实例，配置 CORS 中间件
  2. 定义全部 RESTful API 路由
  3. 处理图片上传、压缩、历史查询、图片获取、记录删除

架构设计：
  采用了简化的"路由直调算法+数据库"模式（未分离 service 层），
  适合小型项目的快速开发。如果项目规模增长，建议抽取 service 层。

API 路由一览：
  GET    /api/health                 健康检查
  POST   /api/compress               上传图片并压缩
  GET    /api/compress/{id}/image    获取压缩/原图
  DELETE /api/compress/{id}          删除压缩记录
  GET    /api/history                压缩历史（分页）

启动方式：
  python main.py
  或
  uvicorn main:app --reload --port 8000
=============================================================================
"""
import os
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, UploadFile, File, Form, Query, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc

from config import UPLOAD_DIR, MAX_IMAGE_SIZE_MB, MAX_K_VALUE
from database import init_db, get_db
from models import CompressionRecord
from schemas import CompressResponse, HistoryResponse, HistoryItem
from core.compressor import compress_image


# ============================================================================
# 应用生命周期管理
# ============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI 应用生命周期事件处理

    启动时（yield 之前）：
      - 调用 init_db() 创建数据库表（如果不存在）
      - 这确保了首次启动时自动初始化数据库

    关闭时（yield 之后）：
      - 可以在此处添加清理逻辑（如关闭连接池）
      - 当前使用 SQLite + aiosqlite，不需要显式清理
    """
    await init_db()
    yield  # 此处应用正在运行，等待请求


# ============================================================================
# FastAPI 应用实例
# ============================================================================

app = FastAPI(
    title="SVD/QR Image Compression System",
    version="1.0.0",
    description="""
基于奇异值分解（SVD）和 QR 分解的图像有损压缩 Web 服务。

## 功能
- **图片压缩**: 上传 PNG/JPEG 图片，选择 SVD 或 QR 算法，设置截断参数 k
- **质量评估**: 自动计算 PSNR、MSE、压缩率、计算耗时
- **历史记录**: 浏览、分页、删除历史压缩记录
- **图片对比**: 原图和压缩图并排展示
    """,
    lifespan=lifespan,
)

# ============================================================================
# CORS 中间件配置
# ============================================================================
# 为什么需要 CORS？
#   前端（localhost:5173）和后端（localhost:8000）是不同的"源"（origin），
#   浏览器的同源策略会阻止前端 JS 跨域请求后端 API。
#   CORSMiddleware 在后端响应中添加 Access-Control-Allow-* 头，
#   告诉浏览器"这个请求是合法的"。
#
# 注意：allow_origins=["*"] 在开发阶段方便，生产环境应限制为前端域名。
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================================
# API 路由
# ============================================================================

# ---- 健康检查 ----

@app.get("/api/health")
async def health():
    """
    健康检查端点

    用途：
      - 服务可用性监控（负载均衡器/监控系统定期探测）
      - 快速验证后端是否正常启动
      - Docker healthcheck 命令的目标
    """
    return {"status": "ok", "version": "1.0.0"}


# ---- 压缩 ----

@app.post("/api/compress", response_model=CompressResponse)
async def compress(
    file: UploadFile = File(..., description="待压缩图片（支持 PNG/JPEG/BMP/GIF/WEBP）"),
    algorithm: str = Form("svd", description="压缩算法: svd 或 qr"),
    k: int = Form(50, ge=1, le=MAX_K_VALUE, description="截断参数，较小=更强压缩"),
    db: AsyncSession = Depends(get_db),
):
    """
    上传图片并执行 SVD 或 QR 有损压缩

    这是系统最核心的端点，处理流程：
      1. 参数校验（算法类型、文件格式、文件大小）
      2. 读取上传文件的字节流
      3. 调用 core.compressor.compress_image 执行压缩
      4. 将原图和压缩图保存到磁盘
      5. 将压缩记录写入 SQLite 数据库
      6. 返回完整的压缩结果 JSON

    前端调用示例:
      const form = new FormData();
      form.append('file', imageFile);
      form.append('algorithm', 'svd');
      form.append('k', '50');
      fetch('/api/compress', { method: 'POST', body: form });

    参数说明:
      - k: 控制压缩强度，k 越小丢弃的奇异值越多
        k=1   → 极度压缩、质量极低
        k=50  → 中等压缩（推荐默认值）
        k=300 → 接近原图质量
    """
    # ---- 参数校验 ----
    # 1. 校验算法名称
    if algorithm not in ("svd", "qr"):
        raise HTTPException(status_code=400, detail="algorithm 必须是 svd 或 qr")

    # 2. 校验文件扩展名（防止用户上传非图片文件）
    filename = file.filename or "unknown.png"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ("png", "jpg", "jpeg", "bmp", "gif", "webp"):
        raise HTTPException(
            status_code=400,
            detail=f"不支持的格式: .{ext}，仅支持 PNG/JPG/JPEG/BMP/GIF/WEBP"
        )

    # 3. 读取文件内容到内存，同时检查大小限制
    file_bytes = await file.read()
    if len(file_bytes) > MAX_IMAGE_SIZE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=400,
            detail=f"图片过大，最大支持 {MAX_IMAGE_SIZE_MB}MB"
        )

    # ---- 执行压缩 ----
    # 用 try 包裹，因为 compress_image 可能抛异常（格式损坏、内存不足等）
    try:
        result = compress_image(file_bytes, algorithm, k)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"压缩失败: {str(e)}")

    # ---- 保存图片文件到磁盘 ----
    # 使用 UUID 的前 8 位作为文件名前缀，保证唯一性
    # 例如: 426f0eab_original.jpg, 426f0eab_compressed.jpg
    file_id = str(uuid.uuid4())[:8]
    original_path = os.path.join(UPLOAD_DIR, f"{file_id}_original.jpg")
    compressed_path = os.path.join(UPLOAD_DIR, f"{file_id}_compressed.jpg")

    with open(original_path, "wb") as f:
        f.write(result["original_bytes"])
    with open(compressed_path, "wb") as f:
        f.write(result["compressed_bytes"])

    # ---- 写入数据库 ----
    # 创建 ORM 对象 → 添加到会话 → 提交事务 → 刷新（获取自增 ID 等）
    record = CompressionRecord(
        original_name=filename,
        original_size=result["original_size"],
        compressed_size=result["compressed_size"],
        image_width=result["width"],
        image_height=result["height"],
        channels=result["channels"],
        algorithm=algorithm,
        k_value=k,
        compression_ratio=result["compression_ratio"],
        mse=result["mse"],
        psnr=result["psnr"],
        compute_time_ms=result["compute_time_ms"],
        original_path=original_path,
        compressed_path=compressed_path,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)  # 刷新以获取数据库生成的 id 和 created_at

    # 转为字典 → Pydantic 校验 → JSON 响应
    resp = record.to_dict()
    return CompressResponse(**resp)


# ---- 获取图片 ----

@app.get("/api/compress/{record_id}/image")
async def get_compressed_image(
    record_id: int,
    img_type: str = Query("compressed", description="'compressed' for compressed image, 'original' for original"),
    db: AsyncSession = Depends(get_db),
):
    """
    获取压缩后的图片文件（或原图）

    为什么不用静态文件服务？
      图片需要根据数据库记录来定位，路径中包含了 UUID。
      直接返回 FileResponse 更灵活，可以添加权限控制等逻辑。

    前端使用:
      <img src="http://localhost:8000/api/compress/1/image?img_type=compressed" />
      <img src="http://localhost:8000/api/compress/1/image?img_type=original" />

    参数:
      record_id: 压缩记录 ID
      img_type:  "compressed"（默认）或 "original"
    """
    # 查询数据库记录
    record = await db.get(CompressionRecord, record_id)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")

    # 根据类型选择文件路径
    file_path = record.compressed_path if img_type == "compressed" else record.original_path

    # 防御性检查：文件可能被手动删除
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="图片文件不存在")

    return FileResponse(file_path, media_type="image/jpeg")


# ---- 删除记录 ----

@app.delete("/api/compress/{record_id}")
async def delete_record(record_id: int, db: AsyncSession = Depends(get_db)):
    """
    删除压缩记录

    操作内容：
      1. 删除磁盘上的原图和压缩图文件（释放存储空间）
      2. 删除数据库中的记录

    为什么先删文件再删记录？
      顺序不太重要，但如果先删记录后删文件失败，会导致
      "孤儿文件"（磁盘上有文件但数据库中没有记录）。
      先删文件的话，如果删文件成功但数据库删除失败，
      前端重新请求时会因为路径找不到而 404，影响较小。
    """
    record = await db.get(CompressionRecord, record_id)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")

    # 删除磁盘上的图片文件（原图 + 压缩图）
    for path in (record.original_path, record.compressed_path):
        if os.path.exists(path):
            os.remove(path)

    # 从数据库删除记录
    await db.delete(record)
    await db.commit()
    return {"message": "删除成功"}


# ---- 历史记录 ----

@app.get("/api/history", response_model=HistoryResponse)
async def get_history(
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    size: int = Query(10, ge=1, le=100, description="Items per page"),
    db: AsyncSession = Depends(get_db),
):
    """
    获取压缩历史记录（分页）

    采用经典的 offset-limit 分页模式：
      - 先查询总数（用于前端计算总页数）
      - 再查询当前页的数据（按时间倒序）

    为什么用 offset-limit 而不是 cursor-based 分页？
      本项目数据量小，offset-limit 最简单直观。
      大数据量场景建议用游标分页（性能更好，避免深分页问题）。

    分页计算：
      总页数 = ceil(total / size)
      offset = (page - 1) * size
      例如: page=2, size=10 → offset=10, 返回第 11-20 条
    """
    # 查询总记录数 — COUNT(*) 聚合查询
    total_result = await db.execute(select(func.count(CompressionRecord.id)))
    total = total_result.scalar()  # scalar() 取出单个值

    # 分页查询 — 按创建时间倒序（最新的在前）
    offset = (page - 1) * size
    result = await db.execute(
        select(CompressionRecord)
        .order_by(desc(CompressionRecord.created_at))
        .offset(offset)
        .limit(size)
    )
    records = result.scalars().all()  # scalars() 返回 ORM 对象迭代器, all() 转为列表

    # 转换为 Pydantic 模型列表
    items = [
        HistoryItem(
            id=r.id,
            original_name=r.original_name,
            algorithm=r.algorithm,
            k_value=r.k_value,
            psnr=r.psnr,
            compression_ratio=r.compression_ratio,
            compute_time_ms=r.compute_time_ms,
            created_at=r.created_at.isoformat() if r.created_at else "",
        )
        for r in records
    ]

    return HistoryResponse(items=items, total=total, page=page, size=size)


# ============================================================================
# 直接运行入口
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    # host="0.0.0.0" 让局域网内其他设备也能访问（不只是 localhost）
    # reload=True 让代码修改后自动重启（开发模式）
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
