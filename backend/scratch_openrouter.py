import requests
import json

api_key = "REMOVED_KEY"
headers = {
    "Authorization": f"Bearer {api_key}",
    "Content-Type": "application/json"
}

# Test 1: Simple text request
payload = {
    "model": "google/gemini-2.0-flash-exp",
    "messages": [{"role": "user", "content": "hi"}]
}

try:
    res = requests.post("https://openrouter.ai/api/v1/chat/completions", json=payload, headers=headers)
    print("Test 1 Status:", res.status_code)
    print("Test 1 Response:", res.text)
except Exception as e:
    print("Test 1 Error:", e)

# Test 2: With google/gemini-2.0-flash
payload["model"] = "google/gemini-2.0-flash"
try:
    res = requests.post("https://openrouter.ai/api/v1/chat/completions", json=payload, headers=headers)
    print("Test 2 Status:", res.status_code)
    print("Test 2 Response:", res.text)
except Exception as e:
    print("Test 2 Error:", e)
