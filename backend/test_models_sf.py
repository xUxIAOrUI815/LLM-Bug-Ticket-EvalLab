import os
import requests
from dotenv import load_dotenv
load_dotenv()

api_key = os.getenv('SILICON_API_KEY', '')
url = 'https://api.siliconflow.cn/v1/chat/completions'
headers = {'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'}

models = [
    'deepseek-ai/DeepSeek-V2.5',
    'Qwen/Qwen2.5-7B-Instruct',
    'Qwen/Qwen2-VL-Max',
    'Qwen/Qwen2-VL-Plus',
    'gpt-4o',
    'gemini-1.5-flash',
]

print('Testing SiliconFlow models:')
for model in models:
    data = {'model': model, 'messages': [{'role': 'user', 'content': 'Hi'}], 'max_tokens': 10}
    r = requests.post(url, json=data, headers=headers, timeout=15)
    if r.status_code == 200:
        print(f'✓ {model}')
    else:
        print(f'✗ {model}: {r.text[:80]}')
