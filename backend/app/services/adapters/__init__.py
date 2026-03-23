"""
模型适配器模块

实现统一的多模型调用接口，支持：
- OpenAI 全系列
- Google Gemini 全系列
- DeepSeek、Qwen-VL、GLM-4V 等国产模型

设计原则：
1. 统一 SDK：OpenAI 兼容模型使用官方 Python SDK
2. 多模态编排：自动处理视频转图片序列
3. 安全性：API Key 不写入日志
"""

from app.services.adapters.base_adapter import (
    BaseModelAdapter,
    ModelResponse,
    MediaInput,
    ModelAdapterError,
    RateLimitError,
    ModelAPIError,
    VisionNotSupportedError,
    Provider,
    ModelConfig,
    is_vision_supported,
    encode_image_to_base64,
    get_image_mime_type,
)
from app.services.adapters.openai_adapter import OpenAIAdapter
from app.services.adapters.factory import get_adapter, create_adapter

try:
    from app.services.adapters.gemini_adapter import GeminiAdapter
except ImportError:
    GeminiAdapter = None

__all__ = [
    "BaseModelAdapter",
    "ModelResponse",
    "MediaInput",
    "ModelConfig",
    "ModelAdapterError",
    "RateLimitError",
    "ModelAPIError",
    "VisionNotSupportedError",
    "Provider",
    "GeminiAdapter",
    "OpenAIAdapter",
    "get_adapter",
    "create_adapter",
    "is_vision_supported",
    "encode_image_to_base64",
    "get_image_mime_type",
]
