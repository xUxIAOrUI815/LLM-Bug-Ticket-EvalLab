"""检查数据库中的数据集和样本"""
import asyncio
import os
from dotenv import load_dotenv
load_dotenv()

from sqlalchemy import text
from app.db.session import engine

async def check_data():
    print("=" * 60)
    print("数据库状态检查")
    print("=" * 60)
    
    async with engine.connect() as conn:
        # 检查数据集
        result = await conn.execute(text("SELECT id, name, total_samples, storage_path FROM datasets"))
        datasets = result.fetchall()
        
        print(f"\n数据集数量: {len(datasets)}")
        for ds in datasets:
            print(f"  - ID: {ds[0]}")
            print(f"    名称: {ds[1]}")
            print(f"    样本数: {ds[2]}")
            print(f"    存储路径: {ds[3]}")
        
        # 检查样本
        result = await conn.execute(text("SELECT sample_id, modality, input_text, image_path, video_path FROM samples"))
        samples = result.fetchall()
        
        print(f"\n样本数量: {len(samples)}")
        for s in samples:
            print(f"  - ID: {s[0]}")
            print(f"    模态: {s[1]}")
            print(f"    文本: {s[2][:50] if s[2] else 'None'}...")
            print(f"    图片: {s[3]}")
            print(f"    视频: {s[4]}")

if __name__ == "__main__":
    asyncio.run(check_data())
