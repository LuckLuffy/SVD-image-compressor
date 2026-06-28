"""
图像检索系统 — FastAPI 入口（简化架构）
=========================================

所有路由集中管理，直接调用 engine 模块。
静态文件服务：将前端 build 产物 (frontend/dist/) 挂载到根路径。
"""
import os, json, uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, UploadFile, File, Form, Query, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc

from config import UPLOAD_DIR, MAX_K_VALUE
from database import init_db, get_db
from models import ImageRecord, SearchHistory, CompressionRecord
from schemas import (
    ImageUploadResponse, ImageListItem, ImageListResponse,
    TagUpdateRequest, WebSearchRequest, WebSearchResponse, WebSearchResultItem,
    ImportWebRequest, SearchRequest, SearchResponse, SearchResultItem,
    CompressResponse, HistoryResponse, HistoryItem,
    SearchHistoryItem, SearchHistoryResponse,
)
import engine

# ============================================================================
# 应用生命周期
# ============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    # 预加载 FAISS 索引
    try:
        engine.search_init()
    except Exception:
        pass
    yield


app = FastAPI(title="Image Retrieval System", version="3.0.0", lifespan=lifespan)

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


# ============================================================================
# 静态文件 — 前端 SPA
# ============================================================================

FRONTEND_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "frontend", "dist"))

@app.get("/api/health")
async def health():
    return {"status": "ok", "version": "3.0.0"}


# ============================================================================
# 图片管理
# ============================================================================

@app.post("/api/images/upload", response_model=ImageUploadResponse, tags=["images"])
async def upload_image(
    file: UploadFile = File(...),
    algorithm: str | None = Form(None),
    k: int | None = Form(None, ge=1, le=MAX_K_VALUE),
    db: AsyncSession = Depends(get_db),
):
    """
    上传图片 → 存储 → 哈希 → 嵌入 → 检测 → 分析 → 入库

    这是系统最复杂的端点，在一次请求中完成了完整的图片处理流水线：
      1. 文件校验（格式 + 大小）
      2. 磁盘存储（原图 + 缩略图 + 感知哈希）
      3. CLIP 嵌入（512 维向量，用于语义搜索）
      4. YOLO 目标检测（自动标签）
      5. 自然语言描述生成
      6. 可选 SVD/QR 压缩
      7. 数据库写入
      8. FAISS 索引更新
    """
    # ---- 文件名校验 ----
    filename = file.filename or "unknown"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ("png", "jpg", "jpeg", "bmp", "gif", "webp"):
        raise HTTPException(400, f"不支持的格式: .{ext}")

    # ---- 大小限制（20MB，防止 OOM）----
    file_bytes = await file.read()
    if len(file_bytes) > 20*1024*1024:
        raise HTTPException(400, "图片过大（最大 20MB）")

    # ---- 步骤 1: 存储到磁盘（原图 + 缩略图 + 感知哈希）----
    try:
        meta = engine.save_image_file(file_bytes, source="upload")
    except Exception as e:
        raise HTTPException(500, f"存储失败: {e}")

    # ---- 步骤 2: CLIP 嵌入（如果模型可用）----
    # 嵌入向量将存入数据库 BLOB 列，并注册到 FAISS 索引
    try:
        emb = engine.embed_image(meta["file_path"])
        emb_blob = emb.tobytes()  # 512 × 4 bytes = 2048 bytes
    except Exception:
        emb_blob = None  # 模型不可用时仍可入库，牺牲语义搜索功能

    # ---- 步骤 3: YOLO 目标检测 → 自动标签 ----
    try:
        detected = engine.detect_objects(meta["file_path"])
        # 提取去重后的类别名作为自动标签，如 ["cat", "couch", "indoor"]
        auto_tags = list(set(o["label"] for o in detected))
    except Exception:
        detected, auto_tags = [], []

    # ---- 步骤 4: 生成自然语言描述 ----
    description = engine.generate_description(
        detected_objects=detected,
        image_width=meta["width"], image_height=meta["height"]
    )

    # ---- 步骤 5: 可选压缩（仅在上传时指定了算法和 k 值）----
    comp_path, comp_size, psnr_v, mse_v, ratio_v, ctime_v = (None,)*6
    if algorithm and k:
        try:
            from core.compressor import compress_image
            r = compress_image(file_bytes, algorithm, k)
            # 压缩后的图片保存为单独的文件
            comp_path = os.path.join(UPLOAD_DIR, f"{str(uuid.uuid4())[:8]}_compressed.jpg")
            with open(comp_path, "wb") as f: f.write(r["compressed_bytes"])
            comp_size, psnr_v, mse_v, ratio_v, ctime_v = r["compressed_size"], r["psnr"], r["mse"], r["compression_ratio"], r["compute_time_ms"]
        except Exception:
            pass  # 压缩失败不影响图片入库

    # ---- 步骤 6: 构建数据库记录 ----
    rec = ImageRecord(
        original_name=filename, source="upload",
        image_width=meta["width"], image_height=meta["height"], channels=meta["channels"],
        file_path=meta["file_path"], file_size=meta["file_size"], thumbnail_path=meta["thumbnail_path"],
        phash=meta["phash"], dhash=meta["dhash"],
        tags_json=json.dumps(auto_tags, ensure_ascii=False),
        tag_sources_json=json.dumps({t:"auto" for t in auto_tags}, ensure_ascii=False),
        detected_objects_json=json.dumps(detected, ensure_ascii=False) if detected else None,
        description=description, embedding_blob=emb_blob,
        algorithm=algorithm, k_value=k, compression_ratio=ratio_v,
        compressed_size=comp_size, compressed_path=comp_path,
        psnr=psnr_v, mse=mse_v, compute_time_ms=ctime_v,
    )
    db.add(rec); await db.commit(); await db.refresh(rec)  # refresh 获取自增 ID

    # ---- 步骤 7: 实时更新 FAISS 索引（不需要等待下次重启）----
    if emb_blob is not None:
        try: engine.search_add(rec.id, emb)
        except Exception: pass

    return ImageUploadResponse(**rec.to_dict())


@app.get("/api/images", response_model=ImageListResponse, tags=["images"])
async def list_images(
    page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
    tags: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    total = (await db.execute(select(func.count(ImageRecord.id)))).scalar()
    offset = (page-1)*size
    records = (await db.execute(
        select(ImageRecord).order_by(desc(ImageRecord.created_at)).offset(offset).limit(size)
    )).scalars().all()

    ft = [t.strip().lower() for t in (tags.split(",") if tags else []) if t.strip()]
    items = []
    for r in records:
        try: rt = json.loads(r.tags_json)
        except: rt = []
        if ft and not all(f in [x.lower() for x in rt] for f in ft):
            continue
        items.append(ImageListItem(id=r.id, original_name=r.original_name, source=r.source,
                     image_width=r.image_width, image_height=r.image_height, file_size=r.file_size,
                     tags=r.tags_json, tag_sources=r.tag_sources_json,
                     has_embedding=r.embedding_blob is not None,
                     created_at=r.created_at.isoformat() if r.created_at else None))
    return ImageListResponse(items=items, total=total, page=page, size=size)


@app.get("/api/images/{rid}", response_model=ImageUploadResponse, tags=["images"])
async def get_image(rid: int, db: AsyncSession = Depends(get_db)):
    r = await db.get(ImageRecord, rid)
    if not r: raise HTTPException(404, "图片不存在")
    return ImageUploadResponse(**r.to_dict())


@app.get("/api/images/{rid}/image", tags=["images"])
async def get_image_file(rid: int, img_type: str = Query("thumbnail"),
                         db: AsyncSession = Depends(get_db)):
    r = await db.get(ImageRecord, rid)
    if not r: raise HTTPException(404, "图片不存在")
    path = {"original": r.file_path, "compressed": r.compressed_path}.get(img_type, r.thumbnail_path or r.file_path)
    if not path or not os.path.exists(path): raise HTTPException(404, "文件不存在")
    return FileResponse(path, media_type="image/jpeg")


@app.delete("/api/images/{rid}", tags=["images"])
async def delete_image(rid: int, db: AsyncSession = Depends(get_db)):
    r = await db.get(ImageRecord, rid)
    if not r: raise HTTPException(404, "图片不存在")
    engine.delete_image_files(r.file_path, r.thumbnail_path, r.compressed_path)
    try: engine.search_remove(rid)
    except Exception: pass
    await db.delete(r); await db.commit()
    return {"message": "删除成功"}


@app.put("/api/images/{rid}/tags", tags=["images"])
async def update_tags(rid: int, body: TagUpdateRequest, db: AsyncSession = Depends(get_db)):
    r = await db.get(ImageRecord, rid)
    if not r: raise HTTPException(404, "图片不存在")
    r.tags_json = json.dumps(body.tags, ensure_ascii=False)
    r.tag_sources_json = json.dumps(body.tag_sources, ensure_ascii=False)
    await db.commit()
    return {"message": "标签已更新"}


@app.put("/api/images/{rid}/description", tags=["images"])
async def update_description(rid: int, body: dict, db: AsyncSession = Depends(get_db)):
    """更新图片描述，同时从描述中自动提取标签"""
    r = await db.get(ImageRecord, rid)
    if not r: raise HTTPException(404, "图片不存在")
    desc = body.get("description", "").strip()
    if len(desc) > 100:
        raise HTTPException(400, "描述不能超过 100 字")
    r.description = desc if desc else None

    # 从描述自动提取标签，与现有人工标签合并
    if desc:
        extracted = engine.extract_tags_from_description(desc)
        if extracted:
            existing_tags = []
            try: existing_tags = json.loads(r.tags_json)
            except: pass
            existing_sources = {}
            try: existing_sources = json.loads(r.tag_sources_json)
            except: pass
            for tag in extracted:
                if tag not in existing_tags:
                    existing_tags.append(tag)
                    existing_sources[tag] = "auto"  # 标记为自动生成
            r.tags_json = json.dumps(existing_tags, ensure_ascii=False)
            r.tag_sources_json = json.dumps(existing_sources, ensure_ascii=False)

    await db.commit()
    return {
        "message": "描述已更新",
        "description": r.description,
        "tags": r.tags_json,
    }


@app.post("/api/images/search-web", response_model=WebSearchResponse, tags=["images"])
async def search_web(body: WebSearchRequest):
    results = engine.web_search(body.keyword, body.max_results)
    return WebSearchResponse(results=[WebSearchResultItem(**r) for r in results])


@app.post("/api/images/import-web", response_model=ImageUploadResponse, tags=["images"])
async def import_web(body: ImportWebRequest, db: AsyncSession = Depends(get_db)):
    try:
        file_bytes = engine.web_download(body.source_url)
    except ValueError as e:
        raise HTTPException(400, str(e))

    meta = engine.save_image_file(file_bytes, source="web")
    name = body.source_url.split("?")[0].rsplit("/", 1)[-1] or "web_image.jpg"

    try:
        emb = engine.embed_image(meta["file_path"]); emb_blob = emb.tobytes()
    except Exception:
        emb_blob = None

    try:
        detected = engine.detect_objects(meta["file_path"])
        auto_tags = list(set(o["label"] for o in detected))
    except Exception:
        detected, auto_tags = [], []

    # 描述：优先用搜索关键词，其次检测结果，最后兜底
    if body.keyword.strip():
        description = f"{body.keyword.strip()}相关图片"[:20]
        # 同时把关键词拆分为标签
        kw_tags = engine.extract_tags_from_description(body.keyword.strip())
        for t in kw_tags:
            if t not in auto_tags:
                auto_tags.append(t)
    else:
        description = engine.generate_description(
            detected_objects=detected,
            image_width=meta["width"], image_height=meta["height"]
        )

    rec = ImageRecord(
        original_name=name, source="web", source_url=body.source_url,
        image_width=meta["width"], image_height=meta["height"], channels=meta["channels"],
        file_path=meta["file_path"], file_size=meta["file_size"], thumbnail_path=meta["thumbnail_path"],
        phash=meta["phash"], dhash=meta["dhash"],
        tags_json=json.dumps(auto_tags, ensure_ascii=False),
        tag_sources_json=json.dumps({t:"auto" for t in auto_tags}, ensure_ascii=False),
        detected_objects_json=json.dumps(detected, ensure_ascii=False) if detected else None,
        description=description, embedding_blob=emb_blob,
    )
    db.add(rec); await db.commit(); await db.refresh(rec)
    if emb_blob is not None:
        try: engine.search_add(rec.id, emb)
        except Exception: pass
    return ImageUploadResponse(**rec.to_dict())


# ============================================================================
# 检索
# ============================================================================

@app.post("/api/search", response_model=SearchResponse, tags=["search"])
async def search(body: SearchRequest, db: AsyncSession = Depends(get_db)):
    """
    混合搜索入口 — 语义搜索(CLIP) + 关键词搜索，择优融合

    搜索策略（两路并行）：
      路径 1 — CLIP 语义搜索：文本 → 512维向量 → FAISS 内积搜索 → semantic_results
      路径 2 — 关键词搜索：分词 → 标签精确匹配 + 描述模糊匹配 → kw_results

    合并策略：
      - 关键词结果优先（精确匹配置信度高）
      - 语义结果补充：ID 已存在 → 分数叠加 50%；ID 不存在 + 分数 ≥ 0.18 → 纳入
      - 两路结果互不覆盖，互补增强
    """
    if not body.query.strip():
        raise HTTPException(400, "查询文本不能为空")

    # ---- 从数据库加载所有图片记录（用于结果填充和关键词搜索）----
    all_recs = (await db.execute(select(ImageRecord))).scalars().all()
    db_recs = [r.to_dict() for r in all_recs]
    lookup = {r["id"]: r for r in db_recs}  # O(1) 查找

    # ---- 路径 1: CLIP 语义搜索 ----
    # 如果 CLIP 模型不可用，此路径静默跳过，不影响关键词搜索
    semantic_results = {}
    try:
        qvec = engine.embed_text(body.query.strip())
        if qvec is not None:
            try:
                # 如果 FAISS 索引为空（新启动/被清除），尝试从 DB 重建
                if _search_empty():
                    engine.search_init([{"id": r["id"], "embedding_blob": r.get("embedding_blob")} for r in db_recs])
            except Exception:
                pass
            # search_execute 内部做 FAISS 搜索 + 标签过滤 + 加权排序
            for sr in engine.search_execute(qvec, body.top_k * 2, body.tag_filters or None, lookup):
                semantic_results[sr["id"]] = sr
    except Exception:
        pass  # 语义搜索失败不阻断请求

    # ---- 路径 2: 关键词搜索（始终运行）----
    # 作为主搜索路径 + CLIP 不可用时的回退方案
    kw_results = engine.search_by_keywords(body.query.strip(), db_recs, body.top_k * 2)

    # ---- 合并两路结果 ----
    merged = {}
    # 关键词结果优先加入（精确匹配置信度高）
    for kw in kw_results:
        merged[kw["id"]] = kw

    # 语义结果补充：按分数降序遍历
    for sr_id, sr in sorted(semantic_results.items(), key=lambda x: -x[1]["relevance_score"]):
        if sr_id in merged:
            # 关键词已命中 → 语义分数加权叠加（上限 1.0）
            merged[sr_id]["relevance_score"] = min(1.0, merged[sr_id]["relevance_score"] + sr["relevance_score"] * 0.5)
        elif sr["relevance_score"] >= 0.18:
            # 纯语义命中 → 仅当相关性超过阈值才纳入（控制召回质量）
            merged[sr_id] = sr

    # ---- 最终排序取 top_k ----
    sorted_results = sorted(merged.values(), key=lambda x: -x["relevance_score"])[:body.top_k]

    # ---- 构建响应 ----
    items = []
    for sr in sorted_results:
        rec = lookup.get(sr["id"])
        if not rec: continue
        items.append(SearchResultItem(
            id=rec["id"], original_name=rec.get("original_name"),
            image_width=rec.get("image_width", 0), image_height=rec.get("image_height", 0),
            file_size=rec.get("file_size", 0), tags=rec.get("tags", "[]"),
            tag_sources=rec.get("tag_sources", "{}"),
            description=rec.get("description"),
            relevance_score=sr["relevance_score"], match_type=sr["match_type"],
            created_at=rec.get("created_at"),
        ))

    # ---- 记录搜索历史（异步写入，不影响响应速度）----
    db.add(SearchHistory(query_text=body.query.strip(),
           result_ids_json=json.dumps([i.id for i in items]),
           result_count=len(items), search_type="combined" if body.tag_filters else "semantic"))
    await db.commit()

    return SearchResponse(results=items, query=body.query.strip(), total=len(items))


@app.get("/api/search/history", response_model=SearchHistoryResponse, tags=["search"])
async def search_history(page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100),
                         db: AsyncSession = Depends(get_db)):
    total = (await db.execute(select(func.count(SearchHistory.id)))).scalar()
    records = (await db.execute(
        select(SearchHistory).order_by(desc(SearchHistory.created_at)).offset((page-1)*size).limit(size)
    )).scalars().all()
    items = [SearchHistoryItem(id=r.id, query_text=r.query_text, result_ids=r.result_ids_json,
                 result_count=r.result_count, search_type=r.search_type,
                 created_at=r.created_at.isoformat() if r.created_at else None) for r in records]
    return SearchHistoryResponse(items=items, total=total, page=page, size=size)


def _search_empty():
    try: return engine._faiss_index is None or engine._faiss_index.ntotal == 0
    except: return True


# ============================================================================
# 兼容旧压缩 API
# ============================================================================

@app.post("/api/compress", response_model=CompressResponse, tags=["compression"])
async def compress(
    file: UploadFile = File(...), algorithm: str = Form("svd"),
    k: int = Form(50, ge=1, le=MAX_K_VALUE), db: AsyncSession = Depends(get_db),
):
    if algorithm not in ("svd", "qr"): raise HTTPException(400, "算法必须是 svd 或 qr")
    ext = (file.filename or "x").rsplit(".",1)[-1].lower()
    if ext not in ("png","jpg","jpeg","bmp","gif","webp"): raise HTTPException(400, f"不支持的格式: .{ext}")
    file_bytes = await file.read()
    if len(file_bytes) > 20*1024*1024: raise HTTPException(400, "图片过大")
    try:
        from core.compressor import compress_image
        r = compress_image(file_bytes, algorithm, k)
    except Exception as e:
        raise HTTPException(500, f"压缩失败: {e}")
    fid = str(uuid.uuid4())[:8]
    op = os.path.join(UPLOAD_DIR, f"{fid}_original.jpg")
    cp = os.path.join(UPLOAD_DIR, f"{fid}_compressed.jpg")
    with open(op,"wb") as f: f.write(r["original_bytes"])
    with open(cp,"wb") as f: f.write(r["compressed_bytes"])
    rec = CompressionRecord(original_name=file.filename or "unknown", original_size=r["original_size"],
        compressed_size=r["compressed_size"], image_width=r["width"], image_height=r["height"],
        channels=r["channels"], algorithm=algorithm, k_value=k, compression_ratio=r["compression_ratio"],
        mse=r["mse"], psnr=r["psnr"], compute_time_ms=r["compute_time_ms"],
        original_path=op, compressed_path=cp)
    db.add(rec); await db.commit(); await db.refresh(rec)
    return CompressResponse(**rec.to_dict())


@app.get("/api/history", response_model=HistoryResponse, tags=["compression"])
async def get_history(page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100),
                      db: AsyncSession = Depends(get_db)):
    total = (await db.execute(select(func.count(CompressionRecord.id)))).scalar()
    records = (await db.execute(
        select(CompressionRecord).order_by(desc(CompressionRecord.created_at)).offset((page-1)*size).limit(size)
    )).scalars().all()
    items = [HistoryItem(id=r.id, original_name=r.original_name, algorithm=r.algorithm, k_value=r.k_value,
              psnr=r.psnr, compression_ratio=r.compression_ratio, compute_time_ms=r.compute_time_ms,
              created_at=r.created_at.isoformat() if r.created_at else "") for r in records]
    return HistoryResponse(items=items, total=total, page=page, size=size)


# ============================================================================
# 挂载前端静态文件（最后注册，避免覆盖 API 路由）
# ============================================================================

if os.path.exists(FRONTEND_DIR):
    @app.get("/{full_path:path}")
    async def serve_frontend(full_path: str):
        """SPA fallback: 非 API 路径返回 index.html"""
        file_path = os.path.join(FRONTEND_DIR, full_path) if full_path else os.path.join(FRONTEND_DIR, "index.html")
        if os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
