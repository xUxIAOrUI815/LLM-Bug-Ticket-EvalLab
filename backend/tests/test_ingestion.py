"""
数据摄入层测试

测试多模态数据摄入功能：
- ZIP 批量上传
- Playground 模式
- 模态检测
- 文件验证
"""

import os
import json
import tempfile
import zipfile
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.db.models import Dataset, Sample, ModalityType, SampleStatus
from app.services.dataset_service import (
    DatasetService,
    InvalidManifestError,
    MissingFileError,
    FileSizeExceededError,
    InvalidFileTypeError,
    EmptySampleError,
    detect_modality,
    secure_filename,
    ManifestSample,
    Manifest,
    ALLOWED_IMAGE_EXTENSIONS,
    ALLOWED_VIDEO_EXTENSIONS,
)


class TestModalityDetection:
    """模态类型检测测试"""
    
    def test_text_only(self):
        """Case: 纯文本样本"""
        sample = ManifestSample(id="001", text="Bug description")
        assert detect_modality(sample) == ModalityType.TEXT.value
    
    def test_image_only(self):
        """Case: 纯图片样本"""
        sample = ManifestSample(id="002", image="screenshot.png")
        assert detect_modality(sample) == ModalityType.IMAGE.value
    
    def test_video_only(self):
        """Case: 纯视频样本"""
        sample = ManifestSample(id="003", video="recording.mp4")
        assert detect_modality(sample) == ModalityType.VIDEO.value
    
    def test_text_and_image(self):
        """Case: 文本+图片混合"""
        sample = ManifestSample(id="004", text="Bug description", image="screenshot.png")
        assert detect_modality(sample) == ModalityType.MIXED.value
    
    def test_text_and_video(self):
        """Case: 文本+视频混合"""
        sample = ManifestSample(id="005", text="Bug description", video="recording.mp4")
        assert detect_modality(sample) == ModalityType.MIXED.value
    
    def test_image_and_video(self):
        """Case: 图片+视频混合"""
        sample = ManifestSample(id="006", image="screenshot.png", video="recording.mp4")
        assert detect_modality(sample) == ModalityType.MIXED.value
    
    def test_all_modalities(self):
        """Case: 全模态混合"""
        sample = ManifestSample(
            id="007",
            text="Bug description",
            image="screenshot.png",
            video="recording.mp4"
        )
        assert detect_modality(sample) == ModalityType.MIXED.value


class TestSecureFilename:
    """安全文件名处理测试"""
    
    def test_normal_filename(self):
        """Case: 正常文件名"""
        assert secure_filename("test.png") == "test.png"
    
    def test_path_traversal(self):
        """Case: 路径遍历攻击"""
        assert secure_filename("../../../etc/passwd") == "passwd"
        assert secure_filename("..\\..\\windows\\system32") == "system32"
    
    def test_null_byte(self):
        """Case: 空字节注入"""
        assert secure_filename("test\x00.png") == "test_.png"
    
    def test_empty_string(self):
        """Case: 空字符串"""
        assert secure_filename("") == ""
    
    def test_dots_in_name(self):
        """Case: 文件名中的点"""
        assert secure_filename("test.file.name.png") == "test.file.name.png"


class TestDatasetService:
    """DatasetService 测试"""
    
    @pytest.fixture
    def temp_storage(self, tmp_path):
        """创建临时存储目录"""
        storage = tmp_path / "uploads"
        storage.mkdir()
        return storage
    
    @pytest.fixture
    def service(self, test_session, temp_storage):
        """创建 DatasetService 实例"""
        return DatasetService(test_session, storage_base=temp_storage)
    
    def test_parse_valid_manifest(self, service, tmp_path):
        """Case: 解析有效的 manifest.json"""
        manifest_content = {
            "name": "Test Dataset",
            "version": "1.0.0",
            "description": "Test description",
            "samples": [
                {
                    "id": "sample_001",
                    "text": "Bug description",
                    "gold_standard": {"title": "Test Bug"}
                }
            ]
        }
        
        manifest_path = tmp_path / "manifest.json"
        with open(manifest_path, 'w', encoding='utf-8') as f:
            json.dump(manifest_content, f)
        
        manifest = service._parse_manifest(manifest_path)
        
        assert manifest.name == "Test Dataset"
        assert manifest.version == "1.0.0"
        assert len(manifest.samples) == 1
        assert manifest.samples[0].id == "sample_001"
    
    def test_parse_missing_name(self, service, tmp_path):
        """Case: manifest 缺少 name 字段"""
        manifest_content = {
            "version": "1.0.0",
            "samples": []
        }
        
        manifest_path = tmp_path / "manifest.json"
        with open(manifest_path, 'w', encoding='utf-8') as f:
            json.dump(manifest_content, f)
        
        with pytest.raises(InvalidManifestError) as exc_info:
            service._parse_manifest(manifest_path)
        
        assert "must contain 'name' field" in str(exc_info.value)
    
    def test_parse_missing_samples(self, service, tmp_path):
        """Case: manifest 缺少 samples 字段"""
        manifest_content = {
            "name": "Test Dataset"
        }
        
        manifest_path = tmp_path / "manifest.json"
        with open(manifest_path, 'w', encoding='utf-8') as f:
            json.dump(manifest_content, f)
        
        with pytest.raises(InvalidManifestError) as exc_info:
            service._parse_manifest(manifest_path)
        
        assert "must contain 'samples' field" in str(exc_info.value)
    
    def test_parse_sample_missing_id(self, service, tmp_path):
        """Case: 样本缺少 id 字段"""
        manifest_content = {
            "name": "Test Dataset",
            "samples": [
                {"text": "Bug description"}
            ]
        }
        
        manifest_path = tmp_path / "manifest.json"
        with open(manifest_path, 'w', encoding='utf-8') as f:
            json.dump(manifest_content, f)
        
        with pytest.raises(InvalidManifestError) as exc_info:
            service._parse_manifest(manifest_path)
        
        assert "missing 'id' field" in str(exc_info.value)
    
    def test_validate_sample_no_content(self, service, tmp_path):
        """Case: 样本无任何输入内容"""
        sample = ManifestSample(id="empty_sample")
        
        _, _, errors = service._validate_sample_files(sample, tmp_path)
        
        assert len(errors) == 1
        assert "No input content" in errors[0]
    
    def test_validate_sample_missing_image(self, service, tmp_path):
        """Case: 样本引用的图片不存在"""
        sample = ManifestSample(id="sample_001", image="nonexistent.png")
        
        _, _, errors = service._validate_sample_files(sample, tmp_path)
        
        assert len(errors) == 1
        assert "not found in ZIP" in errors[0]


class TestZIPIngestion:
    """ZIP 批量上传测试"""
    
    @pytest.fixture
    def temp_storage(self, tmp_path):
        """创建临时存储目录"""
        storage = tmp_path / "uploads"
        storage.mkdir()
        return storage
    
    @pytest.fixture
    def service(self, test_session, temp_storage):
        """创建 DatasetService 实例"""
        return DatasetService(test_session, storage_base=temp_storage)
    
    def create_test_zip(
        self,
        tmp_path: Path,
        manifest: dict,
        files: dict = None
    ) -> Path:
        """
        创建测试用 ZIP 文件
        
        Args:
            tmp_path: 临时目录
            manifest: manifest.json 内容
            files: 额外文件 {filename: content}，content 为 bytes
            
        Returns:
            ZIP 文件路径
        """
        zip_path = tmp_path / "test_dataset.zip"
        
        with zipfile.ZipFile(zip_path, 'w') as zf:
            zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
            
            if files:
                for filename, content in files.items():
                    zf.writestr(filename, content)
        
        return zip_path
    
    @pytest.mark.asyncio
    async def test_ingest_text_only_dataset(self, service, tmp_path):
        """Case: 上传纯文本数据集"""
        manifest = {
            "name": "Text Dataset",
            "version": "1.0.0",
            "samples": [
                {"id": "sample_001", "text": "First bug description"},
                {"id": "sample_002", "text": "Second bug description"},
            ]
        }
        
        zip_path = self.create_test_zip(tmp_path, manifest)
        result = await service.ingest_from_zip(zip_path)
        
        assert result.name == "Text Dataset"
        assert result.total_samples == 2
        assert result.samples_created == 2
        assert len(result.errors) == 0
    
    @pytest.mark.asyncio
    async def test_ingest_missing_manifest(self, service, tmp_path):
        """Case: ZIP 缺少 manifest.json"""
        zip_path = tmp_path / "no_manifest.zip"
        
        with zipfile.ZipFile(zip_path, 'w') as zf:
            zf.writestr("readme.txt", "No manifest here")
        
        with pytest.raises(InvalidManifestError) as exc_info:
            await service.ingest_from_zip(zip_path)
        
        assert "manifest.json not found" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_ingest_missing_referenced_file(self, service, tmp_path):
        """Case: ZIP 中引用的文件不存在"""
        manifest = {
            "name": "Missing File Dataset",
            "samples": [
                {"id": "sample_001", "text": "Bug", "image": "nonexistent.png"}
            ]
        }
        
        zip_path = self.create_test_zip(tmp_path, manifest)
        
        with pytest.raises(MissingFileError) as exc_info:
            await service.ingest_from_zip(zip_path)
        
        assert "not found in ZIP" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_ingest_invalid_image_format(self, service, tmp_path):
        """Case: 无效的图片格式"""
        manifest = {
            "name": "Invalid Format Dataset",
            "samples": [
                {"id": "sample_001", "text": "Bug", "image": "test.gif"}
            ]
        }
        
        files = {"test.gif": b"GIF89a fake gif content"}
        zip_path = self.create_test_zip(tmp_path, manifest, files)
        
        with pytest.raises(MissingFileError) as exc_info:
            await service.ingest_from_zip(zip_path)
        
        assert "Invalid image format" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_ingest_mixed_modality(self, service, tmp_path):
        """Case: 混合模态样本"""
        manifest = {
            "name": "Mixed Dataset",
            "samples": [
                {
                    "id": "sample_001",
                    "text": "Bug description",
                    "image": "screenshot.png",
                    "video": "recording.mp4",
                    "gold_standard": {"title": "Test Bug"}
                }
            ]
        }
        
        files = {
            "screenshot.png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 100,
            "recording.mp4": b"\x00\x00\x00\x20ftypmp42" + b"\x00" * 100
        }
        zip_path = self.create_test_zip(tmp_path, manifest, files)
        
        result = await service.ingest_from_zip(zip_path)
        
        assert result.samples_created == 1
        
        samples = await service.get_samples_by_dataset(result.dataset_id)
        assert len(samples) == 1
        assert samples[0].modality == ModalityType.MIXED.value


class TestSingleSampleCreation:
    """单样本创建测试"""
    
    @pytest.fixture
    def temp_storage(self, tmp_path):
        """创建临时存储目录"""
        storage = tmp_path / "uploads"
        storage.mkdir()
        return storage
    
    @pytest.fixture
    def service(self, test_session, temp_storage):
        """创建 DatasetService 实例"""
        return DatasetService(test_session, storage_base=temp_storage)
    
    @pytest.fixture
    async def test_dataset(self, test_session, temp_storage):
        """创建测试用数据集"""
        from app.db.models import Dataset
        
        dataset = Dataset(
            id=uuid4(),
            name="Test Dataset",
            version="1.0.0",
            storage_path=str(temp_storage / "datasets" / str(uuid4())),
            input_type="multimodal",
            total_samples=0
        )
        test_session.add(dataset)
        await test_session.commit()
        await test_session.refresh(dataset)
        return dataset
    
    @pytest.mark.asyncio
    async def test_create_text_sample(self, service, test_dataset, tmp_path):
        """Case: 创建纯文本样本"""
        sample = await service.create_single_sample(
            dataset_id=test_dataset.id,
            sample_id="text_001",
            text="This is a bug description"
        )
        
        assert sample.modality == ModalityType.TEXT.value
        assert sample.input_text == "This is a bug description"
        assert sample.image_path is None
        assert sample.video_path is None
    
    @pytest.mark.asyncio
    async def test_create_empty_sample_fails(self, service, test_dataset, tmp_path):
        """Case: 创建空样本失败"""
        with pytest.raises(EmptySampleError):
            await service.create_single_sample(
                dataset_id=test_dataset.id,
                sample_id="empty_001"
            )
    
    @pytest.mark.asyncio
    async def test_create_sample_with_image(self, service, test_dataset, tmp_path):
        """Case: 创建带图片的样本"""
        image_path = tmp_path / "test.png"
        image_path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
        
        sample = await service.create_single_sample(
            dataset_id=test_dataset.id,
            sample_id="image_001",
            text="Bug with screenshot",
            image_file=image_path
        )
        
        assert sample.modality == ModalityType.MIXED.value
        assert sample.image_path is not None
    
    @pytest.mark.asyncio
    async def test_create_sample_invalid_image_format(self, service, test_dataset, tmp_path):
        """Case: 无效图片格式"""
        invalid_image = tmp_path / "test.gif"
        invalid_image.write_bytes(b"GIF89a fake content")
        
        with pytest.raises(InvalidFileTypeError):
            await service.create_single_sample(
                dataset_id=test_dataset.id,
                sample_id="invalid_001",
                image_file=invalid_image
            )


class TestPlaygroundEndpoint:
    """Playground 接口测试"""
    
    def test_playground_text_only(self, test_client):
        """Case: Playground 仅文本输入"""
        response = test_client.post(
            "/v1/runs/playground",
            data={"text": "Test bug description"}
        )
        
        assert response.status_code == 201
        data = response.json()
        assert "inference_id" in data
        assert "sample_id" in data
        assert data["modality"] == ModalityType.TEXT.value
    
    def test_playground_no_input_fails(self, test_client):
        """Case: Playground 无输入失败"""
        response = test_client.post("/v1/runs/playground")
        
        assert response.status_code == 422
    
    def test_playground_with_image(self, test_client, tmp_path):
        """Case: Playground 带图片"""
        image_path = tmp_path / "test.png"
        image_path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
        
        with open(image_path, 'rb') as f:
            response = test_client.post(
                "/v1/runs/playground",
                data={"text": "Bug with image"},
                files={"image": ("test.png", f, "image/png")}
            )
        
        assert response.status_code == 201
        data = response.json()
        assert data["modality"] == ModalityType.MIXED.value
    
    def test_playground_invalid_image_format(self, test_client, tmp_path):
        """Case: Playground 无效图片格式"""
        invalid_image = tmp_path / "test.gif"
        invalid_image.write_bytes(b"GIF89a fake content")
        
        with open(invalid_image, 'rb') as f:
            response = test_client.post(
                "/v1/runs/playground",
                files={"image": ("test.gif", f, "image/gif")}
            )
        
        assert response.status_code == 415


class TestDatasetAPI:
    """数据集 API 测试"""
    
    def test_list_datasets(self, test_client):
        """Case: 获取数据集列表"""
        response = test_client.get("/v1/datasets")
        
        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "items" in data
    
    def test_get_nonexistent_dataset(self, test_client):
        """Case: 获取不存在的数据集"""
        fake_id = str(uuid4())
        response = test_client.get(f"/v1/datasets/{fake_id}")
        
        assert response.status_code == 404
    
    def test_upload_invalid_zip(self, test_client, tmp_path):
        """Case: 上传无效 ZIP（缺少 manifest.json）"""
        zip_path = tmp_path / "invalid.zip"
        
        with zipfile.ZipFile(zip_path, 'w') as zf:
            zf.writestr("readme.txt", "No manifest")
        
        with open(zip_path, 'rb') as f:
            response = test_client.post(
                "/v1/datasets/upload",
                files={"file": ("invalid.zip", f, "application/zip")}
            )
        
        assert response.status_code == 400
        assert "manifest.json" in response.json()["detail"]
    
    def test_upload_valid_dataset(self, test_client, tmp_path):
        """Case: 上传有效数据集"""
        manifest = {
            "name": "API Test Dataset",
            "version": "1.0.0",
            "samples": [
                {"id": "sample_001", "text": "Bug description"}
            ]
        }
        
        zip_path = tmp_path / "valid.zip"
        with zipfile.ZipFile(zip_path, 'w') as zf:
            zf.writestr("manifest.json", json.dumps(manifest))
        
        with open(zip_path, 'rb') as f:
            response = test_client.post(
                "/v1/datasets/upload",
                files={"file": ("valid.zip", f, "application/zip")}
            )
        
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "API Test Dataset"
        assert data["total_samples"] == 1
