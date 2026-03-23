"""
Pytest 配置和共享 fixtures
"""

import asyncio
import os
import pytest
from typing import AsyncGenerator

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/bug_ticket_eval_test")
os.environ.setdefault("REDIS_HOST", "localhost")
os.environ.setdefault("REDIS_PORT", "6379")

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool

from app.db.models import Base


@pytest.fixture(scope="session")
def event_loop():
    """创建事件循环"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
async def test_engine():
    """创建测试数据库引擎"""
    from dotenv import load_dotenv
    
    DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/bug_ticket_eval_test")
    
    engine = create_async_engine(
        DATABASE_URL,
        echo=False,
        poolclass=NullPool,
    )
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield engine
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    
    await engine.dispose()


@pytest.fixture
async def test_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """创建测试数据库会话"""
    async_session = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    
    async with async_session() as session:
        yield session
        await session.rollback()


@pytest.fixture
def sample_dataset_data():
    """示例数据集数据"""
    return {
        "name": "test_dataset",
        "version": "1.0.0",
        "description": "Test dataset for unit testing",
        "storage_path": "/app/datasets/v1",
        "input_type": "video",
        "total_samples": 10,
    }


@pytest.fixture
def sample_prompt_data():
    """示例提示词数据"""
    return {
        "name": "test_prompt",
        "version": "1.0.0",
        "content": "You are a bug ticket generator. Generate a bug ticket for: {bug_description}",
        "description": "Test prompt",
        "input_type": "video",
    }


@pytest.fixture
def sample_gold_standard():
    """示例标准答案"""
    return {
        "title": "Login button not working",
        "steps": ["Open browser", "Navigate to login page", "Click login button"],
        "expected": "User should be logged in",
        "actual": "Nothing happens when clicking login button",
        "severity": "high",
        "os": "Windows 11",
        "browser": "Chrome",
    }


@pytest.fixture
def sample_predicted_output():
    """示例模型预测输出"""
    return {
        "title": "Login button not working",
        "steps": ["Open browser", "Navigate to login page", "Click login button"],
        "expected": "User should be logged in",
        "actual": "Nothing happens when clicking login button",
        "severity": "high",
        "os": "Windows 11",
        "browser": "Chrome",
    }


@pytest.fixture
def test_client():
    """创建测试客户端"""
    from fastapi.testclient import TestClient
    from app.main import app
    
    with TestClient(app) as client:
        yield client
