"""
SQLAlchemy ORM 数据模型
=======================

图像检索系统数据库表结构：
  compression_records — 旧压缩历史（保留）
  image_records       — 图片库（新）
  search_history      — 搜索历史（新）
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Text, LargeBinary
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """SQLAlchemy 2.0 声明式基类"""
    pass


class CompressionRecord(Base):
    """
    压缩记录表（旧系统保留）

    表名保持不变，兼容已有的压缩历史数据。
    """
    __tablename__ = "compression_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    original_name = Column(String(255), nullable=False)
    original_size = Column(Integer, nullable=False)
    compressed_size = Column(Integer, nullable=False)
    image_width = Column(Integer, nullable=False)
    image_height = Column(Integer, nullable=False)
    channels = Column(Integer, default=3)
    algorithm = Column(String(10), nullable=False, default="svd")
    k_value = Column(Integer, nullable=False)
    compression_ratio = Column(Float, nullable=False)
    mse = Column(Float, nullable=False)
    psnr = Column(Float, nullable=False)
    compute_time_ms = Column(Float, nullable=False)
    original_path = Column(String(500), nullable=False)
    compressed_path = Column(String(500), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "original_name": self.original_name,
            "original_size": self.original_size,
            "compressed_size": self.compressed_size,
            "image_width": self.image_width,
            "image_height": self.image_height,
            "channels": self.channels,
            "algorithm": self.algorithm,
            "k_value": self.k_value,
            "compression_ratio": self.compression_ratio,
            "mse": self.mse,
            "psnr": self.psnr,
            "compute_time_ms": self.compute_time_ms,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ImageRecord(Base):
    """
    图片库记录表

    存储每张入库图片的完整信息：文件路径、标签（自动+人工）、
    CLIP 嵌入向量、YOLO 检测结果、OpenCV 分析结果、可选压缩信息。

    设计思路：
      - 标签存 JSON 列避免额外关联表（百到千张图的规模 JOIN 不划算）
      - 嵌入向量存 BLOB（512×4=2048 字节），检索时读回重建 FAISS 索引
      - 压缩字段全部可选，不压缩时全部为 null
    """
    __tablename__ = "image_records"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # ---- 来源信息 ----
    original_name = Column(String(255), nullable=True)
    source = Column(String(20), nullable=False, default="upload")  # "upload" | "web"
    source_url = Column(String(1000), nullable=True)

    # ---- 图片属性 ----
    image_width = Column(Integer, nullable=False)
    image_height = Column(Integer, nullable=False)
    channels = Column(Integer, default=3)

    # ---- 文件存储 ----
    file_path = Column(String(500), nullable=False)
    file_size = Column(Integer, nullable=False)
    thumbnail_path = Column(String(500), nullable=True)

    # ---- 感知哈希（重复检测） ----
    phash = Column(String(16), nullable=True)    # pHash 16 字符 hex
    dhash = Column(String(16), nullable=True)    # dHash 16 字符 hex

    # ---- 标签（JSON 列） ----
    tags_json = Column(Text, default="[]")           # ["cat","indoor","animal"]
    tag_sources_json = Column(Text, default="{}")    # {"cat":"auto","indoor":"user"}

    # ---- 检测与分析 ----
    detected_objects_json = Column(Text, nullable=True)
    # [{"label":"cat","confidence":0.95,"bbox":[x1,y1,x2,y2]}, ...]

    # ---- 图片描述 ----
    description = Column(String(100), nullable=True)  # 自动生成的自然语言描述（≤20字）

    # ---- CLIP 嵌入向量 ----
    embedding_blob = Column(LargeBinary, nullable=True)  # 512×float32 = 2048 字节

    # ---- 压缩信息（可选） ----
    algorithm = Column(String(10), nullable=True)
    k_value = Column(Integer, nullable=True)
    compression_ratio = Column(Float, nullable=True)
    compressed_size = Column(Integer, nullable=True)
    compressed_path = Column(String(500), nullable=True)
    psnr = Column(Float, nullable=True)
    mse = Column(Float, nullable=True)
    compute_time_ms = Column(Float, nullable=True)

    # ---- 时间戳 ----
    created_at = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "original_name": self.original_name,
            "source": self.source,
            "source_url": self.source_url,
            "image_width": self.image_width,
            "image_height": self.image_height,
            "channels": self.channels,
            "file_path": self.file_path,
            "file_size": self.file_size,
            "thumbnail_path": self.thumbnail_path,
            "phash": self.phash,
            "dhash": self.dhash,
            "tags": self.tags_json,
            "tag_sources": self.tag_sources_json,
            "detected_objects": self.detected_objects_json,
            "description": self.description,
            "has_embedding": self.embedding_blob is not None,
            "algorithm": self.algorithm,
            "k_value": self.k_value,
            "compression_ratio": self.compression_ratio,
            "compressed_size": self.compressed_size,
            "compressed_path": self.compressed_path,
            "psnr": self.psnr,
            "mse": self.mse,
            "compute_time_ms": self.compute_time_ms,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class SearchHistory(Base):
    """
    搜索历史记录表

    记录每次检索的查询文本、结果和策略，方便回溯分析。
    """
    __tablename__ = "search_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    query_text = Column(String(500), nullable=False)
    result_ids_json = Column(Text, default="[]")
    result_count = Column(Integer, default=0)
    search_type = Column(String(50), default="combined")  # "semantic"|"tag_match"|"combined"
    created_at = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "query_text": self.query_text,
            "result_ids": self.result_ids_json,
            "result_count": self.result_count,
            "search_type": self.search_type,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
