"""
Worker 模块初始化
"""

from app.worker.celery_app import celery_app

__all__ = ["celery_app"]
