import re
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from rank_bm25 import BM25Okapi
from app.models.document import DocumentChunk, Document


class BM25Service:
    def __init__(self):
        # Per-user BM25 index: { user_id -> BM25Okapi }
        self._indexes: Dict[str, Optional[BM25Okapi]] = {}
        # Per-user chunk cache: { user_id -> List[dict] }
        self._caches: Dict[str, List[Dict]] = {}

    def invalidate_cache(self, user_id: Optional[str] = None):
        """
        Clears the BM25 index for a specific user (or all users) and forces
        rebuild on the next search request.
        """
        if user_id:
            self._indexes.pop(user_id, None)
            self._caches.pop(user_id, None)
        else:
            self._indexes.clear()
            self._caches.clear()

    def _tokenize(self, text: str) -> List[str]:
        """Standard lowercase word tokenization."""
        return re.findall(r'\b\w+\b', text.lower())

    def _initialize(self, db: Session, user_id: str):
        """Builds (or rebuilds) the BM25 index for a specific user."""
        query = db.query(DocumentChunk).join(Document).filter(
            Document.is_duplicate == False
        )
        if user_id and user_id != "anonymous":
            query = query.filter(Document.user_id == user_id)

        chunks = query.all()

        if not chunks:
            self._indexes[user_id] = None
            self._caches[user_id] = []
            return

        corpus = [self._tokenize(chunk.content) for chunk in chunks]
        self._indexes[user_id] = BM25Okapi(corpus)

        # Cache plain dicts to avoid SQLAlchemy DetachedInstanceError
        cache = []
        for chunk in chunks:
            doc = chunk.document
            cache.append({
                "id": chunk.id,
                "document_id": chunk.document_id,
                "document_title": doc.title if doc else "Unknown",
                "source_type": doc.source_type if doc else "Unknown",
                "content": chunk.content,
                "metadata_json": chunk.metadata_json or {}
            })
        self._caches[user_id] = cache

    def search(self, db: Session, query: str, user_id: str = "anonymous", limit: int = 5) -> List[Dict[str, Any]]:
        """
        Performs BM25 keyword search scoped to the given user's document corpus.
        """
        # Build index on first access for this user
        if user_id not in self._indexes:
            self._initialize(db, user_id)

        bm25 = self._indexes.get(user_id)
        cache = self._caches.get(user_id, [])

        if not bm25 or not cache:
            return []

        tokenized_query = self._tokenize(query)
        scores = bm25.get_scores(tokenized_query)

        results = []
        for chunk_dict, score in zip(cache, scores):
            if score > 0.0:
                results.append({
                    "id": chunk_dict["id"],
                    "document_id": chunk_dict["document_id"],
                    "document_title": chunk_dict["document_title"],
                    "source_type": chunk_dict["source_type"],
                    "content": chunk_dict["content"],
                    "metadata": chunk_dict["metadata_json"],
                    "score": float(score)
                })

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:limit]


bm25_service = BM25Service()
