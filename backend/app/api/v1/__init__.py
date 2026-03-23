"""
API v1 路由初始化
"""

from fastapi import APIRouter

from app.api.v1.endpoints import registry, runs, results, datasets

api_router = APIRouter(prefix="/v1")

api_router.include_router(datasets.router)
api_router.include_router(registry.router)
api_router.include_router(runs.router)
api_router.include_router(results.router)
