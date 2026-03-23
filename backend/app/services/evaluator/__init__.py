"""
评测引擎模块

提供多维度自动化评测：
- 客观指标 (40%): json_format, schema_integrity, field_accuracy
- 主观指标 (60%): title_quality, steps_logic, severity_rationality (LLM-as-a-Judge)
"""

from app.services.evaluator.metrics import (
    ObjectiveMetrics,
    calculate_objective_metrics,
    check_json_format,
    calculate_schema_integrity,
    calculate_field_accuracy,
)
from app.services.evaluator.judge import (
    LLMJudge,
    SubjectiveScores,
    JudgeResult,
    run_judge_evaluation,
)
from app.services.evaluator.engine import (
    EvaluationEngine,
    EvaluationResult,
    run_evaluation,
)

__all__ = [
    "ObjectiveMetrics",
    "calculate_objective_metrics",
    "check_json_format",
    "calculate_schema_integrity",
    "calculate_field_accuracy",
    "LLMJudge",
    "SubjectiveScores",
    "JudgeResult",
    "run_judge_evaluation",
    "EvaluationEngine",
    "EvaluationResult",
    "run_evaluation",
]
