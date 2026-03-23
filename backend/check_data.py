import psycopg2
conn = psycopg2.connect(host='localhost', port=5432, database='bug_ticket_eval', user='postgres', password='203805')
conn.autocommit = True
cur = conn.cursor()
cur.execute("SELECT id, modality, input_text FROM samples WHERE dataset_id = '6d83978c-25aa-43a8-a681-93b01ab8f824'")
for row in cur.fetchall():
    print(f'ID: {row[0]}, Modality: {row[1]}, Text: {row[2][:50] if row[2] else "None"}...')
