#!/usr/bin
# -*- coding: utf-8 -*-
"""
LLM Bug-Ticket EvalLab - 系统启动与诊断脚本

用法: python scripts/start_and_diagnose.py
"""

import os
import sys
import asyncio
import subprocess
import time
import logging
from pathlib import Path
from datetime import datetime

# 设置控制台编码为 UTF-8
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
FRONTEND_DIR = PROJECT_ROOT / "bug-farm"


def print_banner(text):
    print("\n" + "=" * 60)
    print(f"  {text}")
    print("=" * 60 + "\n")


def check_env_file():
    print_banner("第一阶段：环境配置检查")
    
    env_file = BACKEND_DIR / ".env"
    
    if not env_file.exists():
        print(f"❌ 错误: .env 文件不存在: {env_file}")
        return False
    
    print(f"✅ 找到 .env 文件: {env_file}")
    
    required_vars = [
        "DATABASE_URL",
        "REDIS_HOST",
        "OPENAI_API_KEY",
        "INTERNAL_JUDGE_API_KEY",
    ]
    
    optional_vars = [
        "GEMINI_API_KEY",
        "INTERNAL_JUDGE_MODEL",
    ]
    
    with open(env_file, 'r') as f:
        env_content = f.read()
    
    missing_required = []
    missing_optional = []
    
    for var in required_vars:
        var_found = False
        for line in env_content.split('\n'):
            if line.startswith(f"{var}="):
                var_found = True
                parts = line.split('=', 1)
                value = parts[1] if len(parts) > 1 else ''
                if value and value not in ['your_api_key_here', 'your_openai_api_key_here', 'your_redis_password', 'your_gemini_api_key', 'your_internal_judge_api_key', 'your_']:
                    print(f"  ✅ {var}: 已配置")
                else:
                    missing_required.append(var)
                break
        if not var_found:
            missing_required.append(var)
    
    for var in optional_vars:
        if f"{var}=" not in env_content:
            missing_optional.append(var)
        else:
            print(f"  ⚠️ {var}: 已配置 (可选)")
    
    if missing_required:
        print(f"\n❌ 缺少必需的环境变量:")
        for var in missing_required:
            print(f"  - {var}")
        return False
    
    if missing_optional:
        print(f"\n⚠️ 缺少可选的环境变量 (某些功能可能受限):")
        for var in missing_optional:
            print(f"  - {var}")
    
    return True


async def check_database():
    print_banner("数据库连接检查")
    
    try:
        sys.path.insert(0, str(BACKEND_DIR))
        from app.db.session import engine
        from sqlalchemy import text
        
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            print("✅ 数据库连接成功")
            
            result = await conn.execute(text("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public'
                ORDER BY table_name
            """))
            tables = [row[0] for row in result.fetchall()]
            
            expected_tables = [
                "datasets", "samples", "prompts", "runs",
                "evaluation_results", "llm_cache"
            ]
            
            print(f"\n已创建的表 ({len(tables)} 个):")
            for table in tables:
                status = "✅" if table in expected_tables else "⚠️"
                print(f"  {status} {table}")
            
            missing_tables = set(expected_tables) - set(tables)
            if missing_tables:
                print(f"\n❌ 缺少表: {missing_tables}")
                print("  请运行: python -m app.db.init_db create")
                return False
            
            return True
            
    except Exception as e:
        print(f"❌ 数据库连接失败: {e}")
        return False


def check_redis():
    print_banner("Redis 连接检查")
    
    try:
        import redis
        from dotenv import load_dotenv
        
        load_dotenv(BACKEND_DIR / ".env")
        
        redis_host = os.getenv("REDIS_HOST", "localhost")
        redis_port = int(os.getenv("REDIS_PORT", "6379"))
        
        r = redis.Redis(host=redis_host, port=redis_port)
        r.ping()
        print(f"✅ Redis 连接成功 ({redis_host}:{redis_port})")
        return True
        
    except Exception as e:
        print(f"❌ Redis 连接失败: {e}")
        print("  请确保 Redis 服务正在运行")
        return False


def check_python_dependencies():
    print_banner("Python 依赖检查")
    
    required_packages = [
        "fastapi", "uvicorn", "sqlalchemy", "asyncpg",
        "celery", "redis", "openai", "pydantic"
    ]
    
    missing = []
    for package in required_packages:
        try:
            __import__(package)
            print(f"  ✅ {package}")
        except ImportError:
            missing.append(package)
            print(f"  ❌ {package} - 未安装")
    
    if missing:
        print(f"\n❌ 缺少依赖包: {missing}")
        print("  请运行: pip install -r requirements.txt")
        return False
    
    return True


def check_frontend_dependencies():
    print_banner("前端依赖检查")
    
    package_json = FRONTEND_DIR / "package.json"
    
    if not package_json.exists():
        print(f"⚠️ 前端目录不存在: {FRONTEND_DIR}")
        return False
    
    node_modules = FRONTEND_DIR / "node_modules"
    
    if not node_modules.exists():
        print("⚠️ node_modules 不存在，需要运行 npm install")
        return False
    
    print("✅ 前端依赖已安装")
    return True


def print_startup_commands():
    print_banner("启动命令指南")
    
    print("请按以下顺序启动服务：\n")
    
    print("1. 启动 PostgreSQL (如果未运行):")
    print("   Windows: 启动 PostgreSQL 服务")
    print("   Mac/Linux: brew services start postgresql 或 systemctl start postgresql\n")
    
    print("2. 启动 Redis (如果未运行):")
    print("   Windows: 启动 Redis 服务")
    print("   Mac/Linux: brew services start redis 或 systemctl start redis\n")
    
    print("3. 初始化数据库 (首次运行):")
    print("   cd backend && python -m app.db.init_db create\n")
    
    print("4. 创建冒烟测试数据集:")
    print("   cd backend && python -m app.db.create_smoke_dataset\n")
    
    print("5. 启动后端 API:")
    print("   cd backend && uvicorn app.main:app --reload --port 8000\n")
    
    print("6. 启动 Celery Worker (新终端):")
    print("   cd backend && celery -A app.worker.celery_app worker --loglevel=info\n")
    
    print("7. 启动前端 (新终端):")
    print("   cd bug-farm && npm run dev\n")
    
    print("\n" + "=" * 60)


async def generate_diagnostic_report():
    print_banner("运行诊断报告")
    
    report = {
        "timestamp": datetime.now().isoformat(),
        "checks": {}
    }
    
    report["checks"]["env_file"] = check_env_file()
    report["checks"]["python_deps"] = check_python_dependencies()
    report["checks"]["database"] = await check_database()
    report["checks"]["redis"] = check_redis()
    report["checks"]["frontend_deps"] = check_frontend_dependencies()
    
    all_passed = all(report["checks"].values())
    
    print("\n" + "=" * 60)
    if all_passed:
        print("✅ 所有检查通过！系统准备就绪。")
        print("\n下一步: 按照上述命令启动服务")
    else:
        print("❌ 部分检查未通过，请修复后再启动服务")
    
    print("=" * 60)
    
    return report


async def main():
    print("\n" + "=" * 60)
    print("  LLM Bug-Ticket EvalLab - 系统诊断工具")
    print("  " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("=" * 60)
    
    await generate_diagnostic_report()
    
    print_startup_commands()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    asyncio.run(main())
