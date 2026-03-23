"""
端到端烟雾测试

测试完整的评测流程：
1. 创建数据集、提示词
2. 创建 Run
3. 触发 Celery 任务（Mock）
4. 验证评分计算
5. 验证数据库持久化
"""

import pytest
import asyncio
import uuid
from unittest.mock import patch, AsyncMock, MagicMock
from datetime import datetime

from sqlalchemy import select

from app.db.models import Dataset, Sample, Prompt, Run, EvaluationResult, RunStatus, SampleStatus
from app.services.run_service import RunService
from app.services.evaluator.metrics import calculate_hard_metrics


@pytest.mark.e2e
class TestSmokeTest:
    """端到端烟雾测试"""
    
    async def test_create_run_flow(self, test_session, sample_dataset_data, sample_prompt_data):
        """测试创建 Run 流程"""
        dataset = Dataset(**sample_dataset_data)
        prompt = Prompt(**sample_prompt_data)
        test_session.add(dataset)
        test_session.add(prompt)
        await test_session.commit()
        
        run_service = RunService(test_session)
        
        model_config = {
            "provider": "gemini",
            "name": "gemini-2.0-flash-exp",
            "temperature": 0.7,
            "top_p": 0.95,
            "top_k": 64,
            "max_tokens": 4096,
        }
        
        with patch('app.worker.tasks.evaluate_run_task.delay') as mock_task:
            mock_task.return_value = MagicMock(id="test-task-id")
            
            run, task_id = await run_service.create_run(
                dataset_id=dataset.id,
                prompt_id=prompt.id,
                model_config=model_config,
            )
        
        assert run is not None
        assert run.status == RunStatus.PENDING.value
        assert task_id == "test-task-id"
    
    async def test_evaluation_result_flow(self, test_session, sample_dataset_data, sample_prompt_data, sample_gold_standard):
        """测试评测结果流程"""
        dataset = Dataset(**sample_dataset_data)
        prompt = Prompt(**sample_prompt_data)
        test_session.add(dataset)
        test_session.add(prompt)
        await test_session.commit()
        
        run = Run(
            run_id="test_run_e2e",
            dataset_id=dataset.id,
            prompt_id=prompt.id,
            model_config={"provider": "gemini", "name": "gemini-2.0-flash-exp"},
            status=RunStatus.RUNNING.value,
            progress_total=1,
        )
        test_session.add(run)
        
        sample = Sample(
            dataset_id=dataset.id,
            sample_id="bug_001",
            input_type="video",
            input_text="Login button not working",
            input_video_path="/app/datasets/v1/videos/bug_vid_001.mp4",
            gold_standard=sample_gold_standard,
            sample_index=0,
        )
        test_session.add(sample)
        await test_session.commit()
        
        predicted_output = {
            "title": "Login button not working",
            "steps": ["Open browser", "Navigate to login", "Click login button"],
            "expected": "User should be logged in",
            "actual": "Nothing happens when clicking login button",
            "severity": "high",
            "os": "Windows 11",
            "browser": "Chrome",
        }
        
        result = EvaluationResult(
            run_id=run.id,
            sample_id=sample.id,
            status=SampleStatus.COMPLETED.value,
            raw_output='{"raw": "output"}',
            parsed_output=predicted_output,
            latency_ms=1500,
            token_usage={"prompt_token_count": 100, "completion_token_count": 200, "total_token_count": 300},
        )
        test_session.add(result)
        await test_session.commit()
        
        hard_metrics = calculate_hard_metrics(predicted_output, sample_gold_standard)
        
        result.scores = {
            "hard_metrics": {
                "schema_valid": hard_metrics.schema_valid,
                "field_match_rate": hard_metrics.field_match_rate,
                "severity_mae": hard_metrics.severity_mae,
                "step_similarity": hard_metrics.step_similarity,
                "overall_score": hard_metrics.overall_score,
            },
            "final_score": hard_metrics.overall_score * 0.4,
        }
        result.overall_score = hard_metrics.overall_score * 0.4
        result.completed_at = datetime.utcnow()
        
        await test_session.commit()
        
        result_query = await test_session.execute(
            select(EvaluationResult).where(EvaluationResult.id == result.id)
        )
        saved_result = result_query.scalar_one_or_none()
        
        assert saved_result is not None
        assert saved_result.status == SampleStatus.COMPLETED.value
        assert saved_result.overall_score is not None
        assert saved_result.overall_score > 0
        assert saved_result.scores is not None
    
    async def test_run_status_transitions(self, test_session, sample_dataset_data, sample_prompt_data):
        """测试 Run 状态转换"""
        dataset = Dataset(**sample_dataset_data)
        prompt = Prompt(**sample_prompt_data)
        test_session.add(dataset)
        test_session.add(prompt)
        await test_session.commit()
        
        run = Run(
            run_id="test_status_transition",
            dataset_id=dataset.id,
            prompt_id=prompt.id,
            model_config={"provider": "gemini", "name": "gemini-2.0-flash-exp"},
            status=RunStatus.PENDING.value,
            progress_total=10,
        )
        test_session.add(run)
        await test_session.commit()
        
        run.status = RunStatus.RUNNING.value
        run.started_at = datetime.utcnow()
        await test_session.commit()
        
        assert run.status == RunStatus.RUNNING.value
        
        run.progress_completed = 10
        run.status = RunStatus.COMPLETED.value
        run.completed_at = datetime.utcnow()
        await test_session.commit()
        
        assert run.status == RunStatus.COMPLETED.value
        assert run.completed_at is not None


@pytest.mark.e2e
class TestEndToEndPipeline:
    """完整 Pipeline 测试"""
    
    async def test_full_evaluation_pipeline(self, test_session):
        """测试完整评测 Pipeline"""
        dataset = Dataset(
            name="e2e_test_dataset",
            version="1.0.0",
            description="E2E test dataset",
            storage_path="/app/datasets/v1",
            input_type="video",
            total_samples=1,
        )
        test_session.add(dataset)
        
        prompt = Prompt(
            name="e2e_test_prompt",
            version="1.0.0",
            content="Generate bug ticket for: {bug_description}",
            input_type="video",
        )
        test_session.add(prompt)
        await test_session.commit()
        
        gold_standard = {
            "title": "Login button not working",
            "steps": ["Open browser", "Navigate to login", "Click login"],
            "expected": "User logged in",
            "actual": "Nothing happens",
            "severity": "high",
            "os": "Windows 11",
            "browser": "Chrome",
        }
        
        sample = Sample(
            dataset_id=dataset.id,
            sample_id="bug_001",
            input_type="video",
            input_text="Login button not working",
            input_video_path="/app/datasets/v1/videos/bug_vid_001.mp4",
            gold_standard=gold_standard,
            sample_index=0,
        )
        test_session.add(sample)
        
        run = Run(
            run_id="e2e_test_run",
            dataset_id=dataset.id,
            prompt_id=prompt.id,
            model_config={
                "provider": "gemini",
                "name": "gemini-2.0-flash-exp",
                "temperature": 0.7,
                "max_tokens": 4096,
            },
            status=RunStatus.PENDING.value,
            progress_total=1,
        )
        test_session.add(run)
        await test_session.commit()
        
        predicted = {
            "title": "Login button not working",
            "steps": ["Open browser", "Navigate to login", "Click login button"],
            "expected": "User logged in",
            "actual": "Nothing happens",
            "severity": "high",
            "os": "Windows 11",
            "browser": "Chrome",
        }
        
        hard_metrics = calculate_hard_metrics(predicted, gold_standard)
        
        eval_result = EvaluationResult(
            run_id=run.id,
            sample_id=sample.id,
            status=SampleStatus.COMPLETED.value,
            parsed_output=predicted,
            scores={
                "hard_metrics": {
                    "schema_valid": hard_metrics.schema_valid,
                    "field_match_rate": hard_metrics.field_match_rate,
                    "severity_mae": hard_metrics.severity_mae,
                    "step_similarity": hard_metrics.step_similarity,
                    "overall_score": hard_metrics.overall_score,
                },
                "final_score": hard_metrics.overall_score * 0.4,
            },
            overall_score=hard_metrics.overall_score * 0.4,
            latency_ms=1000,
            completed_at=datetime.utcnow(),
        )
        test_session.add(eval_result)
        
        run.progress_completed = 1
        run.status = RunStatus.COMPLETED.value
        run.completed_at = datetime.utcnow()
        run.metrics_summary = {
            "avg_hard_score": hard_metrics.overall_score,
            "avg_final_score": hard_metrics.overall_score * 0.4,
        }
        
        await test_session.commit()
        
        run_query = await test_session.execute(
            select(Run).where(Run.id == run.id)
        )
        saved_run = run_query.scalar_one_or_none()
        
        assert saved_run.status == RunStatus.COMPLETED.value
        assert saved_run.progress_completed == 1
        assert saved_run.metrics_summary is not None
        
        result_query = await test_session.execute(
            select(EvaluationResult).where(EvaluationResult.run_id == run.id)
        )
        results = result_query.scalars().all()
        
        assert len(results) == 1
        assert results[0].overall_score is not None
        assert results[0].overall_score > 0
