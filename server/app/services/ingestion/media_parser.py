import os
from typing import List, Dict, Any, Tuple
from google import genai
from google.genai import types
from app.core.config import settings

def parse_image(file_path: str) -> Tuple[List[Dict[str, Any]], str]:
    """
    Ingests an image and performs high-fidelity OCR, document layout parsing,
    and table extraction using Gemini.
    
    Returns:
        Tuple: (List of chunks, full extracted text)
    """
    if not settings.GEMINI_API_KEY:
        # Fallback error when key is missing
        raise ValueError("GEMINI_API_KEY is not configured. Visual parsing requires Gemini API.")
        
    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    
    with open(file_path, "rb") as f:
        image_bytes = f.read()
        
    _, ext = os.path.splitext(file_path.lower())
    mime_type = "image/jpeg"
    if ext == ".png":
        mime_type = "image/png"
    elif ext == ".webp":
        mime_type = "image/webp"
    elif ext == ".gif":
        mime_type = "image/gif"
        
    part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
    
    from app.core.ai_client import ai_client

    prompt = (
        "Perform OCR on this image. Extract all text. "
        "If there are tables or charts, recreate them in clean Markdown table structures. "
        "Preserve the reading order and layout."
    )
    
    extracted_text = ai_client.generate_multimodal(
        model="gemini-2.5-flash",
        prompt=prompt,
        file_bytes=image_bytes,
        mime_type=mime_type
    )
    
    chunks = [{
        "content": extracted_text,
        "metadata": {
            "source_image": os.path.basename(file_path),
            "type": "OCR"
        }
    }]
    
    return chunks, extracted_text

def parse_audio(file_path: str) -> Tuple[List[Dict[str, Any]], str]:
    """
    Ingests an audio file and transcribes it using Gemini.
    
    Returns:
        Tuple: (List of chunks with timestamp tags, full transcript text)
    """
    if not settings.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY is not configured. Audio transcription requires Gemini API.")
        
    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    
    with open(file_path, "rb") as f:
        audio_bytes = f.read()
        
    _, ext = os.path.splitext(file_path.lower())
    mime_type = "audio/mp3"
    if ext == ".wav":
        mime_type = "audio/wav"
    elif ext in [".ogg", ".oga"]:
        mime_type = "audio/ogg"
    elif ext in [".m4a", ".aac"]:
        mime_type = "audio/m4a"
    elif ext == ".flac":
        mime_type = "audio/flac"
        
    part = types.Part.from_bytes(data=audio_bytes, mime_type=mime_type)
    
    from app.core.ai_client import ai_client

    prompt = (
        "Transcribe this audio file. Add timestamp indicators like [Timestamp HH:MM:SS] "
        "every 60 seconds or at natural conversation pauses so we can cite sections of the audio."
    )
    
    transcript = ai_client.generate_multimodal(
        model="gemini-2.5-flash",
        prompt=prompt,
        file_bytes=audio_bytes,
        mime_type=mime_type
    )
    
    # Segment transcript into smaller paragraph chunks if large
    chunks = []
    paragraphs = transcript.split("\n\n")
    for idx, p in enumerate(paragraphs):
        p_clean = p.strip()
        if p_clean:
            # Look for timestamp in block
            timestamp_match = re.search(r'\[Timestamp (\d{2}:\d{2}:\d{2})\]', p_clean)
            timestamp = timestamp_match.group(1) if timestamp_match else "00:00:00"
            chunks.append({
                "content": p_clean,
                "metadata": {
                    "timestamp": timestamp,
                    "paragraph_index": idx
                }
            })
            
    if not chunks:
        chunks = [{"content": transcript, "metadata": {"timestamp": "00:00:00"}}]
        
    return chunks, transcript

# Helper regex matching for timestamp extract
import re
