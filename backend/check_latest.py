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
print("最新 Run 的 Evaluation Results")
print("=" * 60)
cur.execute("""
    SELECT er.id, er.sample_id, er.status, er.raw_output, er.error_message 
    FROM evaluation_results er
    WHERE er.run_id = 'be91783e-8c58-4262-93a0-e05086655e2e'
    ORDER BY er.created_at
""")
for row in cur.fetchall():
    print(f"ID: {row[0]}")
    print(f"  Sample ID: {row[1]}")
    print(f"  Status: {row[2]}")
    print(f"  Output: {row[3][:200] if row[3] else 'None'}...")
    print(f"  Error: {row[4]}")
    print()

conn.close()
