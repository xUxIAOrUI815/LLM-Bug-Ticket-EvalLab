from app.worker.celery_app import celery_app

# 手动触发任务
result = celery_app.send_task(
    'app.worker.tasks.evaluate_run_task',
    args=['a5894df8-934e-43e5-995a-3fedc46e0f54'],
    task_id='test-manual-001'
)

print(f'Task ID: {result.id}')
print(f'Task State: {result.state}')
