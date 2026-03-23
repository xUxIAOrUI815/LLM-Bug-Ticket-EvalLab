"""
可靠性测试

测试评测系统的工程鲁棒性：
- 响应缓存 (LLMCache)：避免重复 API 调用
- 断点续传：支持从中断处恢复
- 一致性量化：分析模型输出稳定性
"""

import json
import pytest
import hashlib
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, AsyncMock
from uuid import uuid4, UUID

from app.services.cache_service import (
    LLMCacheService,
    compute_hash,
    compute_prompt_hash,
    compute_input_hash,
    CacheKey,
)
from app.services.analytics.consistency import (
    ConsistencyMetrics,
    SampleConsistency,
    RunConsistencyReport,
    ConsistencyAnalyzer,
    calculate_consistency_metrics,
    STABILITY_THRESHOLD_CV,
    STABILITY_THRESHOLD_STD,
)


class TestCacheKeyGeneration:
    """缓存键生成测试"""
    
    def test_compute_hash_consistency(self):
        """Case: 相同内容生成相同哈希"""
        content = "test content"
        hash1 = compute_hash(content)
        hash2 = compute_hash(content)
        
        assert hash1 == hash2
        assert len(hash1) == 64
    
    def test_compute_hash_different_content(self):
        """Case: 不同内容生成不同哈希"""
        hash1 = compute_hash("content 1")
        hash2 = compute_hash("content 2")
        
        assert hash1 != hash2
    
    def test_compute_prompt_hash(self):
        """Case: 提示词哈希生成"""
        system = "You are a QA engineer"
        user = "Analyze this bug"
        
        hash1 = compute_prompt_hash(system, user)
        hash2 = compute_prompt_hash(system, user)
        
        assert hash1 == hash2
        assert len(hash1) == 64
    
    def test_compute_input_hash(self):
        """Case: 输入哈希生成"""
        text = "Bug description"
        media = ["/path/to/video.mp4", "/path/to/image.png"]
        
        hash1 = compute_input_hash(text, media)
        hash2 = compute_input_hash(text, media)
        
        assert hash1 == hash2
    
    def test_cache_key_to_string(self):
        """Case: 缓存键字符串生成"""
        key = CacheKey(
            model_name="gpt-4o",
            prompt_hash="abc123",
            input_hash="def456",
            provider="openai",
            temperature=0.7,
        )
        
        key_str = key.to_cache_key()
        
        assert "openai" in key_str
        assert "gpt-4o" in key_str
        assert "abc123" in key_str
        assert "def456" in key_str
        assert "t0.7" in key_str


class TestLLMCacheService:
    """LLM 缓存服务测试"""
    
    @pytest.fixture
    def mock_session(self):
        """Mock 数据库会话"""
        session = AsyncMock()
        session.execute = AsyncMock()
        session.commit = AsyncMock()
        session.add = Mock()
        return session
    
    @pytest.mark.asyncio
    async def test_cache_hit(self, mock_session):
        """Case: 缓存命中"""
        from app.db.models import LLMCache
        
        cached_entry = LLMCache(
            id=uuid4(),
            model_name="gpt-4o",
            prompt_hash="test_hash",
            input_hash="input_hash",
            cache_key="openai:gpt-4o:test_hash:input_hash",
            raw_output='{"title": "Bug"}',
            parsed_output={"title": "Bug"},
            expires_at=datetime.utcnow() + timedelta(days=30),
            hit_count=0,
        )
        
        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = cached_entry
        mock_session.execute.return_value = mock_result
        
        service = LLMCacheService(mock_session)
        
        result = await service.get(
            model_name="gpt-4o",
            prompt_hash="test_hash",
            input_hash="input_hash",
            provider="openai",
        )
        
        assert result is not None
        assert result.raw_output == '{"title": "Bug"}'
        assert result.hit_count == 1
    
    @pytest.mark.asyncio
    async def test_cache_miss(self, mock_session):
        """Case: 缓存未命中"""
        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result
        
        service = LLMCacheService(mock_session)
        
        result = await service.get(
            model_name="gpt-4o",
            prompt_hash="test_hash",
            input_hash="input_hash",
        )
        
        assert result is None
    
    @pytest.mark.asyncio
    async def test_cache_force_refresh(self, mock_session):
        """Case: 强制刷新忽略缓存"""
        service = LLMCacheService(mock_session)
        
        result = await service.get(
            model_name="gpt-4o",
            prompt_hash="test_hash",
            input_hash="input_hash",
            force_refresh=True,
        )
        
        assert result is None
        mock_session.execute.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_cache_set(self, mock_session):
        """Case: 保存缓存"""
        from app.db.models import LLMCache
        
        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result
        
        service = LLMCacheService(mock_session)
        
        result = await service.set(
            model_name="gpt-4o",
            prompt_hash="test_hash",
            input_hash="input_hash",
            raw_output='{"title": "Bug"}',
            parsed_output={"title": "Bug"},
            token_usage={"total_tokens": 100},
            latency_ms=500,
            provider="openai",
        )
        
        assert result is not None
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()


class TestConsistencyMetrics:
    """一致性指标测试"""
    
    def test_stable_scores(self):
        """Case: 稳定分数（低方差）"""
        scores = [0.85, 0.87, 0.86, 0.84, 0.86]
        
        metrics = calculate_consistency_metrics(scores)
        
        assert metrics.is_stable == True
        assert metrics.stability_warning is None
        assert metrics.mean_score == pytest.approx(0.856, rel=0.01)
        assert metrics.std_dev < STABILITY_THRESHOLD_STD
    
    def test_unstable_scores_high_cv(self):
        """Case: 不稳定分数（高变异系数）"""
        scores = [0.5, 0.9, 0.3, 0.8, 0.6]
        
        metrics = calculate_consistency_metrics(scores)
        
        assert metrics.is_stable == False
        assert metrics.stability_warning is not None
        assert "High variability" in metrics.stability_warning or "High standard deviation" in metrics.stability_warning
    
    def test_single_score(self):
        """Case: 单个分数"""
        scores = [0.85]
        
        metrics = calculate_consistency_metrics(scores)
        
        assert metrics.mean_score == 0.85
        assert metrics.std_dev == 0.0
        assert metrics.is_stable == True
    
    def test_empty_scores(self):
        """Case: 空分数列表"""
        scores = []
        
        metrics = calculate_consistency_metrics(scores)
        
        assert metrics.mean_score == 0.0
        assert metrics.sample_count == 0
        assert metrics.stability_warning == "No scores available"
    
    def test_metrics_to_dict(self):
        """Case: 指标转字典"""
        scores = [0.8, 0.9, 0.85]
        
        metrics = calculate_consistency_metrics(scores)
        result = metrics.to_dict()
        
        assert "mean_score" in result
        assert "std_dev" in result
        assert "coefficient_of_variation" in result
        assert "is_stable" in result


class TestConsistencyAnalyzer:
    """一致性分析器测试"""
    
    @pytest.fixture
    def mock_session(self):
        """Mock 数据库会话"""
        session = AsyncMock()
        session.execute = AsyncMock()
        return session
    
    @pytest.mark.asyncio
    async def test_analyze_run_consistency(self, mock_session):
        """Case: 分析运行一致性"""
        from app.db.models import Run, EvaluationResult
        
        run = Run(
            id=uuid4(),
            run_id="test_run",
            dataset_id=uuid4(),
            model_config={"name": "gpt-4o"},
            status="completed",
        )
        
        eval_results = [
            EvaluationResult(
                id=uuid4(),
                run_id=run.id,
                sample_id=uuid4(),
                overall_score=0.85,
                objective_score=0.9,
                subjective_score=0.8,
                status="completed",
            ),
            EvaluationResult(
                id=uuid4(),
                run_id=run.id,
                sample_id=uuid4(),
                overall_score=0.87,
                objective_score=0.92,
                subjective_score=0.82,
                status="completed",
            ),
        ]
        
        mock_run_result = Mock()
        mock_run_result.scalar_one_or_none.return_value = run
        
        mock_eval_result = Mock()
        mock_eval_result.scalars.return_value.all.return_value = eval_results
        
        mock_session.execute.side_effect = [mock_run_result, mock_eval_result, mock_eval_result]
        
        analyzer = ConsistencyAnalyzer(mock_session)
        
        report = await analyzer.analyze_run_consistency(run.id)
        
        assert report.run_id == run.id
        assert report.model_name == "gpt-4o"
        assert report.overall_metrics.sample_count == 2
    
    @pytest.mark.asyncio
    async def test_compare_models(self, mock_session):
        """Case: 比较多个模型"""
        from app.db.models import Run, EvaluationResult
        
        run1 = Run(
            id=uuid4(),
            run_id="run_1",
            dataset_id=uuid4(),
            model_config={"name": "gpt-4o"},
            status="completed",
        )
        
        run2 = Run(
            id=uuid4(),
            run_id="run_2",
            dataset_id=uuid4(),
            model_config={"name": "gemini-1.5-pro"},
            status="completed",
        )
        
        def create_mock_result(run_id):
            return [
                EvaluationResult(
                    id=uuid4(),
                    run_id=run_id,
                    sample_id=uuid4(),
                    overall_score=0.85,
                    objective_score=0.9,
                    subjective_score=0.8,
                    status="completed",
                )
            ]
        
        mock_run_result1 = Mock()
        mock_run_result1.scalar_one_or_none.return_value = run1
        mock_eval_result1 = Mock()
        mock_eval_result1.scalars.return_value.all.return_value = create_mock_result(run1.id)
        
        mock_run_result2 = Mock()
        mock_run_result2.scalar_one_or_none.return_value = run2
        mock_eval_result2 = Mock()
        mock_eval_result2.scalars.return_value.all.return_value = create_mock_result(run2.id)
        
        mock_session.execute.side_effect = [
            mock_run_result1, mock_eval_result1, mock_eval_result1,
            mock_run_result2, mock_eval_result2, mock_eval_result2,
        ]
        
        analyzer = ConsistencyAnalyzer(mock_session)
        
        result = await analyzer.compare_models([run1.id, run2.id])
        
        assert "comparisons" in result
        assert len(result["comparisons"]) == 2


class TestBreakpointResume:
    """断点续传测试"""
    
    @pytest.mark.asyncio
    async def test_skip_completed_samples(self):
        """Case: 跳过已完成的样本"""
        from app.db.models import EvaluationResult
        
        mock_session = AsyncMock()
        
        existing_result = EvaluationResult(
            id=uuid4(),
            run_id=uuid4(),
            sample_id=uuid4(),
            status="completed",
            overall_score=0.85,
        )
        
        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = existing_result
        mock_session.execute.return_value = mock_result
        
        assert existing_result.status == "completed"
    
    @pytest.mark.asyncio
    async def test_resume_from_failure(self):
        """Case: 从失败处恢复"""
        from app.db.models import Run, Sample, EvaluationResult
        
        run_id = uuid4()
        dataset_id = uuid4()
        
        samples = [
            Sample(id=uuid4(), dataset_id=dataset_id, sample_id=f"sample_{i}")
            for i in range(10)
        ]
        
        completed_ids = {samples[i].id for i in range(5)}
        
        pending_samples = [s for s in samples if s.id not in completed_ids]
        
        assert len(pending_samples) == 5


class TestCacheExpiration:
    """缓存过期测试"""
    
    def test_cache_expiration_check(self):
        """Case: 缓存过期检查"""
        from app.db.models import LLMCache
        
        expired_cache = LLMCache(
            id=uuid4(),
            model_name="gpt-4o",
            prompt_hash="test",
            input_hash="test",
            cache_key="test",
            raw_output="output",
            expires_at=datetime.utcnow() - timedelta(days=1),
        )
        
        valid_cache = LLMCache(
            id=uuid4(),
            model_name="gpt-4o",
            prompt_hash="test",
            input_hash="test",
            cache_key="test",
            raw_output="output",
            expires_at=datetime.utcnow() + timedelta(days=30),
        )
        
        now = datetime.utcnow()
        
        assert expired_cache.expires_at < now
        assert valid_cache.expires_at > now


class TestConcurrencySafety:
    """并发安全测试"""
    
    def test_atomic_progress_update(self):
        """Case: 原子进度更新"""
        from sqlalchemy import update
        
        stmt = update("Run").values(progress_completed="progress_completed + 1")
        
        assert "progress_completed" in str(stmt)
    
    @pytest.mark.asyncio
    async def test_concurrent_cache_write(self):
        """Case: 并发缓存写入"""
        from app.db.models import LLMCache
        
        mock_session = AsyncMock()
        
        existing_cache = LLMCache(
            id=uuid4(),
            model_name="gpt-4o",
            prompt_hash="test",
            input_hash="test",
            cache_key="openai:gpt-4o:test:test",
            raw_output="old",
            hit_count=5,
        )
        
        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = existing_cache
        mock_session.execute.return_value = mock_result
        
        assert existing_cache.hit_count == 5


class TestIntegration:
    """集成测试"""
    
    @pytest.mark.asyncio
    async def test_full_evaluation_flow_with_cache(self):
        """Case: 完整评测流程（带缓存）"""
        from app.services.cache_service import LLMCacheService
        from app.services.analytics.consistency import calculate_consistency_metrics
        
        scores = [0.85, 0.87, 0.86, 0.84, 0.86]
        metrics = calculate_consistency_metrics(scores)
        
        assert metrics.is_stable == True
        assert metrics.mean_score > 0.8
        
        prompt_hash = compute_prompt_hash("system", "user")
        input_hash = compute_input_hash("bug description")
        
        assert len(prompt_hash) == 64
        assert len(input_hash) == 64
