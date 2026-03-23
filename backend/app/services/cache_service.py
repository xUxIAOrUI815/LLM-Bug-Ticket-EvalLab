"""
LLM 响应缓存服务

实现响应缓存机制：
- Hash 校验：(model_name + prompt_hash + input_hash) 生成唯一 Key
- 缓存查询：命中时直接返回，不调用 API
- 缓存过期：支持 TTL 过期策略
- 缓存统计：记录命中次数

设计原则：
1. 省钱/省时：避免重复调用昂贵 API
2. 幂等性：相同输入产生相同输出
3. 可配置：支持 Force Refresh
"""

import json
import hashlib
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from dataclasses import dataclass

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import LLMCache

logger = logging.getLogger(__name__)


DEFAULT_CACHE_TTL_DAYS = 30


@dataclass
class CacheKey:
    """缓存键"""
    model_name: str
    prompt_hash: str
    input_hash: str
    provider: Optional[str] = None
    temperature: Optional[float] = None
    
    def to_cache_key(self) -> str:
        """生成唯一缓存键"""
        parts = [
            self.provider or "unknown",
            self.model_name,
            self.prompt_hash,
            self.input_hash,
        ]
        if self.temperature is not None:
            parts.append(f"t{self.temperature}")
        return ":".join(parts)


def compute_hash(content: str) -> str:
    """
    计算 SHA256 哈希值
    
    Args:
        content: 内容字符串
        
    Returns:
        str: 64 位十六进制哈希值
    """
    return hashlib.sha256(content.encode('utf-8')).hexdigest()


def compute_prompt_hash(
    system_prompt: str,
    user_prompt: str,
) -> str:
    """
    计算提示词哈希
    
    Args:
        system_prompt: 系统提示词
        user_prompt: 用户提示词
        
    Returns:
        str: 提示词哈希
    """
    combined = f"SYSTEM:{system_prompt}\nUSER:{user_prompt}"
    return compute_hash(combined)


def compute_input_hash(
    input_text: str,
    media_paths: Optional[list] = None,
) -> str:
    """
    计算输入哈希
    
    Args:
        input_text: 输入文本
        media_paths: 媒体文件路径列表
        
    Returns:
        str: 输入哈希
    """
    parts = [input_text or ""]
    if media_paths:
        parts.extend(sorted(media_paths))
    return compute_hash("|".join(parts))


class LLMCacheService:
    """
    LLM 缓存服务
    
    提供：
    - 缓存查询
    - 缓存保存
    - 缓存失效
    - 缓存统计
    """
    
    def __init__(
        self,
        session: AsyncSession,
        ttl_days: int = DEFAULT_CACHE_TTL_DAYS,
    ):
        """
        初始化缓存服务
        
        Args:
            session: 数据库会话
            ttl_days: 缓存有效期（天）
        """
        self.session = session
        self.ttl_days = ttl_days
    
    async def get(
        self,
        model_name: str,
        prompt_hash: str,
        input_hash: str,
        provider: Optional[str] = None,
        force_refresh: bool = False,
    ) -> Optional[LLMCache]:
        """
        获取缓存
        
        Args:
            model_name: 模型名称
            prompt_hash: 提示词哈希
            input_hash: 输入哈希
            provider: 提供商
            force_refresh: 是否强制刷新（忽略缓存）
            
        Returns:
            Optional[LLMCache]: 缓存记录，不存在返回 None
        """
        if force_refresh:
            logger.info(f"Force refresh enabled, skipping cache for {model_name}")
            return None
        
        cache_key = CacheKey(
            model_name=model_name,
            prompt_hash=prompt_hash,
            input_hash=input_hash,
            provider=provider,
        ).to_cache_key()
        
        now = datetime.utcnow()
        
        result = await self.session.execute(
            select(LLMCache).where(
                and_(
                    LLMCache.cache_key == cache_key,
                    LLMCache.expires_at > now,
                )
            )
        )
        
        cache = result.scalar_one_or_none()
        
        if cache:
            cache.hit_count += 1
            await self.session.commit()
            logger.info(
                f"Cache hit for {model_name} - "
                f"key: {cache_key[:32]}..., "
                f"hits: {cache.hit_count}"
            )
        else:
            logger.debug(f"Cache miss for {model_name} - key: {cache_key[:32]}...")
        
        return cache
    
    async def set(
        self,
        model_name: str,
        prompt_hash: str,
        input_hash: str,
        raw_output: str,
        parsed_output: Optional[Dict[str, Any]] = None,
        token_usage: Optional[Dict[str, int]] = None,
        latency_ms: Optional[int] = None,
        provider: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> LLMCache:
        """
        保存缓存
        
        Args:
            model_name: 模型名称
            prompt_hash: 提示词哈希
            input_hash: 输入哈希
            raw_output: 原始输出
            parsed_output: 解析后的输出
            token_usage: Token 使用量
            latency_ms: 延迟（毫秒）
            provider: 提供商
            temperature: 温度参数
            
        Returns:
            LLMCache: 缓存记录
        """
        cache_key = CacheKey(
            model_name=model_name,
            prompt_hash=prompt_hash,
            input_hash=input_hash,
            provider=provider,
            temperature=temperature,
        ).to_cache_key()
        
        expires_at = datetime.utcnow() + timedelta(days=self.ttl_days)
        
        existing = await self.session.execute(
            select(LLMCache).where(LLMCache.cache_key == cache_key)
        )
        existing_cache = existing.scalar_one_or_none()
        
        if existing_cache:
            existing_cache.raw_output = raw_output
            existing_cache.parsed_output = parsed_output
            existing_cache.token_usage = token_usage
            existing_cache.latency_ms = latency_ms
            existing_cache.expires_at = expires_at
            existing_cache.hit_count = 0
            await self.session.commit()
            logger.info(f"Updated cache for {model_name} - key: {cache_key[:32]}...")
            return existing_cache
        
        cache = LLMCache(
            model_name=model_name,
            prompt_hash=prompt_hash,
            input_hash=input_hash,
            cache_key=cache_key,
            raw_output=raw_output,
            parsed_output=parsed_output,
            token_usage=token_usage,
            latency_ms=latency_ms,
            provider=provider,
            temperature=temperature,
            expires_at=expires_at,
            hit_count=0,
        )
        
        self.session.add(cache)
        await self.session.commit()
        
        logger.info(f"Created cache for {model_name} - key: {cache_key[:32]}...")
        
        return cache
    
    async def invalidate(
        self,
        model_name: Optional[str] = None,
        older_than_days: Optional[int] = None,
    ) -> int:
        """
        使缓存失效
        
        Args:
            model_name: 模型名称（可选，不指定则清除所有）
            older_than_days: 超过指定天数的缓存
            
        Returns:
            int: 删除的缓存数量
        """
        from sqlalchemy import delete
        
        conditions = []
        
        if model_name:
            conditions.append(LLMCache.model_name == model_name)
        
        if older_than_days:
            cutoff = datetime.utcnow() - timedelta(days=older_than_days)
            conditions.append(LLMCache.created_at < cutoff)
        
        stmt = delete(LLMCache)
        if conditions:
            stmt = stmt.where(and_(*conditions))
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        deleted_count = result.rowcount
        logger.info(f"Invalidated {deleted_count} cache entries")
        
        return deleted_count
    
    async def get_stats(self) -> Dict[str, Any]:
        """
        获取缓存统计
        
        Returns:
            Dict: 缓存统计信息
        """
        from sqlalchemy import func
        
        total_result = await self.session.execute(
            select(func.count(LLMCache.id))
        )
        total_count = total_result.scalar() or 0
        
        hits_result = await self.session.execute(
            select(func.sum(LLMCache.hit_count))
        )
        total_hits = hits_result.scalar() or 0
        
        return {
            "total_entries": total_count,
            "total_hits": total_hits,
            "avg_hits_per_entry": total_hits / total_count if total_count > 0 else 0,
        }
