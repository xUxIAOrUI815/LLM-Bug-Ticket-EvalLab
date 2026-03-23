import logging
import os
import time
from datetime import datetime
from typing import Optional
from uuid import UUID

from celery import Task
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app.db.models import (
    Dataset,
    EvaluationResult,
    Prompt,
    Run,
    Sample,
    SampleStatus,
)
from app.db.session import AsyncSessionLocal
from app.services.cache_service import LLMCacheService, compute_prompt_hash, compute_input_hash
from app.services.prompt_engine import PromptEngine
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


def create_task_logger(task_name: str, task_id: str):
    """创建任务专属日志记录器"""
    return logging.getLogger(f"task.{task_name}.{task_id}")


@celery_app.task(
    bind=True,
    name="app.worker.tasks.evaluate_run_task",
    max_retries=3,
    default_retry_delay=60,
)
def evaluate_run_task(self, run_id: str) -> dict:
    """
    评估运行任务（主入口）
    
    支持断点续传：
    - 检查已完成的样本，跳过处理
    - 仅处理未完成或失败的样本
    
    Args:
        run_id: 运行 ID
        
    Returns:
        dict: 执行结果摘要
    """
    task_logger = create_task_logger("evaluate_run", self.request.id)
    task_logger.info(f"Starting evaluate_run_task for run_id={run_id}")
    
    import asyncio
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(_evaluate_run_async(run_id, task_logger))
    finally:
        loop.close()


async def _evaluate_run_async(run_id: str, task_logger) -> dict:
    """
    异步执行评估任务
    """
    from sqlalchemy import func as sql_func
    from sqlalchemy import select
    
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Run).where(Run.id == run_id)
        )
        run = result.scalar_one_or_none()
        
        if not run:
            raise ValueError(f"Run {run_id} not found")
        
        result = await session.execute(
            select(Sample).where(Sample.dataset_id == run.dataset_id)
        )
        samples = result.scalars().all()
        
        task_logger.info(f"Found {len(samples)} samples in dataset")
        
        result = await session.execute(
            select(EvaluationResult.sample_id).where(
                EvaluationResult.run_id == run_id,
                EvaluationResult.status == SampleStatus.COMPLETED.value,
            )
        )
        completed_sample_ids = {row[0] for row in result.fetchall()}
        
        run.progress_total = len(samples)
        run.status = "running"
        await session.commit()
        
        task_logger.info(f"Already completed: {len(completed_sample_ids)} samples")
        
        samples_to_process = [
            s for s in samples if s.id not in completed_sample_ids
        ]
        
        task_logger.info(f"Need to process: {len(samples_to_process)} samples")
        
        from app.services.adapters import create_adapter
        from app.services.adapters.base_adapter import Provider
        
        model_config = run.model_config or {}
        provider_str = model_config.get("provider", "siliconflow")
        provider = Provider(provider_str) if isinstance(provider_str, str) else provider_str
        model_name = model_config.get("name", "Qwen/Qwen2.5-7B-Instruct")
        
        api_key = model_config.get("api_key") or os.getenv("SILICON_API_KEY") or os.getenv("OPENAI_API_KEY")
        
        # SiliconFlow 需要特殊的 base_url
        if provider_str == "siliconflow" or provider == Provider.SILICONFLOW:
            base_url = model_config.get("base_url") or os.getenv("SILICON_BASE_URL") or "https://api.siliconflow.cn/v1"
        else:
            base_url = model_config.get("base_url") or os.getenv("OPENAI_BASE_URL")
        
        task_logger.info(f"Creating adapter: provider={provider}, model={model_name}, base_url={base_url}")
        
        adapter = create_adapter(
            provider=provider,
            model_name=model_name,
            api_key=api_key,
            base_url=base_url,
        )
        
        prompt_engine = PromptEngine()
        
        system_prompt = run.system_prompt or ""
        user_prompt_template = run.user_prompt_template or ""
        
        results = []
        for sample in samples_to_process:
            result = await _process_single_sample(
                run=run,
                sample=sample,
                adapter=adapter,
                cache_service=None,
                prompt_engine=prompt_engine,
                system_prompt=system_prompt,
                user_prompt_template=user_prompt_template,
                task_logger=task_logger,
            )
            results.append(result)
        
        result = await session.execute(
            select(sql_func.count(EvaluationResult.id)).where(
                EvaluationResult.run_id == run_id,
                EvaluationResult.status == SampleStatus.COMPLETED.value,
            )
        )
        success_count = result.scalar() or 0
        
        result = await session.execute(
            select(sql_func.count(EvaluationResult.id)).where(
                EvaluationResult.run_id == run_id,
                EvaluationResult.status == SampleStatus.FAILED.value,
            )
        )
        failed_count = result.scalar() or 0
        
        if failed_count > 0:
            run.status = "completed"
        else:
            run.status = "completed"
        run.completed_at = datetime.utcnow()
        await session.commit()
        
        return {
            "run_id": run_id,
            "total_samples": len(samples),
            "processed_now": len(results),
            "success_count": success_count,
            "failed_count": failed_count,
            "status": "completed",
        }


async def _process_single_sample(
    run: Run,
    sample: Sample,
    adapter,
    cache_service,
    prompt_engine,
    system_prompt: str,
    user_prompt_template: str,
    task_logger,
) -> dict:
    """
    处理单个样本
    """
    from sqlalchemy import select
    from app.services.evaluator import run_evaluation
    from app.services.adapters import MediaInput

    sample_start_time = time.time()
    from_cache = False
    latency_ms = 0
    token_usage = {}

    async with AsyncSessionLocal() as sample_session:
        cache_service = LLMCacheService(sample_session)

        try:
            result = await sample_session.execute(
                select(EvaluationResult).where(
                    EvaluationResult.run_id == run.id,
                    EvaluationResult.sample_id == sample.id,
                    EvaluationResult.status == SampleStatus.COMPLETED.value,
                )
            )
            existing = result.scalar_one_or_none()

            if existing:
                task_logger.info(f"Sample {sample.sample_id} already completed, skipping")
                return {
                    "sample_id": str(sample.id),
                    "success": True,
                    "cached": True,
                    "skipped": True,
                }
        except Exception as e:
            task_logger.error(f"Error checking existing result: {str(e)}")

        try:
            prepared_prompt = prompt_engine.prepare_prompt(
                sample=sample,
                system_prompt=system_prompt,
                user_prompt_template=user_prompt_template,
            )

            prompt_hash = compute_prompt_hash(
                system_prompt=prepared_prompt.system_prompt,
                user_prompt=prepared_prompt.user_prompt,
            )

            media_paths = []
            if sample.video_path:
                media_paths.append(sample.video_path)
            if sample.image_path:
                media_paths.append(sample.image_path)

            input_hash = compute_input_hash(
                input_text=sample.input_text or "",
                media_paths=media_paths,
            )

            model_config = run.model_config or {}
            model_name = model_config.get("name", "gpt-4o")
            provider = model_config.get("provider", "openai")
            force_refresh = model_config.get("force_refresh", False)

            cached = await cache_service.get(
                model_name=model_name,
                prompt_hash=prompt_hash,
                input_hash=input_hash,
                provider=provider,
                force_refresh=force_refresh,
            )
            
            if cached:
                raw_output = cached.raw_output
                parsed_output = cached.parsed_output
                token_usage = cached.token_usage
                latency_ms = cached.latency_ms
                from_cache = True
                task_logger.info(f"Cache hit for sample {sample.sample_id}")
            else:
                media = None
                if sample.video_path or sample.image_path:
                    media = MediaInput(
                        video_path=sample.video_path,
                        image_paths=[sample.image_path] if sample.image_path else None,
                        text=sample.input_text,
                    )
                
                response = await adapter.generate(
                    prompt=prepared_prompt.user_prompt,
                    media=media,
                    system_prompt=prepared_prompt.system_prompt,
                    temperature=model_config.get("temperature", 0.7),
                    max_tokens=model_config.get("max_tokens", 4096),
                )
                
                if not response.success:
                    raise Exception(response.error or "Model generation failed")
                
                raw_output = response.raw_output
                parsed_output = response.parsed_output
                token_usage = response.token_usage
                latency_ms = int(response.latency_ms)
                from_cache = False
                
                await cache_service.set(
                    model_name=model_name,
                    prompt_hash=prompt_hash,
                    input_hash=input_hash,
                    raw_output=raw_output,
                    parsed_output=parsed_output,
                    token_usage=token_usage,
                    latency_ms=latency_ms,
                    provider=provider,
                    temperature=model_config.get("temperature"),
                )
                
                task_logger.info(f"API call for sample {sample.sample_id}, tokens: {token_usage}")
            
            gold_standard = sample.gold_standard or {}
            
            eval_result = await run_evaluation(
                sample_id=str(sample.id),
                raw_output=raw_output,
                parsed_output=parsed_output,
                gold_standard=gold_standard,
                input_text=sample.input_text or "",
                enable_judge=True,
            )
            
            eval_record = EvaluationResult(
                run_id=run.id,
                sample_id=sample.id,
                status=SampleStatus.COMPLETED.value,
                raw_output=raw_output,
                parsed_output=parsed_output,
                is_judged=eval_result.is_judged,
                score_breakdown=eval_result.score_breakdown,
                scores=eval_result.score_breakdown,
                overall_score=eval_result.overall_score,
                objective_score=eval_result.objective_score,
                subjective_score=eval_result.subjective_score,
                latency_ms=latency_ms,
                token_usage=token_usage,
                judge_error=eval_result.judge_error,
                completed_at=datetime.utcnow(),
            )
            
            sample_session.add(eval_record)
            
            await sample_session.execute(
                update(Run)
                .where(Run.id == run.id)
                .values(progress_completed=Run.progress_completed + 1)
            )
            
            await sample_session.commit()
            
            elapsed = time.time() - sample_start_time
            task_logger.info(f"Sample {sample.sample_id} completed in {elapsed:.2f}s, from_cache={from_cache}")
            
            return {
                "sample_id": str(sample.id),
                "success": True,
                "cached": from_cache,
                "skipped": False,
                "latency_ms": latency_ms,
                "tokens": token_usage.get("total_token_count") if token_usage else 0,
            }
            
        except Exception as e:
            task_logger.error(f"Error processing sample {sample.sample_id}: {str(e)}")
            
            try:
                error_record = EvaluationResult(
                    run_id=run.id,
                    sample_id=sample.id,
                    status=SampleStatus.FAILED.value,
                    error_message=str(e),
                    completed_at=datetime.utcnow(),
                )
                
                sample_session.add(error_record)
                await sample_session.commit()
            except Exception as commit_error:
                task_logger.error(f"Failed to save error record: {commit_error}")
            
            return {
                "sample_id": str(sample.id),
                "success": False,
                "error": str(e),
            }


@celery_app.task(
    bind=True,
    name="app.worker.tasks.cleanup_expired_cache",
)
def cleanup_expired_cache_task(self) -> dict:
    """
    清理过期缓存任务
    """
    task_logger = create_task_logger("cleanup_cache", self.request.id)
    task_logger.info("Starting cleanup_expired_cache_task")
    
    import asyncio
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(_cleanup_cache_async(task_logger))
    finally:
        loop.close()


async def _cleanup_cache_async(task_logger) -> dict:
    """异步清理缓存"""
    async with AsyncSessionLocal() as session:
        cache_service = LLMCacheService(session)
        deleted_count = await cache_service.cleanup_expired()
        task_logger.info(f"Deleted {deleted_count} expired cache entries")
        
        return {
            "deleted_count": deleted_count,
            "status": "completed",
        }
