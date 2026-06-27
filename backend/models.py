"""
SQLAlchemy ORM 数据模型
=======================

定义数据库表结构和 Python 对象之间的映射关系。

本项目只有一张核心表：compression_records
记录每次图片压缩的完整信息，包括：
  - 原始文件元信息（名称、大小、尺寸）
  - 压缩参数（算法、k 值）
  - 质量指标（PSNR、MSE、压缩率、计算耗时）
  - 文件存储路径

ORM (Object-Relational Mapping) 的作用：
  操作 Python 对象 = 操作数据库行
  record.psnr = 38.2   →  UPDATE compression_records SET psnr = 38.2
  db.add(record)        →  INSERT INTO compression_records ...
  db.delete(record)     →  DELETE FROM compression_records ...
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """
    SQLAlchemy 2.0 声明式基类

    所有 ORM 模型都继承这个类。
    DeclarativeBase 会自动扫描子类的 Column 定义并生成表结构。
    """
    pass


class CompressionRecord(Base):
    """
    压缩记录表 — 存储每次压缩的完整信息

    表名: compression_records

    设计原则：
      - 每条记录对应一次用户压缩操作
      - 同时保存原图和压缩图的文件路径，但不把图片本身存入数据库
        （图片存在磁盘上，数据库只存路径 — BLOB 存储会严重拖慢查询）
      - 保存所有量化指标，方便后续分析和对比
    """
    __tablename__ = "compression_records"

    # ---- 主键 ----
    # autoincrement=True: SQLite 自动生成自增 ID（从 1 开始）
    id = Column(Integer, primary_key=True, autoincrement=True)

    # ---- 文件元信息 ----
    # 用户上传时的原始文件名（如 "photo.png"）
    original_name = Column(String(255), nullable=False)
    # 原始上传文件的字节数
    original_size = Column(Integer, nullable=False)
    # 压缩后 JPEG 文件的字节数
    compressed_size = Column(Integer, nullable=False)

    # ---- 图片属性 ----
    image_width = Column(Integer, nullable=False)
    image_height = Column(Integer, nullable=False)
    # 颜色通道数: 1=灰度, 3=RGB
    channels = Column(Integer, default=3)

    # ---- 压缩参数 ----
    # 使用的算法: "svd" 或 "qr"
    algorithm = Column(String(10), nullable=False, default="svd")
    # 截断参数 k — 这是 SVD/QR 压缩最关键的参数
    # k 越小 → 丢弃信息越多 → 压缩越强、质量越低
    k_value = Column(Integer, nullable=False)

    # ---- 质量指标 ----
    # 理论压缩率 k*(m+n+1)/(m*n)，值越小压缩越强
    compression_ratio = Column(Float, nullable=False)
    # 均方误差（越小越好，0 = 无损）
    mse = Column(Float, nullable=False)
    # 峰值信噪比 dB（越大越好，>40dB 为优秀）
    # 注意：MSE=0 时 PSNR 为 +∞，数据库中存为特殊的浮点值
    psnr = Column(Float, nullable=False)
    # 压缩算法耗时（毫秒）
    compute_time_ms = Column(Float, nullable=False)

    # ---- 文件存储 ----
    # 原图和压缩图在磁盘上的绝对路径
    # 使用 UUID 前缀确保文件名唯一，避免覆盖
    original_path = Column(String(500), nullable=False)
    compressed_path = Column(String(500), nullable=False)

    # ---- 时间戳 ----
    # 记录创建时间，自动设为当前 UTC 时间
    # 注意：datetime.utcnow 在 Python 3.12+ 已弃用，但 SQLAlchemy 默认值仍然有效
    created_at = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        """
        将 ORM 对象转为普通字典

        用途：在 API 响应中返回 JSON 数据。
        为什么不直接返回 ORM 对象？
          - ORM 对象包含数据库连接等内部状态，不适合序列化
          - Pydantic 需要的是纯数据字典
          - 手动控制输出的字段，避免泄露内部路径等敏感信息
        """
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
            # ISO 8601 格式字符串，方便前端解析
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
