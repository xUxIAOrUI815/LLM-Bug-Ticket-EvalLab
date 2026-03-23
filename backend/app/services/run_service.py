"""
Run Service - 业务逻辑层

封装实验管理的核心业务流程：
- 创建 Run 并触发 Celery 任务
- 查询 Run 详情和统计信息
- 删除 Run 及关联数据
- 查询评测结果
- 动态提示词处理

设计原则：
1. 事务管理：确保数据库操作的原子性
2. 错误处理：统一的异常抛出
3. 幂等性：防止重复创建 Run
4. 依赖注入：使用数据库会话
5. 提示词可追溯：存储实际使用的提示词
"""

import json
import logging
from datetime import datetime
from typing import Optional, List, Tuple
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import (
    Dataset,
    Sample,
    Prompt,
    Run,
    EvaluationResult,
    RunStatus,
    SampleStatus,
)
from app.schemas import (
    ModelConfig,
    RunConfig,
    RunCreate,
    RunProgress,
    RunMetrics,
)
from app.services.prompt_engine import (
    PromptEngine,
    PreparedPrompt,
    create_prompt_engine,
)

logger = logging.getLogger(__name__)


class RunServiceError(Exception):
    """Run Service 基础异常"""
    pass


class DatasetNotFoundError(RunServiceError):
    """数据集不存在"""
    pass


class PromptNotFoundError(RunServiceError):
    """提示词不存在"""
    pass


class RunNotFoundError(RunServiceError):
    """Run 不存在"""
    pass


class DuplicateRunError(RunServiceError):
    """重复创建 Run"""
    pass


SUPPORTED_MODELS = {
    "siliconflow": [
        # Text models
        "Qwen/Qwen2.5-7B-Instruct",
        "Qwen/Qwen2.5-14B-Instruct",
        "Qwen/Qwen2.5-72B-Instruct",
        "deepseek-ai/DeepSeek-V2.5",
        "deepseek-ai/DeepSeek-V3",
        # Vision-Language models
        "Qwen/Qwen3-VL-32B-Instruct",
        "Qwen/Qwen2.5-VL-32B-Instruct",
    ],
}

# 模型描述映射
MODEL_DESCRIPTIONS = {
    "Qwen/Qwen2.5-7B-Instruct": "Qwen 2.5 7B 参数文本模型",
    "Qwen/Qwen2.5-14B-Instruct": "Qwen 2.5 14B 参数文本模型",
    "Qwen/Qwen2.5-72B-Instruct": "Qwen 2.5 72B 参数文本模型",
    "deepseek-ai/DeepSeek-V2.5": "DeepSeek V2.5 文本模型",
    "deepseek-ai/DeepSeek-V3": "DeepSeek V3 文本模型",
    "Qwen/Qwen3-VL-32B-Instruct": "Qwen 3 VL 32B 多模态模型",
    "Qwen/Qwen2.5-VL-32B-Instruct": "Qwen 2.5 VL 32B 多模态模型",
}


class RunService:
    """实验管理服务"""

    def __init__(self, session: AsyncSession):
        """
        初始化服务
        
        Args:
            session: 异步数据库会话
        """
        self.session = session
        self.prompt_engine = create_prompt_engine()

    async def validate_and_prepare_run(
        self,
        dataset_id: UUID,
        prompt_id: Optional[UUID],
        model_config: ModelConfig,
        run_config: Optional[RunConfig] = None,
        system_prompt: Optional[str] = None,
        user_prompt_template: Optional[str] = None,
    ) -> Tuple[Dataset, Optional[Prompt], dict, dict, str, str]:
        """
        验证并准备 Run 创建
        
        Args:
            dataset_id: 数据集 ID
            prompt_id: 提示词 ID（可选）
            model_config: 模型配置
            run_config: 运行配置
            system_prompt: 系统提示词（可选）
            user_prompt_template: 用户提示词模板（可选）
            
        Returns:
            Tuple[Dataset, Optional[Prompt], model_config_dict, run_config_dict, system_prompt, user_template]
            
        Raises:
            DatasetNotFoundError: 数据集不存在
        """
        dataset = await self._get_dataset(dataset_id)
        if not dataset:
            raise DatasetNotFoundError(f"Dataset {dataset_id} not found")

        prompt = None
        if prompt_id:
            prompt = await self._get_prompt(prompt_id)
            if not prompt:
                raise PromptNotFoundError(f"Prompt {prompt_id} not found")

        model_config_dict = model_config.model_dump()
        if model_config.provider not in SUPPORTED_MODELS:
            raise ValueError(f"Unsupported provider: {model_config.provider}")
        
        if model_config.name not in SUPPORTED_MODELS.get(model_config.provider, []):
            raise ValueError(
                f"Unsupported model {model_config.name} for provider {model_config.provider}"
            )

        run_config_dict = run_config.model_dump() if run_config else {}

        final_system, final_user = self._prepare_prompts(
            prompt=prompt,
            system_prompt=system_prompt,
            user_prompt_template=user_prompt_template,
        )

        return dataset, prompt, model_config_dict, run_config_dict, final_system, final_user

    def _prepare_prompts(
        self,
        prompt: Optional[Prompt] = None,
        system_prompt: Optional[str] = None,
        user_prompt_template: Optional[str] = None,
    ) -> Tuple[str, str]:
        """
        准备提示词
        
        优先级：
        1. 用户直接提供的 system_prompt / user_prompt_template
        2. 数据库中 Prompt 记录
        3. 默认提示词文件
        
        Args:
            prompt: 数据库中的 Prompt 记录
            system_prompt: 用户提供的系统提示词
            user_prompt_template: 用户提供的用户提示词模板
            
        Returns:
            Tuple[str, str]: (system_prompt, user_prompt_template)
        """
        if system_prompt and user_prompt_template:
            return system_prompt, user_prompt_template
        
        if prompt:
            db_system, db_user = self.prompt_engine.load_prompt_from_db(prompt.content)
            return (
                system_prompt or db_system,
                user_prompt_template or db_user
            )
        
        default_system, default_user = self.prompt_engine.load_default_prompts()
        return (
            system_prompt or default_system,
            user_prompt_template or default_user
        )

    def prepare_sample_prompt(
        self,
        sample: Sample,
        system_prompt: str,
        user_prompt_template: str,
    ) -> PreparedPrompt:
        """
        为单个样本准备提示词
        
        Args:
            sample: 样本对象
            system_prompt: 系统提示词
            user_prompt_template: 用户提示词模板
            
        Returns:
            PreparedPrompt: 准备好的提示词
        """
        return self.prompt_engine.prepare_prompt(
            sample=sample,
            system_prompt=system_prompt,
            user_prompt_template=user_prompt_template,
        )

    async def create_run(
        self,
        dataset_id: UUID,
        prompt_id: Optional[UUID] = None,
        model_config: Optional[ModelConfig] = None,
        run_config: Optional[RunConfig] = None,
        system_prompt: Optional[str] = None,
        user_prompt_template: Optional[str] = None,
        custom_prompt: Optional[str] = None,
        run_create: Optional[RunCreate] = None,
    ) -> Tuple[Run, str]:
        """
        创建 Run 并触发 Celery 任务
        
        Args:
            dataset_id: 数据集 ID
            prompt_id: 提示词 ID（可选）
            model_config: 模型配置
            run_config: 运行配置
            system_prompt: 系统提示词
            user_prompt_template: 用户提示词模板
            run_create: RunCreate schema（可选，优先使用）
            
        Returns:
            Tuple[Run, task_id]: 创建的 Run 和 Celery 任务 ID
            
        Raises:
            DatasetNotFoundError: 数据集不存在
            PromptNotFoundError: 提示词不存在
        """
        if run_create:
            dataset_id = run_create.dataset_id
            prompt_id = run_create.prompt_id
            model_config = run_create.llm_config
            run_config = run_create.run_config
            system_prompt = run_create.system_prompt
            user_prompt_template = run_create.user_prompt_template
            if run_create.custom_prompt and not (system_prompt or user_prompt_template):
                system_prompt = run_create.custom_prompt
                user_prompt_template = "{{input_text}}"
        else:
            if custom_prompt:
                system_prompt = custom_prompt
                user_prompt_template = "{{input_text}}"

        (dataset, prompt, model_cfg, run_cfg, 
         final_system, final_user) = await self.validate_and_prepare_run(
            dataset_id=dataset_id,
            prompt_id=prompt_id,
            model_config=model_config,
            run_config=run_config,
            system_prompt=system_prompt,
            user_prompt_template=user_prompt_template,
        )

        run_id_str = f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        new_run = Run(
            run_id=run_id_str,
            dataset_id=dataset_id,
            prompt_id=prompt_id,
            model_config=model_cfg,
            run_config=run_cfg,
            system_prompt=final_system,
            user_prompt_template=final_user,
            status=RunStatus.PENDING.value,
            progress_completed=0,
            progress_total=dataset.total_samples,
            created_at=datetime.utcnow(),
        )

        self.session.add(new_run)
        await self.session.commit()
        await self.session.refresh(new_run)

        try:
            from app.worker.tasks import evaluate_run_task
            task = evaluate_run_task.delay(str(new_run.id))
            task_id = task.id
            logger.info(f"Celery task {task_id} dispatched for run {new_run.id}")
        except Exception as e:
            logger.error(f"Failed to dispatch Celery task: {e}")
            new_run.status = RunStatus.FAILED.value
            new_run.error_message = f"Failed to dispatch task: {str(e)}"
            await self.session.commit()
            raise RunServiceError(f"Failed to dispatch task: {e}") from e

        return new_run, task_id

    async def get_run(self, run_id: UUID) -> Optional[Run]:
        """
        获取 Run 详情
        
        Args:
            run_id: Run ID
            
        Returns:
            Optional[Run]: Run 记录
        """
        result = await self.session.execute(
            select(Run)
            .options(
                selectinload(Run.dataset),
                selectinload(Run.prompt),
            )
            .where(Run.id == run_id)
        )
        return result.scalar_one_or_none()

    async def get_run_with_stats(self, run_id: UUID) -> Optional[dict]:
        """
        获取 Run 详情及统计信息
        
        Args:
            run_id: Run ID
            
        Returns:
            Optional[dict]: 包含统计信息的 Run 数据
        """
        run = await self.get_run(run_id)
        if not run:
            return None

        stats = await self._get_run_statistics(run_id)

        return {
            "id": run.id,
            "run_id": run.run_id,
            "dataset_id": run.dataset_id,
            "prompt_id": run.prompt_id,
            "model_config": run.model_config,
            "run_config": run.run_config,
            "status": run.status,
            "progress": RunProgress(
                total=run.progress_total,
                completed=stats["completed"],
                failed=stats["failed"],
                pending=stats["pending"],
            ),
            "metrics": RunMetrics(
                success_rate=stats["success_rate"],
                avg_latency_ms=stats["avg_latency_ms"],
                avg_tokens=stats["avg_tokens"],
                field_match_rate=stats.get("field_match_rate"),
                step_overlap=stats.get("step_overlap"),
            ).model_dump() if stats["success_rate"] is not None else None,
            "error_message": run.error_message,
            "created_at": run.created_at,
            "started_at": run.started_at,
            "completed_at": run.completed_at,
        }

    async def list_runs(
        self,
        skip: int = 0,
        limit: int = 20,
        status: Optional[str] = None,
    ) -> Tuple[List[Run], int]:
        """
        列表查询 Runs
        
        Args:
            skip: 跳过数量
            limit: 返回数量
            status: 状态过滤
            
        Returns:
            Tuple[List[Run], total]: Runs 列表和总数
        """
        query = select(Run).order_by(Run.created_at.desc())

        if status:
            query = query.where(Run.status == status)

        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar() or 0

        query = query.offset(skip).limit(limit)
        result = await self.session.execute(query)
        runs = result.scalars().all()

        return list(runs), total

    async def delete_run(self, run_id: UUID) -> bool:
        """
        删除 Run 及关联数据
        
        使用级联删除，自动删除关联的 EvaluationResult。
        
        Args:
            run_id: Run ID
            
        Returns:
            bool: 是否删除成功
        """
        run = await self.get_run(run_id)
        if not run:
            return False

        await self.session.delete(run)
        await self.session.commit()

        logger.info(f"Run {run_id} deleted successfully")
        return True

    async def get_evaluation_results(
        self,
        run_id: UUID,
        skip: int = 0,
        limit: int = 20,
        status: Optional[str] = None,
    ) -> Tuple[List[EvaluationResult], int]:
        """
        获取评测结果列表
        
        Args:
            run_id: Run ID
            skip: 跳过数量
            limit: 返回数量
            status: 状态过滤
            
        Returns:
            Tuple[List[EvaluationResult], total]: 结果列表和总数
        """
        query = select(EvaluationResult).where(
            EvaluationResult.run_id == run_id
        )

        if status:
            query = query.where(EvaluationResult.status == status)

        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar() or 0

        query = query.offset(skip).limit(limit).order_by(EvaluationResult.created_at)
        result = await self.session.execute(query)
        results = result.scalars().all()

        return list(results), total

    async def _get_dataset(self, dataset_id: UUID) -> Optional[Dataset]:
        """获取数据集"""
        result = await self.session.execute(
            select(Dataset).where(Dataset.id == dataset_id)
        )
        return result.scalar_one_or_none()

    async def _get_prompt(self, prompt_id: UUID) -> Optional[Prompt]:
        """获取提示词"""
        result = await self.session.execute(
            select(Prompt).where(Prompt.id == prompt_id)
        )
        return result.scalar_one_or_none()

    async def _get_run_statistics(self, run_id: UUID) -> dict:
        """
        获取 Run 统计信息
        
        Args:
            run_id: Run ID
            
        Returns:
            dict: 统计信息
        """
        result = await self.session.execute(
            select(
                func.count(EvaluationResult.id).label("total"),
                func.sum(func.cast(
                    EvaluationResult.status == SampleStatus.COMPLETED.value,
                    Integer
                )).label("completed"),
                func.sum(func.cast(
                    EvaluationResult.status == SampleStatus.FAILED.value,
                    Integer
                )).label("failed"),
                func.coalesce(func.avg(EvaluationResult.latency_ms), 0).label("avg_latency"),
            )
            .where(EvaluationResult.run_id == run_id)
        )
        
        row = result.one()
        
        total = row.total or 0
        completed = row.completed or 0
        failed = row.failed or 0
        pending = total - completed - failed
        
        success_rate = completed / total if total > 0 else 0.0
        
        avg_latency_ms = 0.0
        if row.avg_latency is not None:
            try:
                avg_latency_ms = float(row.avg_latency)
            except (TypeError, ValueError):
                avg_latency_ms = 0.0
        
        avg_tokens = 0.0
        try:
            token_result = await self.session.execute(
                select(func.avg(
                    func.cast(EvaluationResult.token_usage['total_tokens'], Float)
                ))
                .where(
                    EvaluationResult.run_id == run_id,
                    EvaluationResult.token_usage.isnot(None),
                )
            )
            avg_tokens_result = token_result.scalar()
            if avg_tokens_result is not None:
                try:
                    avg_tokens = float(avg_tokens_result)
                except (TypeError, ValueError):
                    avg_tokens = 0.0
        except Exception:
            avg_tokens = 0.0

        field_match_rate = 0.0
        try:
            field_result = await self.session.execute(
                select(func.avg(
                    func.cast(EvaluationResult.scores['objective']['field_accuracy'], Float)
                ))
                .where(
                    EvaluationResult.run_id == run_id,
                    EvaluationResult.scores.isnot(None),
                )
            )
            field_result_val = field_result.scalar()
            if field_result_val is not None:
                try:
                    field_match_rate = float(field_result_val)
                except (TypeError, ValueError):
                    field_match_rate = 0.0
        except Exception:
            field_match_rate = 0.0

        step_overlap = 0.0
        try:
            step_result = await self.session.execute(
                select(func.avg(
                    func.cast(EvaluationResult.scores['objective']['steps_similarity'], Float)
                ))
                .where(
                    EvaluationResult.run_id == run_id,
                    EvaluationResult.scores.isnot(None),
                )
            )
            step_result_val = step_result.scalar()
            if step_result_val is not None:
                try:
                    step_overlap = float(step_result_val)
                except (TypeError, ValueError):
                    step_overlap = 0.0
        except Exception:
            step_overlap = 0.0

        return {
            "total": total,
            "completed": completed,
            "failed": failed,
            "pending": pending,
            "success_rate": success_rate,
            "avg_latency_ms": avg_latency_ms,
            "avg_tokens": avg_tokens,
            "field_match_rate": field_match_rate,
            "step_overlap": step_overlap,
        }


from sqlalchemy import Integer, Float


class RegistryService:
    """注册中心服务"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_datasets(self) -> List[Dataset]:
        """获取数据集列表"""
        result = await self.session.execute(
            select(Dataset).order_by(Dataset.created_at.desc())
        )
        return list(result.scalars().all())

    async def list_prompts(self) -> List[Prompt]:
        """获取提示词列表"""
        result = await self.session.execute(
            select(Prompt).order_by(Prompt.created_at.desc())
        )
        return list(result.scalars().all())

    def list_models(self) -> List[dict]:
        """获取支持的模型列表"""
        models = []
        for provider, model_list in SUPPORTED_MODELS.items():
            for model_name in model_list:
                supports_video = "vl" in model_name.lower() or "vision" in model_name.lower() or "gemini" in model_name.lower()
                supports_images = "vl" in model_name.lower() or "vision" in model_name.lower() or "glm" in model_name.lower() or "gemini" in model_name.lower()
                
                display_name = model_name.split("/")[-1] if "/" in model_name else model_name
                display_name = display_name.replace("-", " ").replace("_", " ").title()
                
                # 使用预定义的描述，或生成默认描述
                description = MODEL_DESCRIPTIONS.get(model_name, f"{display_name} via SiliconFlow")
                
                models.append({
                    "provider": provider,
                    "name": model_name,
                    "display_name": display_name,
                    "supports_video": supports_video,
                    "supports_images": supports_images,
                    "max_tokens": 8192,
                    "description": description,
                })
        return models
