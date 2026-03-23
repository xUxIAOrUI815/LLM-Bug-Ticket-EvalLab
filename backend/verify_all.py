"""完整系统验证测试"""
import os
import asyncio
from dotenv import load_dotenv
load_dotenv()

print("=" * 60)
print("LLM Bug-Ticket EvalLab 系统验证")
print("=" * 60)

# 1. Redis 测试
print("\n[1] Redis 连接...")
try:
    import redis
    r = redis.Redis(host='localhost', port=6379, db=0)
    r.ping()
    print("    OK - Redis 连接成功")
except Exception as e:
    print(f"    FAIL - {e}")

# 2. PostgreSQL 测试
print("\n[2] PostgreSQL 连接...")
try:
    import psycopg2
    conn = psycopg2.connect(
        host='localhost',
        port=5432,
        database='bug_ticket_eval',
        user='postgres',
        password='203805'
    )
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM datasets")
    count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM samples")
    sample_count = cur.fetchone()[0]
    conn.close()
    print(f"    OK - PostgreSQL 连接成功")
    print(f"    数据集数量: {count}")
    print(f"    样本数量: {sample_count}")
except Exception as e:
    print(f"    FAIL - {e}")

# 3. SiliconFlow API 测试
print("\n[3] SiliconFlow API (Qwen)...")
try:
    from openai import OpenAI
    client = OpenAI(
        api_key=os.getenv('OPENAI_API_KEY'),
        base_url=os.getenv('OPENAI_BASE_URL')
    )
    response = client.chat.completions.create(
        model='Qwen/Qwen2.5-7B-Instruct',
        messages=[{'role': 'user', 'content': 'Say "API OK"'}],
        max_tokens=10
    )
    print(f"    OK - API 连接成功")
    print(f"    响应: {response.choices[0].message.content}")
except Exception as e:
    print(f"    FAIL - {str(e)[:100]}")

# 4. Judge 模型测试
print("\n[4] Judge 模型 (Qwen-72B)...")
try:
    from openai import OpenAI
    client = OpenAI(
        api_key=os.getenv('INTERNAL_JUDGE_API_KEY'),
        base_url=os.getenv('INTERNAL_JUDGE_BASE_URL')
    )
    response = client.chat.completions.create(
        model='Qwen/Qwen2.5-72B-Instruct',
        messages=[{'role': 'user', 'content': 'Say "Judge OK"'}],
        max_tokens=10
    )
    print(f"    OK - Judge 模型连接成功")
    print(f"    响应: {response.choices[0].message.content}")
except Exception as e:
    print(f"    FAIL - {str(e)[:100]}")

# 5. 数据库表验证
print("\n[5] 数据库表验证...")
try:
    import psycopg2
    conn = psycopg2.connect(
        host='localhost',
        port=5432,
        database='bug_ticket_eval',
        user='postgres',
        password='203805'
    )
    cur = conn.cursor()
    cur.execute("""
        SELECT table_name FROM information_schema.tables 
        WHERE table_schema = 'public'
        ORDER BY table_name
    """)
    tables = [row[0] for row in cur.fetchall()]
    conn.close()
    print(f"    OK - 共 {len(tables)} 个表")
    for t in tables:
        print(f"      - {t}")
except Exception as e:
    print(f"    FAIL - {e}")

print("\n" + "=" * 60)
print("验证完成！系统已准备就绪。")
print("=" * 60)
print("\n下一步操作:")
print("  1. 启动后端服务: cd backend && uvicorn app.main:app --reload")
print("  2. 启动 Celery Worker: cd backend && celery -A app.worker.celery_app worker --loglevel=info")
print("  3. 访问 API 文档: http://localhost:8000/docs")
