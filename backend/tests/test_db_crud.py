"""
数据库 CRUD 测试

测试 Dataset, Sample, Prompt, Run, EvaluationResult 等表的创建、读取、更新、删除操作。
"""

import pytest
import uuid
from datetime import datetime
from sqlalchemy import select

from app.db.models import Dataset, Sample, Prompt, Run, EvaluationResult, RunStatus, SampleStatus


@pytest.mark.unit
class TestDatasetCRUD:
    """Dataset 表 CRUD 测试"""
    
    async def test_create_dataset(self, test_session, sample_dataset_data):
        """测试创建数据集"""
        dataset = Dataset(**sample_dataset_data)
        test_session.add(dataset)
        await test_session.commit()
        await test_session.refresh(dataset)
        
        assert dataset.id is not None
        assert dataset.name == sample_dataset_data["name"]
        assert dataset.version == sample_dataset_data["version"]
        assert dataset.total_samples == sample_dataset_data["total_samples"]
    
    async def test_read_dataset(self, test_session, sample_dataset_data):
        """测试读取数据集"""
        dataset = Dataset(**sample_dataset_data)
        test_session.add(dataset)
        await test_session.commit()
        
        result = await test_session.execute(
            select(Dataset).where(Dataset.id == dataset.id)
        )
        found = result.scalar_one_or_none()
        
        assert found is not None
        assert found.name == sample_dataset_data["name"]
    
    async def test_update_dataset(self, test_session, sample_dataset_data):
        """测试更新数据集"""
        dataset = Dataset(**sample_dataset_data)
        test_session.add(dataset)
        await test_session.commit()
        
        dataset.description = "Updated description"
        dataset.total_samples = 20
        await test_session.commit()
        await test_session.refresh(dataset)
        
        assert dataset.description == "Updated description"
        assert dataset.total_samples == 20
    
    async def test_delete_dataset(self, test_session, sample_dataset_data):
        """测试删除数据集"""
        dataset = Dataset(**sample_dataset_data)
        test_session.add(dataset)
        await test_session.commit()
        
        await test_session.delete(dataset)
        await test_session.commit()
        
        result = await test_session.execute(
            select(Dataset).where(Dataset.id == dataset.id)
        )
        found = result.scalar_one_or_none()
        
        assert found is None


@pytest.mark.unit
class TestSampleCRUD:
    """Sample 表 CRUD 测试"""
    
    async def test_create_sample(self, test_session, sample_dataset_data, sample_gold_standard):
        """测试创建样本"""
        dataset = Dataset(**sample_dataset_data)
        test_session.add(dataset)
        await test_session.commit()
        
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
        await test_session.refresh(sample)
        
        assert sample.id is not None
        assert sample.sample_id == "bug_001"
        assert sample.gold_standard == sample_gold_standard
    
    async def test_sample_dataset_relation(self, test_session, sample_dataset_data):
        """测试样本与数据集的关联"""
        dataset = Dataset(**sample_dataset_data)
        test_session.add(dataset)
        await test_session.commit()
        
        sample = Sample(
            dataset_id=dataset.id,
            sample_id="bug_001",
            input_type="video",
            sample_index=0,
        )
        test_session.add(sample)
        await test_session.commit()
        
        result = await test_session.execute(
            select(Sample).where(Sample.id == sample.id)
        )
        found = result.scalar_one_or_none()
        
        assert found.dataset_id == dataset.id


@pytest.mark.unit
class TestPromptCRUD:
    """Prompt 表 CRUD 测试"""
    
    async def test_create_prompt(self, test_session, sample_prompt_data):
        """测试创建提示词"""
        prompt = Prompt(**sample_prompt_data)
        test_session.add(prompt)
        await test_session.commit()
        await test_session.refresh(prompt)
        
        assert prompt.id is not None
        assert prompt.name == sample_prompt_data["name"]
        assert prompt.content == sample_prompt_data["content"]


@pytest.mark.unit
class TestRunCRUD:
    """Run 表 CRUD 测试"""
    
    async def test_create_run(self, test_session, sample_dataset_data, sample_prompt_data):
        """测试创建运行"""
        dataset = Dataset(**sample_dataset_data)
        prompt = Prompt(**sample_prompt_data)
        test_session.add(dataset)
        test_session.add(prompt)
        await test_session.commit()
        
        run = Run(
            run_id="test_run_001",
            dataset_id=dataset.id,
            prompt_id=prompt.id,
            model_config={
                "provider": "gemini",
                "name": "gemini-2.0-flash-exp",
                "temperature": 0.7,
                "max_tokens": 4096,
            },
            status=RunStatus.PENDING.value,
            progress_completed=0,
            progress_total=10,
        )
        test_session.add(run)
        await test_session.commit()
        await test_session.refresh(run)
        
        assert run.id is not None
        assert run.run_id == "test_run_001"
        assert run.status == RunStatus.PENDING.value
    
    async def test_run_status_update(self, test_session, sample_dataset_data, sample_prompt_data):
        """测试运行状态更新"""
        dataset = Dataset(**sample_dataset_data)
        prompt = Prompt(**sample_prompt_data)
        test_session.add(dataset)
        test_session.add(prompt)
        await test_session.commit()
        
        run = Run(
            run_id="test_run_002",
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
        assert run.started_at is not None


@pytest.mark.unit
class TestEvaluationResultCRUD:
    """EvaluationResult 表 CRUD 测试"""
    
    async def test_create_evaluation_result(self, test_session, sample_dataset_data, sample_prompt_data):
        """测试创建评测结果"""
        dataset = Dataset(**sample_dataset_data)
        prompt = Prompt(**sample_prompt_data)
        test_session.add(dataset)
        test_session.add(prompt)
        await test_session.commit()
        
        run = Run(
            run_id="test_run_003",
            dataset_id=dataset.id,
            prompt_id=prompt.id,
            model_config={"provider": "gemini", "name": "gemini-2.0-flash-exp"},
            status=RunStatus.PENDING.value,
            progress_total=10,
        )
        test_session.add(run)
        
        sample = Sample(
            dataset_id=dataset.id,
            sample_id="bug_001",
            input_type="video",
            sample_index=0,
        )
        test_session.add(sample)
        await test_session.commit()
        
        result = EvaluationResult(
            run_id=run.id,
            sample_id=sample.id,
            status=SampleStatus.COMPLETED.value,
            parsed_output={"title": "Test bug", "severity": "high"},
            overall_score=0.85,
        )
        test_session.add(result)
        await test_session.commit()
        await test_session.refresh(result)
        
        assert result.id is not None
        assert result.overall_score == 0.85
        assert result.status == SampleStatus.COMPLETED.value
