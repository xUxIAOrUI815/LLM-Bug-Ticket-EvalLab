"""获取 PostgreSQL 进程信息"""
import psutil
import os

print("PostgreSQL processes:")
print()

for proc in psutil.process_iter(['pid', 'name', 'cmdline', 'exe']):
    if proc.info['name'] and 'postgres' in proc.info['name'].lower():
        print(f"PID: {proc.info['pid']}")
        print(f"Name: {proc.info['name']}")
        print(f"Exe: {proc.info['exe']}")
        if proc.info['cmdline']:
            print(f"Cmdline: {' '.join(proc.info['cmdline'])}")
        print()

print()
print("Looking for postgresql.conf...")
for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
    if proc.info['name'] and 'postgres' in proc.info['name'].lower():
        if proc.info['cmdline']:
            for arg in proc.info['cmdline']:
                if 'data' in arg.lower() or 'conf' in arg.lower():
                    print(f"Found data/conf path: {arg}")
                    if os.path.exists(arg):
                        conf_path = os.path.join(arg, 'postgresql.conf')
                        if os.path.exists(conf_path):
                            print(f"  postgresql.conf: {conf_path}")
