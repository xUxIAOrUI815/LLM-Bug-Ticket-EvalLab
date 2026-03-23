import psycopg2
conn = psycopg2.connect(host='localhost', port=5432, database='bug_ticket_eval', user='postgres', password='203805')
conn.autocommit = True
cur = conn.cursor()

# 删除有问题的 runs
cur.execute("DELETE FROM evaluation_results WHERE run_id = '20ef9cb0-a99a-4802-98a4-401d155d53a0'")
cur.execute("DELETE FROM runs WHERE id = '20ef9cb0-a99a-4802-98a4-401d155d53a0'")
print('Deleted problematic runs')

# 重置序列
cur.execute("SELECT setval('runs_id_seq', (SELECT MAX(id) FROM runs))")
print('Reset sequence')

conn.close()
