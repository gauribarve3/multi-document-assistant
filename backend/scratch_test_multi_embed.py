import requests
import json

api_key = "REMOVED_KEY"
headers = {
    "Authorization": f"Bearer {api_key}",
    "Content-Type": "application/json"
}

# Test multi-input embeddings
payload = {
    "model": "openai/text-embedding-3-small",
    "input": ["hello", "world"]
}

try:
    res = requests.post("https://openrouter.ai/api/v1/embeddings", json=payload, headers=headers)
    print("Status Code:", res.status_code)
    print("Response JSON:")
    print(json.dumps(res.json(), indent=2))
except Exception as e:
    print("Error:", e)
