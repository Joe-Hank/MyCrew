"""Test DashScope DeepSeek model connectivity"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from dotenv import load_dotenv
load_dotenv()

key = os.getenv("OPENAI_API_KEY", "")
base = os.getenv("OPENAI_API_BASE", "")
print(f"BASE: {base}")
print(f"KEY: {key[:8]}...{key[-4:]}" if len(key) > 12 else f"KEY: {key}")

# Test with curl-like request
import json
import urllib.request

# List models first
url = f"{base}/models"
req = urllib.request.Request(url, headers={
    "Authorization": f"Bearer {key}",
})
try:
    resp = urllib.request.urlopen(req, timeout=10)
    data = json.loads(resp.read())
    models = [m["id"] for m in data.get("data", [])]
    ds_models = [m for m in models if "deepseek" in m.lower()]
    print(f"\nAll DeepSeek models on DashScope ({len(ds_models)}):")
    for m in sorted(ds_models):
        print(f"  - {m}")
except Exception as e:
    print(f"Failed to list models: {e}")

# Try a simple chat completion with deepseek-v4-pro
print("\n--- Testing deepseek-v4-pro ---")
url2 = f"{base}/chat/completions"
payload = json.dumps({
    "model": "deepseek-v4-pro",
    "messages": [{"role": "user", "content": "Say hello in 5 words"}],
    "max_tokens": 50,
}).encode()
req2 = urllib.request.Request(url2, data=payload, headers={
    "Authorization": f"Bearer {key}",
    "Content-Type": "application/json",
})
try:
    resp2 = urllib.request.urlopen(req2, timeout=30)
    result = json.loads(resp2.read())
    print(f"OK: {result['choices'][0]['message']['content']}")
except urllib.error.HTTPError as e:
    body = e.read().decode()
    print(f"HTTP {e.code}: {body}")
except Exception as e:
    print(f"Error: {e}")
