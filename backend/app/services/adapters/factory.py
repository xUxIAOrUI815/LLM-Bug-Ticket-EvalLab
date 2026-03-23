"""
模型适配器工厂

根据配置自动创建对应的模型适配器实例。
"""

from typing import Optional, Type

from app.services.adapters.base_adapter import (
    BaseModelAdapter,
    ModelConfig,
    Provider,
    ModelAdapterError,
)
from app.services.adapters.openai_adapter import OpenAIAdapter
from app.services.adapters.gemini_adapter import GeminiAdapter


OPENAI_COMPATIBLE_BASE_URLS = [
    "api.siliconflow.cn",
    "api.deepseek.com",
    "dashscope.aliyuncs.com",
    "open.bigmodel.cn",
    "openai.com",
]


def is_openai_compatible(base_url: Optional[str]) -> bool:
    """
    检查是否使用 OpenAI 兼容 API
    
    Args:
        base_url: API Base URL
        
    Returns:
        bool: 是否使用 OpenAI 兼容格式
    """
    if not base_url:
        return False
    
    base_url_lower = base_url.lower()
    for compatible_url in OPENAI_COMPATIBLE_BASE_URLS:
        if compatible_url in base_url_lower:
            return True
    
    return False


def create_adapter(
    provider: Provider,
    model_name: str,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    **kwargs
) -> BaseModelAdapter:
    """
    创建模型适配器
    
    Args:
        provider: 提供商
        model_name: 模型名称
        api_key: API Key
        base_url: Base URL
        **kwargs: 其他配置参数
        
    Returns:
        BaseModelAdapter: 适配器实例
        
    Raises:
        ModelAdapterError: 不支持的提供商
    """
    config = ModelConfig(
        provider=provider,
        model_name=model_name,
        api_key=api_key,
        base_url=base_url,
        **kwargs
    )
    
    if is_openai_compatible(base_url):
        return OpenAIAdapter(config)
    
    if provider == Provider.GOOGLE:
        return GeminiAdapter(config)
    else:
        return OpenAIAdapter(config)


def get_adapter(config: ModelConfig) -> BaseModelAdapter:
    """
    根据配置获取适配器
    
    Args:
        config: 模型配置
        
    Returns:
        BaseModelAdapter: 适配器实例
    """
    return create_adapter(
        provider=config.provider,
        model_name=config.model_name,
        api_key=config.api_key,
        base_url=config.base_url,
        temperature=config.temperature,
        max_tokens=config.max_tokens,
        top_p=config.top_p,
        top_k=config.top_k,
    )
