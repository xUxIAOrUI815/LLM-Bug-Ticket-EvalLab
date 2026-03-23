"""
一致性分析模块

实现科学严谨的评测分析：
- 内部一致性 (Self-Consistency)：同一模型对同一样本的多次运行稳定性
- 交叉一致性 (Cross-Consistency)：不同模型对同一样本的评价一致性
- 分数分布分析：均值、标准差、方差系数

设计原则：
1. 科学性：量化模型输出的稳定性
2. 可解释性：提供清晰的统计指标
3. 预警机制：识别不稳定的样本或模型
"""

import logging
import statistics
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Run, EvaluationResult, Sample

logger = logging.getLogger(__name__)


@dataclass
class ConsistencyMetrics:
    """一致性指标"""
    mean_score: float
    std_dev: float
    variance: float
    coefficient_of_variation: float
    min_score: float
    max_score: float
    sample_count: int
    is_stable: bool
    stability_warning: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "mean_score": round(self.mean_score, 4),
            "std_dev": round(self.std_dev, 4),
            "variance": round(self.variance, 4),
            "coefficient_of_variation": round(self.coefficient_of_variation, 4),
            "min_score": round(self.min_score, 4),
            "max_score": round(self.max_score, 4),
            "sample_count": self.sample_count,
            "is_stable": self.is_stable,
            "stability_warning": self.stability_warning,
        }


@dataclass
class SampleConsistency:
    """单样本一致性"""
    sample_id: UUID
    sample_name: str
    scores: List[float]
    metrics: ConsistencyMetrics
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "sample_id": str(self.sample_id),
            "sample_name": self.sample_name,
            "scores": [round(s, 4) for s in self.scores],
            "metrics": self.metrics.to_dict(),
        }


@dataclass
class RunConsistencyReport:
    """运行一致性报告"""
    run_id: UUID
    model_name: str
    overall_metrics: ConsistencyMetrics
    objective_metrics: ConsistencyMetrics
    subjective_metrics: ConsistencyMetrics
    unstable_samples: List[SampleConsistency]
    generated_at: datetime = field(default_factory=datetime.utcnow)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": str(self.run_id),
            "model_name": self.model_name,
            "overall_metrics": self.overall_metrics.to_dict(),
            "objective_metrics": self.objective_metrics.to_dict(),
            "subjective_metrics": self.subjective_metrics.to_dict(),
            "unstable_samples": [s.to_dict() for s in self.unstable_samples],
            "generated_at": self.generated_at.isoformat(),
        }


STABILITY_THRESHOLD_CV = 0.15
STABILITY_THRESHOLD_STD = 0.2


def calculate_consistency_metrics(scores: List[float]) -> ConsistencyMetrics:
    """
    计算一致性指标
    
    Args:
        scores: 分数列表
        
    Returns:
        ConsistencyMetrics: 一致性指标
    """
    if not scores:
        return ConsistencyMetrics(
            mean_score=0.0,
            std_dev=0.0,
            variance=0.0,
            coefficient_of_variation=0.0,
            min_score=0.0,
            max_score=0.0,
            sample_count=0,
            is_stable=True,
            stability_warning="No scores available",
        )
    
    mean_score = statistics.mean(scores)
    
    if len(scores) > 1:
        std_dev = statistics.stdev(scores)
        variance = statistics.variance(scores)
    else:
        std_dev = 0.0
        variance = 0.0
    
    coefficient_of_variation = std_dev / mean_score if mean_score > 0 else 0.0
    
    min_score = min(scores)
    max_score = max(scores)
    
    is_stable = True
    stability_warning = None
    
    if coefficient_of_variation > STABILITY_THRESHOLD_CV:
        is_stable = False
        stability_warning = f"High variability detected (CV={coefficient_of_variation:.2f} > {STABILITY_THRESHOLD_CV})"
    elif std_dev > STABILITY_THRESHOLD_STD:
        is_stable = False
        stability_warning = f"High standard deviation (std={std_dev:.2f} > {STABILITY_THRESHOLD_STD})"
    
    return ConsistencyMetrics(
        mean_score=mean_score,
        std_dev=std_dev,
        variance=variance,
        coefficient_of_variation=coefficient_of_variation,
        min_score=min_score,
        max_score=max_score,
        sample_count=len(scores),
        is_stable=is_stable,
        stability_warning=stability_warning,
    )


class ConsistencyAnalyzer:
    """
    一致性分析器
    
    提供多种一致性分析功能。
    """
    
    def __init__(self, session: AsyncSession):
        """
        初始化分析器
        
        Args:
            session: 数据库会话
        """
        self.session = session
    
    async def analyze_run_consistency(
        self,
        run_id: UUID,
    ) -> RunConsistencyReport:
        """
        分析单次运行的一致性
        
        Args:
            run_id: 运行 ID
            
        Returns:
            RunConsistencyReport: 一致性报告
        """
        result = await self.session.execute(
            select(Run).where(Run.id == run_id)
        )
        run = result.scalar_one_or_none()
        
        if not run:
            raise ValueError(f"Run {run_id} not found")
        
        result = await self.session.execute(
            select(EvaluationResult).where(
                and_(
                    EvaluationResult.run_id == run_id,
                    EvaluationResult.overall_score.isnot(None),
                )
            )
        )
        eval_results = result.scalars().all()
        
        overall_scores = [r.overall_score for r in eval_results]
        objective_scores = [r.objective_score for r in eval_results if r.objective_score is not None]
        subjective_scores = [r.subjective_score for r in eval_results if r.subjective_score is not None]
        
        overall_metrics = calculate_consistency_metrics(overall_scores)
        objective_metrics = calculate_consistency_metrics(objective_scores)
        subjective_metrics = calculate_consistency_metrics(subjective_scores)
        
        unstable_samples = await self._identify_unstable_samples(run_id)
        
        model_name = run.model_config.get("name", "unknown") if run.model_config else "unknown"
        
        return RunConsistencyReport(
            run_id=run_id,
            model_name=model_name,
            overall_metrics=overall_metrics,
            objective_metrics=objective_metrics,
            subjective_metrics=subjective_metrics,
            unstable_samples=unstable_samples,
        )
    
    async def _identify_unstable_samples(
        self,
        run_id: UUID,
    ) -> List[SampleConsistency]:
        """
        识别不稳定的样本
        
        Args:
            run_id: 运行 ID
            
        Returns:
            List[SampleConsistency]: 不稳定样本列表
        """
        result = await self.session.execute(
            select(EvaluationResult)
            .where(
                and_(
                    EvaluationResult.run_id == run_id,
                    EvaluationResult.overall_score.isnot(None),
                )
            )
        )
        eval_results = result.scalars().all()
        
        sample_scores: Dict[UUID, List[float]] = {}
        sample_names: Dict[UUID, str] = {}
        
        for er in eval_results:
            if er.sample_id not in sample_scores:
                sample_scores[er.sample_id] = []
                sample_names[er.sample_id] = er.sample_id[:8]
            
            sample_scores[er.sample_id].append(er.overall_score)
        
        unstable_samples = []
        
        for sample_id, scores in sample_scores.items():
            if len(scores) < 2:
                continue
            
            metrics = calculate_consistency_metrics(scores)
            
            if not metrics.is_stable:
                unstable_samples.append(SampleConsistency(
                    sample_id=sample_id,
                    sample_name=sample_names[sample_id],
                    scores=scores,
                    metrics=metrics,
                ))
        
        return unstable_samples
    
    async def compare_models(
        self,
        run_ids: List[UUID],
    ) -> Dict[str, Any]:
        """
        比较多个模型的一致性
        
        Args:
            run_ids: 运行 ID 列表
            
        Returns:
            Dict: 模型比较结果
        """
        comparisons = []
        
        for run_id in run_ids:
            report = await self.analyze_run_consistency(run_id)
            comparisons.append({
                "run_id": str(run_id),
                "model_name": report.model_name,
                "overall_cv": report.overall_metrics.coefficient_of_variation,
                "overall_std": report.overall_metrics.std_dev,
                "is_stable": report.overall_metrics.is_stable,
                "unstable_count": len(report.unstable_samples),
            })
        
        return {
            "comparisons": comparisons,
            "most_stable": min(comparisons, key=lambda x: x["overall_cv"]) if comparisons else None,
            "least_stable": max(comparisons, key=lambda x: x["overall_cv"]) if comparisons else None,
        }
    
    async def get_sample_cross_consistency(
        self,
        sample_id: UUID,
        run_ids: Optional[List[UUID]] = None,
    ) -> Dict[str, Any]:
        """
        获取样本的交叉一致性
        
        分析不同模型对同一样本的评价一致性。
        
        Args:
            sample_id: 样本 ID
            run_ids: 运行 ID 列表（可选）
            
        Returns:
            Dict: 交叉一致性结果
        """
        conditions = [
            EvaluationResult.sample_id == sample_id,
            EvaluationResult.overall_score.isnot(None),
        ]
        
        if run_ids:
            conditions.append(EvaluationResult.run_id.in_(run_ids))
        
        result = await self.session.execute(
            select(EvaluationResult)
            .where(and_(*conditions))
        )
        eval_results = result.scalars().all()
        
        if not eval_results:
            return {
                "sample_id": str(sample_id),
                "error": "No evaluation results found",
            }
        
        model_scores: Dict[str, List[float]] = {}
        
        for er in eval_results:
            result = await self.session.execute(
                select(Run).where(Run.id == er.run_id)
            )
            run = result.scalar_one_or_none()
            
            if run and run.model_config:
                model_name = run.model_config.get("name", "unknown")
            else:
                model_name = "unknown"
            
            if model_name not in model_scores:
                model_scores[model_name] = []
            model_scores[model_name].append(er.overall_score)
        
        all_scores = []
        for scores in model_scores.values():
            all_scores.extend(scores)
        
        overall_metrics = calculate_consistency_metrics(all_scores)
        
        per_model_metrics = {}
        for model_name, scores in model_scores.items():
            per_model_metrics[model_name] = calculate_consistency_metrics(scores).to_dict()
        
        return {
            "sample_id": str(sample_id),
            "overall_consistency": overall_metrics.to_dict(),
            "per_model_consistency": per_model_metrics,
            "model_count": len(model_scores),
        }
