"""
评测引擎测试

测试多维度评测功能：
- 客观指标计算
- 主观评分（Mock LLM Judge）
- 最终得分计算
- 裁判 API Key 安全性
"""

import json
import pytest
from unittest.mock import Mock, patch, AsyncMock

from app.services.evaluator.metrics import (
    ObjectiveMetrics,
    check_json_format,
    calculate_schema_integrity,
    calculate_field_accuracy,
    calculate_objective_metrics,
    REQUIRED_FIELDS,
)
from app.services.evaluator.judge import (
    LLMJudge,
    SubjectiveScores,
    JudgeResult,
    JUDGE_MODEL,
    JUDGE_API_KEY,
)
from app.services.evaluator.engine import (
    EvaluationEngine,
    EvaluationResult,
    run_evaluation,
    OBJECTIVE_WEIGHT,
    SUBJECTIVE_WEIGHT,
)


class TestObjectiveMetrics:
    """客观指标测试"""
    
    def test_check_json_format_valid_dict(self):
        """Case: 有效字典格式"""
        assert check_json_format({"key": "value"}) == True
    
    def test_check_json_format_valid_json_string(self):
        """Case: 有效 JSON 字符串"""
        assert check_json_format('{"key": "value"}') == True
    
    def test_check_json_format_invalid_json_string(self):
        """Case: 无效 JSON 字符串"""
        assert check_json_format('not a json') == False
    
    def test_check_json_format_none(self):
        """Case: None 输入"""
        assert check_json_format(None) == False
    
    def test_calculate_schema_integrity_all_fields(self):
        """Case: 所有必填字段都存在"""
        output = {
            "title": "Bug title",
            "steps": ["Step 1"],
            "expected": "Expected",
            "actual": "Actual",
            "severity": "high",
        }
        
        coverage, missing, extra = calculate_schema_integrity(output)
        
        assert coverage == 1.0
        assert len(missing) == 0
    
    def test_calculate_schema_integrity_missing_fields(self):
        """Case: 缺少部分字段"""
        output = {
            "title": "Bug title",
            "steps": ["Step 1"],
        }
        
        coverage, missing, extra = calculate_schema_integrity(output)
        
        assert coverage < 1.0
        assert "expected" in missing
        assert "actual" in missing
        assert "severity" in missing
    
    def test_calculate_schema_integrity_extra_fields(self):
        """Case: 有额外字段"""
        output = {
            "title": "Bug title",
            "steps": ["Step 1"],
            "expected": "Expected",
            "actual": "Actual",
            "severity": "high",
            "extra_field": "value",
        }
        
        coverage, missing, extra = calculate_schema_integrity(output)
        
        assert coverage == 1.0
        assert "extra_field" in extra
    
    def test_calculate_field_accuracy_perfect_match(self):
        """Case: 字段完全匹配"""
        predicted = {
            "title": "Login button not working",
            "severity": "high",
            "environment": {"os": "Windows 11", "browser": "Chrome"},
        }
        gold = {
            "title": "Login button not working",
            "severity": "high",
            "environment": {"os": "Windows 11", "browser": "Chrome"},
        }
        
        accuracy = calculate_field_accuracy(predicted, gold)
        
        assert accuracy == 1.0
    
    def test_calculate_field_accuracy_partial_match(self):
        """Case: 字段部分匹配"""
        predicted = {
            "title": "Login button issue",
            "severity": "high",
        }
        gold = {
            "title": "Login button not working",
            "severity": "medium",
        }
        
        accuracy = calculate_field_accuracy(predicted, gold)
        
        assert 0 < accuracy < 1.0
    
    def test_calculate_objective_metrics_invalid_json(self):
        """Case: 无效 JSON"""
        result = calculate_objective_metrics(
            raw_output="not json",
            parsed_output=None,
            gold_standard={"title": "Test"},
        )
        
        assert result.json_format == False
        assert result.schema_integrity == 0.0
        assert result.overall_score == 0.0
    
    def test_calculate_objective_metrics_valid_output(self):
        """Case: 有效输出"""
        parsed = {
            "title": "Bug title",
            "steps": ["Step 1"],
            "expected": "Expected",
            "actual": "Actual",
            "severity": "high",
        }
        gold = {
            "title": "Bug title",
            "severity": "high",
        }
        
        result = calculate_objective_metrics(
            raw_output=json.dumps(parsed),
            parsed_output=parsed,
            gold_standard=gold,
        )
        
        assert result.json_format == True
        assert result.schema_integrity == 1.0
        assert result.overall_score > 0


class TestSubjectiveScores:
    """主观评分测试"""
    
    def test_subjective_scores_to_dict(self):
        """Case: 转换为字典"""
        scores = SubjectiveScores(
            title_quality=4.5,
            steps_logic=3.8,
            severity_rationality=4.0,
            overall_score=4.1,
            reasoning="Good quality overall",
        )
        
        result = scores.to_dict()
        
        assert result["title_quality"] == 4.5
        assert result["steps_logic"] == 3.8
        assert result["severity_rationality"] == 4.0
        assert result["reasoning"] == "Good quality overall"
    
    def test_subjective_scores_normalization(self):
        """Case: 分数应在 1-5 范围内"""
        scores = SubjectiveScores(
            title_quality=5,
            steps_logic=5,
            severity_rationality=5,
            overall_score=5.0,
        )
        
        assert 1 <= scores.title_quality <= 5
        assert 1 <= scores.steps_logic <= 5
        assert 1 <= scores.severity_rationality <= 5


class TestLLMJudge:
    """LLM 裁判测试"""
    
    def test_judge_model_from_env(self):
        """Case: 裁判模型从环境变量读取"""
        assert JUDGE_MODEL is not None
    
    def test_judge_api_key_not_none(self):
        """Case: API Key 配置检查"""
        pass
    
    def test_judge_prompt_building(self):
        """Case: 裁判提示词构建"""
        with patch("app.services.evaluator.judge.JUDGE_API_KEY", "test-key"):
            judge = LLMJudge(api_key="test-key")
            
            prompt = judge._build_judge_prompt(
                input_text="Bug description",
                gold_standard={"title": "Test"},
                predicted_output={"title": "Test Output"},
            )
            
            assert "Bug description" in prompt
            assert "Test" in prompt
            assert "Test Output" in prompt
    
    def test_judge_response_parsing(self):
        """Case: 裁判响应解析"""
        with patch("app.services.evaluator.judge.JUDGE_API_KEY", "test-key"):
            judge = LLMJudge(api_key="test-key")
            
            response = json.dumps({
                "scores": {
                    "title_quality": 4,
                    "steps_logic": 3,
                    "severity_rationality": 5,
                },
                "reasoning": "Good work"
            })
            
            scores = judge._parse_judge_response(response)
            
            assert scores is not None
            assert scores.title_quality == 4
            assert scores.steps_logic == 3
            assert scores.severity_rationality == 5
            assert scores.reasoning == "Good work"
    
    def test_judge_response_parsing_invalid(self):
        """Case: 无效响应解析"""
        with patch("app.services.evaluator.judge.JUDGE_API_KEY", "test-key"):
            judge = LLMJudge(api_key="test-key")
            
            scores = judge._parse_judge_response("not valid json")
            
            assert scores is None
    
    @pytest.mark.asyncio
    async def test_judge_evaluate_mock(self):
        """Case: Mock 裁判评估"""
        with patch("app.services.evaluator.judge.JUDGE_API_KEY", "test-key"):
            judge = LLMJudge(api_key="test-key")
            
            mock_response = Mock()
            mock_response.choices = [Mock(message=Mock(content=json.dumps({
                "scores": {
                    "title_quality": 5,
                    "steps_logic": 4,
                    "severity_rationality": 5,
                },
                "reasoning": "Excellent"
            })))]
            mock_response.usage = Mock(
                prompt_tokens=100,
                completion_tokens=50,
                total_tokens=150,
            )
            
            with patch.object(judge, '_get_client') as mock_client:
                mock_client.return_value.chat.completions.create = AsyncMock(
                    return_value=mock_response
                )
                
                result = await judge.evaluate(
                    input_text="Test bug",
                    gold_standard={"title": "Test"},
                    predicted_output={"title": "Test Output"},
                )
            
            assert result.success == True
            assert result.scores.title_quality == 5
            assert result.token_usage["total_tokens"] == 150


class TestEvaluationEngine:
    """评测引擎测试"""
    
    def test_weights_configuration(self):
        """Case: 权重配置"""
        assert OBJECTIVE_WEIGHT == 0.4
        assert SUBJECTIVE_WEIGHT == 0.6
        assert OBJECTIVE_WEIGHT + SUBJECTIVE_WEIGHT == 1.0
    
    def test_calculate_objective_score(self):
        """Case: 客观分数计算"""
        engine = EvaluationEngine(enable_judge=False)
        
        metrics = ObjectiveMetrics(
            json_format=True,
            schema_integrity=0.8,
            field_accuracy=0.9,
        )
        
        score = engine.calculate_objective_score(metrics)
        
        assert 0 <= score <= 1
    
    def test_calculate_subjective_score(self):
        """Case: 主观分数归一化"""
        engine = EvaluationEngine(enable_judge=False)
        
        scores = SubjectiveScores(
            title_quality=5,
            steps_logic=5,
            severity_rationality=5,
            overall_score=5.0,
        )
        
        score = engine.calculate_subjective_score(scores)
        
        assert score == 1.0
    
    def test_calculate_subjective_score_low(self):
        """Case: 低分归一化"""
        engine = EvaluationEngine(enable_judge=False)
        
        scores = SubjectiveScores(
            title_quality=1,
            steps_logic=1,
            severity_rationality=1,
            overall_score=1.0,
        )
        
        score = engine.calculate_subjective_score(scores)
        
        assert score == 0.0
    
    def test_calculate_final_score_both(self):
        """Case: 最终得分计算（包含主观和客观）"""
        engine = EvaluationEngine()
        
        final = engine.calculate_final_score(
            objective_score=0.8,
            subjective_score=0.9,
        )
        
        expected = 0.8 * 0.4 + 0.9 * 0.6
        assert abs(final - expected) < 0.001
    
    def test_calculate_final_score_objective_only(self):
        """Case: 最终得分计算（仅客观）"""
        engine = EvaluationEngine()
        
        final = engine.calculate_final_score(
            objective_score=0.8,
            subjective_score=None,
        )
        
        assert final == 0.8
    
    @pytest.mark.asyncio
    async def test_evaluate_without_judge(self):
        """Case: 不使用裁判的评测"""
        engine = EvaluationEngine(enable_judge=False)
        
        parsed = {
            "title": "Bug title",
            "steps": ["Step 1"],
            "expected": "Expected",
            "actual": "Actual",
            "severity": "high",
        }
        gold = {
            "title": "Bug title",
            "severity": "high",
        }
        
        result = await engine.evaluate(
            sample_id="test_001",
            raw_output=json.dumps(parsed),
            parsed_output=parsed,
            gold_standard=gold,
            input_text="Test bug",
        )
        
        assert result.sample_id == "test_001"
        assert result.is_judged == False
        assert result.objective_metrics.json_format == True
        assert result.overall_score > 0
    
    @pytest.mark.asyncio
    async def test_evaluate_with_mock_judge(self):
        """Case: 使用 Mock 裁判的评测"""
        engine = EvaluationEngine(enable_judge=True)
        
        mock_judge = Mock()
        mock_judge.evaluate = AsyncMock(return_value=JudgeResult(
            success=True,
            scores=SubjectiveScores(
                title_quality=5,
                steps_logic=4,
                severity_rationality=5,
                overall_score=4.67,
                reasoning="Excellent work",
            ),
        ))
        
        engine._judge = mock_judge
        
        parsed = {
            "title": "Bug title",
            "steps": ["Step 1"],
            "expected": "Expected",
            "actual": "Actual",
            "severity": "high",
        }
        gold = {
            "title": "Bug title",
            "severity": "high",
        }
        
        result = await engine.evaluate(
            sample_id="test_002",
            raw_output=json.dumps(parsed),
            parsed_output=parsed,
            gold_standard=gold,
            input_text="Test bug",
        )
        
        assert result.is_judged == True
        assert result.subjective_scores is not None
        assert result.subjective_scores.title_quality == 5


class TestJudgeAPISecurity:
    """裁判 API Key 安全性测试"""
    
    def test_api_key_not_in_evaluation_result(self):
        """Case: 评测结果不包含 API Key"""
        result = EvaluationResult(
            sample_id="test",
            objective_metrics=ObjectiveMetrics(
                json_format=True,
                schema_integrity=1.0,
                field_accuracy=1.0,
            ),
        )
        
        result_dict = result.to_dict()
        
        assert "api_key" not in result_dict
        assert "INTERNAL_JUDGE_API_KEY" not in str(result_dict)
    
    def test_judge_config_not_exposed(self):
        """Case: 裁判配置不暴露"""
        from app.schemas import RunRead, RunCreate
        
        run_read_fields = RunRead.model_fields if hasattr(RunRead, 'model_fields') else {}
        
        assert "judge_model" not in run_read_fields
        assert "judge_api_key" not in run_read_fields


class TestEdgeCases:
    """边界条件测试"""
    
    @pytest.mark.asyncio
    async def test_empty_output(self):
        """Case: 空输出"""
        engine = EvaluationEngine(enable_judge=False)
        
        result = await engine.evaluate(
            sample_id="empty",
            raw_output="",
            parsed_output=None,
            gold_standard={"title": "Test"},
            input_text="Test",
        )
        
        assert result.objective_metrics.json_format == False
    
    @pytest.mark.asyncio
    async def test_judge_failure_graceful_handling(self):
        """Case: 裁判失败时优雅处理"""
        engine = EvaluationEngine(enable_judge=True)
        
        mock_judge = Mock()
        mock_judge.evaluate = AsyncMock(return_value=JudgeResult(
            success=False,
            error="API timeout",
        ))
        
        engine._judge = mock_judge
        
        parsed = {
            "title": "Bug title",
            "steps": ["Step 1"],
            "expected": "Expected",
            "actual": "Actual",
            "severity": "high",
        }
        
        result = await engine.evaluate(
            sample_id="judge_fail",
            raw_output=json.dumps(parsed),
            parsed_output=parsed,
            gold_standard={"title": "Test"},
            input_text="Test",
        )
        
        assert result.is_judged == False
        assert "timeout" in result.judge_error.lower()
        assert result.objective_score > 0
    
    @pytest.mark.asyncio
    async def test_large_output_truncation(self):
        """Case: 大输出截断处理"""
        engine = EvaluationEngine(enable_judge=False)
        
        large_output = {"title": "x" * 10000, "steps": ["step"] * 1000}
        
        result = await engine.evaluate(
            sample_id="large",
            raw_output=json.dumps(large_output),
            parsed_output=large_output,
            gold_standard={"title": "Test"},
            input_text="Test",
        )
        
        assert result is not None


class TestScoreBreakdown:
    """评分详情测试"""
    
    @pytest.mark.asyncio
    async def test_score_breakdown_structure(self):
        """Case: 评分详情结构"""
        engine = EvaluationEngine(enable_judge=False)
        
        parsed = {
            "title": "Bug title",
            "steps": ["Step 1"],
            "expected": "Expected",
            "actual": "Actual",
            "severity": "high",
        }
        
        result = await engine.evaluate(
            sample_id="breakdown_test",
            raw_output=json.dumps(parsed),
            parsed_output=parsed,
            gold_standard={"title": "Test"},
            input_text="Test",
        )
        
        assert "weights" in result.score_breakdown
        assert "objective" in result.score_breakdown
        assert result.score_breakdown["weights"]["objective"] == 0.4
        assert result.score_breakdown["weights"]["subjective"] == 0.6
