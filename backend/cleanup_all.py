import psycopg2
conn = psycopg2.connect(host='localhost', port=5432, database='bug_ticket_eval', user='postgres', password='203805')
conn.autocommit = True
cur = conn.cursor()

# 删除所有 runs 和 evaluation_results
cur.execute("DELETE FROM evaluation_results")
cur.execute("DELETE FROM runs")
print('Deleted all runs and evaluation_results')

conn.close()
