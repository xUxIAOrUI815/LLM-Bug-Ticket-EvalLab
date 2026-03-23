"""
FastAPI 应用入口

配置：
- 注册所有路由
- 配置 CORS
- 全局异常处理
- 健康检查
"""

import os
import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from dotenv import load_dotenv

from app.api.v1 import api_router
from app.db.session import engine, AsyncSessionLocal
from app.db.models import Base
from app.schemas import ErrorResponse, ErrorDetail, HealthResponse

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    应用生命周期管理
    
    启动时：创建数据库表
    关闭时：清理资源
    """
    logger.info("Application starting up...")
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    logger.info("Database tables created")
    
    yield
    
    logger.info("Application shutting down...")
    await engine.dispose()


app = FastAPI(
    title="LLM Bug-Ticket EvalLab API",
    description="API for LLM Bug Ticket Evaluation",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =========================
# 全局异常处理
# =========================

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    全局异常处理器
    
    捕获所有未处理的异常，返回标准化的 JSON 错误响应。
    """
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            error=ErrorDetail(
                code="INTERNAL_ERROR",
                message=str(exc),
            ),
        ).model_dump(),
    )


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    """参数校验异常处理器"""
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=ErrorResponse(
            error=ErrorDetail(
                code="VALIDATION_ERROR",
                message=str(exc),
            ),
        ).model_dump(),
    )


# =========================
# 健康检查
# =========================

@app.get("/health", response_model=HealthResponse)
async def health_check():
    """
    健康检查端点
    
    检查数据库和 Redis 连接状态。
    """
    db_status = "healthy"
    redis_status = "healthy"
    
    try:
        async with AsyncSessionLocal() as session:
            from sqlalchemy import text
            await session.execute(text("SELECT 1"))
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        db_status = "unhealthy"
    
    try:
        import redis.asyncio as redis
        r = redis.Redis(
            host=os.getenv("REDIS_HOST", "localhost"),
            port=int(os.getenv("REDIS_PORT", "6379")),
            db=int(os.getenv("REDIS_DB", "0")),
        )
        await r.ping()
        await r.close()
    except Exception as e:
        logger.error(f"Redis health check failed: {e}")
        redis_status = "unhealthy"
    
    return HealthResponse(
        status="healthy" if db_status == "healthy" and redis_status == "healthy" else "degraded",
        version="1.0.0",
        database=db_status,
        redis=redis_status,
    )


# =========================
# 注册路由
# =========================

app.include_router(api_router, prefix="/api")


# =========================
# 根路径
# =========================

@app.get("/")
async def root():
    """API 根路径"""
    return {
        "name": "LLM Bug-Ticket EvalLab API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
    }
