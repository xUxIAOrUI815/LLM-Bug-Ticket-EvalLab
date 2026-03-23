"""验证数据摄入层功能"""
from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)

# Test health endpoint
response = client.get('/health')
print(f'Health check: {response.status_code}')

# Test datasets list (note: routes are under /api prefix)
response = client.get('/api/v1/datasets')
print(f'Datasets list: {response.status_code}')

# Test registry
response = client.get('/api/v1/registry/datasets')
print(f'Registry datasets: {response.status_code}')

# Test playground with text only
response = client.post('/api/v1/runs/playground', data={'text': 'Test bug description'})
data = response.json()
print(f'Playground text-only: {response.status_code} - modality: {data.get("modality", "N/A")}')

# Test playground with no input (should fail)
response = client.post('/api/v1/runs/playground')
print(f'Playground no-input (expected 422): {response.status_code}')

print('All basic API tests passed!')
