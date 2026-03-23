import os
import requests

# 直接测试 SiliconFlow API
api_key = os.getenv('OPENAI_API_KEY', '')  # 这应该是有效的 key

print(f"API Key: {api_key[:20]}...")

# 使用正确的 base_url
url = 'https://api.siliconflow.cn/v1/chat/completions'
headers = {
    'Authorization': f'Bearer {api_key}',
    'Content-Type': 'application/json'
}

# 测试推荐的模型
models = [
    'Qwen/Qwen2-VL-Max',
    'Qwen/Qwen2-VL-Plus',
    'gpt-4o',
    'gpt-4o-mini',
    'gemini-1.5-pro',
    'gemini-1.5-flash',
]

for model in models:
    data = {
        'model': model,
        'messages': [{'role': 'user', 'content': 'Hi'}],
        'max_tokens': 10
    }
    r = requests.post(url, json=data, headers=headers, timeout=15)
    print(f"\n{model}:")
    print(f"  Status: {r.status_code}")
    if r.status_code == 200:
        print(f"  SUCCESS!")
    else:
        print(f"  Error: {r.text[:200]}")
