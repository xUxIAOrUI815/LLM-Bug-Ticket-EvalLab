"""
动态提示词引擎

实现灵活的提示词模板系统：
- 变量替换（支持 {{input_text}}, {{sample_metadata}} 等）
- 默认提示词加载
- 多模态上下文编排
- 提示词版本化存储

设计原则：
1. 容错性：变量缺失时使用空字符串
2. 安全性：转义特殊字符防止注入
3. 可追溯：完整存储实际使用的提示词
"""

import os
import re
import json
import logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List

from app.db.models import Sample

logger = logging.getLogger(__name__)


DEFAULT_PROMPTS_DIR = Path(__file__).parent.parent / "prompts"

DEFAULT_SYSTEM_PROMPT = """You are an experienced QA engineer specializing in bug ticket documentation. Your task is to analyze bug reports and generate structured, professional bug tickets.

Guidelines:
- Be precise and concise
- Include all relevant technical details
- Use standard bug ticket format
- Output in valid JSON format"""

DEFAULT_USER_PROMPT_TEMPLATE = """Analyze the following bug report and generate a structured bug ticket.

Bug Description:
{{input_text}}

{% if sample_metadata %}
Environment Information:
- OS: {{sample_metadata.os}}
- Browser: {{sample_metadata.browser}}
- Version: {{sample_metadata.version}}
{% endif %}

Please output the bug ticket in the following JSON format:
{
    "title": "Brief bug title",
    "steps": ["Step 1", "Step 2", ...],
    "expected": "Expected behavior",
    "actual": "Actual behavior",
    "severity": "low/medium/high/critical",
    "environment": {
        "os": "...",
        "browser": "...",
        "version": "..."
    },
    "tags": ["tag1", "tag2"],
    "confidence": 0.0-1.0
}"""


@dataclass
class PreparedPrompt:
    """准备好的提示词"""
    system_prompt: str
    user_prompt: str
    template_variables: Dict[str, Any] = field(default_factory=dict)


class PromptEngine:
    """
    提示词引擎
    
    负责：
    1. 模板变量替换
    2. 默认提示词加载
    3. 多模态上下文编排
    """
    
    VARIABLE_PATTERN = re.compile(r'\{\{(\w+(?:\.\w+)*)\}\}')
    BLOCK_PATTERN = re.compile(r'\{%\s*if\s+(\w+(?:\.\w+)*)\s*%\}(.*?)\{%\s*endif\s*%\}', re.DOTALL)
    
    def __init__(self, prompts_dir: Optional[Path] = None):
        """
        初始化提示词引擎
        
        Args:
            prompts_dir: 提示词目录，默认为 backend/app/prompts
        """
        self.prompts_dir = prompts_dir or DEFAULT_PROMPTS_DIR
        self._default_system_prompt: Optional[str] = None
        self._default_user_template: Optional[str] = None
    
    def load_default_prompts(self) -> tuple[str, str]:
        """
        加载默认提示词
        
        Returns:
            tuple: (system_prompt, user_template)
        """
        if self._default_system_prompt is None:
            system_path = self.prompts_dir / "default_system.txt"
            if system_path.exists():
                self._default_system_prompt = system_path.read_text(encoding='utf-8')
            else:
                self._default_system_prompt = DEFAULT_SYSTEM_PROMPT
        
        if self._default_user_template is None:
            user_path = self.prompts_dir / "default_ticket_v1.txt"
            if user_path.exists():
                self._default_user_template = user_path.read_text(encoding='utf-8')
            else:
                self._default_user_template = DEFAULT_USER_PROMPT_TEMPLATE
        
        return self._default_system_prompt, self._default_user_template
    
    def load_prompt_from_db(self, prompt_content: str) -> tuple[str, str]:
        """
        从数据库加载提示词
        
        Args:
            prompt_content: 数据库中存储的提示词内容
            
        Returns:
            tuple: (system_prompt, user_template)
        """
        try:
            data = json.loads(prompt_content)
            system = data.get('system_prompt', '')
            user = data.get('user_prompt_template', '')
            return system, user
        except json.JSONDecodeError:
            return '', prompt_content
    
    def extract_variables(self, sample: Sample) -> Dict[str, Any]:
        """
        从样本中提取模板变量
        
        Args:
            sample: 样本对象
            
        Returns:
            Dict: 模板变量字典
        """
        variables = {
            'input_text': sample.input_text or '',
            'sample_id': sample.sample_id,
            'modality': sample.modality,
            'dataset_id': str(sample.dataset_id),
        }
        
        if sample.sample_metadata:
            if isinstance(sample.sample_metadata, dict):
                variables['sample_metadata'] = sample.sample_metadata
            else:
                variables['sample_metadata'] = {}
        else:
            variables['sample_metadata'] = {}
        
        if sample.gold_standard:
            variables['gold_standard'] = sample.gold_standard
        
        return variables
    
    def substitute_variables(
        self,
        template: str,
        variables: Dict[str, Any]
    ) -> str:
        """
        替换模板中的变量
        
        支持：
        - 简单变量：{{variable}}
        - 嵌套变量：{{object.property}}
        - 条件块：{% if variable %}...{% endif %}
        
        Args:
            template: 模板字符串
            variables: 变量字典
            
        Returns:
            str: 替换后的字符串
        """
        result = self._process_conditional_blocks(template, variables)
        
        result = self._substitute_simple_variables(result, variables)
        
        return result.strip()
    
    def _process_conditional_blocks(
        self,
        template: str,
        variables: Dict[str, Any]
    ) -> str:
        """
        处理条件块
        
        Args:
            template: 模板字符串
            variables: 变量字典
            
        Returns:
            str: 处理后的字符串
        """
        def replace_block(match):
            var_path = match.group(1)
            block_content = match.group(2)
            
            value = self._get_nested_value(variables, var_path)
            
            if value:
                return self._substitute_simple_variables(block_content, variables)
            return ''
        
        return self.BLOCK_PATTERN.sub(replace_block, template)
    
    def _substitute_simple_variables(
        self,
        template: str,
        variables: Dict[str, Any]
    ) -> str:
        """
        替换简单变量
        
        Args:
            template: 模板字符串
            variables: 变量字典
            
        Returns:
            str: 替换后的字符串
        """
        def replace_var(match):
            var_path = match.group(1)
            value = self._get_nested_value(variables, var_path)
            
            if value is None:
                return ''
            
            if isinstance(value, (dict, list)):
                return json.dumps(value, ensure_ascii=False)
            
            return str(value)
        
        return self.VARIABLE_PATTERN.sub(replace_var, template)
    
    def _get_nested_value(
        self,
        data: Dict[str, Any],
        path: str
    ) -> Any:
        """
        获取嵌套值
        
        Args:
            data: 数据字典
            path: 点分隔的路径（如 "sample_metadata.os"）
            
        Returns:
            Any: 值，不存在则返回 None
        """
        keys = path.split('.')
        value = data
        
        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return None
        
        return value
    
    def prepare_prompt(
        self,
        sample: Sample,
        system_prompt: Optional[str] = None,
        user_prompt_template: Optional[str] = None,
    ) -> PreparedPrompt:
        """
        准备提示词
        
        Args:
            sample: 样本对象
            system_prompt: 系统提示词（可选，使用默认）
            user_prompt_template: 用户提示词模板（可选，使用默认）
            
        Returns:
            PreparedPrompt: 准备好的提示词
        """
        default_system, default_user = self.load_default_prompts()
        
        final_system = system_prompt or default_system
        final_template = user_prompt_template or default_user
        
        variables = self.extract_variables(sample)
        
        user_prompt = self.substitute_variables(final_template, variables)
        
        return PreparedPrompt(
            system_prompt=final_system,
            user_prompt=user_prompt,
            template_variables=variables,
        )
    
    def estimate_token_count(self, text: str) -> int:
        """
        估算文本的 Token 数量
        
        简单估算：英文约 4 字符 = 1 token，中文约 1.5 字符 = 1 token
        
        Args:
            text: 文本
            
        Returns:
            int: 估算的 token 数
        """
        chinese_chars = sum(1 for c in text if '\u4e00' <= c <= '\u9fff')
        other_chars = len(text) - chinese_chars
        
        estimated_tokens = int(chinese_chars / 1.5 + other_chars / 4)
        
        return max(estimated_tokens, 1)
    
    def validate_prompt_length(
        self,
        system_prompt: str,
        user_prompt: str,
        context_window: int = 128000,
        max_prompt_ratio: float = 0.2
    ) -> bool:
        """
        验证提示词长度
        
        确保提示词不超过 context_window 的指定比例
        
        Args:
            system_prompt: 系统提示词
            user_prompt: 用户提示词
            context_window: 模型上下文窗口大小
            max_prompt_ratio: 最大提示词占比
            
        Returns:
            bool: 是否通过验证
        """
        total_text = system_prompt + user_prompt
        estimated_tokens = self.estimate_token_count(total_text)
        max_tokens = int(context_window * max_prompt_ratio)
        
        if estimated_tokens > max_tokens:
            logger.warning(
                f"Prompt length ({estimated_tokens} tokens) exceeds "
                f"maximum allowed ({max_tokens} tokens)"
            )
            return False
        
        return True
    
    def escape_json_special_chars(self, text: str) -> str:
        """
        转义 JSON 特殊字符
        
        防止用户输入破坏 JSON 请求结构
        
        Args:
            text: 原始文本
            
        Returns:
            str: 转义后的文本
        """
        return text.replace('\\', '\\\\').replace('"', '\\"')


def create_prompt_engine(prompts_dir: Optional[Path] = None) -> PromptEngine:
    """
    创建提示词引擎实例
    
    Args:
        prompts_dir: 提示词目录
        
    Returns:
        PromptEngine: 提示词引擎实例
    """
    return PromptEngine(prompts_dir=prompts_dir)
