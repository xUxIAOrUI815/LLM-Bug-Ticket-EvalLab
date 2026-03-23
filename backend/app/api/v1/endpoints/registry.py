"""
注册中心 API 路由

提供数据集、提示词、模型的信息查询。
"""

from typing import List
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.services.run_service import RegistryService
from app.schemas import (
    RegistryDataset,
    RegistryPrompt,
    RegistryModel,
    RegistryResponse,
)

router = APIRouter(prefix="/registry", tags=["Registry"])


@router.get("/datasets", response_model=List[RegistryDataset])
async def list_datasets(
    session: AsyncSession = Depends(get_db),
):
    """
    获取可用数据集列表
    
    Returns:
        List[RegistryDataset]: 数据集列表
    """
    service = RegistryService(session)
    datasets = await service.list_datasets()
    
    return [
        RegistryDataset(
            id=d.id,
            name=d.name,
            version=d.version,
            description=d.description,
            input_type=d.input_type,
            total_samples=d.total_samples,
        )
        for d in datasets
    ]


@router.get("/prompts", response_model=List[RegistryPrompt])
async def list_prompts(
    session: AsyncSession = Depends(get_db),
):
    """
    获取预设提示词版本列表
    
    Returns:
        List[RegistryPrompt]: 提示词列表
    """
    service = RegistryService(session)
    prompts = await service.list_prompts()
    
    return [
        RegistryPrompt(
            id=p.id,
            name=p.name,
            version=p.version,
            description=p.description,
            input_type=p.input_type,
        )
        for p in prompts
    ]


@router.get("/models", response_model=List[RegistryModel])
async def list_models():
    """
    获取系统支持的模型清单
    
    Returns:
        List[RegistryModel]: 模型列表
    """
    service = RegistryService(None)
    models = service.list_models()
    
    return [
        RegistryModel(
            provider=m["provider"],
            name=m["name"],
            display_name=m["display_name"],
            supports_video=m["supports_video"],
            supports_images=m["supports_images"],
            max_tokens=m["max_tokens"],
            description=m["description"],
        )
        for m in models
    ]


@router.get("", response_model=RegistryResponse)
async def get_registry(
    session: AsyncSession = Depends(get_db),
):
    """
    获取注册中心完整信息
    
    Returns:
        RegistryResponse: 包含数据集、提示词、模型的完整信息
    """
    service = RegistryService(session)
    
    datasets = await service.list_datasets()
    prompts = await service.list_prompts()
    models = service.list_models()
    
    return RegistryResponse(
        datasets=[
            RegistryDataset(
                id=d.id,
                name=d.name,
                version=d.version,
                description=d.description,
                input_type=d.input_type,
                total_samples=d.total_samples,
            )
            for d in datasets
        ],
        prompts=[
            RegistryPrompt(
                id=p.id,
                name=p.name,
                version=p.version,
                description=p.description,
                input_type=p.input_type,
            )
            for p in prompts
        ],
        models=[
            RegistryModel(
                provider=m["provider"],
                name=m["name"],
                display_name=m["display_name"],
                supports_video=m["supports_video"],
                supports_images=m["supports_images"],
                max_tokens=m["max_tokens"],
                description=m["description"],
            )
            for m in models
        ],
    )
