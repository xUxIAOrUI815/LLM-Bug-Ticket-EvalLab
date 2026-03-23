"""
数据库会话管理

本模块负责初始化 PostgreSQL 异步引擎和会话管理器。
使用 SQLAlchemy 2.0 的异步支持，提供高效的数据库连接池。

配置说明：
- DATABASE_URL: PostgreSQL 连接字符串，格式：postgresql+asyncpg://user:pass@host:port/dbname
- 连接池配置：根据应用需求调整 pool_size 和 max_overflow
- pool_pre_ping: 每次从池中获取连接时先测试连接是否有效
"""

import os
import logging
from pathlib import Path
from typing import AsyncGenerator
from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker,
    AsyncEngine,
)
from sqlalchemy.pool import NullPool

# 确保能够找到.env文件
env_path = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

# 获取数据库连接 URL
DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError(
        "Missing DATABASE_URL in .env\n"
        "Please configure your database connection in backend/.env\n"
        "Example: postgresql+asyncpg://postgres:postgres@localhost:5432/bug_ticket_eval"
    )

# 配置日志
logger = logging.getLogger(__name__)


def create_async_engine_config() -> dict:
    """
    创建异步引擎配置
    
    配置项说明：
    - echo: 是否打印 SQL 语句（开发环境设为 True，生产环境设为 False）
    - pool_pre_ping: 每次获取连接时测试连接是否有效
    - pool_size: 保持的空闲连接数
    - max_overflow: 允许创建的最大额外连接数
    - pool_recycle: 连接回收时间（秒），避免连接超时
    - pool_timeout: 获取连接的超时时间（秒）
    """
    is_dev = os.getenv("ENV", "development").lower() == "development"
    
    return {
        # 开发环境打印 SQL，生产环境关闭
        "echo": is_dev,
        
        # 连接池预检，确保连接有效
        "pool_pre_ping": True,
        
        # 连接池大小
        "pool_size": int(os.getenv("DB_POOL_SIZE", "5")),
        
        # 最大溢出连接数
        "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "10")),
        
        # 连接回收时间（秒），避免 MySQL/PostgreSQL 的 wait_timeout
        "pool_recycle": int(os.getenv("DB_POOL_RECYCLE", "3600")),
        
        # 获取连接超时时间（秒）
        "pool_timeout": 30,
        
        # 启用未来特性
        "future": True,
    }


# 创建异步引擎
import sys
is_celery = "celery" in " ".join(sys.argv).lower()

logger.info(f"Creating async engine (Celery: {is_celery}) with URL: {DATABASE_URL.split('@')[0]}@***")

engine_kwargs = create_async_engine_config()

if is_celery:
    engine_kwargs["poolclass"] = NullPool
    engine_kwargs.pop("pool_size", None)
    engine_kwargs.pop("max_overflow", None)
    engine_kwargs.pop("pool_recycle", None)
    engine_kwargs.pop("pool_timeout", None)
    engine_kwargs.pop("pool_pre_ping", None)
    logger.info("Using NullPool for Celery worker")

engine: AsyncEngine = create_async_engine(
    DATABASE_URL,
    **engine_kwargs
)


# 创建异步会话工厂
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,  # 提交后不自动过期对象，允许在事务外访问
    class_=AsyncSession,
    autocommit=False,        # 显式提交
    autoflush=False,         # 显式刷新
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    获取数据库会话的依赖函数
    
    使用 FastAPI 的 Depends 机制，在请求结束时自动关闭会话。
    
    用法示例：
    ```python
    from fastapi import Depends
    
    async def my_endpoint(db: AsyncSession = Depends(get_db)):
        # 使用 db 进行数据库操作
        pass
    ```
    
    Yields:
        AsyncSession: 异步数据库会话
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception as e:
            logger.error(f"Database session error: {e}")
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """
    初始化数据库连接
    
    用于在应用启动时测试数据库连接是否正常。
    """
    from sqlalchemy import text
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SELECT 1"))
        logger.info("Database connection established successfully")
    except Exception as e:
        logger.error(f"Failed to connect to database: {e}")
        raise


async def close_db() -> None:
    """
    关闭数据库连接
    
    用于在应用关闭时优雅地关闭所有数据库连接。
    """
    await engine.dispose()
    logger.info("Database connections closed")


# =========================
# 辅助函数
# =========================

async def get_session() -> AsyncSession:
    """
    创建一个新的数据库会话
    
    注意：使用完后需要手动关闭会话，
    推荐使用 get_db() 依赖函数代替。
    
    Returns:
        AsyncSession: 新的异步会话
    """
    session = AsyncSessionLocal()
    return session


async def test_connection() -> bool:
    """
    测试数据库连接是否正常
    
    Returns:
        bool: 连接是否正常
    """
    from sqlalchemy import text
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception as e:
        logger.error(f"Database connection test failed: {e}")
        return False
