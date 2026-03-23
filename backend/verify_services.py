import asyncio
import os
import sys

from dotenv import load_dotenv
load_dotenv()

print('=' * 50)
print('服务连接验证')
print('=' * 50)

# 1. 测试 Redis
print('\n[1] Redis 连接测试...')
try:
    import redis
    r = redis.Redis(host='localhost', port=6379, db=0)
    r.ping()
    print('    OK - Redis 连接成功!')
except Exception as e:
    print(f'    FAIL - Redis 连接失败: {e}')

# 2. 测试 PostgreSQL (连接默认 postgres 数据库)
print('\n[2] PostgreSQL 连接测试...')
async def test_postgres():
    try:
        import asyncpg
        conn = await asyncpg.connect('postgresql://postgres:postgres@localhost:5432/postgres')
        version = await conn.fetchval('SELECT version()')
        print(f'    OK - PostgreSQL 连接成功!')
        print(f'    版本: {version[:60]}...')
        
        exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = 'bug_ticket_eval'")
        if exists:
            print('    OK - 数据库 bug_ticket_eval 已存在')
        else:
            print('    FAIL - 数据库 bug_ticket_eval 不存在，需要创建')
            print('    提示: 在 PostgreSQL 中执行 CREATE DATABASE bug_ticket_eval;')
        await conn.close()
        return True
    except Exception as e:
        print(f'    FAIL - PostgreSQL 连接失败: {e}')
        return False

asyncio.run(test_postgres())

# 3. 测试 OpenAI API
print('\n[3] OpenAI API 连接测试...')
try:
    from openai import OpenAI
    client = OpenAI(
        api_key=os.getenv('OPENAI_API_KEY'),
        base_url=os.getenv('OPENAI_BASE_URL')
    )
    response = client.chat.completions.create(
        model='gpt-4o-mini',
        messages=[{'role': 'user', 'content': 'Say OK'}],
        max_tokens=5
    )
    print(f'    OK - OpenAI API 连接成功!')
    print(f'    响应: {response.choices[0].message.content}')
except Exception as e:
    print(f'    FAIL - OpenAI API 连接失败: {str(e)[:100]}')

# 4. 测试 Gemini API
print('\n[4] Gemini API 连接测试...')
try:
    import google.generativeai as genai
    genai.configure(api_key=os.getenv('GEMINI_API_KEY'))
    model = genai.GenerativeModel('gemini-1.5-flash')
    response = model.generate_content('Say OK')
    print(f'    OK - Gemini API 连接成功!')
    print(f'    响应: {response.text[:30]}...')
except Exception as e:
    print(f'    FAIL - Gemini API 连接失败: {str(e)[:100]}')

print('\n' + '=' * 50)
print('验证完成')
print('=' * 50)
