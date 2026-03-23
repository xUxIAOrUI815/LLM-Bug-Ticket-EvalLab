import requests
r = requests.get('http://localhost:8000/api/v1/registry/models')
for m in r.json():
    print(f"{m['name']}: {m['description']}")
