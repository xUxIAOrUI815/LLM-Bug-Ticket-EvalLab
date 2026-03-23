import psycopg2
conn = psycopg2.connect(host='localhost', port=5432, database='bug_ticket_eval', user='postgres', password='203805')
conn.autocommit = True
cur = conn.cursor()

# 获取最新的 run
cur.execute("SELECT id, run_id, status FROM runs ORDER BY created_at DESC LIMIT 1")
run = cur.fetchone()
print(f"Latest Run: {run}")

if run:
    # 获取这个 run 的 error
    cur.execute("SELECT status, error_message FROM evaluation_results WHERE run_id = %s ORDER BY created_at DESC LIMIT 1", (run[0],))
    result = cur.fetchone()
    print(f"Latest Result: {result}")
