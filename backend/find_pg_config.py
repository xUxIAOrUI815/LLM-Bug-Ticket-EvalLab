"""查找 PostgreSQL 配置文件"""
import os
import glob

possible_paths = [
    r"C:\Program Files\PostgreSQL",
    r"C:\Program Files (x86)\PostgreSQL",
    os.path.expanduser("~/.postgresql"),
    "/var/lib/postgresql",
    "/usr/local/var/postgres",
]

print("Searching for PostgreSQL configuration files...")
print()

for base_path in possible_paths:
    if os.path.exists(base_path):
        print(f"Found: {base_path}")
        for root, dirs, files in os.walk(base_path):
            for f in files:
                if f in ('postgresql.conf', 'pg_hba.conf'):
                    full_path = os.path.join(root, f)
                    print(f"  - {full_path}")

print()
print("Checking environment variables...")
pg_vars = ['PGDATA', 'PGHOST', 'PGPORT', 'PGUSER', 'PGDATABASE']
for var in pg_vars:
    val = os.environ.get(var)
    if val:
        print(f"  {var} = {val}")

print()
print("Checking common data directories...")
data_dirs = [
    r"C:\Program Files\PostgreSQL\17\data",
    r"C:\Program Files\PostgreSQL\16\data",
    r"C:\Program Files\PostgreSQL\15\data",
    r"C:\Program Files\PostgreSQL\14\data",
]
for d in data_dirs:
    if os.path.exists(d):
        print(f"Found data dir: {d}")
        conf = os.path.join(d, "postgresql.conf")
        if os.path.exists(conf):
            print(f"  postgresql.conf exists")
