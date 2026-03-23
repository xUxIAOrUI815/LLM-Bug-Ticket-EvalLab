"""
数据集管理 API 路由

提供数据集的上传、查询、删除等操作。
支持 ZIP 批量上传和单样本创建。
"""

import os
import shutil
import tempfile
import logging
from pathlib import Path
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.db.models import Dataset, Sample, ModalityType
from app.services.dataset_service import (
    DatasetService,
    DatasetServiceError,
    InvalidManifestError,
    MissingFileError,
    FileSizeExceededError,
    InvalidFileTypeError,
    EmptySampleError,
    IngestionResult,
)
from app.schemas import (
    DatasetRead,
    DatasetListResponse,
    SampleRead,
    SampleListResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/datasets", tags=["Datasets"])


@router.post("/upload", response_model=DatasetRead, status_code=status.HTTP_201_CREATED)
async def upload_dataset(
    file: UploadFile = File(..., description="ZIP 文件，包含 manifest.json 和媒体文件"),
    session: AsyncSession = Depends(get_db),
):
    """
    上传 ZIP 数据集
    
    ZIP 包结构要求：
    - manifest.json（必需）：定义数据集和样本信息
    - 媒体文件：图片（JPG/PNG）或视频（MP4/WebM）
    
    manifest.json 格式：
    ```json
    {
        "name": "数据集名称",
        "version": "1.0.0",
        "description": "描述",
        "samples": [
            {
                "id": "sample_001",
                "text": "Bug 描述文本",
                "image": "screenshot.png",
                "video": "recording.mp4",
                "gold_standard": {...},
                "metadata": {"os": "Windows 11"}
            }
        ]
    }
    ```
    
    限制：
    - ZIP 大小：最大 500MB
    - 图片大小：最大 10MB（JPG/PNG）
    - 视频大小：最大 100MB（MP4/WebM）
    """
    if not file.filename or not file.filename.lower().endswith('.zip'):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only ZIP files are accepted"
        )
    
    temp_file = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix='.zip') as temp_file:
            shutil.copyfileobj(file.file, temp_file)
            temp_path = Path(temp_file.name)
        
        service = DatasetService(session)
        result = await service.ingest_from_zip(temp_path)
        
        dataset = await service.get_dataset(result.dataset_id)
        if not dataset:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve created dataset"
            )
        
        return DatasetRead(
            id=dataset.id,
            name=dataset.name,
            version=dataset.version,
            description=dataset.description,
            storage_path=dataset.storage_path,
            input_type=dataset.input_type,
            total_samples=dataset.total_samples,
            created_at=dataset.created_at,
        )
        
    except FileSizeExceededError as e:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(e)
        )
    except InvalidManifestError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid manifest.json: {e}"
        )
    except MissingFileError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except DatasetServiceError as e:
        logger.error(f"Dataset upload failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Dataset upload failed: {e}"
        )
    finally:
        if temp_file and Path(temp_file.name).exists():
            os.unlink(temp_file.name)
        await file.close()


@router.get("", response_model=DatasetListResponse)
async def list_datasets(
    skip: int = 0,
    limit: int = 100,
    session: AsyncSession = Depends(get_db),
):
    """
    获取数据集列表
    
    Args:
        skip: 跳过数量
        limit: 返回数量限制
        
    Returns:
        DatasetListResponse: 数据集列表
    """
    from sqlalchemy import select, func
    
    count_result = await session.execute(select(func.count(Dataset.id)))
    total = count_result.scalar() or 0
    
    result = await session.execute(
        select(Dataset)
        .order_by(Dataset.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    datasets = list(result.scalars().all())
    
    return DatasetListResponse(
        total=total,
        items=[
            DatasetRead(
                id=d.id,
                name=d.name,
                version=d.version,
                description=d.description,
                storage_path=d.storage_path,
                input_type=d.input_type,
                total_samples=d.total_samples,
                created_at=d.created_at,
            )
            for d in datasets
        ]
    )


@router.get("/{dataset_id}", response_model=DatasetRead)
async def get_dataset(
    dataset_id: UUID,
    session: AsyncSession = Depends(get_db),
):
    """
    获取数据集详情
    
    Args:
        dataset_id: 数据集 ID
        
    Returns:
        DatasetRead: 数据集详情
    """
    service = DatasetService(session)
    dataset = await service.get_dataset(dataset_id)
    
    if not dataset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dataset {dataset_id} not found"
        )
    
    return DatasetRead(
        id=dataset.id,
        name=dataset.name,
        version=dataset.version,
        description=dataset.description,
        storage_path=dataset.storage_path,
        input_type=dataset.input_type,
        total_samples=dataset.total_samples,
        created_at=dataset.created_at,
    )


@router.delete("/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_dataset(
    dataset_id: UUID,
    session: AsyncSession = Depends(get_db),
):
    """
    删除数据集
    
    删除数据集及其所有样本和关联的媒体文件。
    
    Args:
        dataset_id: 数据集 ID
    """
    service = DatasetService(session)
    deleted = await service.delete_dataset(dataset_id)
    
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dataset {dataset_id} not found"
        )


@router.get("/{dataset_id}/samples", response_model=SampleListResponse)
async def list_samples(
    dataset_id: UUID,
    skip: int = 0,
    limit: int = 100,
    session: AsyncSession = Depends(get_db),
):
    """
    获取数据集的样本列表
    
    Args:
        dataset_id: 数据集 ID
        skip: 跳过数量
        limit: 返回数量限制
        
    Returns:
        SampleListResponse: 样本列表
    """
    from sqlalchemy import select, func
    
    service = DatasetService(session)
    dataset = await service.get_dataset(dataset_id)
    
    if not dataset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dataset {dataset_id} not found"
        )
    
    count_result = await session.execute(
        select(func.count(Sample.id)).where(Sample.dataset_id == dataset_id)
    )
    total = count_result.scalar() or 0
    
    result = await session.execute(
        select(Sample)
        .where(Sample.dataset_id == dataset_id)
        .order_by(Sample.sample_index)
        .offset(skip)
        .limit(limit)
    )
    samples = list(result.scalars().all())
    
    return SampleListResponse(
        total=total,
        items=[
            SampleRead(
                id=s.id,
                dataset_id=s.dataset_id,
                sample_id=s.sample_id,
                modality=s.modality,
                input_text=s.input_text,
                image_path=s.image_path,
                video_path=s.video_path,
                status=s.status,
                created_at=s.created_at,
            )
            for s in samples
        ]
    )


@router.post("/{dataset_id}/samples", response_model=SampleRead, status_code=status.HTTP_201_CREATED)
async def create_sample(
    dataset_id: UUID,
    sample_id: str = Form(..., description="样本 ID"),
    text: Optional[str] = Form(None, description="文本输入"),
    image: Optional[UploadFile] = File(None, description="图片文件（JPG/PNG）"),
    video: Optional[UploadFile] = File(None, description="视频文件（MP4/WebM）"),
    session: AsyncSession = Depends(get_db),
):
    """
    创建单个样本
    
    支持纯文本、纯图片、纯视频或混合输入。
    至少需要提供一种输入类型。
    
    Args:
        dataset_id: 数据集 ID
        sample_id: 样本 ID
        text: 文本描述
        image: 图片文件
        video: 视频文件
        
    Returns:
        SampleRead: 创建的样本信息
    """
    service = DatasetService(session)
    dataset = await service.get_dataset(dataset_id)
    
    if not dataset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dataset {dataset_id} not found"
        )
    
    temp_image = None
    temp_video = None
    
    try:
        if image and image.filename:
            with tempfile.NamedTemporaryFile(delete=False, suffix=Path(image.filename).suffix) as f:
                shutil.copyfileobj(image.file, f)
                temp_image = Path(f.name)
        
        if video and video.filename:
            with tempfile.NamedTemporaryFile(delete=False, suffix=Path(video.filename).suffix) as f:
                shutil.copyfileobj(video.file, f)
                temp_video = Path(f.name)
        
        sample = await service.create_single_sample(
            dataset_id=dataset_id,
            sample_id=sample_id,
            text=text,
            image_file=temp_image,
            video_file=temp_video,
        )
        
        return SampleRead(
            id=sample.id,
            dataset_id=sample.dataset_id,
            sample_id=sample.sample_id,
            modality=sample.modality,
            input_text=sample.input_text,
            image_path=sample.image_path,
            video_path=sample.video_path,
            status=sample.status,
            created_at=sample.created_at,
        )
        
    except EmptySampleError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except FileSizeExceededError as e:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(e)
        )
    except InvalidFileTypeError as e:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=str(e)
        )
    finally:
        if temp_image and temp_image.exists():
            os.unlink(temp_image)
        if temp_video and temp_video.exists():
            os.unlink(temp_video)
        if image:
            await image.close()
        if video:
            await video.close()
