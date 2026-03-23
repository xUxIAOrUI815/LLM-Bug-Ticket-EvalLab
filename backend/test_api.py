"""验证 SiliconFlow API 连接"""
import os
from dotenv import load_dotenv
load_dotenv()

print("=" * 50)
print("SiliconFlow API 连接测试")
print("=" * 50)

# 测试 OpenAI 兼容 API
print("\n[1] 测试 SiliconFlow API (Qwen 模型)...")
try:
    from openai import OpenAI
    client = OpenAI(
        api_key=os.getenv('OPENAI_API_KEY'),
        base_url=os.getenv('OPENAI_BASE_URL')
    )
    response = client.chat.completions.create(
        model='Qwen/Qwen2.5-7B-Instruct',
        messages=[{'role': 'user', 'content': 'Say OK'}],
        max_tokens=10
    )
    print(f"    OK - API 连接成功!")
    print(f"    响应: {response.choices[0].message.content}")
except Exception as e:
    print(f"    FAIL - API 连接失败: {str(e)[:150]}")

# 测试 Gemini 模型
print("\n[2] 测试 SiliconFlow API (Gemini 模型)...")
try:
    from openai import OpenAI
    client = OpenAI(
        api_key=os.getenv('GEMINI_API_KEY'),
        base_url=os.getenv('OPENAI_BASE_URL')
    )
    response = client.chat.completions.create(
        model='google/gemini-2-flash-exp',
        messages=[{'role': 'user', 'content': 'Say OK'}],
        max_tokens=10
    )
    print(f"    OK - Gemini 模型连接成功!")
    print(f"    响应: {response.choices[0].message.content}")
except Exception as e:
    print(f"    FAIL - Gemini 模型连接失败: {str(e)[:150]}")

# 测试 Judge 模型
print("\n[3] 测试 Judge 模型 (Qwen-72B)...")
try:
    from openai import OpenAI
    client = OpenAI(
        api_key=os.getenv('INTERNAL_JUDGE_API_KEY'),
        base_url=os.getenv('INTERNAL_JUDGE_BASE_URL')
    )
    response = client.chat.completions.create(
        model='Qwen/Qwen2.5-72B-Instruct',
        messages=[{'role': 'user', 'content': 'Say OK'}],
        max_tokens=10
    )
    print(f"    OK - Judge 模型连接成功!")
    print(f"    响应: {response.choices[0].message.content}")
except Exception as e:
    print(f"    FAIL - Judge 模型连接失败: {str(e)[:150]}")

print("\n" + "=" * 50)
print("测试完成")
print("=" * 50)
