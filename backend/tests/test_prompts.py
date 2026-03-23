"""
动态提示词引擎测试

测试提示词模板系统的功能：
- 变量替换
- 条件块处理
- 默认提示词加载
- 提示词长度验证
"""

import os
import json
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from app.services.prompt_engine import (
    PromptEngine,
    PreparedPrompt,
    create_prompt_engine,
    DEFAULT_SYSTEM_PROMPT,
    DEFAULT_USER_PROMPT_TEMPLATE,
)
from app.db.models import Sample


class TestVariableSubstitution:
    """变量替换测试"""
    
    def setup(self):
        """设置测试环境"""
        self.engine = PromptEngine()
    
    def test_simple_variable(self):
        """Case: 简单变量替换"""
        template = "Bug description: {{input_text}}"
        variables = {"input_text": "Login button not working"}
        
        result = self.engine.substitute_variables(template, variables)
        
        assert result == "Bug description: Login button not working"
    
    def test_multiple_variables(self):
        """Case: 多变量替换"""
        template = "ID: {{sample_id}}, Modality: {{modality}}"
        variables = {
            "sample_id": "sample_001",
            "modality": "video"
        }
        
        result = self.engine.substitute_variables(template, variables)
        
        assert result == "ID: sample_001, Modality: video"
    
    def test_nested_variable(self):
        """Case: 嵌套变量替换"""
        template = "OS: {{sample_metadata.os}}, Browser: {{sample_metadata.browser}}"
        variables = {
            "sample_metadata": {
                "os": "Windows 11",
                "browser": "Chrome 120"
            }
        }
        
        result = self.engine.substitute_variables(template, variables)
        
        assert result == "OS: Windows 11, Browser: Chrome 120"
    
    def test_missing_variable(self):
        """Case: 变量缺失时使用空字符串"""
        template = "Bug: {{input_text}}, OS: {{sample_metadata.os}}"
        variables = {"input_text": "Test bug"}
        
        result = self.engine.substitute_variables(template, variables)
        
        assert result == "Bug: Test bug, OS: "
    
    def test_dict_to_json(self):
        """Case: 字典变量转 JSON"""
        template = "Gold standard: {{gold_standard}}"
        variables = {
            "gold_standard": {"title": "Test Bug", "severity": "high"}
        }
        
        result = self.engine.substitute_variables(template, variables)
        
        assert '"title": "Test Bug"' in result
        assert '"severity": "high"' in result


class TestConditionalBlocks:
    """条件块测试"""
    
    def setup(self):
        """设置测试环境"""
        self.engine = PromptEngine()
    
    def test_conditional_block_present(self):
        """Case: 条件块变量存在"""
        template = """
Bug: {{input_text}}
{% if sample_metadata %}
OS: {{sample_metadata.os}}
{% endif %}
        """
        variables = {
            "input_text": "Test bug",
            "sample_metadata": {"os": "Windows 11"}
        }
        
        result = self.engine.substitute_variables(template, variables)
        
        assert "Bug: Test bug" in result
        assert "OS: Windows 11" in result
    
    def test_conditional_block_missing(self):
        """Case: 条件块变量不存在"""
        template = """
Bug: {{input_text}}
{% if sample_metadata %}
OS: {{sample_metadata.os}}
{% endif %}
        """
        variables = {"input_text": "Test bug"}
        
        result = self.engine.substitute_variables(template, variables)
        
        assert "Bug: Test bug" in result
        assert "OS:" not in result
    
    def test_nested_in_conditional(self):
        """Case: 条件块内的嵌套变量"""
        template = """
{% if sample_metadata %}
Environment:
- OS: {{sample_metadata.os}}
- Browser: {{sample_metadata.browser}}
{% endif %}
        """
        variables = {
            "sample_metadata": {
                "os": "macOS",
                "browser": "Safari"
            }
        }
        
        result = self.engine.substitute_variables(template, variables)
        
        assert "OS: macOS" in result
        assert "Browser: Safari" in result


class TestSampleVariableExtraction:
    """样本变量提取测试"""
    
    def setup(self):
        """设置测试环境"""
        self.engine = PromptEngine()
    
    def test_extract_from_text_sample(self):
        """Case: 从纯文本样本提取变量"""
        sample = Sample(
            id="test-id",
            dataset_id="dataset-id",
            sample_id="sample_001",
            modality="text",
            input_text="Login button not working",
            sample_metadata={"os": "Windows 11"},
        )
        
        variables = self.engine.extract_variables(sample)
        
        assert variables["input_text"] == "Login button not working"
        assert variables["sample_id"] == "sample_001"
        assert variables["modality"] == "text"
        assert variables["sample_metadata"]["os"] == "Windows 11"
    
    def test_extract_from_video_sample(self):
        """Case: 从视频样本提取变量"""
        sample = Sample(
            id="test-id",
            dataset_id="dataset-id",
            sample_id="sample_002",
            modality="video",
            input_text=None,
            video_path="videos/test.mp4",
            sample_metadata={"browser": "Chrome"},
        )
        
        variables = self.engine.extract_variables(sample)
        
        assert variables["input_text"] == ""
        assert variables["modality"] == "video"
        assert variables["sample_metadata"]["browser"] == "Chrome"
    
    def test_extract_without_metadata(self):
        """Case: 样本无元数据"""
        sample = Sample(
            id="test-id",
            dataset_id="dataset-id",
            sample_id="sample_003",
            modality="text",
            input_text="Test bug",
            sample_metadata=None,
        )
        
        variables = self.engine.extract_variables(sample)
        
        assert variables["input_text"] == "Test bug"
        assert variables["sample_metadata"] == {}


class TestDefaultPromptLoading:
    """默认提示词加载测试"""
    
    def test_load_default_prompts(self):
        """Case: 加载默认提示词"""
        engine = PromptEngine()
        
        system, user = engine.load_default_prompts()
        
        assert len(system) > 0
        assert len(user) > 0
        assert "{{input_text}}" in user
    
    def test_load_from_file(self, tmp_path):
        """Case: 从文件加载提示词"""
        prompts_dir = tmp_path / "prompts"
        prompts_dir.mkdir()
        
        system_file = prompts_dir / "default_system.txt"
        system_file.write_text("Custom system prompt", encoding='utf-8')
        
        user_file = prompts_dir / "default_ticket_v1.txt"
        user_file.write_text("Custom user template: {{input_text}}", encoding='utf-8')
        
        engine = PromptEngine(prompts_dir=prompts_dir)
        system, user = engine.load_default_prompts()
        
        assert system == "Custom system prompt"
        assert user == "Custom user template: {{input_text}}"


class TestPromptPreparation:
    """提示词准备测试"""
    
    def setup(self):
        """设置测试环境"""
        self.engine = PromptEngine()
    
    def test_prepare_with_custom_prompts(self):
        """Case: 使用自定义提示词"""
        sample = Sample(
            id="test-id",
            dataset_id="dataset-id",
            sample_id="sample_001",
            modality="text",
            input_text="Test bug description",
        )
        
        prepared = self.engine.prepare_prompt(
            sample=sample,
            system_prompt="You are a QA engineer.",
            user_prompt_template="Analyze: {{input_text}}",
        )
        
        assert prepared.system_prompt == "You are a QA engineer."
        assert prepared.user_prompt == "Analyze: Test bug description"
    
    def test_prepare_with_default_prompts(self):
        """Case: 使用默认提示词"""
        sample = Sample(
            id="test-id",
            dataset_id="dataset-id",
            sample_id="sample_001",
            modality="text",
            input_text="Bug description here",
        )
        
        prepared = self.engine.prepare_prompt(sample=sample)
        
        assert len(prepared.system_prompt) > 0
        assert "Bug description here" in prepared.user_prompt
    
    def test_prepare_with_partial_custom(self):
        """Case: 部分自定义提示词"""
        sample = Sample(
            id="test-id",
            dataset_id="dataset-id",
            sample_id="sample_001",
            modality="text",
            input_text="Test bug",
        )
        
        prepared = self.engine.prepare_prompt(
            sample=sample,
            system_prompt="Custom system prompt",
        )
        
        assert prepared.system_prompt == "Custom system prompt"
        assert len(prepared.user_prompt) > 0


class TestPromptLengthValidation:
    """提示词长度验证测试"""
    
    def setup(self):
        """设置测试环境"""
        self.engine = PromptEngine()
    
    def test_validate_short_prompt(self):
        """Case: 短提示词通过验证"""
        system = "You are a QA engineer."
        user = "Analyze this bug."
        
        result = self.engine.validate_prompt_length(
            system_prompt=system,
            user_prompt=user,
            context_window=128000,
            max_prompt_ratio=0.2,
        )
        
        assert result is True
    
    def test_validate_long_prompt(self):
        """Case: 超长提示词验证失败"""
        system = "x" * 50000
        user = "y" * 50000
        
        result = self.engine.validate_prompt_length(
            system_prompt=system,
            user_prompt=user,
            context_window=128000,
            max_prompt_ratio=0.2,
        )
        
        assert result is False
    
    def test_estimate_token_count_english(self):
        """Case: 英文 Token 估算"""
        text = "This is a test sentence with multiple words."
        
        tokens = self.engine.estimate_token_count(text)
        
        assert tokens > 0
        assert tokens < len(text)
    
    def test_estimate_token_count_chinese(self):
        """Case: 中文 Token 估算"""
        text = "这是一个测试句子，包含多个中文字符。"
        
        tokens = self.engine.estimate_token_count(text)
        
        assert tokens > 0


class TestJSONEscaping:
    """JSON 转义测试"""
    
    def setup(self):
        """设置测试环境"""
        self.engine = PromptEngine()
    
    def test_escape_quotes(self):
        """Case: 转义引号"""
        text = 'He said "Hello"'
        
        result = self.engine.escape_json_special_chars(text)
        
        assert result == 'He said \\"Hello\\"'
    
    def test_escape_backslash(self):
        """Case: 转义反斜杠"""
        text = "Path: C:\\Users\\test"
        
        result = self.engine.escape_json_special_chars(text)
        
        assert result == "Path: C:\\\\Users\\\\test"


class TestPromptFromDatabase:
    """从数据库加载提示词测试"""
    
    def setup(self):
        """设置测试环境"""
        self.engine = PromptEngine()
    
    def test_load_json_prompt(self):
        """Case: 加载 JSON 格式提示词"""
        prompt_content = json.dumps({
            "system_prompt": "System from DB",
            "user_prompt_template": "User template from DB"
        })
        
        system, user = self.engine.load_prompt_from_db(prompt_content)
        
        assert system == "System from DB"
        assert user == "User template from DB"
    
    def test_load_plain_text_prompt(self):
        """Case: 加载纯文本提示词"""
        prompt_content = "Plain text prompt"
        
        system, user = self.engine.load_prompt_from_db(prompt_content)
        
        assert system == ""
        assert user == "Plain text prompt"
    
    def test_load_partial_json_prompt(self):
        """Case: 加载部分 JSON 提示词"""
        prompt_content = json.dumps({
            "user_prompt_template": "Only user template"
        })
        
        system, user = self.engine.load_prompt_from_db(prompt_content)
        
        assert system == ""
        assert user == "Only user template"


class TestIntegration:
    """集成测试"""
    
    def test_full_prompt_workflow(self):
        """Case: 完整提示词工作流"""
        engine = PromptEngine()
        
        sample = Sample(
            id="test-id",
            dataset_id="dataset-id",
            sample_id="sample_integration",
            modality="mixed",
            input_text="Login button fails on mobile",
            sample_metadata={
                "os": "iOS 17",
                "browser": "Safari",
                "version": "2.0.1"
            },
        )
        
        custom_system = "You are a senior QA engineer. Output in JSON format."
        custom_template = """
Analyze this bug report:
{{input_text}}

{% if sample_metadata %}
Environment:
- OS: {{sample_metadata.os}}
- Browser: {{sample_metadata.browser}}
{% endif %}

Provide a structured bug ticket.
        """
        
        prepared = engine.prepare_prompt(
            sample=sample,
            system_prompt=custom_system,
            user_prompt_template=custom_template,
        )
        
        assert "senior QA engineer" in prepared.system_prompt
        assert "Login button fails on mobile" in prepared.user_prompt
        assert "iOS 17" in prepared.user_prompt
        assert "Safari" in prepared.user_prompt
        
        is_valid = engine.validate_prompt_length(
            prepared.system_prompt,
            prepared.user_prompt
        )
        assert is_valid is True
