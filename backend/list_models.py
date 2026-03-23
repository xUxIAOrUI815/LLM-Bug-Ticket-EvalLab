"""获取 SiliconFlow 可用模型列表"""
import os
from dotenv import load_dotenv
load_dotenv()

from openai import OpenAI

client = OpenAI(
    api_key=os.getenv('OPENAI_API_KEY'),
    base_url=os.getenv('OPENAI_BASE_URL')
)

print("SiliconFlow 可用模型列表:")
print("=" * 50)

try:
    models = client.models.list()
    for model in models.data:
        if 'gemini' in model.id.lower() or 'google' in model.id.lower():
            print(f"  {model.id}")
except Exception as e:
    print(f"Error: {e}")

print("\n所有模型:")
try:
    models = client.models.list()
    for model in sorted(models.data, key=lambda x: x.id):
        print(f"  {model.id}")
except Exception as e:
    print(f"Error: {e}")
