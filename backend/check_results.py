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
cur.execute("SELECT id, run_id, status, progress_total, progress_completed, error_message, created_at FROM runs")
for row in cur.fetchall():
    print(f"ID: {row[0]}")
    print(f"  Run ID: {row[1]}")
    print(f"  Status: {row[2]}")
    print(f"  Progress: {row[4]}/{row[3]}")
    print(f"  Error: {row[5]}")
    print(f"  Created: {row[6]}")
    print()

print("=" * 60)
print("Evaluation Results 表")
print("=" * 60)
cur.execute("SELECT id, run_id, sample_id, status, raw_output, error_message FROM evaluation_results LIMIT 10")
for row in cur.fetchall():
    print(f"ID: {row[0]}")
    print(f"  Run ID: {row[1]}")
    print(f"  Sample ID: {row[2]}")
    print(f"  Status: {row[3]}")
    print(f"  Output: {row[4][:100] if row[4] else 'None'}...")
    print(f"  Error: {row[5]}")
    print()

conn.close()
