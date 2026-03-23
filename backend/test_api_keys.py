import requests
import os

# 尝试使用各种可能的 API key
api_keys = [
    os.getenv("SILICON_API_KEY"),
    os.getenv("OPENAI_API_KEY"),
]

# 先打印所有环境变量看有哪些 API key
print("Available API Keys:")
for k, v in os.environ.items():
    if 'KEY' in k.upper() or 'API' in k.upper():
        print(f"  {k}: {v[:15]}..." if v else f"  {k}: (empty)")

print("\n" + "="*50)

# 测试 SiliconFlow API
url = 'https://api.siliconflow.cn/v1/chat/completions'

models_to_test = [
    'Qwen/Qwen2.5-7B-Instruct',
    'Qwen/Qwen2-VL',
    'THUDM/glm-4v-flash',
]

for api_key in api_keys:
    if not api_key:
        continue
        
    print(f"\nTesting with key: {api_key[:15]}...")
    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json'
    }
    
    for model in models_to_test:
        data = {
            'model': model,
            'messages': [{'role': 'user', 'content': 'Hi'}],
            'max_tokens': 10
        }
        try:
            r = requests.post(url, json=data, headers=headers, timeout=10)
            result = r.json()
            if r.status_code == 200:
                print(f"  ✓ {model}: SUCCESS")
            else:
                print(f"  ✗ {model}: {r.status_code} - {result.get('error', {}).get('message', str(result)[:100])}")
        except Exception as e:
            print(f"  ✗ {model}: Error - {e}")
