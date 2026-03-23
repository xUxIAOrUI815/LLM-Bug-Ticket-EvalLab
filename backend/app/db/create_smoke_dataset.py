"""
冒烟测试数据集创建脚本

创建一个包含多模态样本的测试数据集：
- 1个纯文本样本
- 1个纯图片样本  
- 1个视频样本

用法：
    python -m app.db.create_smoke_dataset
"""

import asyncio
import logging
from datetime import datetime
from uuid import uuid4

from app.db.session import AsyncSessionLocal
from app.db.models import Dataset, Sample, ModalityType, SampleStatus

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def create_smoke_dataset():
    """创建冒烟测试数据集"""
    
    async with AsyncSessionLocal() as session:
        dataset = Dataset(
            id=uuid4(),
            name="Smoke Test Dataset",
            version="1.0.0",
            description="冒烟测试数据集 - 包含纯文本、纯图片、视频三种模态样本",
            storage_path="smoke_test",
            input_type="multimodal",
            total_samples=3,
        )
        session.add(dataset)
        await session.commit()
        
        dataset_id = dataset.id
        logger.info(f"Created dataset: {dataset_id}")
        
        samples_data = [
            {
                "sample_id": "smoke_text_001",
                "modality": ModalityType.TEXT.value,
                "input_text": """
Bug Report: Login Button Not Working

Description:
When I try to login to the application, the login button does not respond. 
I click the button but nothing happens - no error message, no loading indicator, nothing.

Steps to reproduce:
1. Open the application
2. Navigate to the login page
3. Enter valid credentials
4. Click the login button

Expected: User should be logged in and redirected to dashboard
Actual: Nothing happens, button appears unresponsive

Environment:
- OS: Windows 11
- Browser: Chrome 120.0
- App Version: 2.1.0
""",
                "gold_standard": {
                    "title": "Login button unresponsive on click",
                    "steps": [
                        "Open the application",
                        "Navigate to the login page",
                        "Enter valid credentials",
                        "Click the login button"
                    ],
                    "expected": "User should be logged in and redirected to dashboard",
                    "actual": "Nothing happens, button appears unresponsive",
                    "severity": "high",
                    "environment": {
                        "os": "Windows 11",
                        "browser": "Chrome 120.0",
                        "version": "2.1.0"
                    }
                },
                "sample_metadata": {
                    "os": "Windows 11",
                    "browser": "Chrome 120.0",
                    "version": "2.1.0"
                }
            },
            {
                "sample_id": "smoke_image_001",
                "modality": ModalityType.IMAGE.value,
                "input_text": "Please analyze the attached screenshot showing the UI bug.",
                "image_path": "smoke_test/smoke_image_001/screenshot.png",
                "gold_standard": {
                    "title": "UI layout broken on mobile view",
                    "steps": [
                        "Open the application on mobile device",
                        "Navigate to the dashboard page",
                        "Observe the layout issues"
                    ],
                    "expected": "Layout should be responsive and properly aligned",
                    "actual": "Elements overlap and text is cut off",
                    "severity": "medium"
                },
                "sample_metadata": {
                    "device": "iPhone 15",
                    "browser": "Safari",
                    "viewport": "390x844"
                }
            },
            {
                "sample_id": "smoke_video_001",
                "modality": ModalityType.VIDEO.value,
                "input_text": "Please analyze the attached video recording showing the bug behavior.",
                "video_path": "smoke_test/smoke_video_001/recording.mp4",
                "gold_standard": {
                    "title": "Application crashes when uploading large files",
                    "steps": [
                        "Login to the application",
                        "Navigate to file upload section",
                        "Select a file larger than 50MB",
                        "Click upload button"
                    ],
                    "expected": "File should upload successfully with progress indicator",
                    "actual": "Application crashes and closes unexpectedly",
                    "severity": "critical"
                },
                "sample_metadata": {
                    "os": "macOS Sonoma",
                    "browser": "Firefox 121",
                    "file_size": "75MB"
                }
            }
        ]
        
        for idx, data in enumerate(samples_data):
            sample = Sample(
                id=uuid4(),
                dataset_id=dataset_id,
                sample_id=data["sample_id"],
                modality=data["modality"],
                input_text=data.get("input_text"),
                image_path=data.get("image_path"),
                video_path=data.get("video_path"),
                gold_standard=data.get("gold_standard"),
                sample_metadata=data.get("sample_metadata"),
                sample_index=idx,
                status=SampleStatus.PENDING.value,
            )
            session.add(sample)
        
        await session.commit()
        
        logger.info(f"Created {len(samples_data)} samples")
        
        from sqlalchemy import text
        result = await session.execute(
            text("SELECT COUNT(*) FROM samples WHERE dataset_id = :dataset_id"),
            {"dataset_id": str(dataset_id)}
        )
        
        return {
            "dataset_id": str(dataset_id),
            "dataset_name": "Smoke Test Dataset",
            "total_samples": len(samples_data),
            "samples": [s["sample_id"] for s in samples_data]
        }


def main():
    """命令行入口"""
    result = asyncio.run(create_smoke_dataset())
    
    print("\n" + "="*60)
    print("冒烟测试数据集创建成功！")
    print("="*60)
    print(f"数据集 ID: {result['dataset_id']}")
    print(f"数据集名称: {result['dataset_name']}")
    print(f"样本数量: {result['total_samples']}")
    print("\n样本列表:")
    for sample_id in result['samples']:
        print(f"  - {sample_id}")
    print("\n" + "="*60)
    print("提示: 请确保在 .env 中配置了有效的 API Keys:")
    print("  - OPENAI_API_KEY 或 INTERNAL_JUDGE_API_KEY")
    print("  - GEMINI_API_KEY (如果使用 Gemini)")
    print("="*60)


if __name__ == "__main__":
    main()
