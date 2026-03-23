import os
import requests

key = os.getenv('OPENAI_API_KEY', '')
print(f'Using key: {key[:20]}...')

url = 'https://api.siliconflow.cn/v1/chat/completions'
headers = {'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'}

# 测试各种可能的模型名称
models = [
    'Qwen/Qwen2.5-VL-7B-Instruct',
    'Qwen/Qwen2.5-VL',
    'Qwen/Qwen2-VL-Max',
    'Qwen/Qwen-VL-Max',
    'Qwen2-VL',
    'qwen-vl-max',
    'qwen-vl-plus',
    'THUDM/glm-4v',
    'THUDM/glm-4v-plus',
    'glm-4v',
    'gpt-4o',
    'gpt-4o-2024-08-06',
    'gemini-1.5-pro',
    'gemini-1.5-flash',
    'google/gemini-pro-vision',
]

print('\nTesting models:')
for model in models:
    data = {
        'model': model,
        'messages': [{'role': 'user', 'content': 'Hi'}],
        'max_tokens': 5
    }
    r = requests.post(url, json=data, headers=headers, timeout=10)
    result = r.json()
    if r.status_code == 200:
        print(f'✓ {model}: SUCCESS')
    else:
        msg = result.get('error', {}).get('message', '')[:60]
        print(f'✗ {model}: {r.status_code} - {msg}')
