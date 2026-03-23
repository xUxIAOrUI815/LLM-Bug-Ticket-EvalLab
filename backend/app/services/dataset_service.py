"""
Dataset Service - 数据集管理服务

实现多模态数据摄入层：
- ZIP 批量上传处理
- 单样本 Playground 模式
- 文件存储管理
- 模态类型自动检测

设计原则：
1. 原子性操作：ZIP 上传失败时清理临时文件
2. 安全性：文件名 secure_filename 处理
3. 模态无关：支持纯文本、纯图片、纯视频、混合输入
"""

import os
import json
import shutil
import hashlib
import logging
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
from uuid import UUID, uuid4
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Dataset, Sample, ModalityType, SampleStatus

logger = logging.getLogger(__name__)


ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png'}
ALLOWED_VIDEO_EXTENSIONS = {'.mp4', '.webm'}
MAX_ZIP_SIZE = 500 * 1024 * 1024
MAX_IMAGE_SIZE = 10 * 1024 * 1024
MAX_VIDEO_SIZE = 100 * 1024 * 1024


class DatasetServiceError(Exception):
    """Dataset Service 基础异常"""
    pass


class InvalidManifestError(DatasetServiceError):
    """manifest.json 格式错误"""
    pass


class MissingFileError(DatasetServiceError):
    """ZIP 中引用的文件不存在"""
    pass


class FileSizeExceededError(DatasetServiceError):
    """文件大小超限"""
    pass


class InvalidFileTypeError(DatasetServiceError):
    """文件类型不支持"""
    pass


class EmptySampleError(DatasetServiceError):
    """样本无任何输入内容"""
    pass


@dataclass
class ManifestSample:
    """manifest.json 中的样本定义"""
    id: str
    text: Optional[str] = None
    image: Optional[str] = None
    video: Optional[str] = None
    gold_standard: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class Manifest:
    """manifest.json 结构"""
    name: str
    version: str = "1.0.0"
    description: Optional[str] = None
    samples: List[ManifestSample] = field(default_factory=list)


@dataclass
class IngestionResult:
    """数据摄入结果"""
    dataset_id: UUID
    name: str
    total_samples: int
    samples_created: int
    errors: List[str] = field(default_factory=list)


def secure_filename(filename: str) -> str:
    """
    安全文件名处理
    
    移除路径遍历字符，保留安全的文件名
    """
    if not filename:
        return ""
    
    filename = os.path.basename(filename)
    
    dangerous_chars = ['..', '/', '\\', '\x00']
    for char in dangerous_chars:
        filename = filename.replace(char, '_')
    
    return filename.strip()


def detect_modality(sample: ManifestSample) -> str:
    """
    检测样本的模态类型
    
    Args:
        sample: 样本定义
        
    Returns:
        ModalityType 枚举值
    """
    has_text = bool(sample.text and sample.text.strip())
    has_image = bool(sample.image)
    has_video = bool(sample.video)
    
    media_count = sum([has_image, has_video])
    
    if media_count > 1 or (has_text and media_count >= 1):
        return ModalityType.MIXED.value
    elif has_video:
        return ModalityType.VIDEO.value
    elif has_image:
        return ModalityType.IMAGE.value
    else:
        return ModalityType.TEXT.value


def validate_file_extension(filename: str, allowed_extensions: set) -> bool:
    """验证文件扩展名"""
    ext = Path(filename).suffix.lower()
    return ext in allowed_extensions


class DatasetService:
    """
    数据集管理服务
    
    提供数据集的创建、上传、样本管理等功能。
    """
    
    def __init__(self, session: AsyncSession, storage_base: Optional[Path] = None):
        """
        初始化服务
        
        Args:
            session: 异步数据库会话
            storage_base: 存储根目录，默认为 backend/data/uploads
        """
        self.session = session
        self.storage_base = storage_base or Path(__file__).parent.parent.parent / "data" / "uploads"
        self.storage_base.mkdir(parents=True, exist_ok=True)
    
    def _get_dataset_storage_path(self, dataset_id: UUID) -> Path:
        """获取数据集存储路径"""
        return self.storage_base / "datasets" / str(dataset_id)
    
    def _get_sample_storage_path(self, dataset_id: UUID, sample_id: str) -> Path:
        """获取样本存储路径"""
        return self._get_dataset_storage_path(dataset_id) / sample_id
    
    def _parse_manifest(self, manifest_path: Path) -> Manifest:
        """
        解析 manifest.json
        
        Args:
            manifest_path: manifest.json 文件路径
            
        Returns:
            Manifest 对象
            
        Raises:
            InvalidManifestError: manifest 格式错误
        """
        try:
            with open(manifest_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            raise InvalidManifestError(f"Invalid JSON format: {e}")
        except FileNotFoundError:
            raise InvalidManifestError("manifest.json not found in ZIP package")
        
        if 'name' not in data:
            raise InvalidManifestError("manifest.json must contain 'name' field")
        
        if 'samples' not in data:
            raise InvalidManifestError("manifest.json must contain 'samples' field")
        
        samples = []
        for idx, s in enumerate(data.get('samples', [])):
            if 'id' not in s:
                raise InvalidManifestError(f"Sample at index {idx} missing 'id' field")
            
            sample = ManifestSample(
                id=str(s['id']),
                text=s.get('text'),
                image=s.get('image'),
                video=s.get('video'),
                gold_standard=s.get('gold_standard'),
                metadata=s.get('metadata')
            )
            samples.append(sample)
        
        return Manifest(
            name=data['name'],
            version=data.get('version', '1.0.0'),
            description=data.get('description'),
            samples=samples
        )
    
    def _validate_sample_files(
        self,
        sample: ManifestSample,
        extract_dir: Path
    ) -> Tuple[Optional[str], Optional[str], List[str]]:
        """
        验证样本引用的文件是否存在且有效
        
        Args:
            sample: 样本定义
            extract_dir: ZIP 解压目录
            
        Returns:
            (image_relative_path, video_relative_path, errors)
        """
        errors = []
        image_path = None
        video_path = None
        
        has_text = bool(sample.text and sample.text.strip())
        has_image = bool(sample.image)
        has_video = bool(sample.video)
        
        if not has_text and not has_image and not has_video:
            errors.append(f"Sample {sample.id}: No input content (text, image, or video required)")
            return None, None, errors
        
        if sample.image:
            safe_name = secure_filename(sample.image)
            full_path = extract_dir / safe_name
            
            if not full_path.exists():
                errors.append(f"Sample {sample.id}: Image file '{sample.image}' not found in ZIP")
            elif not validate_file_extension(safe_name, ALLOWED_IMAGE_EXTENSIONS):
                errors.append(f"Sample {sample.id}: Invalid image format. Allowed: {ALLOWED_IMAGE_EXTENSIONS}")
            else:
                file_size = full_path.stat().st_size
                if file_size > MAX_IMAGE_SIZE:
                    errors.append(f"Sample {sample.id}: Image size {file_size} exceeds limit {MAX_IMAGE_SIZE}")
                else:
                    image_path = safe_name
        
        if sample.video:
            safe_name = secure_filename(sample.video)
            full_path = extract_dir / safe_name
            
            if not full_path.exists():
                errors.append(f"Sample {sample.id}: Video file '{sample.video}' not found in ZIP")
            elif not validate_file_extension(safe_name, ALLOWED_VIDEO_EXTENSIONS):
                errors.append(f"Sample {sample.id}: Invalid video format. Allowed: {ALLOWED_VIDEO_EXTENSIONS}")
            else:
                file_size = full_path.stat().st_size
                if file_size > MAX_VIDEO_SIZE:
                    errors.append(f"Sample {sample.id}: Video size {file_size} exceeds limit {MAX_VIDEO_SIZE}")
                else:
                    video_path = safe_name
        
        return image_path, video_path, errors
    
    async def ingest_from_zip(
        self,
        zip_file_path: Path,
        created_by: Optional[str] = None
    ) -> IngestionResult:
        """
        从 ZIP 文件导入数据集
        
        工作流程：
        1. 验证 ZIP 文件大小
        2. 解压到临时目录
        3. 解析 manifest.json
        4. 验证所有样本文件
        5. 创建 Dataset 和 Sample 记录
        6. 移动文件到正式存储目录
        7. 清理临时文件
        
        Args:
            zip_file_path: ZIP 文件路径
            created_by: 创建者标识
            
        Returns:
            IngestionResult: 导入结果
            
        Raises:
            FileSizeExceededError: ZIP 文件过大
            InvalidManifestError: manifest 格式错误
            MissingFileError: 引用的文件不存在
        """
        errors = []
        
        zip_size = zip_file_path.stat().st_size
        if zip_size > MAX_ZIP_SIZE:
            raise FileSizeExceededError(f"ZIP file size {zip_size} exceeds limit {MAX_ZIP_SIZE}")
        
        dataset_id = uuid4()
        temp_dir = Path(tempfile.mkdtemp(prefix="dataset_upload_"))
        
        try:
            with zipfile.ZipFile(zip_file_path, 'r') as zf:
                zf.extractall(temp_dir)
            
            manifest_path = temp_dir / "manifest.json"
            manifest = self._parse_manifest(manifest_path)
            
            all_errors = []
            for sample in manifest.samples:
                _, _, sample_errors = self._validate_sample_files(sample, temp_dir)
                all_errors.extend(sample_errors)
            
            if all_errors:
                raise MissingFileError("\n".join(all_errors))
            
            dataset = Dataset(
                id=dataset_id,
                name=manifest.name,
                version=manifest.version,
                description=manifest.description,
                storage_path=str(self._get_dataset_storage_path(dataset_id)),
                input_type="multimodal",
                total_samples=len(manifest.samples),
                extra_data={"created_by": created_by} if created_by else None
            )
            self.session.add(dataset)
            
            samples_created = 0
            for idx, sample_def in enumerate(manifest.samples):
                image_rel, video_rel, _ = self._validate_sample_files(sample_def, temp_dir)
                
                sample_storage = self._get_sample_storage_path(dataset_id, sample_def.id)
                sample_storage.mkdir(parents=True, exist_ok=True)
                
                final_image_path = None
                final_video_path = None
                
                if image_rel:
                    src = temp_dir / secure_filename(sample_def.image)
                    dst = sample_storage / secure_filename(sample_def.image)
                    shutil.copy2(src, dst)
                    final_image_path = f"{sample_def.id}/{secure_filename(sample_def.image)}"
                
                if video_rel:
                    src = temp_dir / secure_filename(sample_def.video)
                    dst = sample_storage / secure_filename(sample_def.video)
                    shutil.copy2(src, dst)
                    final_video_path = f"{sample_def.id}/{secure_filename(sample_def.video)}"
                
                sample = Sample(
                    dataset_id=dataset_id,
                    sample_id=sample_def.id,
                    modality=detect_modality(sample_def),
                    input_text=sample_def.text,
                    image_path=final_image_path,
                    video_path=final_video_path,
                    sample_metadata=sample_def.metadata,
                    gold_standard=sample_def.gold_standard,
                    sample_index=idx,
                    status=SampleStatus.PENDING.value
                )
                self.session.add(sample)
                samples_created += 1
            
            await self.session.commit()
            
            return IngestionResult(
                dataset_id=dataset_id,
                name=manifest.name,
                total_samples=len(manifest.samples),
                samples_created=samples_created,
                errors=errors
            )
            
        except Exception as e:
            await self.session.rollback()
            dataset_storage = self._get_dataset_storage_path(dataset_id)
            if dataset_storage.exists():
                shutil.rmtree(dataset_storage)
            raise
        finally:
            if temp_dir.exists():
                shutil.rmtree(temp_dir)
    
    async def create_single_sample(
        self,
        dataset_id: UUID,
        sample_id: str,
        text: Optional[str] = None,
        image_file: Optional[Path] = None,
        video_file: Optional[Path] = None,
        gold_standard: Optional[Dict[str, Any]] = None,
        sample_metadata: Optional[Dict[str, Any]] = None
    ) -> Sample:
        """
        创建单个样本
        
        用于 Playground 模式或单样本添加。
        
        Args:
            dataset_id: 数据集 ID
            sample_id: 样本 ID
            text: 文本输入
            image_file: 图片文件路径
            video_file: 视频文件路径
            gold_standard: 标准答案
            sample_metadata: 元数据
            
        Returns:
            创建的 Sample 对象
            
        Raises:
            EmptySampleError: 样本无任何输入
            InvalidFileTypeError: 文件类型不支持
            FileSizeExceededError: 文件大小超限
        """
        has_text = bool(text and text.strip())
        has_image = bool(image_file)
        has_video = bool(video_file)
        
        if not has_text and not has_image and not has_video:
            raise EmptySampleError("Sample must have at least one input: text, image, or video")
        
        sample_storage = self._get_sample_storage_path(dataset_id, sample_id)
        sample_storage.mkdir(parents=True, exist_ok=True)
        
        image_rel_path = None
        video_rel_path = None
        
        if image_file:
            if not validate_file_extension(image_file.name, ALLOWED_IMAGE_EXTENSIONS):
                raise InvalidFileTypeError(f"Invalid image format. Allowed: {ALLOWED_IMAGE_EXTENSIONS}")
            
            file_size = image_file.stat().st_size
            if file_size > MAX_IMAGE_SIZE:
                raise FileSizeExceededError(f"Image size {file_size} exceeds limit {MAX_IMAGE_SIZE}")
            
            safe_name = secure_filename(image_file.name)
            dst = sample_storage / safe_name
            shutil.copy2(image_file, dst)
            image_rel_path = f"{sample_id}/{safe_name}"
        
        if video_file:
            if not validate_file_extension(video_file.name, ALLOWED_VIDEO_EXTENSIONS):
                raise InvalidFileTypeError(f"Invalid video format. Allowed: {ALLOWED_VIDEO_EXTENSIONS}")
            
            file_size = video_file.stat().st_size
            if file_size > MAX_VIDEO_SIZE:
                raise FileSizeExceededError(f"Video size {file_size} exceeds limit {MAX_VIDEO_SIZE}")
            
            safe_name = secure_filename(video_file.name)
            dst = sample_storage / safe_name
            shutil.copy2(video_file, dst)
            video_rel_path = f"{sample_id}/{safe_name}"
        
        temp_sample = ManifestSample(
            id=sample_id,
            text=text,
            image=image_rel_path,
            video=video_rel_path
        )
        
        sample = Sample(
            dataset_id=dataset_id,
            sample_id=sample_id,
            modality=detect_modality(temp_sample),
            input_text=text,
            image_path=image_rel_path,
            video_path=video_rel_path,
            sample_metadata=sample_metadata,
            gold_standard=gold_standard,
            status=SampleStatus.PENDING.value
        )
        
        self.session.add(sample)
        await self.session.commit()
        await self.session.refresh(sample)
        
        return sample
    
    async def get_dataset(self, dataset_id: UUID) -> Optional[Dataset]:
        """获取数据集"""
        result = await self.session.execute(
            select(Dataset).where(Dataset.id == dataset_id)
        )
        return result.scalar_one_or_none()
    
    async def get_samples_by_dataset(self, dataset_id: UUID) -> List[Sample]:
        """获取数据集的所有样本"""
        result = await self.session.execute(
            select(Sample)
            .where(Sample.dataset_id == dataset_id)
            .order_by(Sample.sample_index)
        )
        return list(result.scalars().all())
    
    async def delete_dataset(self, dataset_id: UUID) -> bool:
        """
        删除数据集及其所有样本和文件
        
        Args:
            dataset_id: 数据集 ID
            
        Returns:
            是否删除成功
        """
        dataset = await self.get_dataset(dataset_id)
        if not dataset:
            return False
        
        samples = await self.get_samples_by_dataset(dataset_id)
        for sample in samples:
            await self.session.delete(sample)
        
        await self.session.delete(dataset)
        await self.session.commit()
        
        storage_path = self._get_dataset_storage_path(dataset_id)
        if storage_path.exists():
            shutil.rmtree(storage_path)
        
        return True
    
    def get_full_media_path(self, dataset_id: UUID, relative_path: str) -> Path:
        """
        获取媒体文件的完整路径
        
        Args:
            dataset_id: 数据集 ID
            relative_path: 相对路径
            
        Returns:
            完整文件路径
        """
        return self._get_dataset_storage_path(dataset_id) / relative_path
