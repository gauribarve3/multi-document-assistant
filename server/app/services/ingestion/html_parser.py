import requests
from bs4 import BeautifulSoup
from typing import List, Dict, Any, Tuple
import os

def parse_html(url_or_filepath: str) -> Tuple[List[Dict[str, Any]], str]:
    """
    Parses HTML content from a website URL or a local HTML file.
    Uses BeautifulSoup to clean out script/style elements, then chunks the 
    content semantically using headings (H1-H4).
    
    Returns:
        Tuple: (List of chunk dicts, clean full text for hashing)
    """
    content = ""
    if url_or_filepath.startswith("http://") or url_or_filepath.startswith("https://"):
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        res = requests.get(url_or_filepath, headers=headers, timeout=10)
        res.raise_for_status()
        content = res.text
    else:
        with open(url_or_filepath, "r", encoding="utf-8") as f:
            content = f.read()
            
    soup = BeautifulSoup(content, "html.parser")
    
    # Remove navigation, footers, scripts, and styling to prevent noise
    for element in soup(["script", "style", "nav", "footer", "header", "aside"]):
        element.decompose()
        
    chunks = []
    current_chunk = []
    current_header = "General Information"
    
    # Extract text block elements in document order
    for element in soup.find_all(['h1', 'h2', 'h3', 'h4', 'p', 'li', 'article']):
        text = element.get_text().strip()
        if not text:
            continue
            
        if element.name in ['h1', 'h2', 'h3', 'h4']:
            # Flush current chunk
            if current_chunk:
                chunk_text = "\n".join(current_chunk)
                chunks.append({
                    "content": f"### {current_header}\n{chunk_text}",
                    "metadata": {"section_header": current_header}
                })
                current_chunk = []
            current_header = text
        else:
            # Avoid duplicating long list items or paragraphs
            if text not in current_chunk:
                current_chunk.append(text)
                
    # Add remaining text
    if current_chunk:
        chunk_text = "\n".join(current_chunk)
        chunks.append({
            "content": f"### {current_header}\n{chunk_text}",
            "metadata": {"section_header": current_header}
        })
        
    # Fallback to character splitting if structure parsing failed
    if not chunks:
        raw_text = soup.get_text()
        lines = (line.strip() for line in raw_text.splitlines())
        chunks_text = [phrase.strip() for line in lines for phrase in line.split("  ")]
        clean_text = "\n".join(chunk for chunk in chunks_text if chunk)
        
        chunk_size = 1500
        for i in range(0, len(clean_text), chunk_size):
            chunks.append({
                "content": clean_text[i:i+chunk_size],
                "metadata": {"section_header": "Content Block"}
            })
            
    full_text = "\n".join([c["content"] for c in chunks])
    return chunks, full_text
