"""
数据库连接管理模块
==================

负责：
  1. 创建异步 SQLAlchemy 引擎（连接 SQLite）
  2. 提供会话工厂（async_sessionmaker）
  3. 初始化数据库表结构（init_db）
  4. 提供 FastAPI 依赖注入函数（get_db）

核心概念：
  - Engine:     数据库连接池，整个应用生命周期只有一个实例
  - Session:    一次数据库会话，通常对应一个 HTTP 请求
  - async:      所有操作都是异步的，不阻塞事件循环

为什么用 aiosqlite 而不是 sqlite3？
  FastAPI 是异步框架，如果使用同步的 sqlite3 驱动会在数据库操作时
  阻塞整个事件循环。aiosqlite 是兼容 asyncio 的 SQLite 驱动。
"""
from sqlalchemy.ext.asyncio import (
    create_async_engine,   # 创建异步数据库引擎
    AsyncSession,          # 异步会话类型
    async_sessionmaker,    # 会话工厂（替代已废弃的 sessionmaker）
)
from config import DATABASE_URL


# ===== 引擎与会话工厂 =====
# echo=False: 不在控制台打印 SQL 语句（调试时可设为 True）
# 引擎是惰性初始化的，第一次使用时才真正连接数据库
engine = create_async_engine(DATABASE_URL, echo=False)

# async_sessionmaker 创建一个"会话工厂"，每次调用返回一个新的 AsyncSession
# expire_on_commit=False: 提交后不过期对象，允许在 commit 后继续访问属性
#   （这在 FastAPI 返回 ORM 对象数据时很重要，因为 commit 发生在返回之前）
async_session = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def init_db():
    """
    初始化数据库 — 创建所有 ORM 模型对应的表

    调用时机：FastAPI 应用启动时（在 lifespan 事件中调用）

    实现细节：
      - Base.metadata.create_all 会检查所有继承了 Base 的模型
      - 只创建不存在的表（已存在的表不会重复创建也不修改）
      - 因此本项目的迁移策略是"自动建表"而非 Alembic 迁移
      - 适合开发和简单项目，生产环境应使用 Alembic 管理 schema 变更
    """
    # 延迟导入避免循环依赖 — models 也会导入 database 的 engine
    from models import Base

    # engine.begin() 开启一个事务
    # run_sync 在异步上下文中执行同步的 create_all
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db():
    """
    FastAPI 依赖注入函数 — 为每个请求提供一个数据库会话

    用法（在路由函数中）:
        @app.get("/api/xxx")
        async def endpoint(db: AsyncSession = Depends(get_db)):
            ...

    生命周期：
      1. 请求到达 → 创建新会话
      2. 路由处理中 → 使用会话执行查询
      3. 请求结束 → finally 块确保会话被关闭（归还连接到连接池）

    为什么用 generator（yield）而不是 async function？
      FastAPI 的 Depends 支持 generator 形式的依赖，
      yield 之前的代码在请求前执行，yield 之后的代码在请求后执行（清理）。
    """
    async with async_session() as session:
        try:
            yield session
        finally:
            # 确保无论请求成功或失败，会话都会被关闭
            await session.close()
