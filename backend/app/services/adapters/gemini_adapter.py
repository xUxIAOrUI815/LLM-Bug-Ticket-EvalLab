"""
Google Gemini 模型适配器

封装 Google Generative AI SDK，支持 Gemini 1.5/2.0 系列模型。
原生支持视频输入。
"""

import os
import time
import logging
import asyncio
from typing import Optional, List, Dict, Any

from app.services.adapters.base_adapter import (
    BaseModelAdapter,
    ModelResponse,
    MediaInput,
    ModelConfig,
    ModelAdapterError,
    RateLimitError,
    ModelAPIError,
    VisionNotSupportedError,
    Provider,
    is_vision_supported,
    encode_image_to_base64,
    get_image_mime_type,
)

logger = logging.getLogger(__name__)

try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False
    logger.warning("google-generativeai not installed. Gemini adapter will not be available.")


class GeminiAdapter(BaseModelAdapter):
    """
    Google Gemini 模型适配器
    
    支持：
    - Gemini 1.5 Pro / Flash
    - Gemini 2.0 Flash / Pro
    - 原生视频输入（通过 File API）
    """
    
    def __init__(
        self,
        config: ModelConfig,
        max_retries: int = 3,
        timeout: int = 120,
    ):
        if not GEMINI_AVAILABLE:
            raise ModelAdapterError(
                "google-generativeai is not installed. "
                "Please install it with: pip install google-generativeai"
            )
        super().__init__(config, max_retries, timeout)
        
        self._client: Optional[Any] = None
    
    def _get_api_key(self) -> str:
        """
        获取 Gemini API Key
        
        Returns:
            str: API Key
        """
        api_key = self.config.api_key or os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ModelAdapterError(
                "Gemini API key not found. "
                "Please set GEMINI_API_KEY environment variable or provide api_key in config."
            )
        return api_key
    
    def _get_client(self):
        """
        获取或创建 Gemini 客户端
        
        Returns:
            Gemini 客户端
        """
        if self._client is None:
            genai.configure(api_key=self._get_api_key())
            self._client = genai
        return self._client
    
    def supports_video(self) -> bool:
        """
        是否支持视频输入
        
        Gemini 1.5+ 系列原生支持视频
        
        Returns:
            bool: True
        """
        return True
    
    def supports_vision(self) -> bool:
        """
        是否支持视觉输入
        
        Returns:
            bool: True
        """
        return True
    
    async def generate(
        self,
        prompt: str,
        media: Optional[MediaInput] = None,
        system_prompt: Optional[str] = None,
        **kwargs
    ) -> ModelResponse:
        """
        生成内容
        
        Args:
            prompt: 用户提示词
            media: 媒体输入（视频/图片）
            system_prompt: 系统提示词（定义模型角色和行为准则）
            **kwargs: 其他参数
            
        Returns:
            ModelResponse: 模型响应
        """
        start_time = time.time()
        
        try:
            client = self._get_client()
            
            contents = []
            
            if system_prompt:
                contents.append({"text": f"System: {system_prompt}\n\n"})
            
            if media:
                if media.video_path:
                    video_file = client.upload_file(media.video_path)
                    contents.append(video_file)
                
                if media.image_paths:
                    for image_path in media.image_paths:
                        image_file = client.upload_file(image_path)
                        contents.append(image_file)
            
            contents.append({"text": prompt})
            
            generation_config = {
                "temperature": kwargs.get("temperature", self.config.temperature),
                "max_output_tokens": kwargs.get("max_tokens", self.config.max_tokens),
                "top_p": kwargs.get("top_p", self.config.top_p),
                "top_k": kwargs.get("top_k", self.config.top_k),
            }
            
            model = client.GenerativeModel(
                model_name=self.config.model_name,
            )
            
            response = await asyncio.wait_for(
                model.generate_content(
                    contents=contents,
                    generation_config=generation_config,
                ),
                timeout=self.timeout,
            )
            
            latency_ms = (time.time() - start_time) * 1000
            
            raw_output = response.text or ""
            
            token_usage = None
            if response.usage_metadata:
                token_usage = {
                    "prompt_tokens": response.usage_metadata.prompt_token_count,
                    "completion_tokens": response.usage_metadata.candidates_token_count,
                    "total_tokens": response.usage_metadata.total_token_count,
                }
            
            return ModelResponse(
                success=True,
                raw_output=raw_output,
                parsed_output=self._parse_response(raw_output),
                token_usage=token_usage,
                latency_ms=latency_ms,
                model_name=self.config.model_name,
                provider=self.config.provider.value,
            )
            
        except Exception as e:
            if "rate" in str(e).lower() or "limit" in str(e).lower():
                raise RateLimitError(f"Gemini rate limit exceeded: {e}")
            if "blocked" in str(e).lower():
                raise ModelAPIError(f"Gemini blocked prompt: {e}")
            if isinstance(e, asyncio.TimeoutError):
                raise ModelAPIError(f"Gemini request timeout after {self.timeout}s")
            logger.error(f"Gemini API error: {e}")
            raise ModelAPIError(f"Gemini API error: {e}")
