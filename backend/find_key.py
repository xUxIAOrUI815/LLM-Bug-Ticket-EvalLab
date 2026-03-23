import os
import requests

# 尝试所有可能的环境变量
for env_name in ['OPENAI_API_KEY', 'SILICON_API_KEY', 'API_KEY', 'DEEPSEEK_API_KEY']:
    key = os.getenv(env_name, '')
    if key:
        print(f'{env_name}: {key[:30]}...')

# 直接从 tasks.py 的调用链中获取
# 看看哪个 key 实际被使用
print('\n--- Testing with direct POST ---')

# 看看是否有任何环境变量包含 sk-
for k, v in os.environ.items():
    if 'sk-' in v.lower():
        print(f'Found key in {k}: {v[:20]}...')
