import os
import requests
import json
from dotenv import load_dotenv

# Load environment variables
load_dotenv()
env_path = os.path.join(os.path.dirname(__file__), ".env")
if os.path.exists(env_path):
    load_dotenv(env_path)

api_key = os.getenv("OPENROUTER_API_KEY") or os.getenv("GEMINI_API_KEY")

if not api_key:
    print("Warning: Neither OPENROUTER_API_KEY nor GEMINI_API_KEY is set in environment/env file.")

headers = {
    "Authorization": f"Bearer {api_key or ''}",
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
