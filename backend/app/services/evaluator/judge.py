"""
LLM-as-a-Judge 主观评分模块

实现隐藏裁判机制：
- 裁判模型固定在服务端，前端用户无法选择
- API Key 从环境变量读取，确保安全性
- 主观指标：title_quality, steps_logic, severity_rationality

设计原则：
1. 隐藏性：裁判配置不暴露给前端
2. 一致性：使用 temperature=0 保证评分稳定
3. 容错性：裁判失败不影响硬指标
"""

import os
import json
import logging
import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Any

from openai import AsyncOpenAI

logger = logging.getLogger(__name__)


JUDGE_MODEL = os.getenv("INTERNAL_JUDGE_MODEL", "gpt-4o")
JUDGE_API_KEY = os.getenv("INTERNAL_JUDGE_API_KEY", os.getenv("OPENAI_API_KEY"))
JUDGE_BASE_URL = os.getenv("INTERNAL_JUDGE_BASE_URL", "https://api.openai.com/v1")

PROMPTS_DIR = Path(__file__).parent.parent.parent / "prompts"


@dataclass
class SubjectiveScores:
    """主观评分结果"""
    title_quality: float
    steps_logic: float
    severity_rationality: float
    overall_score: float
    reasoning: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "title_quality": round(self.title_quality, 2),
            "steps_logic": round(self.steps_logic, 2),
            "severity_rationality": round(self.severity_rationality, 2),
            "overall_score": round(self.overall_score, 2),
            "reasoning": self.reasoning,
        }


@dataclass
class JudgeResult:
    """裁判结果"""
    success: bool
    scores: Optional[SubjectiveScores] = None
    raw_response: str = ""
    token_usage: Optional[Dict[str, int]] = None
    error: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "scores": self.scores.to_dict() if self.scores else None,
            "raw_response": self.raw_response,
            "token_usage": self.token_usage,
            "error": self.error,
        }


def load_judge_prompt() -> str:
    """
    加载裁判提示词模板
    
    Returns:
        str: 提示词模板
    """
    prompt_path = PROMPTS_DIR / "judge_prompt_v1.txt"
    
    if prompt_path.exists():
        return prompt_path.read_text(encoding='utf-8')
    
    return DEFAULT_JUDGE_PROMPT


DEFAULT_JUDGE_PROMPT = """You are an expert QA engineer acting as a judge to evaluate bug ticket quality.

## Your Task
Compare the predicted bug ticket against the gold standard and provide scores for each dimension.

## Input
- **Original Input**: The user's bug description
- **Gold Standard**: The reference bug ticket (correct answer)
- **Predicted Output**: The model's generated bug ticket

## Scoring Rubric (1-5 scale)

### title_quality (标题质量)
- 5: Title is concise, accurate, and professional
- 4: Title is good but could be slightly improved
- 3: Title is acceptable but lacks clarity or precision
- 2: Title is vague or misleading
- 1: Title is missing or completely irrelevant

### steps_logic (步骤逻辑)
- 5: Steps are clear, logical, and reproducible
- 4: Steps are good with minor clarity issues
- 3: Steps are acceptable but could be clearer
- 2: Steps are confusing or incomplete
- 1: Steps are missing or illogical

### severity_rationality (严重程度合理性)
- 5: Severity perfectly matches the bug impact
- 4: Severity is appropriate with minor deviation
- 3: Severity is acceptable but debatable
- 2: Severity is inappropriate
- 1: Severity is missing or completely wrong

## Output Format
Return ONLY a valid JSON object:
```json
{
    "scores": {
        "title_quality": <1-5>,
        "steps_logic": <1-5>,
        "severity_rationality": <1-5>
    },
    "reasoning": "<Brief explanation of the scores>"
}
```

## Evaluation Input

**Original Input**:
{{input_text}}

**Gold Standard**:
{{gold_standard}}

**Predicted Output**:
{{predicted_output}}

Provide your evaluation in the specified JSON format.
"""


class LLMJudge:
    """
    LLM 裁判类
    
    使用隐藏的裁判模型对模型输出进行主观评分。
    """
    
    def __init__(
        self,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: int = 60,
    ):
        """
        初始化裁判
        
        Args:
            model: 裁判模型名称（默认从环境变量读取）
            api_key: API Key（默认从环境变量读取）
            base_url: API Base URL
            timeout: 请求超时时间
        """
        self.model = model or JUDGE_MODEL
        self.api_key = api_key or JUDGE_API_KEY
        self.base_url = base_url or JUDGE_BASE_URL
        self.timeout = timeout
        
        if not self.api_key:
            raise ValueError(
                "Judge API key not configured. "
                "Please set INTERNAL_JUDGE_API_KEY or OPENAI_API_KEY environment variable."
            )
        
        self._client: Optional[AsyncOpenAI] = None
        self._prompt_template = load_judge_prompt()
    
    def _get_client(self) -> AsyncOpenAI:
        """获取或创建 OpenAI 客户端"""
        if self._client is None:
            self._client = AsyncOpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
                timeout=self.timeout,
            )
        return self._client
    
    def _build_judge_prompt(
        self,
        input_text: str,
        gold_standard: Dict[str, Any],
        predicted_output: Dict[str, Any],
    ) -> str:
        """
        构建裁判提示词
        
        Args:
            input_text: 原始输入文本
            gold_standard: 标准答案
            predicted_output: 预测输出
            
        Returns:
            str: 完整的裁判提示词
        """
        prompt = self._prompt_template
        
        prompt = prompt.replace("{{input_text}}", input_text or "N/A")
        prompt = prompt.replace(
            "{{gold_standard}}",
            json.dumps(gold_standard, ensure_ascii=False, indent=2)
        )
        prompt = prompt.replace(
            "{{predicted_output}}",
            json.dumps(predicted_output, ensure_ascii=False, indent=2)
        )
        
        return prompt
    
    def _parse_judge_response(self, response_text: str) -> Optional[SubjectiveScores]:
        """
        解析裁判响应
        
        Args:
            response_text: 裁判模型的原始响应
            
        Returns:
            Optional[SubjectiveScores]: 解析后的评分
        """
        try:
            data = json.loads(response_text)
            
            if "scores" in data:
                scores = data["scores"]
                title_quality = float(scores.get("title_quality", 0))
                steps_logic = float(scores.get("steps_logic", 0))
                severity_rationality = float(scores.get("severity_rationality", 0))
                
                title_quality = max(1, min(5, title_quality))
                steps_logic = max(1, min(5, steps_logic))
                severity_rationality = max(1, min(5, severity_rationality))
                
                overall_score = (title_quality + steps_logic + severity_rationality) / 3.0
                
                return SubjectiveScores(
                    title_quality=title_quality,
                    steps_logic=steps_logic,
                    severity_rationality=severity_rationality,
                    overall_score=overall_score,
                    reasoning=data.get("reasoning", ""),
                )
            
            return None
            
        except json.JSONDecodeError:
            logger.error(f"Failed to parse judge response: {response_text[:200]}")
            return None
    
    async def evaluate(
        self,
        input_text: str,
        gold_standard: Dict[str, Any],
        predicted_output: Dict[str, Any],
    ) -> JudgeResult:
        """
        执行主观评分
        
        Args:
            input_text: 原始输入文本
            gold_standard: 标准答案
            predicted_output: 预测输出
            
        Returns:
            JudgeResult: 裁判结果
        """
        try:
            client = self._get_client()
            
            prompt = self._build_judge_prompt(input_text, gold_standard, predicted_output)
            
            response = await asyncio.wait_for(
                client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": "You are an expert QA judge. Always respond with valid JSON only."},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.0,
                    max_tokens=1000,
                ),
                timeout=self.timeout,
            )
            
            raw_response = response.choices[0].message.content or ""
            
            token_usage = None
            if response.usage:
                token_usage = {
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens,
                }
                logger.info(
                    f"Judge API call - Model: {self.model}, "
                    f"Tokens: {token_usage['total_tokens']} "
                    f"(prompt: {token_usage['prompt_tokens']}, completion: {token_usage['completion_tokens']})"
                )
            
            scores = self._parse_judge_response(raw_response)
            
            if scores:
                return JudgeResult(
                    success=True,
                    scores=scores,
                    raw_response=raw_response,
                    token_usage=token_usage,
                )
            else:
                return JudgeResult(
                    success=False,
                    raw_response=raw_response,
                    token_usage=token_usage,
                    error="Failed to parse judge response",
                )
                
        except asyncio.TimeoutError:
            error_msg = f"Judge API timeout after {self.timeout}s"
            logger.error(error_msg)
            return JudgeResult(success=False, error=error_msg)
            
        except Exception as e:
            error_msg = f"Judge API error: {str(e)}"
            logger.error(error_msg)
            return JudgeResult(success=False, error=error_msg)


async def run_judge_evaluation(
    input_text: str,
    gold_standard: Dict[str, Any],
    predicted_output: Dict[str, Any],
    model: Optional[str] = None,
) -> JudgeResult:
    """
    便捷函数：运行裁判评估
    
    Args:
        input_text: 原始输入文本
        gold_standard: 标准答案
        predicted_output: 预测输出
        model: 裁判模型名称
        
    Returns:
        JudgeResult: 裁判结果
    """
    judge = LLMJudge(model=model)
    return await judge.evaluate(input_text, gold_standard, predicted_output)
