"""
应用配置模块
============

集中管理所有配置常量。旧压缩系统的配置保持不变，新增检索系统的配置。

设计原则：
  - 所有"魔法数字"统一放在这里，修改配置不需要翻业务代码
  - 路径基于 BASE_DIR 计算，支持任意位置部署
  - 阈值类配置有注释说明取值范围和调优方向
"""
import os

# ---- 路径配置 ----
# BASE_DIR = backend/ 目录，所有相对路径以此为基准
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")         # 原图和压缩图存储
THUMBNAIL_DIR = os.path.join(BASE_DIR, "thumbnails")    # 缩略图存储（300px）
MODEL_DIR = os.path.join(BASE_DIR, "models")            # ONNX 模型文件目录

# ---- 数据库配置 ----
# 使用 aiosqlite（异步 SQLite 驱动），避免阻塞 FastAPI 事件循环
# 数据库文件位于 backend/app.db
DATABASE_URL = f"sqlite+aiosqlite:///{os.path.join(BASE_DIR, 'app.db')}"

# 确保目录存在（首次启动时自动创建）
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(THUMBNAIL_DIR, exist_ok=True)
os.makedirs(MODEL_DIR, exist_ok=True)

# ---- 旧系统限制 ----
MAX_IMAGE_SIZE_MB = 20    # 上传图片最大尺寸（MB）
MAX_K_VALUE = 500         # SVD/QR 截断参数 k 的上限

# ---- 缩略图配置 ----
THUMBNAIL_MAX_SIZE = 300  # 缩略图最大边长（像素），等比缩放

# ---- ONNX 模型路径 ----
# CLIP ViT-B/32：用于图文多模态嵌入
#   图像编码器: ~600MB，将 224×224 RGB → 512维向量
#   文本编码器: ~350MB，将 BPE tokens → 512维向量
#   分词器: tokenizer.json + vocab.json + merges.txt（BPE 词表）
CLIP_MODEL_DIR = os.path.join(MODEL_DIR, "clip-vit-b32")
CLIP_IMAGE_MODEL = os.path.join(CLIP_MODEL_DIR, "clip-image-vit-b32.onnx")
CLIP_TEXT_MODEL = os.path.join(CLIP_MODEL_DIR, "clip-text-vit-b32.onnx")
CLIP_TOKENIZER_DIR = os.path.join(CLIP_MODEL_DIR, "tokenizer")

# YOLOv8 nano：目标检测模型
#   ~12MB，输入 640×640，输出 80 类 COCO 物体的检测框
YOLO_MODEL_PATH = os.path.join(MODEL_DIR, "yolov8n.onnx")
COCO_LABELS_PATH = os.path.join(MODEL_DIR, "coco_labels.txt")

# ---- FAISS 配置 ----
FAISS_INDEX_PATH = os.path.join(BASE_DIR, "faiss_index.bin")  # 向量索引持久化文件

# ---- 检索配置 ----
SEARCH_DEFAULT_TOP_K = 20      # 默认返回结果数
SEARCH_MAX_CANDIDATES = 50     # FAISS 搜索的最大候选数（> top_k，留过滤余量）

# 组合搜索权重（三者之和 = 1.0）
# 调优建议：
#   - 提高 WEIGHT_SEMANTIC → 更重视"语义相似"（适合模糊查询）
#   - 提高 WEIGHT_TAG      → 更重视"标签匹配"（适合精确筛选）
SEARCH_WEIGHT_SEMANTIC = 0.6    # CLIP 语义相似度权重
SEARCH_WEIGHT_TAG = 0.3         # 标签 Jaccard 匹配度权重
SEARCH_WEIGHT_STRUCTURAL = 0.1  # 结构特征相似度权重（当前未使用，预留）

# YOLO 检测配置
DETECTION_CONFIDENCE_THRESHOLD = 0.5  # 低于此置信度的检测结果不当作标签
# 调优：降低 → 更多检测框但更多误报；升高 → 更少但更精确

# 嵌入向量维度（CLIP ViT-B/32 输出 512 维）
# 修改此值需要同时换模型，不可随意改动
EMBEDDING_DIM = 512
