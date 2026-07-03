import hashlib
from typing import Optional
from sqlalchemy.orm import Session
from app.models.document import Document

def calculate_hash(content: str) -> str:
    """
    Computes the SHA-256 hash of a string to identify exact duplicates.
    """
    return hashlib.sha256(content.encode("utf-8")).hexdigest()

def check_exact_duplicate(db: Session, content_hash: str) -> Optional[Document]:
    """
    Queries database for a document with the identical SHA-256 hash.
    """
    return db.query(Document).filter(Document.sha256_hash == content_hash).first()
