import asyncio
import httpx
import json

async def test_async_api():
    """
    测试异步API功能
    """
    base_url = "http://localhost:8000"
    
    async with httpx.AsyncClient() as client:
        # 1. 测试健康检查
        print("1. 测试健康检查...")
        try:
            response = await client.get(f"{base_url}/v1/registry/datasets")
            print(f"   数据集列表: {response.json()}")
        except Exception as e:
            print(f"   错误: {e}")
        
        # 2. 测试提示词列表
        print("\n2. 测试提示词列表...")
        try:
            response = await client.get(f"{base_url}/v1/registry/prompts")
            print(f"   提示词列表: {response.json()}")
        except Exception as e:
            print(f"   错误: {e}")
        
        # 3. 测试模型列表
        print("\n3. 测试模型列表...")
        try:
            response = await client.get(f"{base_url}/v1/registry/models")
            print(f"   模型列表: {response.json()}")
        except Exception as e:
            print(f"   错误: {e}")
        
        # 4. 测试异步运行创建（小规模测试）
        print("\n4. 测试异步运行创建...")
        try:
            run_request = {
                "dataset_version": "v1",
                "prompt_name": "ticket_v1_schema",
                "model": "gemini-3-flash-preview",
                "max_samples": 2,  # 小规模测试
                "max_concurrent": 2,  # 测试并发控制
                "retry_attempts": 2,
                "retry_delay": 1.0,
                "resume": False
            }
            
            print(f"   发送请求: {json.dumps(run_request, indent=2, ensure_ascii=False)}")
            response = await client.post(
                f"{base_url}/v1/runs",
                json=run_request,
                timeout=300.0  # 5分钟超时
            )
            
            if response.status_code == 200:
                result = response.json()
                print(f"   运行创建成功!")
                print(f"   运行ID: {result['run_id']}")
                print(f"   状态: {result['status']}")
                print(f"   指标: {json.dumps(result['metrics'], indent=2, ensure_ascii=False)}")
            else:
                print(f"   错误: {response.status_code}")
                print(f"   响应: {response.text}")
        except Exception as e:
            print(f"   错误: {e}")
        
        print("\n5. 测试完成!")

if __name__ == "__main__":
    print("=" * 50)
    print("异步API功能测试")
    print("=" * 50)
    asyncio.run(test_async_api())