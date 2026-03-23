"""
分析模块

提供评测结果分析功能：
- 一致性分析：量化模型输出的稳定性
- 交叉比较：不同模型的横向对比
- 统计报告：生成评测报告
"""

from app.services.analytics.consistency import (
    ConsistencyMetrics,
    SampleConsistency,
    RunConsistencyReport,
    ConsistencyAnalyzer,
    calculate_consistency_metrics,
    STABILITY_THRESHOLD_CV,
    STABILITY_THRESHOLD_STD,
)

__all__ = [
    "ConsistencyMetrics",
    "SampleConsistency",
    "RunConsistencyReport",
    "ConsistencyAnalyzer",
    "calculate_consistency_metrics",
    "STABILITY_THRESHOLD_CV",
    "STABILITY_THRESHOLD_STD",
]
