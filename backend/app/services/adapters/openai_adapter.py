"""
OpenAI 兼容模型适配器

万能适配器，支持：
- OpenAI 全系列（GPT-4o, GPT-4.1, GPT-4-turbo）
- DeepSeek 全系列（deepseek-chat, deepseek-vl）
- Qwen-VL 全系列（qwen-vl-max, qwen2.5-vl）
- GLM-4V 全系列（glm-4v, glm-4v-plus）
- 所有 OpenAI 兼容 API

设计原则：
1. 统一 SDK：使用 OpenAI 官方 Python SDK
2. 自动降级：视频自动抽帧转图片序列
3. 统一重试：429 状态码统一重试
"""

import os
import time
import logging
import asyncio
from typing import Optional, List, Dict, Any

from openai import AsyncOpenAI, APIStatusError, RateLimitError as OpenAIRateLimitError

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


class OpenAIAdapter(BaseModelAdapter):
    """
    OpenAI 兼容模型适配器
    
    支持所有 OpenAI API 兼容的模型提供商：
    - OpenAI: GPT-4o, GPT-4-turbo, GPT-4.1
    - DeepSeek: deepseek-chat, deepseek-vl
    - Qwen: qwen-vl-max, qwen2.5-vl
    - GLM: glm-4v, glm-4v-plus
    - Custom: 任何 OpenAI 兼容 API
    """
    
    def __init__(
        self,
        config: ModelConfig,
        max_retries: int = 3,
        timeout: int = 120,
    ):
        super().__init__(config, max_retries, timeout)
        self._client: Optional[AsyncOpenAI] = None
    
    def _get_api_key(self) -> str:
        """
        获取 API Key
        
        根据提供商从环境变量读取
        
        Returns:
            str: API Key
        """
        env_keys = {
            Provider.OPENAI: "OPENAI_API_KEY",
            Provider.DEEPSEEK: "DEEPSEEK_API_KEY",
            Provider.QWEN: "QWEN_API_KEY",
            Provider.GLM: "GLM_API_KEY",
            Provider.SILICONFLOW: "SILICON_API_KEY",
            Provider.CUSTOM: "CUSTOM_API_KEY",
        }
        
        if self.config.api_key:
            return self.config.api_key
        
        env_key = env_keys.get(self.config.provider, "OPENAI_API_KEY")
        api_key = os.getenv(env_key)
        
        if not api_key:
            raise ModelAdapterError(
                f"API key not found. Please set {env_key} environment variable "
                f"or provide api_key in config."
            )
        
        return api_key
    
    def _get_client(self) -> AsyncOpenAI:
        """
        获取或创建 OpenAI 客户端
        
        Returns:
            AsyncOpenAI: OpenAI 异步客户端
        """
        if self._client is None:
            self._client = AsyncOpenAI(
                api_key=self._get_api_key(),
                base_url=self._get_base_url(),
                timeout=self.timeout,
            )
        return self._client
    
    def supports_video(self) -> bool:
        """
        是否支持视频输入
        
        OpenAI 模型原生不支持视频，需要先抽帧
        
        Returns:
            bool: False（需要通过抽帧处理）
        """
        return False
    
    def _build_messages(
        self,
        prompt: str,
        media: Optional[MediaInput] = None,
        system_prompt: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        构建 OpenAI 消息格式
        
        Args:
            prompt: 用户提示词
            media: 媒体输入
            system_prompt: 系统提示词（可选）
            
        Returns:
            List[Dict]: 消息列表
        """
        messages = []
        
        if system_prompt:
            messages.append({
                "role": "system",
                "content": system_prompt,
            })
        
        content = []
        
        if media and media.image_paths:
            for image_path in media.image_paths:
                try:
                    base64_image = encode_image_to_base64(image_path)
                    mime_type = get_image_mime_type(image_path)
                    
                    content.append({
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{mime_type};base64,{base64_image}"
                        }
                    })
                except Exception as e:
                    logger.warning(f"Failed to encode image {image_path}: {e}")
        
        content.append({
            "type": "text",
            "text": prompt,
        })
        
        messages.append({
            "role": "user",
            "content": content if len(content) > 1 else prompt,
        })
        
        return messages
    
    async def _call_with_retry(
        self,
        messages: List[Dict[str, Any]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
        top_p: float = 0.95,
    ) -> Any:
        """
        带重试的 API 调用
        
        统一处理 429 状态码的重试逻辑
        
        Args:
            messages: 消息列表
            temperature: 温度参数
            max_tokens: 最大 token 数
            top_p: Top-p 参数
            
        Returns:
            Any: API 响应
        """
        client = self._get_client()
        
        for attempt in range(self.max_retries):
            try:
                response = await asyncio.wait_for(
                    client.chat.completions.create(
                        model=self.config.model_name,
                        messages=messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        top_p=top_p,
                    ),
                    timeout=self.timeout,
                )
                return response
                
            except OpenAIRateLimitError as e:
                wait_time = 2 ** (attempt + 1)
                logger.warning(
                    f"Rate limit hit, waiting {wait_time}s before retry "
                    f"(attempt {attempt + 1}/{self.max_retries})"
                )
                await asyncio.sleep(wait_time)
                
            except asyncio.TimeoutError:
                logger.error(f"Request timeout after {self.timeout}s")
                raise ModelAPIError(f"Request timeout after {self.timeout}s")
            
            except APIStatusError as e:
                if e.status_code == 429:
                    wait_time = 2 ** (attempt + 1)
                    logger.warning(
                        f"Rate limit (429), waiting {wait_time}s before retry "
                        f"(attempt {attempt + 1}/{self.max_retries})"
                    )
                    await asyncio.sleep(wait_time)
                else:
                    raise ModelAPIError(f"API error: {e.status_code} - {e.message}")
            
            except Exception as e:
                logger.error(f"Unexpected error: {e}")
                raise ModelAPIError(f"Unexpected error: {e}")
        
        raise RateLimitError(f"Max retries ({self.max_retries}) exceeded")
    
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
            **kwargs: 其他参数（temperature, max_tokens 等）
            
        Returns:
            ModelResponse: 模型响应
        """
        start_time = time.time()
        
        try:
            prepared_media = self._prepare_media(media)
            
            messages = self._build_messages(prompt, prepared_media, system_prompt)
            
            temperature = kwargs.get("temperature", self.config.temperature)
            max_tokens = kwargs.get("max_tokens", self.config.max_tokens)
            top_p = kwargs.get("top_p", self.config.top_p)
            
            response = await self._call_with_retry(
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                top_p=top_p,
            )
            
            latency_ms = (time.time() - start_time) * 1000
            
            raw_output = response.choices[0].message.content or ""
            
            token_usage = None
            if response.usage:
                token_usage = {
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens,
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
            
        except VisionNotSupportedError:
            raise
        except OpenAIRateLimitError as e:
            raise RateLimitError(f"Rate limit exceeded: {e}")
        except APIStatusError as e:
            raise ModelAPIError(f"API error: {e.status_code} - {e.message}")
        except ModelAdapterError:
            raise
        except Exception as e:
            logger.error(f"Generation failed: {e}")
            raise ModelAPIError(f"Generation failed: {e}")
