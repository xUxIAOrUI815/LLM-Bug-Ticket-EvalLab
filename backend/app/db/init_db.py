"""
数据库表创建脚本

使用 SQLModel 的 create_all 功能创建所有数据表。
在应用启动前运行此脚本初始化数据库。

用法：
    python -m app.db.init_db

或者在代码中调用：
    from app.db.init_db import init_database
    await init_database()
"""

import asyncio
import logging
from sqlalchemy import text

from app.db.models import Base
from app.db.session import engine, init_db

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def create_tables() -> None:
    """
    创建所有数据表
    
    使用 SQLModel 的 metadata 创建所有定义的表。
    这会创建：
    - datasets: 数据集表
    - samples: 样本表
    - prompts: 提示词表
    - runs: 运行表
    - evaluation_results: 评测结果表
    - llm_cache: LLM 缓存表
    """
    logger.info("Creating database tables...")
    
    # 创建所有表
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    logger.info("Database tables created successfully!")


async def drop_tables() -> None:
    """
    删除所有数据表（危险操作）
    
    注意：此操作会删除所有数据，请谨慎使用！
    """
    logger.warning("Dropping all database tables...")
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    
    logger.warning("All database tables dropped!")


async def init_database() -> None:
    """
    初始化数据库
    
    1. 测试数据库连接
    2. 创建所有表（如果不存在）
    """
    logger.info("Initializing database...")
    
    # 测试连接
    await init_db()
    
    # 创建表
    await create_tables()
    
    logger.info("Database initialization complete!")


async def reset_database() -> None:
    """
    重置数据库（危险操作）
    
    先删除所有表，再重新创建。
    """
    await drop_tables()
    await create_tables()
    logger.info("Database reset complete!")


async def show_tables() -> None:
    """
    显示所有已创建的表
    """
    async with engine.connect() as conn:
        result = await conn.execute(text("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public'
            ORDER BY table_name
        """))
        tables = result.fetchall()
        
        logger.info("Existing tables:")
        for table in tables:
            logger.info(f"  - {table[0]}")


def main():
    """
    命令行入口
    """
    import sys
    
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python -m app.db.init_db create  # 创建表")
        print("  python -m app.db.init_db drop     # 删除表（危险）")
        print("  python -m app.db.init_db reset    # 重置表（危险）")
        print("  python -m app.db.init_db show     # 显示表")
        sys.exit(1)
    
    command = sys.argv[1].lower()
    
    if command == "create":
        asyncio.run(init_database())
    elif command == "drop":
        asyncio.run(drop_tables())
    elif command == "reset":
        asyncio.run(reset_database())
    elif command == "show":
        asyncio.run(show_tables())
    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
