"""
Pydantic 数据校验模型（Schemas）
================================

旧压缩系统 + 新图像检索系统的全部请求/响应模型。
"""
from pydantic import BaseModel


# ============================================================================
# 旧压缩系统（保留）
# ============================================================================

class CompressResponse(BaseModel):
    id: int
    original_name: str
    original_size: int
    compressed_size: int
    image_width: int
    image_height: int
    channels: int
    algorithm: str
    k_value: int
    compression_ratio: float
    mse: float
    psnr: float
    compute_time_ms: float
    created_at: str


class HistoryItem(BaseModel):
    id: int
    original_name: str
    algorithm: str
    k_value: int
    psnr: float
    compression_ratio: float
    compute_time_ms: float
    created_at: str


class HistoryResponse(BaseModel):
    items: list[HistoryItem]
    total: int
    page: int
    size: int


class ErrorResponse(BaseModel):
    detail: str


# ============================================================================
# 新图像检索系统 — 图片管理
# ============================================================================

class ImageUploadResponse(BaseModel):
    """
    上传/导入图片后的完整响应

    包含图片的所有元数据：文件信息、标签、检测结果、描述、
    CLIP 嵌入状态、压缩信息。前端根据此模型渲染详情弹窗。

    注意: tags 和 tag_sources 是 JSON 字符串而非原生 list/dict，
    因为 SQLite 不支持 JSON 原生列，前端负责 JSON.parse()。
    """
    id: int
    original_name: str | None      # 原始文件名（上传）或 URL 路径（网络导入）
    source: str                    # "upload" | "web"
    source_url: str | None         # 网络来源 URL（仅 source="web"）
    image_width: int               # 像素宽度
    image_height: int              # 像素高度
    channels: int                  # 1=灰度, 3=RGB, 4=RGBA（入库已转 RGB）
    file_size: int                 # 文件字节数
    tags: str                      # JSON 数组字符串，如 '["cat","animal"]'
    tag_sources: str               # JSON 对象字符串，如 '{"cat":"auto","animal":"user"}'
    detected_objects: str | None   # YOLO 检测结果 JSON，可为 null
    description: str | None        # 自然语言描述（≤20 字），可为 null
    has_embedding: bool            # CLIP 嵌入是否成功（True→可语义搜索）
    # ---- 压缩信息（上传时未压缩则全部为 null）----
    algorithm: str | None          # "svd" | "qr" | null
    k_value: int | None            # 截断参数
    compression_ratio: float | None # 理论压缩率（0~1，越小压缩越强）
    compressed_size: int | None    # 压缩后文件字节数
    psnr: float | None             # 峰值信噪比（dB）
    mse: float | None              # 均方误差
    compute_time_ms: float | None  # 压缩算法耗时（毫秒）
    created_at: str | None         # ISO 8601 创建时间


class ImageListItem(BaseModel):
    """
    图片列表项（精简版，用于网格展示）

    相比 ImageUploadResponse 去掉了大字段（detected_objects）
    和压缩详情（仅保留布尔标记），减少列表 API 的响应体积。
    """
    id: int
    original_name: str | None
    source: str
    image_width: int
    image_height: int
    file_size: int
    tags: str                      # JSON 数组字符串
    tag_sources: str               # JSON 对象字符串
    has_embedding: bool            # 前端可据此显示"可语义搜索"图标
    created_at: str | None


class ImageListResponse(BaseModel):
    """图片分页列表 — 支持按标签筛选"""
    items: list[ImageListItem]
    total: int                     # 符合筛选条件的图片总数
    page: int                      # 当前页码（1-based）
    size: int                      # 每页数量


class TagUpdateRequest(BaseModel):
    """
    标签更新请求

    同时传入 tags 和 tag_sources 确保数据一致性。
    前端需要维护 tags 和 tag_sources 的同步关系。
    """
    tags: list[str]              # 如 ["cat", "indoor", "animal"]
    tag_sources: dict[str, str]  # 如 {"cat": "auto", "indoor": "user"}


# ============================================================================
# 网络搜图
# ============================================================================

class WebSearchRequest(BaseModel):
    """网络搜图请求 — 前端输入关键词后调用 ddgs/LoremFlickr 搜索"""
    keyword: str                   # 搜索关键词，支持中英文
    max_results: int = 12          # 最多返回结果数（默认 12，填满 4×3 网格）


class WebSearchResultItem(BaseModel):
    """单条网络搜图结果 — 前端展示缩略图 + 导入按钮"""
    source_url: str                # 原图直链（用于下载）
    thumbnail_url: str             # 缩略图 URL（用于网格预览）
    title: str                     # 图片标题/描述


class WebSearchResponse(BaseModel):
    """网络搜图响应 — results 可能为空（无结果或网络故障）"""
    results: list[WebSearchResultItem]


class ImportWebRequest(BaseModel):
    """导入网络图片请求 — 将远程图片下载并入库"""
    source_url: str                # 远程图片 URL
    keyword: str = ""              # 搜索关键词，用作默认描述和标签来源


# ============================================================================
# 图像检索
# ============================================================================

class SearchRequest(BaseModel):
    """
    检索请求 — 支持纯文本查询和标签筛选的组合

    示例:
      { "query": "蓝天白云下的风景", "tag_filters": ["outdoor"], "top_k": 20 }
    """
    query: str                     # 自然语言查询文本
    tag_filters: list[str] = []    # 可选标签筛选（AND 逻辑，必须全部满足）
    top_k: int = 20                # 返回结果数量上限


class SearchResultItem(BaseModel):
    """
    单条检索结果 — 包含匹配信息和原图片元数据

    relevance_score 的解读:
      - 1.0  = 完美匹配（标签精确命中 + 语义高度相似）
      - 0.7+ = 高相关性
      - 0.4+ = 中等相关性
      - <0.4 = 弱相关（可能只是语义模糊相似）
    """
    id: int
    original_name: str | None
    image_width: int
    image_height: int
    file_size: int
    tags: str                      # JSON 数组字符串
    tag_sources: str               # JSON 对象字符串
    description: str | None        # 图片的自然语言描述
    relevance_score: float         # 综合相关性评分 0~1
    match_type: str                # "semantic" | "tag" | "both" → 前端据此显示不同颜色的 badge
    created_at: str | None


class SearchResponse(BaseModel):
    """检索响应 — total 可能小于 top_k（没有足够匹配结果）"""
    results: list[SearchResultItem]
    query: str                     # 回显查询文本
    total: int                     # 实际返回的结果数


# ============================================================================
# 搜索历史
# ============================================================================

class SearchHistoryItem(BaseModel):
    """
    单条搜索历史

    注意: result_ids 是 JSON 数组字符串（如 "[1,3,5]"），
    而非原生列表。前端可直接用 JSON.parse() 解析。
    """
    id: int
    query_text: str                # 用户当时的查询文本
    result_ids: str                # JSON 数组 — 当时搜索结果的所有图片 ID
    result_count: int              # 结果数量
    search_type: str               # "semantic" | "tag_match" | "combined"
    created_at: str | None


class SearchHistoryResponse(BaseModel):
    """搜索历史分页列表"""
    items: list[SearchHistoryItem]
    total: int
    page: int
    size: int
