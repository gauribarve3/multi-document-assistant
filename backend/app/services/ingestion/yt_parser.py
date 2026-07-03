import re
from typing import List, Dict, Any, Tuple, Optional
from youtube_transcript_api import YouTubeTranscriptApi

def extract_video_id(url: str) -> Optional[str]:
    """
    Extracts the 11-character video ID from various YouTube URL formats.
    """
    pattern = r'(?:https?:\/\/)?(?:www\.)?(?:youtube\.com\/(?:[^\/\n\s]+\/\S+\/|(?:v|e(?:mbed)?)\/|\S*?[?&]v=)|youtu\.be\/)([a-zA-Z0-9_-]{11})'
    match = re.search(pattern, url)
    return match.group(1) if match else None

def parse_youtube(url: str) -> Tuple[List[Dict[str, Any]], str]:
    """
    Downloads the transcript for a YouTube video and aggregates items 
    into timed 60-second chunks, preserving timestamps for fine-grained citations.
    
    Returns:
        Tuple: (List of chunks with timestamps, full transcript text)
    """
    video_id = extract_video_id(url)
    if not video_id:
        raise ValueError(f"Invalid YouTube URL: {url}")
        
    try:
        # youtube-transcript-api v1.x: instantiate and use fetch()
        api = YouTubeTranscriptApi()
        fetched = api.fetch(video_id)
        # Convert FetchedTranscript to list of plain dicts
        transcript = [{"text": snippet.text, "start": snippet.start} for snippet in fetched]
    except Exception as e:
        raise ValueError(f"Could not retrieve YouTube transcript for video {video_id}: {str(e)}")
        
    chunks = []
    current_chunk = []
    chunk_start_time = 0.0
    
    for entry in transcript:
        text = entry["text"].replace("\n", " ").strip()
        start = entry["start"]
        
        if not current_chunk:
            chunk_start_time = start
            
        current_chunk.append(text)
        
        # Group transcripts in ~60 second blocks
        if start - chunk_start_time >= 60.0:
            m, s = divmod(int(chunk_start_time), 60)
            h, m = divmod(m, 60)
            time_str = f"{h:02d}:{m:02d}:{s:02d}"
            
            chunk_content = " ".join(current_chunk)
            chunks.append({
                "content": f"[Timestamp {time_str}] {chunk_content}",
                "metadata": {
                    "timestamp": time_str,
                    "seconds": chunk_start_time
                }
            })
            current_chunk = []
            
    # Clean up remainder
    if current_chunk:
        m, s = divmod(int(chunk_start_time), 60)
        h, m = divmod(m, 60)
        time_str = f"{h:02d}:{m:02d}:{s:02d}"
        chunk_content = " ".join(current_chunk)
        chunks.append({
            "content": f"[Timestamp {time_str}] {chunk_content}",
            "metadata": {
                "timestamp": time_str,
                "seconds": chunk_start_time
            }
        })
        
    full_text = "\n".join([c["content"] for c in chunks])
    return chunks, full_text
