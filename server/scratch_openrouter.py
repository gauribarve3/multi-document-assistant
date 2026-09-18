import os
import requests
import json
# pyrefly: ignore [missing-import]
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
