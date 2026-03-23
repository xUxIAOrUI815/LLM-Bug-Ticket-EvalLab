"""
Pydantic Schemas 定义

定义所有 API 请求/响应的数据模型。
使用 Pydantic v2 进行数据校验。
"""

from datetime import datetime
from typing import Optional, List, Any
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict
from enum import Enum


class RunStatusEnum(str, Enum):
    """运行状态枚举"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class SampleStatusEnum(str, Enum):
    """样本状态枚举"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class InputTypeEnum(str, Enum):
    """输入类型枚举"""
    TEXT = "text"
    VIDEO = "video"


class ModalityTypeEnum(str, Enum):
    """模态类型枚举"""
    TEXT = "text"
    IMAGE = "image"
    VIDEO = "video"
    MIXED = "mixed"


class ModelProviderEnum(str, Enum):
    """模型提供商枚举"""
    GEMINI = "gemini"
    OPENAI = "openai"


# =========================
# Dataset Schemas
# =========================

class DatasetBase(BaseModel):
    """数据集基础字段"""
    name: str = Field(..., description="数据集名称")
    version: str = Field(default="1.0.0", description="数据集版本")
    description: Optional[str] = Field(None, description="数据集描述")
    storage_path: str = Field(..., description="数据集存储路径")
    input_type: str = Field(default="all", description="支持的输入类型")
    total_samples: int = Field(default=0, description="样本总数")


class DatasetCreate(DatasetBase):
    """创建数据集请求"""
    metadata: Optional[dict] = Field(None, description="其他元数据")


class DatasetRead(BaseModel):
    """数据集响应"""
    id: UUID
    name: str
    version: str = Field(default="1.0.0", description="数据集版本")
    description: Optional[str] = None
    storage_path: str
    input_type: str = Field(default="all", description="支持的输入类型")
    total_samples: int = Field(default=0, description="样本总数")
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DatasetListResponse(BaseModel):
    """数据集列表响应"""
    total: int
    items: List[DatasetRead]


# =========================
# Prompt Schemas
# =========================

class PromptBase(BaseModel):
    """提示词基础字段"""
    name: str = Field(..., description="提示词名称")
    version: str = Field(default="1.0.0", description="版本号")
    content: str = Field(..., description="提示词内容")
    description: Optional[str] = Field(None, description="提示词描述")
    input_type: str = Field(default="all", description="适用输入类型")


class PromptCreate(PromptBase):
    """创建提示词请求"""
    metadata: Optional[dict] = Field(None, description="其他配置")


class PromptRead(PromptBase):
    """提示词响应"""
    id: UUID
    metadata: Optional[dict] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# =========================
# Sample Schemas
# =========================

class SampleRead(BaseModel):
    """样本响应"""
    id: UUID
    dataset_id: UUID
    sample_id: str
    modality: str = Field(default="text", description="模态类型")
    input_text: Optional[str] = None
    image_path: Optional[str] = None
    video_path: Optional[str] = None
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SampleListResponse(BaseModel):
    """样本列表响应"""
    total: int
    items: List[SampleRead]


class SampleCreate(BaseModel):
    """创建样本请求"""
    sample_id: str = Field(..., description="样本 ID")
    text: Optional[str] = Field(None, description="文本输入")
    gold_standard: Optional[dict] = Field(None, description="标准答案")
    sample_metadata: Optional[dict] = Field(None, description="样本元数据")


# =========================
# Run Schemas
# =========================

class ModelConfig(BaseModel):
    """模型配置"""
    provider: str = Field(..., description="模型提供商")
    name: str = Field(..., description="模型名称")
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    top_p: float = Field(default=0.95, ge=0.0, le=1.0)
    top_k: int = Field(default=64, ge=1)
    max_tokens: int = Field(default=4096, ge=1)


class RunConfig(BaseModel):
    """运行配置"""
    max_concurrent: int = Field(default=5, ge=1, le=20)
    retry_attempts: int = Field(default=3, ge=0, le=10)
    retry_delay: int = Field(default=60, ge=1)
    max_video_frames: int = Field(default=20, ge=1, le=50)


class RunCreate(BaseModel):
    """创建实验请求"""
    dataset_id: UUID = Field(..., description="数据集 ID")
    prompt_id: Optional[UUID] = Field(None, description="提示词 ID（可选，使用自定义提示词时可不填）")
    llm_config: ModelConfig = Field(..., alias="model_config", description="模型配置")
    run_config: Optional[RunConfig] = Field(None, description="运行配置")
    system_prompt: Optional[str] = Field(None, description="系统提示词（定义模型角色和行为准则）")
    user_prompt_template: Optional[str] = Field(None, description="用户提示词模板（支持 {{input_text}} 等变量）")
    custom_prompt: Optional[str] = Field(None, alias="custom_prompt", description="自定义提示词（完整提示词内容）")

    model_config = ConfigDict(populate_by_name=True)


class RunProgress(BaseModel):
    """运行进度"""
    total: int = Field(default=0, description="总样本数")
    completed: int = Field(default=0, description="已完成数")
    failed: int = Field(default=0, description="失败数")
    pending: int = Field(default=0, description="待处理数")


class RunMetrics(BaseModel):
    """运行指标摘要"""
    success_rate: Optional[float] = Field(None, description="成功率")
    avg_latency_ms: Optional[float] = Field(None, description="平均延迟(ms)")
    avg_tokens: Optional[float] = Field(None, description="平均 Token 消耗")
    field_match_rate: Optional[float] = Field(None, description="字段匹配率")
    step_overlap: Optional[float] = Field(None, description="步骤重合度")


class RunRead(BaseModel):
    """实验响应"""
    id: UUID
    run_id: str = Field(..., description="人类可读运行 ID")
    dataset_id: UUID
    prompt_id: UUID
    llm_config: dict = Field(alias="model_config", description="模型配置")
    run_config: Optional[dict] = None
    status: str
    progress: RunProgress = Field(default_factory=RunProgress)
    metrics: Optional[dict] = None
    error_message: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class RunListResponse(BaseModel):
    """实验列表响应"""
    total: int
    items: List[RunRead]


class RunCreateResponse(BaseModel):
    """创建实验响应"""
    run_id: UUID
    task_id: str = Field(..., description="Celery 任务 ID")
    message: str = "Run created successfully"


# =========================
# EvaluationResult Schemas
# =========================

class EvaluationResultBase(BaseModel):
    """评测结果基础字段"""
    sample_id: UUID
    status: str
    raw_output: Optional[str] = None
    parsed_output: Optional[dict] = None
    parse_error: Optional[str] = None
    schema_errors: Optional[List[str]] = None
    scores: Optional[dict] = None
    overall_score: Optional[float] = None
    latency_ms: Optional[int] = None
    token_usage: Optional[dict] = None
    error_message: Optional[str] = None
    retry_count: int = 0


class EvaluationResultRead(EvaluationResultBase):
    """评测结果响应"""
    id: UUID
    run_id: UUID
    created_at: datetime
    completed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class EvaluationResultWithSample(EvaluationResultRead):
    """包含样本信息的评测结果"""
    sample: Optional[dict] = None


class EvaluationResultListResponse(BaseModel):
    """评测结果列表响应"""
    total: int
    items: List[EvaluationResultRead]
    page: int
    page_size: int


# =========================
# Registry Schemas
# =========================

class RegistryDataset(BaseModel):
    """注册中心数据集信息"""
    id: UUID
    name: str
    version: str
    description: Optional[str]
    input_type: str
    total_samples: int


class RegistryPrompt(BaseModel):
    """注册中心提示词信息"""
    id: UUID
    name: str
    version: str
    description: Optional[str]
    input_type: str


class RegistryModel(BaseModel):
    """注册中心模型信息"""
    provider: str
    name: str
    display_name: str
    supports_video: bool
    supports_images: bool
    max_tokens: int
    description: str


class RegistryResponse(BaseModel):
    """注册中心响应"""
    datasets: List[RegistryDataset]
    prompts: List[RegistryPrompt]
    models: List[RegistryModel]


# =========================
# Error Schemas
# =========================

class ErrorDetail(BaseModel):
    """错误详情"""
    code: str
    message: str
    field: Optional[str] = None


class ErrorResponse(BaseModel):
    """标准错误响应"""
    error: ErrorDetail
    request_id: Optional[str] = None


# =========================
# Health Check
# =========================

class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str
    version: str
    database: str
    redis: str


# =========================
# Playground Schemas
# =========================

class PlaygroundRequest(BaseModel):
    """Playground 请求"""
    text: Optional[str] = Field(None, description="文本输入")
    prompt_id: Optional[UUID] = Field(None, description="提示词 ID")
    llm_config: Optional[ModelConfig] = Field(None, description="模型配置")


class PlaygroundResponse(BaseModel):
    """Playground 响应"""
    inference_id: str = Field(..., description="推理 ID")
    sample_id: str = Field(..., description="临时样本 ID")
    modality: str = Field(..., description="检测到的模态类型")
    status: str = Field(default="pending", description="处理状态")
    message: str = Field(default="Playground inference started")
