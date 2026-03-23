"""测试 API 连接"""
import requests
import json

BASE_URL = "http://localhost:8000"

print("=" * 60)
print("API 连接测试")
print("=" * 60)

# 1. 测试数据集列表
print("\n[1] 获取数据集列表...")
try:
    resp = requests.get(f"{BASE_URL}/api/v1/datasets")
    data = resp.json()
    print(f"    状态码: {resp.status_code}")
    print(f"    数据集数量: {data.get('total', 0)}")
    for ds in data.get('items', []):
        print(f"      - {ds['name']} (ID: {ds['id'][:8]}...)")
except Exception as e:
    print(f"    错误: {e}")

# 2. 测试模型列表
print("\n[2] 获取模型列表...")
try:
    resp = requests.get(f"{BASE_URL}/api/v1/registry/models")
    data = resp.json()
    print(f"    状态码: {resp.status_code}")
    print(f"    模型数量: {len(data.get('models', []))}")
    for m in data.get('models', [])[:5]:
        print(f"      - {m['display_name']} ({m['provider']})")
except Exception as e:
    print(f"    错误: {e}")

# 3. 测试 Prompt 列表
print("\n[3] 获取 Prompt 列表...")
try:
    resp = requests.get(f"{BASE_URL}/api/v1/registry/prompts")
    data = resp.json()
    print(f"    状态码: {resp.status_code}")
    print(f"    Prompt 数量: {len(data.get('prompts', []))}")
    for p in data.get('prompts', []):
        print(f"      - {p['name']} (v{p['version']})")
except Exception as e:
    print(f"    错误: {e}")

print("\n" + "=" * 60)
print("测试完成")
print("=" * 60)
print("\n前端地址: http://localhost:5173")
print("后端地址: http://localhost:8000")
print("API 文档: http://localhost:8000/docs")
