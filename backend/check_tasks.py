import redis
import json

r = redis.Redis(host='localhost', port=6379, db=0)

# 检查 Celery result 存储
keys = r.keys('celery*')
print('Celery 任务结果键:', keys[:10])

# 检查特定任务的 ID
task_ids = [
    '7c85e53d-cb80-4498-b10a-e2d4f8e495fa',  # 最新的任务
    '5e6d6649-935b-4afb-9db1-5464a067d719',  # 之前创建的任务
]
for tid in task_ids:
    key = f'celery-task-meta-{tid}'
    val = r.get(key)
    if val:
        try:
            data = json.loads(val)
            print(f'任务 {tid}: status={data.get("status")}, result={str(data.get("result"))[:100]}')
        except:
            print(f'任务 {tid}: {val[:100]}')
    else:
        print(f'任务 {tid}: None')
