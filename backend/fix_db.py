import psycopg2

conn = psycopg2.connect(
    host='localhost',
    port=5432,
    database='bug_ticket_eval',
    user='postgres',
    password='203805'
)
conn.autocommit = True
cur = conn.cursor()

# 终止所有空闲连接
cur.execute("""
    SELECT pg_terminate_backend(pid) 
    FROM pg_stat_activity 
    WHERE datname = 'bug_ticket_eval' 
    AND state = 'idle' 
    AND pid <> pg_backend_pid()
""")
print("Terminated idle connections")

# 重置数据库状态
cur.execute("ROLLBACK")
print("Rollback done")

conn.close()
