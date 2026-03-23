"""
数据库模型定义

使用 SQLAlchemy 2.0 Declarative 定义所有数据库表。
"""

from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any
from uuid import UUID, uuid4

from sqlalchemy import Column, String, Integer, ForeignKey, Index, UniqueConstraint, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy import JSON as SA_JSON


class Base(DeclarativeBase):
    """SQLAlchemy 2.0 Declarative Base"""
    pass


class RunStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class SampleStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class ModalityType(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    VIDEO = "video"
    MIXED = "mixed"


class Dataset(Base):
    __tablename__ = "datasets"
    
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255), index=True)
    version: Mapped[str] = mapped_column(String(50), default="1.0.0")
    description: Mapped[Optional[str]] = mapped_column(Text, default=None)
    storage_path: Mapped[str] = mapped_column(String(500))
    input_type: Mapped[str] = mapped_column(String(50), default="all")
    total_samples: Mapped[int] = mapped_column(Integer, default=0)
    extra_data: Mapped[Optional[dict]] = mapped_column(SA_JSON, default=None)
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.now)
    
    runs: Mapped[list["Run"]] = relationship("Run", back_populates="dataset")
    
    __table_args__ = (
        UniqueConstraint('name', 'version', name='uq_dataset_name_version'),
    )


class Sample(Base):
    __tablename__ = "samples"
    
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    dataset_id: Mapped[UUID] = mapped_column(ForeignKey("datasets.id"))
    sample_id: Mapped[str] = mapped_column(String(100), index=True)
    modality: Mapped[str] = mapped_column(String(50), default=ModalityType.TEXT.value)
    input_text: Mapped[Optional[str]] = mapped_column(Text, default=None)
    image_path: Mapped[Optional[str]] = mapped_column(String(500), default=None)
    video_path: Mapped[Optional[str]] = mapped_column(String(500), default=None)
    sample_metadata: Mapped[Optional[dict]] = mapped_column(SA_JSON, default=None)
    gold_standard: Mapped[Optional[dict]] = mapped_column(SA_JSON, default=None)
    sample_index: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(50), default=SampleStatus.PENDING.value)
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.now)
    
    __table_args__ = (
        Index('idx_sample_dataset_id', 'dataset_id'),
    )


class Prompt(Base):
    __tablename__ = "prompts"
    
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255), index=True)
    version: Mapped[str] = mapped_column(String(50), default="1.0.0")
    content: Mapped[str] = mapped_column(Text)
    description: Mapped[Optional[str]] = mapped_column(Text, default=None)
    input_type: Mapped[str] = mapped_column(String(50), default="all")
    extra_data: Mapped[Optional[dict]] = mapped_column(SA_JSON, default=None)
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.now)
    
    runs: Mapped[list["Run"]] = relationship("Run", back_populates="prompt")
    
    __table_args__ = (
        UniqueConstraint('name', 'version', name='uq_prompt_name_version'),
    )


class Run(Base):
    __tablename__ = "runs"
    
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[str] = mapped_column(String(100), index=True)
    dataset_id: Mapped[UUID] = mapped_column(ForeignKey("datasets.id"))
    prompt_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("prompts.id"), default=None)
    model_config: Mapped[dict] = mapped_column(SA_JSON)
    run_config: Mapped[Optional[dict]] = mapped_column(SA_JSON, default=None)
    system_prompt: Mapped[Optional[str]] = mapped_column(Text, default=None)
    user_prompt_template: Mapped[Optional[str]] = mapped_column(Text, default=None)
    status: Mapped[str] = mapped_column(String(50), default=RunStatus.PENDING.value)
    progress_total: Mapped[int] = mapped_column(Integer, default=0)
    progress_completed: Mapped[int] = mapped_column(Integer, default=0)
    metrics_summary: Mapped[Optional[dict]] = mapped_column(SA_JSON, default=None)
    error_message: Mapped[Optional[str]] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    started_at: Mapped[Optional[datetime]] = mapped_column(default=None)
    completed_at: Mapped[Optional[datetime]] = mapped_column(default=None)
    
    dataset: Mapped[Optional["Dataset"]] = relationship("Dataset", back_populates="runs")
    prompt: Mapped[Optional["Prompt"]] = relationship("Prompt", back_populates="runs")
    
    __table_args__ = (
        Index('idx_run_dataset_id', 'dataset_id'),
        Index('idx_run_status', 'status'),
    )


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"
    
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"))
    sample_id: Mapped[UUID] = mapped_column(ForeignKey("samples.id"))
    status: Mapped[str] = mapped_column(String(50), default=SampleStatus.PENDING.value)
    raw_output: Mapped[Optional[str]] = mapped_column(Text, default=None)
    parsed_output: Mapped[Optional[dict]] = mapped_column(SA_JSON, default=None)
    parse_error: Mapped[Optional[str]] = mapped_column(Text, default=None)
    is_judged: Mapped[bool] = mapped_column(default=False)
    score_breakdown: Mapped[Optional[dict]] = mapped_column(SA_JSON, default=None)
    scores: Mapped[Optional[dict]] = mapped_column(SA_JSON, default=None)
    overall_score: Mapped[Optional[float]] = mapped_column(default=None)
    objective_score: Mapped[Optional[float]] = mapped_column(default=None)
    subjective_score: Mapped[Optional[float]] = mapped_column(default=None)
    latency_ms: Mapped[Optional[int]] = mapped_column(default=None)
    token_usage: Mapped[Optional[dict]] = mapped_column(SA_JSON, default=None)
    judge_token_usage: Mapped[Optional[dict]] = mapped_column(SA_JSON, default=None)
    error_message: Mapped[Optional[str]] = mapped_column(Text, default=None)
    judge_error: Mapped[Optional[str]] = mapped_column(Text, default=None)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    completed_at: Mapped[Optional[datetime]] = mapped_column(default=None)
    
    __table_args__ = (
        Index('idx_result_run_id', 'run_id'),
        Index('idx_result_sample_id', 'sample_id'),
    )


class LLMCache(Base):
    __tablename__ = "llm_cache"
    
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    model_name: Mapped[str] = mapped_column(String(100), index=True)
    prompt_hash: Mapped[str] = mapped_column(String(64), index=True)
    input_hash: Mapped[str] = mapped_column(String(64), index=True)
    cache_key: Mapped[str] = mapped_column(String(256), unique=True, index=True)
    raw_output: Mapped[str] = mapped_column(Text)
    parsed_output: Mapped[Optional[dict]] = mapped_column(SA_JSON, default=None)
    token_usage: Mapped[Optional[dict]] = mapped_column(SA_JSON, default=None)
    latency_ms: Mapped[Optional[int]] = mapped_column(default=None)
    provider: Mapped[Optional[str]] = mapped_column(String(50), default=None)
    temperature: Mapped[Optional[float]] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    expires_at: Mapped[Optional[datetime]] = mapped_column(default=None)
    hit_count: Mapped[int] = mapped_column(Integer, default=0)
    
    __table_args__ = (
        Index('idx_cache_model_prompt', 'model_name', 'prompt_hash'),
        Index('idx_cache_key', 'cache_key'),
        Index('idx_cache_expires', 'expires_at'),
    )
