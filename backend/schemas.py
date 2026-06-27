"""
Pydantic 数据校验模型（Schemas）
================================

定义 API 请求和响应的数据结构。

Pydantic 在 FastAPI 中的角色：
  1. 请求校验 — 自动检查前端发来的 JSON 是否符合预期格式
  2. 响应序列化 — 将 Python 对象转为 JSON 响应
  3. API 文档生成 — FastAPI 自动从 Pydantic 模型生成 Swagger 文档

与 SQLAlchemy models 的区别：
  - models.py: 数据库表结构（与 SQL 对应）
  - schemas.py: API 接口契约（与 JSON 对应）
  - 两者分开可以让数据库结构变化不影响 API 契约（或反之）
"""
from pydantic import BaseModel


# ============================================================================
# 压缩相关
# ============================================================================

class CompressResponse(BaseModel):
    """
    POST /api/compress 的响应体

    包含一次完整压缩操作的所有结果数据。
    前端拿到这个响应后：
      - 指标卡片：显示 psnr, mse, compression_ratio, compute_time_ms
      - 图片对比：用 id 构造 GET /api/compress/{id}/image 请求获取图片
      - 下载按钮：同样用图片接口，加 download 属性
    """
    id: int
    original_name: str           # 原始文件名
    original_size: int           # 原始大小（bytes）
    compressed_size: int         # 压缩后大小（bytes）
    image_width: int
    image_height: int
    channels: int                # 1=灰度, 3=彩色
    algorithm: str               # "svd" | "qr"
    k_value: int                 # 截断参数
    compression_ratio: float     # 理论压缩率 0~1
    mse: float                   # 均方误差
    psnr: float                  # 峰值信噪比 dB
    compute_time_ms: float       # 计算耗时 ms
    created_at: str              # ISO 8601 时间字符串


# ============================================================================
# 历史记录相关
# ============================================================================

class HistoryItem(BaseModel):
    """
    历史记录列表中的单条数据

    相比 CompressResponse 精简了一些字段（不返回图片尺寸、文件大小等），
    因为列表页只需要关键信息，详细数据可以点进去再请求。
    """
    id: int
    original_name: str
    algorithm: str
    k_value: int
    psnr: float
    compression_ratio: float
    compute_time_ms: float
    created_at: str


class HistoryResponse(BaseModel):
    """
    GET /api/history 的响应体

    标准的分页响应格式：
      items: 当前页的数据列表
      total: 总记录数（用于计算总页数）
      page:  当前页码
      size:  每页数量
    """
    items: list[HistoryItem]
    total: int
    page: int
    size: int


# ============================================================================
# 通用
# ============================================================================

class ErrorResponse(BaseModel):
    """
    错误响应格式

    FastAPI 的 HTTPException 会自动生成这种格式的响应，
    这里显式定义是为了在 API 文档中展示错误格式。
    """
    detail: str
