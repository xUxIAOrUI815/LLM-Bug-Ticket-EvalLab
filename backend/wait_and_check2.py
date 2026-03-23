import time
print("等待 20 秒...")
time.sleep(20)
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
print("最新 Run 状态")
print("=" * 60)
cur.execute("SELECT id, run_id, status, progress_total, progress_completed, error_message FROM runs ORDER BY created_at DESC LIMIT 1")
row = cur.fetchone()
if row:
    print(f"ID: {row[0]}")
    print(f"  Run ID: {row[1]}")
    print(f"  Status: {row[2]}")
    print(f"  Progress: {row[4]}/{row[3]}")
    print(f"  Error: {row[5]}")

print("=" * 60)
print("Evaluation Results")
print("=" * 60)
cur.execute("""
    SELECT er.status, er.raw_output, er.error_message 
    FROM evaluation_results er
    WHERE er.run_id = (SELECT id FROM runs ORDER BY created_at DESC LIMIT 1)
    ORDER BY er.created_at
""")
for row in cur.fetchall():
    print(f"Status: {row[0]}")
    print(f"Output: {row[1][:200] if row[1] else 'None'}...")
    print(f"Error: {row[2]}")
    print()

conn.close()
