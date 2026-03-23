"""
模型适配器单元测试

测试 GeminiAdapter 和 OpenAIAdapter 的基本功能。
使用 Mock 避免实际 API 调用。
"""

import pytest
from unittest.mock import Mock, patch, AsyncMock
import json

from app.services.adapters import (
    BaseModelAdapter,
    GeminiAdapter,
    OpenAIAdapter,
    ModelAdapterFactory,
    ModelResponse,
    MediaInput,
)
from app.services.evaluator.metrics import (
    calculate_hard_metrics,
    check_schema_validity,
    calculate_field_match_rate,
    calculate_severity_alignment,
    calculate_step_similarity,
)


@pytest.mark.unit
class TestAdapterFactory:
    """适配器工厂测试"""
    
    def test_create_gemini_adapter(self):
        """测试创建 Gemini 适配器"""
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test_key'}):
            adapter = ModelAdapterFactory.create('gemini', 'gemini-2.0-flash-exp')
            assert isinstance(adapter, GeminiAdapter)
            assert adapter.model_name == 'gemini-2.0-flash-exp'
    
    def test_create_openai_adapter(self):
        """测试创建 OpenAI 适配器"""
        with patch.dict('os.environ', {'OPENAI_API_KEY': 'test_key'}):
            adapter = ModelAdapterFactory.create('openai', 'gpt-4o')
            assert isinstance(adapter, OpenAIAdapter)
            assert adapter.model_name == 'gpt-4o'
    
    def test_unsupported_provider(self):
        """测试不支持的提供商"""
        with pytest.raises(ValueError) as exc_info:
            ModelAdapterFactory.create('anthropic', 'claude-3')
        assert 'Unsupported model provider' in str(exc_info.value)


@pytest.mark.unit
class TestGeminiAdapter:
    """Gemini 适配器测试"""
    
    @pytest.mark.asyncio
    async def test_supports_video(self):
        """测试视频支持"""
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test_key'}):
            adapter = GeminiAdapter()
            assert adapter.supports_video() is True
    
    @pytest.mark.asyncio
    async def test_parse_response_json(self):
        """测试 JSON 解析"""
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test_key'}):
            adapter = GeminiAdapter()
            
            raw = '{"title": "Test", "severity": "high"}'
            parsed = adapter._parse_response(raw)
            
            assert parsed is not None
            assert parsed['title'] == 'Test'
            assert parsed['severity'] == 'high'
    
    @pytest.mark.asyncio
    async def test_parse_response_markdown(self):
        """测试 Markdown 解析"""
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test_key'}):
            adapter = GeminiAdapter()
            
            raw = '''```json
{"title": "Test", "severity": "high"}
```'''
            parsed = adapter._parse_response(raw)
            
            assert parsed is not None
            assert parsed['title'] == 'Test'
    
    @pytest.mark.asyncio
    async def test_parse_invalid_json(self):
        """测试无效 JSON 解析"""
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test_key'}):
            adapter = GeminiAdapter()
            
            raw = 'This is not JSON'
            parsed = adapter._parse_response(raw)
            
            assert parsed is None


@pytest.mark.unit
class TestOpenAIAdapter:
    """OpenAI 适配器测试"""
    
    @pytest.mark.asyncio
    async def test_supports_video(self):
        """测试视频支持"""
        with patch.dict('os.environ', {'OPENAI_API_KEY': 'test_key'}):
            adapter = OpenAIAdapter()
            assert adapter.supports_video() is False
    
    @pytest.mark.asyncio
    async def test_prepare_media_video_to_frames(self):
        """测试视频转帧"""
        with patch.dict('os.environ', {'OPENAI_API_KEY': 'test_key'}):
            adapter = OpenAIAdapter()
            
            media = MediaInput(video_path="/fake/path/video.mp4")
            prepared = adapter._prepare_media(media)
            
            assert prepared is not None


@pytest.mark.unit
class TestMediaInput:
    """媒体输入测试"""
    
    def test_media_input_creation(self):
        """测试媒体输入创建"""
        media = MediaInput(
            video_path="/path/to/video.mp4",
            text="Test description"
        )
        
        assert media.video_path == "/path/to/video.mp4"
        assert media.text == "Test description"
    
    def test_media_input_images(self):
        """测试图片输入"""
        media = MediaInput(
            image_paths=["/path/to/image1.jpg", "/path/to/image2.jpg"]
        )
        
        assert len(media.image_paths) == 2


@pytest.mark.unit
class TestModelResponse:
    """模型响应测试"""
    
    def test_model_response_creation(self):
        """测试模型响应创建"""
        response = ModelResponse(
            success=True,
            raw_output='{"title": "test"}',
            parsed_output={"title": "test"},
            token_usage={"total_token_count": 100},
            latency_ms=1000.0,
            model_name="test-model"
        )
        
        assert response.success is True
        assert response.parsed_output["title"] == "test"
        assert response.token_usage["total_token_count"] == 100
