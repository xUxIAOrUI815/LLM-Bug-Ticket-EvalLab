"""
创建 PostgreSQL 数据库的脚本
需要在 PostgreSQL 服务运行时执行
"""
import asyncio
import sys

async def create_database():
    import asyncpg
    
    print("尝试连接 PostgreSQL...")
    print("连接字符串: postgresql://postgres:postgres@localhost:5432/postgres")
    print()
    
    try:
        conn = await asyncpg.connect(
            'postgresql://postgres:postgres@localhost:5432/postgres',
            timeout=10
        )
        print("OK - 连接成功!")
        
        exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = 'bug_ticket_eval'")
        
        if exists:
            print("数据库 bug_ticket_eval 已存在")
        else:
            print("正在创建数据库 bug_ticket_eval...")
            await conn.execute('CREATE DATABASE bug_ticket_eval')
            print("OK - 数据库创建成功!")
        
        await conn.close()
        return True
        
    except Exception as e:
        print(f"FAIL - 错误: {type(e).__name__}: {e}")
        print()
        print("=" * 50)
        print("请手动执行以下步骤:")
        print("=" * 50)
        print("1. 打开 pgAdmin 或 psql 命令行")
        print("2. 使用管理员账户登录")
        print("3. 执行: CREATE DATABASE bug_ticket_eval;")
        print("4. 如果密码不对，执行: ALTER USER postgres WITH PASSWORD 'postgres';")
        print()
        print("或者检查 pg_hba.conf 配置文件，确保允许密码认证连接")
        return False

if __name__ == "__main__":
    asyncio.run(create_database())
