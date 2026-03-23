"""
评测引擎 - 编排客观和主观评测流程

整合硬指标和软指标：
- 客观指标 (40%): json_format, schema_integrity, field_accuracy
- 主观指标 (60%): title_quality, steps_logic, severity_rationality

设计原则：
1. 异步评测：客观和主观评测并行执行
2. 容错性：裁判失败不影响硬指标
3. 可追溯：完整记录评分细节
"""

import json
import logging
import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID

from app.services.evaluator.metrics import (
    calculate_objective_metrics,
    calculate_steps_similarity,
    ObjectiveMetrics,
)
from app.services.evaluator.judge import (
    LLMJudge,
    JudgeResult,
    SubjectiveScores,
)

logger = logging.getLogger(__name__)


OBJECTIVE_WEIGHT = 0.4
SUBJECTIVE_WEIGHT = 0.6


@dataclass
class EvaluationResult:
    """完整评测结果"""
    sample_id: str
    objective_metrics: ObjectiveMetrics
    subjective_scores: Optional[SubjectiveScores] = None
    is_judged: bool = False
    judge_error: str = ""
    overall_score: float = 0.0
    objective_score: float = 0.0
    subjective_score: float = 0.0
    score_breakdown: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "is_judged": self.is_judged,
            "objective_score": round(self.objective_score, 4),
            "subjective_score": round(self.subjective_score, 4),
            "overall_score": round(self.overall_score, 4),
            "objective_metrics": self.objective_metrics.to_dict(),
            "subjective_scores": self.subjective_scores.to_dict() if self.subjective_scores else None,
            "judge_error": self.judge_error,
            "score_breakdown": self.score_breakdown,
        }


class EvaluationEngine:
    """
    评测引擎
    
    编排客观指标和主观评分的完整评测流程。
    """
    
    def __init__(
        self,
        objective_weight: float = OBJECTIVE_WEIGHT,
        subjective_weight: float = SUBJECTIVE_WEIGHT,
        enable_judge: bool = True,
    ):
        """
        初始化评测引擎
        
        Args:
            objective_weight: 客观指标权重
            subjective_weight: 主观指标权重
            enable_judge: 是否启用裁判评分
        """
        self.objective_weight = objective_weight
        self.subjective_weight = subjective_weight
        self.enable_judge = enable_judge
        
        self._judge: Optional[LLMJudge] = None
    
    def _get_judge(self) -> Optional[LLMJudge]:
        """获取裁判实例"""
        if not self.enable_judge:
            return None
        
        if self._judge is None:
            try:
                self._judge = LLMJudge()
            except ValueError as e:
                logger.warning(f"Judge initialization failed: {e}")
                return None
        
        return self._judge
    
    def calculate_objective_score(self, metrics: ObjectiveMetrics) -> float:
        """
        计算客观指标总分
        
        Args:
            metrics: 客观指标
            
        Returns:
            float: 归一化的客观分数 (0-1)
        """
        return metrics.overall_score
    
    def calculate_subjective_score(self, scores: SubjectiveScores) -> float:
        """
        计算主观指标总分
        
        将 1-5 分归一化为 0-1
        
        Args:
            scores: 主观评分
            
        Returns:
            float: 归一化的主观分数 (0-1)
        """
        return (scores.overall_score - 1) / 4.0
    
    def calculate_final_score(
        self,
        objective_score: float,
        subjective_score: Optional[float] = None,
    ) -> float:
        """
        计算最终得分
        
        Final Score = Objective * 0.4 + Subjective * 0.6
        
        如果主观评分不可用，则使用客观分数作为最终分数。
        
        Args:
            objective_score: 客观分数
            subjective_score: 主观分数
            
        Returns:
            float: 最终得分 (0-1)
        """
        if subjective_score is None:
            return objective_score
        
        return (
            objective_score * self.objective_weight +
            subjective_score * self.subjective_weight
        )
    
    async def evaluate(
        self,
        sample_id: str,
        raw_output: str,
        parsed_output: Optional[Dict[str, Any]],
        gold_standard: Dict[str, Any],
        input_text: str = "",
    ) -> EvaluationResult:
        """
        执行完整评测
        
        Args:
            sample_id: 样本 ID
            raw_output: 模型原始输出
            parsed_output: 解析后的输出
            gold_standard: 标准答案
            input_text: 原始输入文本
            
        Returns:
            EvaluationResult: 完整评测结果
        """
        objective_metrics = calculate_objective_metrics(
            raw_output=raw_output,
            parsed_output=parsed_output,
            gold_standard=gold_standard,
        )
        
        objective_score = self.calculate_objective_score(objective_metrics)
        
        subjective_scores = None
        subjective_score = None
        is_judged = False
        judge_error = ""
        
        if self.enable_judge and parsed_output:
            judge = self._get_judge()
            
            if judge:
                try:
                    judge_result = await judge.evaluate(
                        input_text=input_text,
                        gold_standard=gold_standard,
                        predicted_output=parsed_output,
                    )
                    
                    if judge_result.success:
                        subjective_scores = judge_result.scores
                        subjective_score = self.calculate_subjective_score(subjective_scores)
                        is_judged = True
                    else:
                        judge_error = judge_result.error
                        logger.warning(f"Judge evaluation failed for sample {sample_id}: {judge_error}")
                        
                except Exception as e:
                    judge_error = str(e)
                    logger.error(f"Judge evaluation error for sample {sample_id}: {e}")
        
        overall_score = self.calculate_final_score(objective_score, subjective_score)
        
        steps_similarity = calculate_steps_similarity(
            parsed_output.get("steps") if parsed_output else None,
            gold_standard.get("steps") if gold_standard else None,
        )

        score_breakdown = {
            "weights": {
                "objective": self.objective_weight,
                "subjective": self.subjective_weight,
            },
            "objective": {
                "json_format": objective_metrics.json_format,
                "schema_integrity": objective_metrics.schema_integrity,
                "field_accuracy": objective_metrics.field_accuracy,
                "steps_similarity": steps_similarity,
                "missing_fields": objective_metrics.missing_fields,
            },
            "subjective": {
                "is_judged": is_judged,
                "title_quality": subjective_scores.title_quality if subjective_scores else None,
                "steps_logic": subjective_scores.steps_logic if subjective_scores else None,
                "severity_rationality": subjective_scores.severity_rationality if subjective_scores else None,
                "reasoning": subjective_scores.reasoning if subjective_scores else None,
            } if is_judged else None,
        }
        
        return EvaluationResult(
            sample_id=sample_id,
            objective_metrics=objective_metrics,
            subjective_scores=subjective_scores,
            is_judged=is_judged,
            judge_error=judge_error,
            overall_score=overall_score,
            objective_score=objective_score,
            subjective_score=subjective_score,
            score_breakdown=score_breakdown,
        )
    
    async def evaluate_batch(
        self,
        samples: List[Dict[str, Any]],
        max_concurrent: int = 5,
    ) -> List[EvaluationResult]:
        """
        批量评测
        
        Args:
            samples: 样本列表，每个样本包含：
                - sample_id: 样本 ID
                - raw_output: 原始输出
                - parsed_output: 解析后的输出
                - gold_standard: 标准答案
                - input_text: 输入文本
            max_concurrent: 最大并发数
            
        Returns:
            List[EvaluationResult]: 评测结果列表
        """
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def evaluate_with_semaphore(sample: Dict[str, Any]) -> EvaluationResult:
            async with semaphore:
                return await self.evaluate(
                    sample_id=sample.get("sample_id", ""),
                    raw_output=sample.get("raw_output", ""),
                    parsed_output=sample.get("parsed_output"),
                    gold_standard=sample.get("gold_standard", {}),
                    input_text=sample.get("input_text", ""),
                )
        
        tasks = [evaluate_with_semaphore(sample) for sample in samples]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        final_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"Evaluation failed for sample {samples[i].get('sample_id')}: {result}")
                final_results.append(EvaluationResult(
                    sample_id=samples[i].get("sample_id", ""),
                    objective_metrics=ObjectiveMetrics(
                        json_format=False,
                        schema_integrity=0.0,
                        field_accuracy=0.0,
                    ),
                    judge_error=str(result),
                ))
            else:
                final_results.append(result)
        
        return final_results


async def run_evaluation(
    sample_id: str,
    raw_output: str,
    parsed_output: Optional[Dict[str, Any]],
    gold_standard: Dict[str, Any],
    input_text: str = "",
    enable_judge: bool = True,
) -> EvaluationResult:
    """
    便捷函数：运行评测
    
    Args:
        sample_id: 样本 ID
        raw_output: 原始输出
        parsed_output: 解析后的输出
        gold_standard: 标准答案
        input_text: 输入文本
        enable_judge: 是否启用裁判
        
    Returns:
        EvaluationResult: 评测结果
    """
    engine = EvaluationEngine(enable_judge=enable_judge)
    return await engine.evaluate(
        sample_id=sample_id,
        raw_output=raw_output,
        parsed_output=parsed_output,
        gold_standard=gold_standard,
        input_text=input_text,
    )
