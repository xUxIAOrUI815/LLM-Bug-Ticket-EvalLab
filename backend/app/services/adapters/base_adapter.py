"""
模型适配器基础接口

定义所有模型适配器必须实现的抽象接口。
"""

import os
import json
import base64
import logging
import asyncio
import tempfile
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List, Dict, Any
from pathlib import Path

import cv2
import numpy as np
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

logger = logging.getLogger(__name__)


class Provider(str, Enum):
    """模型提供商枚举"""
    OPENAI = "openai"
    GOOGLE = "google"
    DEEPSEEK = "deepseek"
    QWEN = "qwen"
    GLM = "glm"
    SILICONFLOW = "siliconflow"
    CUSTOM = "custom"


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
    provider: str = ""


@dataclass
class MediaInput:
    """媒体输入数据结构"""
    video_path: Optional[str] = None
    image_paths: List[str] = field(default_factory=list)
    text: str = ""


@dataclass
class ModelConfig:
    """模型配置"""
    provider: Provider
    model_name: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    temperature: float = 0.7
    max_tokens: int = 4096
    top_p: float = 0.95
    top_k: int = 64


class ModelAdapterError(Exception):
    """模型适配器基础异常"""
    pass


class RateLimitError(ModelAdapterError):
    """API 频率超限异常"""
    pass


class ModelAPIError(ModelAdapterError):
    """模型 API 调用异常"""
    pass


class VisionNotSupportedError(ModelAdapterError):
    """模型不支持视觉输入异常"""
    pass


VISION_SUPPORTED_MODELS = {
    Provider.OPENAI: [
        "gpt-4o",
        "gpt-4o-mini",
        "gpt-4-turbo",
        "gpt-4-vision-preview",
        "gpt-4.1",
        "gpt-4.1-mini",
        "gpt-4.1-nano",
    ],
    Provider.GOOGLE: [
        "gemini-1.5-pro",
        "gemini-1.5-flash",
        "gemini-1.5-flash-preview",
        "gemini-2.0-flash",
        "gemini-2.0-pro",
        "gemini-pro-vision",
    ],
    Provider.DEEPSEEK: [
        "deepseek-vl",
        "deepseek-vl2",
    ],
    Provider.QWEN: [
        "qwen-vl-max",
        "qwen-vl-plus",
        "qwen-vl-ocr",
        "qwen2.5-vl",
        "qwen2-vl",
    ],
    Provider.GLM: [
        "glm-4v",
        "glm-4v-plus",
        "glm-4v-flash",
    ],
    Provider.SILICONFLOW: [
        "glm-4v",
        "glm-4v-plus", 
        "glm-4v-flash",
        "qwen-vl-max",
        "qwen-vl-plus",
        "qwen2.5-vl",
        "qwen2-vl",
        "qwen2.5-vl-7b",
        "qwen2.5-vl-32b",
        "deepseek-vl",
        "deepseek-vl2",
        "gpt-4o",
        "gpt-4o-mini",
        "gpt-4-turbo",
        "gemini-1.5-pro",
        "gemini-1.5-flash",
        "gemini-2.0-flash",
        "gemini-2-flash-exp",
    ],
    Provider.CUSTOM: [],
}

DEFAULT_BASE_URLS = {
    Provider.OPENAI: "https://api.openai.com/v1",
    Provider.GOOGLE: "https://generativelanguage.googleapis.com/v1beta",
    Provider.DEEPSEEK: "https://api.deepseek.com/v1",
    Provider.QWEN: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    Provider.GLM: "https://open.bigmodel.cn/api/paas/v4",
    Provider.SILICONFLOW: "https://api.siliconflow.cn/v1",
    Provider.CUSTOM: None,
}


def is_vision_supported(provider: Provider, model_name: str) -> bool:
    """
    检查模型是否支持视觉输入
    
    Args:
        provider: 提供商
        model_name: 模型名称
        
    Returns:
        bool: 是否支持视觉
    """
    supported = VISION_SUPPORTED_MODELS.get(provider, [])
    model_lower = model_name.lower()
    
    for pattern in supported:
        if pattern.lower() in model_lower:
            return True
    
    return False


def extract_frames_from_video(
    video_path: str,
    max_frames: int = 10,
    fps: float = 1.0,
) -> List[str]:
    """
    从视频中均匀采样帧
    
    Args:
        video_path: 视频文件路径
        max_frames: 最大提取帧数
        fps: 抽帧帧率（每秒提取多少帧）
        
    Returns:
        List[str]: 提取的帧图片路径列表（临时文件）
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
    duration = total_frames / video_fps if video_fps > 0 else 0
    
    frames = []
    temp_dir = tempfile.mkdtemp(prefix="video_frames_")
    
    if duration <= max_frames / fps:
        interval = max(1, total_frames // max_frames)
        frame_indices = list(range(0, total_frames, interval))[:max_frames]
    else:
        interval = int(video_fps / fps)
        frame_indices = list(range(0, total_frames, interval))[:max_frames]
    
    for idx in frame_indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ret, frame = cap.read()
        
        if not ret:
            continue
        
        frame_path = os.path.join(temp_dir, f"frame_{len(frames):04d}.jpg")
        cv2.imwrite(frame_path, frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        frames.append(frame_path)
    
    cap.release()
    
    logger.info(f"Extracted {len(frames)} frames from video: {video_path}")
    return frames


def encode_image_to_base64(image_path: str) -> str:
    """
    将图片编码为 Base64
    
    Args:
        image_path: 图片路径
        
    Returns:
        str: Base64 编码字符串
    """
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def get_image_mime_type(image_path: str) -> str:
    """
    获取图片 MIME 类型
    
    Args:
        image_path: 图片路径
        
    Returns:
        str: MIME 类型
    """
    ext = Path(image_path).suffix.lower()
    mime_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }
    return mime_map.get(ext, "image/jpeg")


class BaseModelAdapter(ABC):
    """
    模型适配器抽象基类
    
    所有模型适配器必须实现以下接口：
    - generate(): 生成内容
    - supports_video(): 是否支持视频输入
    """
    
    def __init__(
        self,
        config: ModelConfig,
        max_retries: int = 3,
        timeout: int = 120,
    ):
        """
        初始化适配器
        
        Args:
            config: 模型配置
            max_retries: 最大重试次数
            timeout: 请求超时时间（秒）
        """
        self.config = config
        self.max_retries = max_retries
        self.timeout = timeout
        
        logger.info(f"Initialized {self.__class__.__name__} with model: {config.model_name}")
    
    @abstractmethod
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
        pass
    
    @abstractmethod
    def supports_video(self) -> bool:
        """
        是否支持视频输入
        
        Returns:
            bool: 是否支持视频
        """
        pass
    
    def supports_vision(self) -> bool:
        """
        是否支持视觉输入（图片/视频）
        
        Returns:
            bool: 是否支持视觉
        """
        return is_vision_supported(self.config.provider, self.config.model_name)
    
    def _prepare_media(self, media: Optional[MediaInput]) -> MediaInput:
        """
        准备媒体输入
        
        如果模型不支持视频，自动进行抽帧处理。
        
        Args:
            media: 原始媒体输入
            
        Returns:
            MediaInput: 处理后的媒体输入
            
        Raises:
            VisionNotSupportedError: 模型不支持视觉输入
        """
        if media is None:
            return MediaInput()
        
        has_media = media.video_path or media.image_paths
        
        if has_media and not self.supports_vision():
            raise VisionNotSupportedError(
                f"Model '{self.config.model_name}' does not support vision input. "
                f"Please select a multimodal model (e.g., qwen-vl-max, gpt-4o, gemini-1.5-pro)."
            )
        
        if media.video_path and not self.supports_video():
            frames = extract_frames_from_video(
                video_path=media.video_path,
                max_frames=10,
                fps=1.0,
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
            return json.loads(raw_output)
        except json.JSONDecodeError:
            pass
        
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
        
        start = raw_output.find("{")
        end = raw_output.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(raw_output[start:end + 1])
            except json.JSONDecodeError:
                pass
        
        return None
    
    def _get_base_url(self) -> str:
        """
        获取 API Base URL
        
        优先使用用户配置，否则使用默认值
        
        Returns:
            str: Base URL
        """
        if self.config.base_url:
            return self.config.base_url
        
        default = DEFAULT_BASE_URLS.get(self.config.provider)
        if not default:
            raise ModelAdapterError(f"No base URL configured for provider: {self.config.provider}")
        
        return default
