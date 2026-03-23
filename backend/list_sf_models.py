import os
import requests

key = os.getenv('OPENAI_API_KEY', '')
print(f'Using key: {key[:20]}...')

url = 'https://api.siliconflow.cn/v1/models'
headers = {'Authorization': f'Bearer {key}'}
r = requests.get(url, headers=headers)
print(f'Status: {r.status_code}')

if r.status_code == 200:
    data = r.json()
    print(f'Total models: {len(data.get("data", []))}')
    
    # 找出支持 vision 的模型
    vision_models = [m.get('id') for m in data.get('data', []) 
                     if 'vision' in m.get('id', '').lower() 
                     or 'vl' in m.get('id', '').lower()
                     or 'qwen' in m.get('id', '').lower()
                     or 'glm' in m.get('id', '').lower()
                     or 'gpt-4o' in m.get('id', '').lower()
                     or 'gemini' in m.get('id', '').lower()]
    
    print('\nVision-capable models:')
    for m in vision_models[:30]:
        print(f'  - {m}')
else:
    print(r.text[:200])
