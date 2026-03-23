"""
添加预设 Prompt 模板到数据库
"""
import asyncio
import json
import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()

from sqlalchemy import text
from app.db.session import AsyncSessionLocal
from app.db.models import Prompt


PROMPT_TEMPLATES = [
    {
        "name": "Bug Report - Markdown",
        "version": "1.0.0",
        "description": "生成 Markdown 格式的 Bug 工单",
        "input_type": "mixed",
        "content": json.dumps({
            "system": "你是资深 QA 工程师。请根据输入内容（可能是文字描述或录屏视频），生成一份清晰的 Bug 工单。",
            "user": """输入内容：{{input_text}}

请根据以上内容生成 Bug 工单。

要求：
1) 给出一个简洁明确的标题
2) 给出可复现的步骤（按顺序）
3) 写清预期结果与实际结果
4) 给出严重级别（low/medium/high/critical）并解释原因
5) 给出可能的标签（tags）

输出用 Markdown 即可，结构清晰。"""
        }, ensure_ascii=False),
    },
    {
        "name": "Bug Report - JSON",
        "version": "1.0.0",
        "description": "生成 JSON 格式的结构化 Bug 工单",
        "input_type": "mixed",
        "content": json.dumps({
            "system": "你是资深 QA 工程师。请根据输入内容（文字或视频），生成结构化 Bug 工单。",
            "user": """输入内容：{{input_text}}

请根据以上内容生成结构化 Bug 工单。

必须严格输出 JSON（不要 Markdown，不要代码块，不要多余解释），并满足如下 schema：

{{schema}}

规则：
- steps 至少 3 条；每条以动词开头，尽量具体（例如"打开…/点击…/输入…/观察…"）
- 如果环境信息缺失，environment 的字段填空字符串 ""，但字段必须存在
- severity 参考：页面崩溃/白屏/数据泄露 => high 或 critical；轻微 UI 问题 => low 或 medium
- confidence 取 0~1，表示你对工单准确性的自信程度（环境缺失或信息不完整时应降低）"""
        }, ensure_ascii=False),
    },
]


async def add_prompts():
    print("添加预设 Prompt 模板...")
    
    async with AsyncSessionLocal() as session:
        for template in PROMPT_TEMPLATES:
            result = await session.execute(
                text("SELECT id FROM prompts WHERE name = :name AND version = :version"),
                {"name": template["name"], "version": template["version"]}
            )
            existing = result.fetchone()
            
            if existing:
                print(f"  - {template['name']} v{template['version']} 已存在，跳过")
                continue
            
            prompt = Prompt(
                name=template["name"],
                version=template["version"],
                description=template["description"],
                input_type=template["input_type"],
                content=template["content"],
            )
            session.add(prompt)
            print(f"  - 添加: {template['name']} v{template['version']}")
        
        await session.commit()
    
    async with AsyncSessionLocal() as session:
        result = await session.execute(text("SELECT id, name, version FROM prompts"))
        prompts = result.fetchall()
        print(f"\n当前数据库中的 Prompt 模板 ({len(prompts)} 个):")
        for p in prompts:
            print(f"  - {p[1]} v{p[2]}")


if __name__ == "__main__":
    asyncio.run(add_prompts())
