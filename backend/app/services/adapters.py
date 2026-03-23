"""
模型适配器模块

实现 Adapter Pattern，支持多模型（Gemini, GPT-4o）统一调用。
提供视频抽帧、请求构建、响应解析等通用功能。

设计原则：
1. 统一接口：所有适配器实现相同的调用方法
2. 视频兼容：自动处理不支持视频的模型（抽帧）
3. 错误处理：统一的异常处理和重试机制
4. 日志记录：完整的请求/响应日志
"""

import os
import json
import base64
import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, Any
from pathlib import Path
from io import BytesIO

import cv2
import numpy as np
from dotenv import load_dotenv
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

# 环境变量加载
env_path = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

logger = logging.getLogger(__name__)


# =========================
# 数据结构定义
# =========================

@dataclass
class ModelResponse:
    """模型响应数据结构"""
    success: bool
    raw_output: str
    parsed_output: Optional[dict] = None
    error: Optional[str] = None
    token_usage: Optional[dict] = None
    latency_ms: float = 0.0
    model_name: str = ""


@dataclass
class MediaInput:
    """媒体输入数据结构"""
    video_path: Optional[str] = None
    image_paths: list[str] = field(default_factory=list)
    text: str = ""


# =========================
# 异常定义
# =========================

class ModelAdapterError(Exception):
    """模型适配器基础异常"""
    pass


class RateLimitError(ModelAdapterError):
    """API 频率超限异常"""
    pass


class ModelAPIError(ModelAdapterError):
    """模型 API 调用异常"""
    pass


# =========================
# 抽象基类
# =========================

class BaseModelAdapter(ABC):
    """
    模型适配器抽象基类
    
    所有模型适配器必须实现以下接口：
    - generate(): 生成内容
    - supports_video(): 是否支持视频输入
    """
    
    def __init__(
        self,
        model_name: str,
        api_key: Optional[str] = None,
        max_retries: int = 3,
        timeout: int = 120,
    ):
        """
        初始化适配器
        
        Args:
            model_name: 模型名称
            api_key: API 密钥（可选，从环境变量读取）
            max_retries: 最大重试次数
            timeout: 请求超时时间（秒）
        """
        self.model_name = model_name
        self.api_key = api_key or self._get_api_key()
        self.max_retries = max_retries
        self.timeout = timeout
        
        logger.info(f"Initialized {self.__class__.__name__} with model: {model_name}")
    
    @abstractmethod
    def _get_api_key(self) -> str:
        """获取 API 密钥"""
        pass
    
    @abstractmethod
    async def generate(
        self,
        prompt: str,
        media: Optional[MediaInput] = None,
        **kwargs
    ) -> ModelResponse:
        """
        生成内容
        
        Args:
            prompt: 提示词
            media: 媒体输入（视频/图片）
            **kwargs: 其他参数
            
        Returns:
            ModelResponse: 模型响应
        """
        pass
    
    @abstractmethod
    def supports_video(self) -> bool:
        """
        是否支持视频输入
        
        Returns:
            bool: 是否支持视频
        """
        pass
    
    def _prepare_media(self, media: Optional[MediaInput]) -> Optional[MediaInput]:
        """
        准备媒体输入
        
        如果模型不支持视频，自动进行抽帧处理。
        
        Args:
            media: 原始媒体输入
            
        Returns:
            MediaInput: 处理后的媒体输入
        """
        if media is None or (not media.video_path and not media.image_paths):
            return None
        
        if media.video_path and not self.supports_video():
            frames = extract_frames_from_video(
                video_path=media.video_path,
                max_frames=20,
                fps=1,
            )
            return MediaInput(
                image_paths=frames,
                text=media.text,
            )
        
        return media
    
    def _parse_response(self, raw_output: str) -> Optional[dict]:
        """
        解析模型响应
        
        尝试从 Markdown/JSON 字符串中提取 JSON。
        
        Args:
            raw_output: 原始输出
            
        Returns:
            Optional[dict]: 解析后的 JSON，解析失败返回 None
        """
        try:
            # 尝试直接解析
            return json.loads(raw_output)
        except json.JSONDecodeError:
            pass
        
        # 尝试从 markdown 代码块中提取
        import re
        json_match = re.search(
            r"```(?:json)?\s*([\s\S]*?)\s*```",
            raw_output
        )
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass
        
        # 尝试找到第一个 { 和最后一个 } 之间的内容
        start = raw_output.find("{")
        end = raw_output.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(raw_output[start:end + 1])
            except json.JSONDecodeError:
                pass
        
        return None


# =========================
# 视频处理工具
# =========================

def extract_frames_from_video(
    video_path: str,
    max_frames: int = 20,
    fps: float = 1.0,
) -> list[str]:
    """
    从视频中提取帧并转为 Base64 编码的图片路径列表
    
    使用等间隔抽帧策略，将视频帧保存为临时文件。
    
    Args:
        video_path: 视频文件路径
        max_frames: 最大提取帧数
        fps: 抽帧帧率（每秒提取多少帧）
        
    Returns:
        list[str]: 提取的帧图片路径列表
    """
    if not os.path.exists(video_path):
        logger.warning(f"Video file not found: {video_path}")
        return []
    
    import tempfile
    
    cap = cv2.VideoCapture(video_path)
    
    if not cap.isOpened():
        logger.error(f"Failed to open video: {video_path}")
        return []
    
    video_fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    # 计算帧间隔
    frame_interval = max(1, int(video_fps / fps))
    
    # 计算实际提取的帧数
    num_frames = min(max_frames, total_frames // frame_interval)
    
    frames = []
    frame_count = 0
    saved_count = 0
    
    with tempfile.TemporaryDirectory() as tmpdir:
        while saved_count < num_frames:
            ret, frame = cap.read()
            
            if not ret:
                break
            
            if frame_count % frame_interval == 0:
                # 保存帧
                frame_path = os.path.join(
                    tmpdir,
                    f"frame_{saved_count:04d}.jpg"
                )
                cv2.imwrite(frame_path, frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
                frames.append(frame_path)
                saved_count += 1
            
            frame_count += 1
        
        # 将临时文件复制到持久化目录
        if frames:
            # 创建输出目录
            output_dir = os.path.join(
                os.path.dirname(video_path),
                "..",
                "frames",
                os.path.basename(video_path).replace(".mp4", "")
            )
            os.makedirs(output_dir, exist_ok=True)
            
            # 复制文件
            output_frames = []
            for i, src_frame in enumerate(frames):
                dst_frame = os.path.join(output_dir, f"frame_{i:04d}.jpg")
                import shutil
                shutil.copy(src_frame, dst_frame)
                output_frames.append(dst_frame)
            
            frames = output_frames
    
    cap.release()
    logger.info(
        f"Extracted {len(frames)} frames from {video_path} "
        f"(max: {max_frames}, fps: {fps})"
    )
    
    return frames


def video_to_base64_frames(
    video_path: str,
    max_frames: int = 20,
    fps: float = 1.0,
) -> list[str]:
    """
    将视频帧转为 Base64 编码的字符串列表
    
    Args:
        video_path: 视频文件路径
        max_frames: 最大提取帧数
        fps: 抽帧帧率
        
    Returns:
        list[str]: Base64 编码的图片字符串列表
    """
    if not os.path.exists(video_path):
        logger.warning(f"Video file not found: {video_path}")
        return []
    
    cap = cv2.VideoCapture(video_path)
    
    if not cap.isOpened():
        logger.error(f"Failed to open video: {video_path}")
        return []
    
    video_fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    frame_interval = max(1, int(video_fps / fps))
    num_frames = min(max_frames, total_frames // frame_interval)
    
    frames = []
    frame_count = 0
    saved_count = 0
    
    while saved_count < num_frames:
        ret, frame = cap.read()
        
        if not ret:
            break
        
        if frame_count % frame_interval == 0:
            # 转为 Base64
            _, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
            b64_frame = base64.b64encode(buffer).decode("utf-8")
            frames.append(b64_frame)
            saved_count += 1
        
        frame_count += 1
    
    cap.release()
    logger.info(
        f"Converted {len(frames)} frames to base64 from {video_path}"
    )
    
    return frames


# =========================
# Gemini 适配器
# =========================

class GeminiAdapter(BaseModelAdapter):
    """
    Google Gemini 模型适配器
    
    使用 google-generativeai SDK 调用 Gemini 模型。
    支持多模态输入（文本、图片、视频）。
    """
    
    def __init__(
        self,
        model_name: str = "gemini-2.0-flash-exp",
        api_key: Optional[str] = None,
        max_retries: int = 3,
        timeout: int = 120,
    ):
        super().__init__(
            model_name=model_name,
            api_key=api_key,
            max_retries=max_retries,
            timeout=timeout,
        )
        
        self._client = None
    
    def _get_api_key(self) -> str:
        """获取 Google API 密钥"""
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise ModelAdapterError("GEMINI_API_KEY not found in environment")
        return key
    
    def _get_client(self):
        """获取或初始化 Google GenAI 客户端"""
        if self._client is None:
            import google.genai as genai
            genai.configure(api_key=self.api_key)
            self._client = genai
        return self._client
    
    def supports_video(self) -> bool:
        """Gemini 支持视频输入"""
        return True
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=60),
        retry=retry_if_exception_type(Exception),
        reraise=True,
    )
    async def generate(
        self,
        prompt: str,
        media: Optional[MediaInput] = None,
        **kwargs
    ) -> ModelResponse:
        """
        调用 Gemini API 生成内容
        
        Args:
            prompt: 提示词
            media: 媒体输入
            
        Returns:
            ModelResponse: 模型响应
        """
        import time
        start_time = time.time()
        
        client = self._get_client()
        
        # 构建请求内容
        contents = []
        
        # 添加文本
        if prompt:
            contents.append(prompt)
        
        # 添加媒体
        if media:
            # 添加图片
            for img_path in media.image_paths:
                if os.path.exists(img_path):
                    img_bytes = open(img_path, "rb").read()
                    contents.append(
                        {"mime_type": "image/jpeg", "data": img_bytes}
                    )
            
            # 添加视频
            if media.video_path and os.path.exists(media.video_path):
                video_bytes = open(media.video_path, "rb").read()
                contents.append(
                    {"mime_type": "video/mp4", "data": video_bytes}
                )
        
        try:
            # 调用 API
            response = client.models.generate_content(
                model=self.model_name,
                contents=contents,
                generation_config={
                    "temperature": kwargs.get("temperature", 0.7),
                    "max_output_tokens": kwargs.get("max_tokens", 4096),
                    "top_p": kwargs.get("top_p", 0.95),
                    "top_k": kwargs.get("top_k", 64),
                }
            )
            
            raw_output = response.text
            
            # 解析响应
            parsed_output = self._parse_response(raw_output)
            
            # 提取 token 使用量
            token_usage = None
            if hasattr(response, "usage_metadata"):
                token_usage = {
                    "prompt_token_count": getattr(
                        response.usage_metadata, "prompt_token_count", 0
                    ),
                    "candidates_token_count": getattr(
                        response.usage_metadata, "candidates_token_count", 0
                    ),
                    "total_token_count": getattr(
                        response.usage_metadata, "total_token_count", 0
                    ),
                }
            
            latency = (time.time() - start_time) * 1000
            
            logger.info(
                f"Gemini generate completed - "
                f"latency: {latency:.2f}ms, "
                f"tokens: {token_usage.get('total_token_count', 'N/A') if token_usage else 'N/A'}"
            )
            
            return ModelResponse(
                success=True,
                raw_output=raw_output,
                parsed_output=parsed_output,
                token_usage=token_usage,
                latency_ms=latency,
                model_name=self.model_name,
            )
            
        except Exception as e:
            error_msg = str(e)
            latency = (time.time() - start_time) * 1000
            
            logger.error(f"Gemini API error: {error_msg}")
            
            # 检查是否是速率限制
            if "429" in error_msg or "rate" in error_msg.lower():
                raise RateLimitError(error_msg) from e
            
            raise ModelAPIError(error_msg) from e


# =========================
# OpenAI 适配器
# =========================

class OpenAIAdapter(BaseModelAdapter):
    """
    OpenAI 模型适配器
    
    使用 openai SDK 调用 GPT-4o 模型。
    不支持视频输入，需要先抽帧转换为图片。
    """
    
    def __init__(
        self,
        model_name: str = "gpt-4o",
        api_key: Optional[str] = None,
        max_retries: int = 3,
        timeout: int = 120,
        base_url: Optional[str] = None,
    ):
        super().__init__(
            model_name=model_name,
            api_key=api_key,
            max_retries=max_retries,
            timeout=timeout,
        )
        
        self.base_url = base_url or os.getenv("OPENAI_BASE_URL")
        self._client = None
    
    def _get_api_key(self) -> str:
        """获取 OpenAI API 密钥"""
        key = os.getenv("OPENAI_API_KEY")
        if not key:
            raise ModelAdapterError("OPENAI_API_KEY not found in environment")
        return key
    
    def _get_client(self):
        """获取或初始化 OpenAI 客户端"""
        if self._client is None:
            from openai import AsyncOpenAI
            
            client_kwargs = {
                "api_key": self.api_key,
                "timeout": self.timeout,
                "max_retries": self.max_retries,
            }
            
            if self.base_url:
                client_kwargs["base_url"] = self.base_url
            
            self._client = AsyncOpenAI(**client_kwargs)
        
        return self._client
    
    def supports_video(self) -> bool:
        """OpenAI GPT-4o 不支持视频输入"""
        return False
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=60),
        retry=retry_if_exception_type(Exception),
        reraise=True,
    )
    async def generate(
        self,
        prompt: str,
        media: Optional[MediaInput] = None,
        **kwargs
    ) -> ModelResponse:
        """
        调用 OpenAI API 生成内容
        
        注意：如果传入视频，会自动进行抽帧处理。
        
        Args:
            prompt: 提示词
            media: 媒体输入
            
        Returns:
            ModelResponse: 模型响应
        """
        import time
        start_time = time.time()
        
        # 处理媒体输入（自动抽帧）
        media = self._prepare_media(media)
        
        client = self._get_client()
        
        # 构建消息
        messages = [{"role": "user", "content": []}]
        
        # 添加文本
        if prompt:
            messages[0]["content"].append({
                "type": "text",
                "text": prompt,
            })
        
        # 添加图片
        if media and media.image_paths:
            for img_path in media.image_paths:
                if os.path.exists(img_path):
                    # 读取图片并转为 base64
                    with open(img_path, "rb") as f:
                        img_data = base64.b64encode(f.read()).decode("utf-8")
                    
                    messages[0]["content"].append({
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{img_data}"
                        }
                    })
        
        try:
            # 调用 API
            response = await client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                temperature=kwargs.get("temperature", 0.7),
                max_tokens=kwargs.get("max_tokens", 4096),
                top_p=kwargs.get("top_p", 0.95),
            )
            
            raw_output = response.choices[0].message.content or ""
            
            # 解析响应
            parsed_output = self._parse_response(raw_output)
            
            # 提取 token 使用量
            token_usage = None
            if response.usage:
                token_usage = {
                    "prompt_token_count": response.usage.prompt_tokens,
                    "candidates_token_count": response.usage.completion_tokens,
                    "total_token_count": response.usage.total_tokens,
                }
            
            latency = (time.time() - start_time) * 1000
            
            logger.info(
                f"OpenAI generate completed - "
                f"latency: {latency:.2f}ms, "
                f"tokens: {token_usage.get('total_token_count', 'N/A') if token_usage else 'N/A'}"
            )
            
            return ModelResponse(
                success=True,
                raw_output=raw_output,
                parsed_output=parsed_output,
                token_usage=token_usage,
                latency_ms=latency,
                model_name=self.model_name,
            )
            
        except Exception as e:
            error_msg = str(e)
            latency = (time.time() - start_time) * 1000
            
            logger.error(f"OpenAI API error: {error_msg}")
            
            # 检查是否是速率限制
            if "429" in error_msg or "rate" in error_msg.lower():
                raise RateLimitError(error_msg) from e
            
            raise ModelAPIError(error_msg) from e


# =========================
# 适配器工厂
# =========================

class ModelAdapterFactory:
    """模型适配器工厂"""
    
    _adapters = {
        "gemini": GeminiAdapter,
        "openai": OpenAIAdapter,
    }
    
    @classmethod
    def create(
        cls,
        model_provider: str,
        model_name: Optional[str] = None,
        **kwargs
    ) -> BaseModelAdapter:
        """
        创建模型适配器
        
        Args:
            model_provider: 模型提供商 (gemini/openai)
            model_name: 模型名称
            **kwargs: 其他参数
            
        Returns:
            BaseModelAdapter: 模型适配器实例
            
        Raises:
            ValueError: 不支持的模型提供商
        """
        adapter_class = cls._adapters.get(model_provider.lower())
        
        if not adapter_class:
            raise ValueError(
                f"Unsupported model provider: {model_provider}. "
                f"Supported: {list(cls._adapters.keys())}"
            )
        
        # 默认模型名称
        if model_name is None:
            default_models = {
                "gemini": "gemini-2.0-flash-exp",
                "openai": "gpt-4o",
            }
            model_name = default_models.get(model_provider.lower())
        
        return adapter_class(model_name=model_name, **kwargs)
    
    @classmethod
    def register(cls, name: str, adapter_class: type):
        """注册新的适配器"""
        cls._adapters[name.lower()] = adapter_class
