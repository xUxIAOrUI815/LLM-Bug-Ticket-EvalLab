"""
硬指标计算模块 (Programmatic Metrics)

实现客观、可程序自动校验的评测指标：
- json_format: 是否为合法 JSON (0/0)
- schema_integrity: 必填字段覆盖率 (0-1)
- field_accuracy: 环境信息、版本等硬信息的提取准确率

设计原则：
1. 纯程序校验，2. 快速执行
3. 可解释性强
"""

import json
import re
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field


@dataclass
class ObjectiveMetrics:
    """客观指标结果"""
    json_format: bool
    schema_integrity: float
    field_accuracy: float
    missing_fields: List[str] = field(default_factory=list)
    extra_fields: List[str] = field(default_factory=list)
    overall_score: float = 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "json_format": self.json_format,
            "schema_integrity": round(self.schema_integrity, 4),
            "field_accuracy": round(self.field_accuracy, 4),
            "missing_fields": self.missing_fields,
            "extra_fields": self.extra_fields,
            "overall_score": round(self.overall_score, 4),
        }


REQUIRED_FIELDS = [
    "title",
    "steps",
    "expected",
    "actual",
    "severity",
]

OPTIONAL_FIELDS = [
    "environment",
    "os",
    "browser",
    "version",
    "tags",
    "priority",
]

SEVERITY_LEVELS = {
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
    "urgent": 4,
}


def check_json_format(output: Any) -> bool:
    """
    检查是否为合法 JSON
    
    Args:
        output: 模型输出
        
    Returns:
        bool: 是否为合法 JSON
    """
    if output is None:
        return False
    
    if isinstance(output, dict):
        return True
    
    if isinstance(output, str):
        try:
            json.loads(output)
            return True
        except json.JSONDecodeError:
            return False
    
    return False


def calculate_schema_integrity(
    output: Dict[str, Any],
    required_fields: Optional[List[str]] = None,
) -> Tuple[float, List[str], List[str]]:
    """
    计算必填字段覆盖率
    
    Args:
        output: 模型输出
        required_fields: 必填字段列表
        
    Returns:
        Tuple[float, List[str], List[str]]: (覆盖率, 缺失字段, 额外字段)
    """
    if required_fields is None:
        required_fields = REQUIRED_FIELDS
    
    if not isinstance(output, dict):
        return 0.0, required_fields, []
    
    present_fields = set(output.keys())
    required_set = set(required_fields)
    
    missing = list(required_set - present_fields)
    extra = list(present_fields - required_set)
    
    coverage = len(required_set - set(missing)) / len(required_set) if required_set else 0.0
    
    return coverage, missing, extra


def normalize_text(text: str) -> str:
    """标准化文本用于比较"""
    if not text:
        return ""
    return str(text).strip().lower()


def calculate_field_accuracy(
    predicted: Dict[str, Any],
    gold_standard: Dict[str, Any],
) -> float:
    """
    计算字段准确率
    
    比较预测值与标准答案的匹配程度。
    重点比较：title, steps, expected, actual, severity, environment
    
    Args:
        predicted: 预测输出
        gold_standard: 标准答案
        
    Returns:
        float: 字段准确率 (0-1)
    """
    if not isinstance(predicted, dict) or not isinstance(gold_standard, dict):
        return 0.0
    
    fields_to_compare = ["title", "severity"]
    
    matches = 0
    total = 0
    
    for field in fields_to_compare:
        pred_val = normalize_text(str(predicted.get(field, "")))
        gold_val = normalize_text(str(gold_standard.get(field, "")))
        
        if gold_val:
            total += 1
            if pred_val == gold_val:
                matches += 1
            elif pred_val in gold_val or gold_val in pred_val:
                matches += 0.5
    
    env_fields = ["os", "browser", "environment"]
    for field in env_fields:
        pred_env = predicted.get("environment", {}) or {}
        gold_env = gold_standard.get("environment", {}) or {}
        
        if isinstance(pred_env, dict) and isinstance(gold_env, dict):
            for env_field in ["os", "browser"]:
                pred_val = normalize_text(str(pred_env.get(env_field, "")))
                gold_val = normalize_text(str(gold_env.get(env_field, "")))
                
                if gold_val:
                    total += 1
                    if pred_val and (pred_val in gold_val or gold_val in pred_val):
                        matches += 1
    
    return matches / total if total > 0 else 0.0


def calculate_steps_similarity(
    predicted_steps: Any,
    gold_steps: Any,
) -> float:
    """
    计算步骤相似度
    
    使用 Jaccard 相似度计算步骤列表的重合程度。
    
    Args:
        predicted_steps: 预测的步骤
        gold_steps: 标准步骤
        
    Returns:
        float: 相似度 (0-1)
    """
    def normalize_steps(steps: Any) -> List[str]:
        if not steps:
            return []
        if isinstance(steps, str):
            steps = [s.strip() for s in steps.split("\n") if s.strip()]
        if isinstance(steps, list):
            return [str(s).strip().lower() for s in steps if s]
        return []
    
    pred_normalized = normalize_steps(predicted_steps)
    gold_normalized = normalize_steps(gold_steps)
    
    if not pred_normalized or not gold_normalized:
        return 0.0
    
    def tokenize(text: str) -> set:
        return set(re.findall(r'\w+', text.lower()))
    
    pred_tokens = [tokenize(step) for step in pred_normalized]
    gold_tokens = [tokenize(step) for step in gold_normalized]
    
    total_similarity = 0.0
    
    for pred_set in pred_tokens:
        if not pred_set:
            continue
        max_sim = 0.0
        for gold_set in gold_tokens:
            if not gold_set:
                continue
            intersection = len(pred_set & gold_set)
            union = len(pred_set | gold_set)
            jaccard = intersection / union if union > 0 else 0.0
            max_sim = max(max_sim, jaccard)
        total_similarity += max_sim
    
    return total_similarity / len(pred_tokens) if pred_tokens else 0.0


def calculate_severity_accuracy(
    predicted: Dict[str, Any],
    gold_standard: Dict[str, Any],
) -> Tuple[bool, float]:
    """
    计算严重程度准确性
    
    Args:
        predicted: 预测输出
        gold_standard: 标准答案
        
    Returns:
        Tuple[bool, float]: (是否完全正确, 归一化误差)
    """
    pred_severity = normalize_text(str(predicted.get("severity", "")))
    gold_severity = normalize_text(str(gold_standard.get("severity", "")))
    
    pred_level = SEVERITY_LEVELS.get(pred_severity, 0)
    gold_level = SEVERITY_LEVELS.get(gold_severity, 1)
    
    is_correct = pred_severity == gold_severity
    
    normalized_error = abs(pred_level - gold_level) / 3.0
    
    return is_correct, normalized_error


def calculate_objective_metrics(
    raw_output: Any,
    parsed_output: Optional[Dict[str, Any]],
    gold_standard: Dict[str, Any],
) -> ObjectiveMetrics:
    """
    计算所有客观指标
    
    Args:
        raw_output: 模型原始输出
        parsed_output: 解析后的输出
        gold_standard: 标准答案
        
    Returns:
        ObjectiveMetrics: 客观指标结果
    """
    json_format = check_json_format(parsed_output or raw_output)
    
    if not json_format or not isinstance(parsed_output, dict):
        return ObjectiveMetrics(
            json_format=False,
            schema_integrity=0.0,
            field_accuracy=0.0,
            missing_fields=REQUIRED_FIELDS,
            extra_fields=[],
            overall_score=0.0,
        )
    
    schema_integrity, missing_fields, extra_fields = calculate_schema_integrity(
        parsed_output
    )
    
    field_accuracy = calculate_field_accuracy(parsed_output, gold_standard)
    
    overall_score = (
        (1.0 if json_format else 0.0) * 0.4 +
        schema_integrity * 0.3 +
        field_accuracy * 0.3
    )
    
    return ObjectiveMetrics(
        json_format=json_format,
        schema_integrity=schema_integrity,
        field_accuracy=field_accuracy,
        missing_fields=missing_fields,
        extra_fields=extra_fields,
        overall_score=overall_score,
    )
