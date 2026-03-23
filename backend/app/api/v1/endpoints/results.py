"""
结果查询 API 路由

提供实验评测结果的查询和对比功能。
"""

from typing import Optional, List
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.services.run_service import RunService, RunNotFoundError
from app.schemas import (
    EvaluationResultRead,
    EvaluationResultListResponse,
    EvaluationResultWithSample,
)

router = APIRouter(prefix="/runs/{run_id}/results", tags=["Results"])


@router.get("", response_model=EvaluationResultListResponse)
async def list_results(
    run_id: UUID,
    skip: int = Query(0, ge=0, description="跳过数量"),
    limit: int = Query(20, ge=1, le=100, description="返回数量"),
    status_filter: Optional[str] = Query(None, description="状态过滤"),
    session: AsyncSession = Depends(get_db),
):
    """
    分页获取实验的评测结果
    
    Args:
        run_id: Run ID
        skip: 跳过数量
        limit: 返回数量
        status_filter: 状态过滤
        
    Returns:
        EvaluationResultListResponse: 评测结果列表
    """
    service = RunService(session)
    
    run = await service.get_run(run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Run {run_id} not found",
        )
    
    results, total = await service.get_evaluation_results(
        run_id=run_id,
        skip=skip,
        limit=limit,
        status=status_filter,
    )
    
    items = [
        EvaluationResultRead(
            id=r.id,
            run_id=r.run_id,
            sample_id=r.sample_id,
            status=r.status,
            raw_output=r.raw_output,
            parsed_output=r.parsed_output,
            parse_error=r.parse_error,
            scores=r.scores,
            overall_score=r.overall_score,
            latency_ms=r.latency_ms,
            token_usage=r.token_usage,
            error_message=r.error_message,
            retry_count=r.retry_count,
            created_at=r.created_at,
            completed_at=r.completed_at,
        )
        for r in results
    ]
    
    return EvaluationResultListResponse(
        total=total,
        items=items,
        page=skip // limit + 1,
        page_size=limit,
    )


@router.get("/{result_id}", response_model=EvaluationResultRead)
async def get_result(
    run_id: UUID,
    result_id: UUID,
    session: AsyncSession = Depends(get_db),
):
    """
    获取单条评测结果详情
    
    Args:
        run_id: Run ID
        result_id: 结果 ID
        
    Returns:
        EvaluationResultRead: 评测结果详情
    """
    from sqlalchemy import select
    from app.db.models import EvaluationResult
    
    result = await session.execute(
        select(EvaluationResult).where(
            EvaluationResult.id == result_id,
            EvaluationResult.run_id == run_id,
        )
    )
    evaluation_result = result.scalar_one_or_none()
    
    if not evaluation_result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Result {result_id} not found for run {run_id}",
        )
    
    return EvaluationResultRead(
        id=evaluation_result.id,
        run_id=evaluation_result.run_id,
        sample_id=evaluation_result.sample_id,
        status=evaluation_result.status,
        raw_output=evaluation_result.raw_output,
        parsed_output=evaluation_result.parsed_output,
        parse_error=evaluation_result.parse_error,
        scores=evaluation_result.scores,
        overall_score=evaluation_result.overall_score,
        latency_ms=evaluation_result.latency_ms,
        token_usage=evaluation_result.token_usage,
        error_message=evaluation_result.error_message,
        retry_count=evaluation_result.retry_count,
        created_at=evaluation_result.created_at,
        completed_at=evaluation_result.completed_at,
    )
