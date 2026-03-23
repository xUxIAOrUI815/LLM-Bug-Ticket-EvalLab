import os

print("All environment variables:")
for k, v in sorted(os.environ.items()):
    print(f"{k}={v[:50]}..." if len(v) > 50 else f"{k}={v}")
