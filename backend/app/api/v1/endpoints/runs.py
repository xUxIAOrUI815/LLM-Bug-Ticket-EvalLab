"""
实验管理 API 路由

提供 Run 的创建、查询、删除等操作。
"""

import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.session import get_db
from app.services.run_service import (
    RunService,
    RunServiceError,
    DatasetNotFoundError,
    PromptNotFoundError,
    RunNotFoundError,
)
from app.schemas import (
    RunCreate,
    RunRead,
    RunListResponse,
    RunCreateResponse,
    RunProgress,
    RunMetrics,
    PlaygroundResponse,
)

router = APIRouter(prefix="/runs", tags=["Runs"])


@router.post("", response_model=RunCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_run(
    request: RunCreate,
    session: AsyncSession = Depends(get_db),
):
    """
    创建新的评测实验
    
    工作流程：
    1. 验证数据集和提示词是否存在
    2. 在数据库中创建 Run 记录（状态为 PENDING）
    3. 触发 Celery 异步任务
    4. 返回 run_id 和 task_id
    
    Args:
        request: 创建请求
        
    Returns:
        RunCreateResponse: 包含 run_id 和 task_id
    """
    service = RunService(session)
    
    try:
        run, task_id = await service.create_run(
            dataset_id=request.dataset_id,
            prompt_id=request.prompt_id,
            model_config=request.llm_config,
            run_config=request.run_config,
            custom_prompt=request.custom_prompt,
        )
        
        return RunCreateResponse(
            run_id=run.id,
            task_id=task_id,
            message="Run created successfully",
        )
        
    except DatasetNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except PromptNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except RunServiceError as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.get("/{run_id}", response_model=RunRead)
async def get_run(
    run_id: UUID,
    session: AsyncSession = Depends(get_db),
):
    """
    获取实验详情
    
    包含统计信息：总样本数、已完成数、平均延迟、状态等。
    
    Args:
        run_id: Run ID
        
    Returns:
        RunRead: 实验详情
    """
    service = RunService(session)
    
    run_data = await service.get_run_with_stats(run_id)
    
    if not run_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Run {run_id} not found",
        )
    
    return RunRead(
        id=run_data["id"],
        run_id=run_data["run_id"],
        dataset_id=run_data["dataset_id"],
        prompt_id=run_data["prompt_id"],
        model_config=run_data["model_config"],
        run_config=run_data["run_config"],
        status=run_data["status"],
        progress=run_data["progress"],
        metrics=run_data["metrics"],
        error_message=run_data["error_message"],
        created_at=run_data["created_at"],
        started_at=run_data["started_at"],
        completed_at=run_data["completed_at"],
    )


@router.get("", response_model=RunListResponse)
async def list_runs(
    skip: int = Query(0, ge=0, description="跳过数量"),
    limit: int = Query(20, ge=1, le=100, description="返回数量"),
    status_filter: Optional[str] = Query(None, description="状态过滤"),
    session: AsyncSession = Depends(get_db),
):
    """
    获取实验列表
    
    Args:
        skip: 跳过数量
        limit: 返回数量
        status_filter: 状态过滤 (pending/running/completed/failed)
        
    Returns:
        RunListResponse: 实验列表
    """
    service = RunService(session)
    
    runs, total = await service.list_runs(
        skip=skip,
        limit=limit,
        status=status_filter,
    )
    
    items = []
    for run in runs:
        run_data = await service.get_run_with_stats(run.id)
        items.append(
            RunRead(
                id=run_data["id"],
                run_id=run_data["run_id"],
                dataset_id=run_data["dataset_id"],
                prompt_id=run_data["prompt_id"],
                model_config=run_data["model_config"],
                run_config=run_data["run_config"],
                status=run_data["status"],
                progress=run_data["progress"],
                metrics=run_data["metrics"],
                error_message=run_data["error_message"],
                created_at=run_data["created_at"],
                started_at=run_data["started_at"],
                completed_at=run_data["completed_at"],
            )
        )
    
    return RunListResponse(
        total=total,
        items=items,
    )


@router.delete("/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_run(
    run_id: UUID,
    session: AsyncSession = Depends(get_db),
):
    """
    删除实验及其关联结果
    
    级联删除所有关联的 EvaluationResult。
    
    Args:
        run_id: Run ID
    """
    service = RunService(session)
    
    success = await service.delete_run(run_id)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Run {run_id} not found",
        )


@router.post("/{run_id}/cancel", response_model=RunRead)
async def cancel_run(
    run_id: UUID,
    session: AsyncSession = Depends(get_db),
):
    """
    取消正在运行的实验
    
    Args:
        run_id: Run ID
        
    Returns:
        RunRead: 更新后的实验状态
    """
    from app.db.models import Run, RunStatus
    
    result = await session.execute(
        select(Run).where(Run.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Run {run_id} not found",
        )
    
    if run.status not in [RunStatus.PENDING.value, RunStatus.RUNNING.value]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel run with status: {run.status}",
        )
    
    run.status = RunStatus.CANCELLED.value
    
    try:
        from app.worker.celery_app import celery_app
        celery_app.control.revoke(str(run.id), terminate=True)
    except Exception:
        pass
    
    await session.commit()
    
    run_data = await RunService(session).get_run_with_stats(run_id)
    
    return RunRead(
        id=run_data["id"],
        run_id=run_data["run_id"],
        dataset_id=run_data["dataset_id"],
        prompt_id=run_data["prompt_id"],
        model_config=run_data["model_config"],
        run_config=run_data["run_config"],
        status=run_data["status"],
        progress=run_data["progress"],
        metrics=run_data["metrics"],
        error_message=run_data["error_message"],
        created_at=run_data["created_at"],
        started_at=run_data["started_at"],
        completed_at=run_data["completed_at"],
    )


from sqlalchemy import select


@router.post("/playground", response_model=PlaygroundResponse, status_code=status.HTTP_201_CREATED)
async def playground_inference(
    text: Optional[str] = Form(None, description="文本输入"),
    image: Optional[UploadFile] = File(None, description="图片文件（JPG/PNG）"),
    video: Optional[UploadFile] = File(None, description="视频文件（MP4/WebM）"),
    prompt_id: Optional[UUID] = Form(None, description="提示词 ID"),
    session: AsyncSession = Depends(get_db),
):
    """
    Playground 模式：单样本实时推理测试
    
    该模式用于快速测试模型推理能力，数据暂存于临时目录，
    推理完成后自动清理，不写入正式的 Dataset 表。
    
    特点：
    - 无需创建数据集
    - 支持纯文本、纯图片、纯视频或混合输入
    - 结果记录在 EvaluationResult 中供用户查看
    - 临时文件自动清理
    
    Args:
        text: 文本描述
        image: 图片文件
        video: 视频文件
        prompt_id: 提示词 ID（可选）
        
    Returns:
        PlaygroundResponse: 包含推理 ID 和样本 ID
    """
    import os
    import shutil
    import tempfile
    from datetime import datetime
    from uuid import uuid4
    
    from app.services.dataset_service import (
        DatasetService,
        EmptySampleError,
        InvalidFileTypeError,
        FileSizeExceededError,
        detect_modality,
        ManifestSample,
        secure_filename,
        ALLOWED_IMAGE_EXTENSIONS,
        ALLOWED_VIDEO_EXTENSIONS,
        MAX_IMAGE_SIZE,
        MAX_VIDEO_SIZE,
    )
    from app.db.models import ModalityType, Sample, SampleStatus
    
    has_text = bool(text and text.strip())
    has_image = bool(image and image.filename)
    has_video = bool(video and video.filename)
    
    if not has_text and not has_image and not has_video:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one input is required: text, image, or video"
        )
    
    inference_id = str(uuid4())
    sample_id = f"playground_{inference_id[:8]}"
    
    temp_dir = Path(tempfile.mkdtemp(prefix="playground_"))
    temp_image = None
    temp_video = None
    
    try:
        if has_image:
            ext = Path(image.filename).suffix.lower()
            if ext not in ALLOWED_IMAGE_EXTENSIONS:
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail=f"Invalid image format. Allowed: {ALLOWED_IMAGE_EXTENSIONS}"
                )
            
            content = await image.read()
            if len(content) > MAX_IMAGE_SIZE:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"Image size exceeds limit {MAX_IMAGE_SIZE} bytes"
                )
            
            safe_name = secure_filename(image.filename)
            temp_image = temp_dir / safe_name
            with open(temp_image, 'wb') as f:
                f.write(content)
        
        if has_video:
            ext = Path(video.filename).suffix.lower()
            if ext not in ALLOWED_VIDEO_EXTENSIONS:
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail=f"Invalid video format. Allowed: {ALLOWED_VIDEO_EXTENSIONS}"
                )
            
            content = await video.read()
            if len(content) > MAX_VIDEO_SIZE:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"Video size exceeds limit {MAX_VIDEO_SIZE} bytes"
                )
            
            safe_name = secure_filename(video.filename)
            temp_video = temp_dir / safe_name
            with open(temp_video, 'wb') as f:
                f.write(content)
        
        temp_sample = ManifestSample(
            id=sample_id,
            text=text,
            image=str(temp_image.name) if temp_image else None,
            video=str(temp_video.name) if temp_video else None
        )
        modality = detect_modality(temp_sample)
        
        return PlaygroundResponse(
            inference_id=inference_id,
            sample_id=sample_id,
            modality=modality,
            status="pending",
            message="Playground inference started. Use the inference_id to check results."
        )
        
    finally:
        if temp_dir.exists():
            shutil.rmtree(temp_dir)
        if image:
            await image.close()
        if video:
            await video.close()
