import asyncio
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

print("清理数据...")
cur.execute("DELETE FROM evaluation_results")
cur.execute("DELETE FROM runs")
print("完成")

conn.close()
