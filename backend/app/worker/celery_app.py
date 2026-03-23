"""
Celery 应用初始化与配置

使用 Celery + Redis 实现任务队列。
支持并发控制，防止 API 频率超限。

配置说明：
- broker: Redis URL 作为消息代理
- result_backend: Redis URL 存储任务结果
- task_serializer: 任务序列化方式
- result_serializer: 结果序列化方式
- timezone: 时区设置
- enable_utc: 启用 UTC 时间
"""

import os
import logging
from pathlib import Path
from dotenv import load_dotenv

# 确保能够找到.env文件
env_path = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

from celery import Celery
from celery.signals import worker_init, worker_shutdown

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def get_redis_url() -> str:
    """
    获取 Redis 连接 URL
    
    Returns:
        str: Redis URL，格式：redis://host:port/db
    """
    redis_host = os.getenv("REDIS_HOST", "localhost")
    redis_port = os.getenv("REDIS_PORT", "6379")
    redis_db = os.getenv("REDIS_DB", "0")
    redis_password = os.getenv("REDIS_PASSWORD", "")
    
    if redis_password:
        return f"redis://:{redis_password}@{redis_host}:{redis_port}/{redis_db}"
    return f"redis://{redis_host}:{redis_port}/{redis_db}"


def create_celery_app() -> Celery:
    """
    创建并配置 Celery 应用
    
    Returns:
        Celery: 配置好的 Celery 应用实例
    """
    app = Celery(
        "bug_ticket_eval",
        broker=get_redis_url(),
        backend=get_redis_url(),
        include=[
            "app.worker.tasks",  # 导入任务模块
        ]
    )
    
    # 配置
    app.conf.update(
        # 序列化配置
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        
        # 时间配置
        timezone="UTC",
        enable_utc=True,
        
        # 任务结果配置
        result_expires=3600 * 24,  # 24 小时后过期
        result_persistent=True,
        
        # 任务执行配置
        task_acks_late=True,  # 任务完成后才确认
        task_reject_on_worker_lost=True,  # worker 丢失时拒绝任务
        task_track_started=True,  # 跟踪任务开始
        
        # Worker 配置
        worker_prefetch_multiplier=1,  # 每次只预取一个任务
        worker_max_tasks_per_child=100,  # 每个子进程最多执行 100 个任务
        worker_disable_rate_limits=True,  # 禁用速率限制（我们自己在任务中控制）
        
        # 重试配置
        task_default_retry_delay=60,  # 默认重试延迟（秒）
        task_max_retries=3,  # 最大重试次数
        
        # Redis 配置
        broker_connection_retry_on_startup=True,
        broker_connection_retry=True,
        broker_connection_max_retries=10,
        
        # 任务路由
        task_routes={
            "app.worker.tasks.evaluate_run_task": {"queue": "eval"},
            "app.worker.tasks.process_sample_task": {"queue": "eval"},
        },
    )
    
    return app


# 创建 Celery 应用实例
celery_app = create_celery_app()


# =========================
# Worker 信号处理
# =========================

@worker_init.connect
def on_worker_init(**kwargs):
    """
    Worker 初始化时的回调
    
    可以在这里初始化数据库连接、加载配置等。
    """
    logger.info("Celery worker initialized")
    logger.info(f"Redis URL: {get_redis_url().split('@')[-1] if '@' in get_redis_url() else get_redis_url()}")


@worker_shutdown.connect
def on_worker_shutdown(**kwargs):
    """
    Worker 关闭时的回调
    
    可以在这里清理资源、关闭数据库连接等。
    """
    logger.info("Celery worker shutting down")


# =========================
# 辅助函数
# =========================

def get_task_status(task_id: str) -> dict:
    """
    获取任务状态
    
    Args:
        task_id: 任务 ID
        
    Returns:
        dict: 任务状态信息
    """
    from celery.result import AsyncResult
    
    result = AsyncResult(task_id, app=celery_app)
    
    return {
        "task_id": task_id,
        "status": result.status,
        "result": result.result if result.ready() else None,
        "info": result.info,
    }


def revoke_task(task_id: str, terminate: bool = False) -> bool:
    """
    撤销任务
    
    Args:
        task_id: 任务 ID
        terminate: 是否强制终止
        
    Returns:
        bool: 是否成功撤销
    """
    celery_app.control.revoke(task_id, terminate=terminate)
    logger.info(f"Task {task_id} revoked")
    return True
