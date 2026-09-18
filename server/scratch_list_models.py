import requests

res = requests.get("https://openrouter.ai/api/v1/models")
data = res.json()
gemini_models = [m["id"] for m in data.get("data", []) if "gemini" in m["id"]]
print("Gemini models on OpenRouter:")
for m in sorted(gemini_models):
    print(" -", m)
