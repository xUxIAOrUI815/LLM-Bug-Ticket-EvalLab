import time
import sys
print("等待 15 秒...")
time.sleep(15)
print("检查结果...")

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

print("=" * 60)
print("Runs 表")
print("=" * 60)
cur.execute("SELECT id, run_id, status, progress_total, progress_completed, error_message FROM runs ORDER BY created_at DESC LIMIT 3")
for row in cur.fetchall():
    print(f"ID: {row[0]}")
    print(f"  Run ID: {row[1]}")
    print(f"  Status: {row[2]}")
    print(f"  Progress: {row[4]}/{row[3]}")
    print(f"  Error: {row[5]}")
    print()

conn.close()
