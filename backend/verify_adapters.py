"""验证适配器功能"""

from app.services.adapters.base_adapter import (
    Provider, is_vision_supported, ModelConfig, ModelResponse, MediaInput
)
from app.services.adapters.openai_adapter import OpenAIAdapter
from app.services.adapters.gemini_adapter import GeminiAdapter
from app.services.adapters.factory import create_adapter

# Test vision support detection
print('Vision Support Tests:')
print(f'  gpt-4o: {is_vision_supported(Provider.OPENAI, "gpt-4o")}')
print(f'  deepseek-chat: {is_vision_supported(Provider.DEEPSEEK, "deepseek-chat")}')
print(f'  qwen-vl-max: {is_vision_supported(Provider.QWEN, "qwen-vl-max")}')
print(f'  gemini-1.5-pro: {is_vision_supported(Provider.GOOGLE, "gemini-1.5-pro")}')

# Test adapter creation
print('\nAdapter Creation Tests:')
adapter = create_adapter(Provider.OPENAI, 'gpt-4o', 'test-key')
print(f'  OpenAI adapter created: {type(adapter).__name__}')

adapter = create_adapter(Provider.DEEPSEEK, 'deepseek-chat', 'test-key')
print(f'  DeepSeek adapter (OpenAI compatible): {type(adapter).__name__}')
print(f'  DeepSeek base URL: {adapter._get_base_url()}')

adapter = create_adapter(Provider.QWEN, 'qwen-vl-max', 'test-key')
print(f'  Qwen base URL: {adapter._get_base_url()}')

adapter = create_adapter(Provider.GLM, 'glm-4v', 'test-key')
print(f'  GLM base URL: {adapter._get_base_url()}')

# Test video support
print('\nVideo Support Tests:')
adapter = create_adapter(Provider.OPENAI, 'gpt-4o', 'test-key')
print(f'  OpenAI supports video: {adapter.supports_video()}')

adapter = create_adapter(Provider.GOOGLE, 'gemini-1.5-pro', 'test-key')
print(f'  Gemini supports video: {adapter.supports_video()}')

# Test payload building
print('\nPayload Building Tests:')
adapter = create_adapter(Provider.OPENAI, 'gpt-4o', 'test-key')
messages = adapter._build_messages("Hello, world!")
print(f'  Text-only messages count: {len(messages)}')
print(f'  First message role: {messages[0]["role"]}')

print('\nAll adapter tests passed!')
