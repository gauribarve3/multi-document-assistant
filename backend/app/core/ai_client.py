import os
import base64
import random
import requests
from google import genai
from google.genai import types
from app.core.config import settings

class AIClient:
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY or ""
        self.is_openrouter = self.api_key.startswith("sk-or-")
        if not self.is_openrouter:
            try:
                self.gemini_client = genai.Client(api_key=self.api_key) if self.api_key else None
            except Exception as e:
                print(f"Failed to initialize direct Gemini client: {e}")
                self.gemini_client = None
        else:
            self.gemini_client = None

    def generate_content(self, prompt: str, response_mime_type: str = None, system_instruction: str = None, model: str = "gemini-2.0-flash") -> str:
        self.api_key = settings.GEMINI_API_KEY or ""
        self.is_openrouter = self.api_key.startswith("sk-or-")
        
        if self.is_openrouter:
            # Map model name for OpenRouter
            or_model = "google/gemini-2.5-flash" if "gemini" in model else model
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            messages = []
            if system_instruction:
                messages.append({"role": "system", "content": system_instruction})
            messages.append({"role": "user", "content": prompt})
            
            payload = {
                "model": or_model,
                "messages": messages,
                "max_tokens": 1500
            }
            if response_mime_type == "application/json":
                payload["response_format"] = {"type": "json_object"}
            
            try:
                res = requests.post("https://openrouter.ai/api/v1/chat/completions", json=payload, headers=headers, timeout=60)
                if res.status_code != 200:
                    print(f"OpenRouter error response text: {res.text}")
                res.raise_for_status()
                return res.json()["choices"][0]["message"]["content"]
            except Exception as e:
                if 'res' in locals():
                    print(f"OpenRouter failed response details: {res.text}")
                print(f"OpenRouter call failed: {e}")
                raise e
        else:
            if not self.gemini_client:
                # Lazy initialization check if key updated
                self.gemini_client = genai.Client(api_key=self.api_key)
            
            config = {}
            if response_mime_type:
                config["response_mime_type"] = response_mime_type
            if system_instruction:
                config["system_instruction"] = system_instruction
                
            response = self.gemini_client.models.generate_content(
                model=model,
                contents=prompt,
                config=config if config else None
            )
            return response.text or ""

    def generate_multimodal(self, prompt: str, file_bytes: bytes, mime_type: str, model: str = "gemini-2.0-flash") -> str:
        self.api_key = settings.GEMINI_API_KEY or ""
        self.is_openrouter = self.api_key.startswith("sk-or-")
        
        if self.is_openrouter:
            or_model = "google/gemini-2.5-flash" if "gemini" in model else model
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            b64_data = base64.b64encode(file_bytes).decode("utf-8")
            
            payload = {
                "model": or_model,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64_data}"}}
                        ]
                    }
                ],
                "max_tokens": 1500
            }
            
            try:
                res = requests.post("https://openrouter.ai/api/v1/chat/completions", json=payload, headers=headers, timeout=90)
                if res.status_code != 200:
                    print(f"OpenRouter error response text: {res.text}")
                res.raise_for_status()
                return res.json()["choices"][0]["message"]["content"]
            except Exception as e:
                if 'res' in locals():
                    print(f"OpenRouter failed response details: {res.text}")
                print(f"OpenRouter multimodal call failed: {e}")
                raise e
        else:
            if not self.gemini_client:
                self.gemini_client = genai.Client(api_key=self.api_key)
            part = types.Part.from_bytes(data=file_bytes, mime_type=mime_type)
            response = self.gemini_client.models.generate_content(
                model=model,
                contents=[part, prompt]
            )
            return response.text or ""

    def embed_content(self, text: str) -> list:
        res = self.embed_contents([text])
        return res[0] if res else [random.random() for _ in range(768)]

    def embed_contents(self, texts: List[str]) -> List[List[float]]:
        self.api_key = settings.GEMINI_API_KEY or ""
        self.is_openrouter = self.api_key.startswith("sk-or-")
        
        if not texts:
            return []
            
        sub_batch_size = 100
        all_embeddings = []
        
        for idx_start in range(0, len(texts), sub_batch_size):
            sub_texts = texts[idx_start:idx_start + sub_batch_size]
            
            if self.is_openrouter:
                headers = {
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                }
                payload = {
                    "model": "openai/text-embedding-3-small",
                    "input": sub_texts
                }
                try:
                    res = requests.post("https://openrouter.ai/api/v1/embeddings", json=payload, headers=headers, timeout=30)
                    res.raise_for_status()
                    res_json = res.json()
                    if "data" not in res_json:
                        print(f"OpenRouter embedding failed response: {res.text}")
                        raise KeyError("data")
                    data = res_json["data"]
                    # Sort by index to preserve order
                    data_sorted = sorted(data, key=lambda x: x.get("index", 0))
                    embeddings = [item["embedding"][:768] for item in data_sorted]
                    all_embeddings.extend(embeddings)
                except Exception as e:
                    if 'res' in locals():
                        print(f"OpenRouter embedding failed details: {res.text}")
                    print(f"OpenRouter sub-batch embedding failed: {e}. Falling back to random embeddings.")
                    all_embeddings.extend([[random.random() for _ in range(768)] for _ in sub_texts])
            else:
                if not self.gemini_client:
                    try:
                        self.gemini_client = genai.Client(api_key=self.api_key)
                    except Exception:
                        all_embeddings.extend([[random.random() for _ in range(768)] for _ in sub_texts])
                        continue
                try:
                    res = self.gemini_client.models.embed_content(
                        model="text-embedding-004",
                        contents=sub_texts
                    )
                    if hasattr(res, "embeddings") and res.embeddings:
                        embeddings = [emb.values for emb in res.embeddings]
                        all_embeddings.extend(embeddings)
                    elif hasattr(res, "embedding") and res.embedding:
                        all_embeddings.append(res.embedding.values)
                except Exception as e:
                    print(f"Gemini sub-batch embedding failed: {e}")
                    all_embeddings.extend([[random.random() for _ in range(768)] for _ in sub_texts])
                    
        return all_embeddings

ai_client = AIClient()
