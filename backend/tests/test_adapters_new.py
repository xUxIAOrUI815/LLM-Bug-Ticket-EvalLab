"""
模型适配器测试

测试多模型适配器的功能：
- Payload 构建正确性
- 模态降级逻辑
- 视觉能力检测
- 错误处理
"""

import os
import json
import tempfile
from unittest.mock import Mock, patch, MagicMock

import pytest

from app.services.adapters.base_adapter import (
    BaseModelAdapter,
    ModelResponse,
    MediaInput,
    ModelConfig,
    Provider,
    ModelAdapterError,
    RateLimitError,
    VisionNotSupportedError,
    is_vision_supported,
    extract_frames_from_video,
    encode_image_to_base64,
    VISION_SUPPORTED_MODELS,
)
from app.services.adapters.openai_adapter import OpenAIAdapter
from app.services.adapters.gemini_adapter import GeminiAdapter
from app.services.adapters.factory import create_adapter, get_adapter


class TestVisionSupport:
    """视觉能力检测测试"""
    
    def test_openai_vision_models(self):
        """Case: OpenAI 视觉模型"""
        assert is_vision_supported(Provider.OPENAI, "gpt-4o") == True
        assert is_vision_supported(Provider.OPENAI, "gpt-4o-mini") == True
        assert is_vision_supported(Provider.OPENAI, "gpt-4-vision-preview") == True
    
    def test_openai_text_only_models(self):
        """Case: OpenAI 纯文本模型"""
        assert is_vision_supported(Provider.OPENAI, "gpt-3.5-turbo") == False
        assert is_vision_supported(Provider.OPENAI, "gpt-4") == False
    
    def test_gemini_vision_models(self):
        """Case: Gemini 视觉模型"""
        assert is_vision_supported(Provider.GOOGLE, "gemini-1.5-pro") == True
        assert is_vision_supported(Provider.GOOGLE, "gemini-2.0-flash") == True
    
    def test_deepseek_vision_models(self):
        """Case: DeepSeek 视觉模型"""
        assert is_vision_supported(Provider.DEEPSEEK, "deepseek-vl") == True
        assert is_vision_supported(Provider.DEEPSEEK, "deepseek-chat") == False
    
    def test_qwen_vision_models(self):
        """Case: Qwen 视觉模型"""
        assert is_vision_supported(Provider.QWEN, "qwen-vl-max") == True
        assert is_vision_supported(Provider.QWEN, "qwen2.5-vl") == True
        assert is_vision_supported(Provider.QWEN, "qwen-turbo") == False
    
    def test_glm_vision_models(self):
        """Case: GLM 视觉模型"""
        assert is_vision_supported(Provider.GLM, "glm-4v") == True
        assert is_vision_supported(Provider.GLM, "glm-4") == False


class TestOpenAIAdapterPayload:
    """OpenAI 适配器 Payload 构建测试"""
    
    def setup(self):
        """设置测试配置"""
        self.config = ModelConfig(
            provider=Provider.OPENAI,
            model_name="gpt-4o",
            api_key="test-key",
        )
        self.adapter = OpenAIAdapter(self.config)
    
    def test_build_text_only_messages(self):
        """Case: 纯文本消息"""
        messages = self.adapter._build_messages("Hello, world!")
        
        assert len(messages) == 1
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] == "Hello, world!"
    
    def test_build_messages_with_images(self, tmp_path):
        """Case: 带图片的消息"""
        image_path = tmp_path / "test.png"
        with open(image_path, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01")
        
        media = MediaInput(image_paths=[str(image_path)])
        messages = self.adapter._build_messages("Describe this image", media)
        
        assert len(messages) == 1
        content = messages[0]["content"]
        
        text_parts = [p for p in content if isinstance(p, dict) and p.get("type") == "text"]
        image_parts = [p for p in content if isinstance(p, dict) and p.get("type") == "image_url"]
        
        assert len(text_parts) == 1
        assert text_parts[0]["text"] == "Describe this image"
        assert len(image_parts) == 1
    
    def test_build_messages_with_multiple_images(self, tmp_path):
        """Case: 多张图片的消息"""
        image_paths = []
        for i in range(3):
                path = tmp_path / f"test_{i}.png"
                with open(path, "wb") as f:
                    f.write(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01")
                image_paths.append(str(path))
        
        media = MediaInput(image_paths=image_paths)
        messages = self.adapter._build_messages("Describe these images", media)
        
        content = messages[0]["content"]
        image_parts = [p for p in content if isinstance(p, dict) and p.get("type") == "image_url"]
        
        assert len(image_parts) == 3
    
    def test_supports_video(self):
        """Case: OpenAI 不支持原生视频"""
        assert self.adapter.supports_video() == False
    
    def test_prepare_media_with_video(self, tmp_path):
        """Case: 视频自动抽帧"""
        video_path = tmp_path / "test.mp4"
        with open(video_path, "wb") as f:
            f.write(b"\x00\x00\x00\x20ftypmp42" + b"\x00" * 100)
        
        with patch("app.services.adapters.base_adapter.extract_frames_from_video") as mock_extract:
            mock_extract.return_value = [str(tmp_path / "frame_0.jpg")]
            
            media = MediaInput(video_path=str(video_path))
            prepared = self.adapter._prepare_media(media)
            
            assert prepared.video_path is None
            assert len(prepared.image_paths) == 1


class TestOpenAIAdapterProviders:
    """不同提供商的 OpenAI 兼容适配器测试"""
    
    def test_deepseek_adapter(self):
        """Case: DeepSeek 适配器"""
        config = ModelConfig(
            provider=Provider.DEEPSEEK,
            model_name="deepseek-chat",
            api_key="test-key",
        )
        adapter = OpenAIAdapter(config)
        
        assert adapter._get_base_url() == "https://api.deepseek.com/v1"
    
    def test_qwen_adapter(self):
        """Case: Qwen 适配器"""
        config = ModelConfig(
            provider=Provider.QWEN,
            model_name="qwen-vl-max",
            api_key="test-key",
        )
        adapter = OpenAIAdapter(config)
        
        assert adapter._get_base_url() == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    
    def test_glm_adapter(self):
        """Case: GLM 适配器"""
        config = ModelConfig(
            provider=Provider.GLM,
            model_name="glm-4v",
            api_key="test-key",
        )
        adapter = OpenAIAdapter(config)
        
        assert adapter._get_base_url() == "https://open.bigmodel.cn/api/paas/v4"
    
    def test_custom_base_url(self):
        """Case: 自定义 Base URL"""
        custom_url = "https://custom-api.example.com/v1"
        config = ModelConfig(
            provider=Provider.CUSTOM,
            model_name="custom-model",
            api_key="test-key",
            base_url=custom_url,
        )
        adapter = OpenAIAdapter(config)
        
        assert adapter._get_base_url() == custom_url


class TestVisionNotSupported:
    """视觉不支持错误测试"""
    
    def test_text_model_with_image_raises_error(self):
        """Case: 纯文本模型传入图片报错"""
        config = ModelConfig(
            provider=Provider.DEEPSEEK,
            model_name="deepseek-chat",
            api_key="test-key",
        )
        adapter = OpenAIAdapter(config)
        
        media = MediaInput(text="test", image_paths=["test.png"])
        
        with pytest.raises(VisionNotSupportedError) as exc_info:
            adapter._prepare_media(media)
        
        assert "does not support vision" in str(exc_info.value)
        assert "qwen-vl-max" in str(exc_info.value)


class TestGeminiAdapter:
    """Gemini 适配器测试"""
    
    def test_supports_video(self):
        """Case: Gemini 支持原生视频"""
        config = ModelConfig(
            provider=Provider.GOOGLE,
            model_name="gemini-1.5-pro",
            api_key="test-key",
        )
        adapter = GeminiAdapter(config)
        
        assert adapter.supports_video() == True
        assert adapter.supports_vision() == True
    
    def test_gemini_config(self):
        """Case: Gemini 配置"""
        config = ModelConfig(
            provider=Provider.GOOGLE,
            model_name="gemini-2.0-flash",
            api_key="test-key",
        )
        adapter = GeminiAdapter(config)
        
        assert adapter.config.provider == Provider.GOOGLE
        assert adapter.config.model_name == "gemini-2.0-flash"


class TestAdapterFactory:
    """适配器工厂测试"""
    
    def test_create_openai_adapter(self):
        """Case: 创建 OpenAI 适配器"""
        adapter = create_adapter(
            provider=Provider.OPENAI,
            model_name="gpt-4o",
            api_key="test-key",
        )
        
        assert isinstance(adapter, OpenAIAdapter)
    
    def test_create_gemini_adapter(self):
        """Case: 创建 Gemini 适配器"""
        adapter = create_adapter(
            provider=Provider.GOOGLE,
            model_name="gemini-1.5-pro",
            api_key="test-key",
        )
        
        assert isinstance(adapter, GeminiAdapter)
    
    def test_create_deepseek_adapter(self):
        """Case: 创建 DeepSeek 适配器（使用 OpenAI 兼容）"""
        adapter = create_adapter(
            provider=Provider.DEEPSEEK,
            model_name="deepseek-chat",
            api_key="test-key",
        )
        
        assert isinstance(adapter, OpenAIAdapter)
        assert adapter.config.provider == Provider.DEEPSEEK
    
    def test_get_adapter(self):
        """Case: 通过配置获取适配器"""
        config = ModelConfig(
            provider=Provider.QWEN,
            model_name="qwen-vl-max",
            api_key="test-key",
        )
        
        adapter = get_adapter(config)
        
        assert isinstance(adapter, OpenAIAdapter)


class TestModelResponse:
    """模型响应测试"""
    
    def test_response_parsing(self):
        """Case: 响应解析"""
        adapter = OpenAIAdapter(ModelConfig(
            provider=Provider.OPENAI,
            model_name="gpt-4o",
            api_key="test-key",
        ))
        
        json_output = '{"title": "Test Bug", "severity": "high"}'
        parsed = adapter._parse_response(json_output)
        
        assert parsed == {"title": "Test Bug", "severity": "high"}
    
    def test_response_parsing_with_markdown(self):
        """Case: Markdown 代码块解析"""
        adapter = OpenAIAdapter(ModelConfig(
            provider=Provider.OPENAI,
            model_name="gpt-4o",
            api_key="test-key",
        ))
        
        markdown_output = '''Here is the result:
```json
{
    "title": "Test Bug",
    "steps": ["Step 1", "Step 2"]
}
```
        '''
        parsed = adapter._parse_response(markdown_output)
        
        assert parsed == {"title": "Test Bug", "steps": ["Step 1", "Step 2"]}
    
    def test_response_parsing_embedded_json(self):
        """Case: 嵌入式 JSON 解析"""
        adapter = OpenAIAdapter(ModelConfig(
            provider=Provider.OPENAI,
            model_name="gpt-4o",
            api_key="test-key",
        ))
        
        text_output = '''Some text before {"key": "value"} some text after'''
        parsed = adapter._parse_response(text_output)
        
        assert parsed == {"key": "value"}


class TestMediaInput:
    """媒体输入测试"""
    
    def test_text_only_media(self):
        """Case: 纯文本媒体"""
        media = MediaInput(text="Bug description")
        
        assert media.video_path is None
        assert len(media.image_paths) == 0
        assert media.text == "Bug description"
    
    def test_video_media(self):
        """Case: 视频媒体"""
        media = MediaInput(video_path="/path/to/video.mp4")
        
        assert media.video_path == "/path/to/video.mp4"
    
    def test_mixed_media(self):
        """Case: 混合媒体"""
        media = MediaInput(
            video_path="/path/to/video.mp4",
            image_paths=["/path/to/image1.png", "/path/to/image2.png"],
            text="Bug description"
        )
        
        assert media.video_path == "/path/to/video.mp4"
        assert len(media.image_paths) == 2
        assert media.text == "Bug description"
