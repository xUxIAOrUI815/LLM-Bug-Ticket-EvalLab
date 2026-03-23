import os
import requests

key = os.getenv('OPENAI_API_KEY', '')
print(f'Using key: {key}')

if not key:
    print('ERROR: No API key found!')
    exit(1)

url = 'https://api.siliconflow.cn/v1/chat/completions'
headers = {'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'}

models = [
    'Qwen/Qwen2.5-7B-Instruct',
    'Qwen/Qwen2-VL',
]

print('\nTesting models:')
for model in models:
    data = {
        'model': model,
        'messages': [{'role': 'user', 'content': 'Hi'}],
        'max_tokens': 5
    }
    try:
        r = requests.post(url, json=data, headers=headers, timeout=10)
        print(f'\n{model}:')
        print(f'  Status: {r.status_code}')
        print(f'  Response: {r.text[:200]}')
    except Exception as e:
        print(f'{model}: Error - {e}')
