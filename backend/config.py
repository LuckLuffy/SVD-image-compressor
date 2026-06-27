"""
应用配置模块
============

集中管理所有配置常量，遵循"配置与代码分离"原则。

为什么这样做？
  - 修改配置时不需要翻遍所有代码
  - 不同环境（开发/生产）可以使用不同的配置值
  - 敏感信息（如生产数据库密码）可从环境变量读取，不写死在代码中

注意：本简化版本使用硬编码值，生产环境建议用 pydantic-settings
从 .env 文件或环境变量加载配置。
"""
import os

# ---- 路径配置 ----
# __file__ 是当前文件的绝对路径
# os.path.dirname 取其所在目录，即 backend/
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 上传图片的存储目录
# 使用 os.path.join 而非字符串拼接，确保跨平台兼容（Windows \ vs Linux /）
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")

# ---- 数据库配置 ----
# SQLite 数据库文件路径
# 使用 aiosqlite 驱动实现异步数据库访问（配合 SQLAlchemy 的 async 模式）
# 格式: dialect+driver:///path
#   - sqlite:       数据库方言（SQLite）
#   - aiosqlite:    异步驱动（注意不是标准的 sqlite3）
#   - /// 后跟绝对路径
DATABASE_URL = f"sqlite+aiosqlite:///{os.path.join(BASE_DIR, 'app.db')}"

# 确保上传目录存在 — 在模块导入时就创建
# exist_ok=True 避免目录已存在时抛出异常
os.makedirs(UPLOAD_DIR, exist_ok=True)

# ---- 业务限制 ----
# 上传文件大小上限（MB）
# 防止用户上传超大图片导致服务器内存溢出或响应超时
MAX_IMAGE_SIZE_MB = 20

# 截断参数 k 的最大值
# k 过大会导致计算时间过长且失去压缩意义
# 对于大多数图片，k=300 已经接近无损
MAX_K_VALUE = 500
