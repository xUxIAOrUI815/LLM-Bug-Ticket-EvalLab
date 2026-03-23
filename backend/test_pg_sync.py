"""使用 psycopg2 同步驱动测试 PostgreSQL 连接"""
import psycopg2
from psycopg2 import OperationalError

def test_connection():
    print("Testing PostgreSQL connection...")
    print("Connection string: postgresql://postgres:203805@localhost:5432/postgres")
    print()
    
    try:
        conn = psycopg2.connect(
            host='localhost',
            port=5432,
            database='postgres',
            user='postgres',
            password='203805',
            connect_timeout=5
        )
        print("OK - Connection successful!")
        
        conn.autocommit = True
        cur = conn.cursor()
        
        cur.execute("SELECT 1 FROM pg_database WHERE datname = 'bug_ticket_eval'")
        exists = cur.fetchone()
        
        if exists:
            print("Database bug_ticket_eval already exists")
        else:
            print("Creating database bug_ticket_eval...")
            cur.execute('CREATE DATABASE bug_ticket_eval')
            print("OK - Database created successfully!")
        
        conn.close()
        return True
        
    except OperationalError as e:
        print(f"FAIL - Connection error: {e}")
        return False
    except Exception as e:
        print(f"FAIL - Other error: {type(e).__name__}: {e}")
        return False

if __name__ == "__main__":
    test_connection()
