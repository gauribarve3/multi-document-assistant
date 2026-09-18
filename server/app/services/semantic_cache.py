"""
Semantic Query Cache — stores recent query-response pairs in memory and
returns cached results when an incoming query is semantically similar
(cosine similarity > threshold) to a previously answered query.

Reduces LLM API costs and response latency for repeated/similar questions.
Cache is scoped per user_id and invalidated when new documents are ingested.
"""

import time
# pyrefly: ignore [missing-import]
import numpy as np
from typing import Optional, Dict, List, Any, Tuple


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    """Compute cosine similarity between two embedding vectors."""
    a_arr = np.array(a, dtype=np.float32)
    b_arr = np.array(b, dtype=np.float32)
    dot = np.dot(a_arr, b_arr)
    norm_a = np.linalg.norm(a_arr)
    norm_b = np.linalg.norm(b_arr)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(dot / (norm_a * norm_b))


class SemanticCache:
    """
    In-memory semantic cache that stores query embeddings and their
    corresponding OrchestratedResponse dicts.
    
    Entries are scoped by user_id and expire after `ttl_seconds`.
    """

    def __init__(self, similarity_threshold: float = 0.95, ttl_seconds: int = 1800, max_entries_per_user: int = 50):
        self.threshold = similarity_threshold
        self.ttl = ttl_seconds
        self.max_entries = max_entries_per_user
        # Structure: {user_id: [{"embedding": [...], "query": str, "response": dict, "timestamp": float}, ...]}
        self._store: Dict[str, List[Dict[str, Any]]] = {}

    def get(self, user_id: str, query_embedding: List[float]) -> Optional[Dict[str, Any]]:
        """
        Check if a semantically similar query exists in the cache.
        
        Returns:
            The cached response dict if a match is found (similarity > threshold),
            or None if no match exists.
        """
        if not user_id or user_id not in self._store:
            return None

        now = time.time()
        entries = self._store[user_id]

        # Clean expired entries while searching
        valid_entries = []
        best_match = None
        best_score = 0.0

        for entry in entries:
            # Skip expired entries
            if now - entry["timestamp"] > self.ttl:
                continue
            valid_entries.append(entry)

            similarity = _cosine_similarity(query_embedding, entry["embedding"])
            if similarity > self.threshold and similarity > best_score:
                best_score = similarity
                best_match = entry

        # Update store with only valid entries
        self._store[user_id] = valid_entries

        if best_match:
            print(f"[SemanticCache] [HIT] Cache HIT for user '{user_id}' "
                  f"(similarity={best_score:.4f}, cached_query='{best_match['query'][:60]}...')")
            return best_match["response"]

        return None

    def put(self, user_id: str, query_embedding: List[float], query_text: str, response: Dict[str, Any]):
        """
        Store a query-response pair in the cache.
        """
        if not user_id:
            return

        if user_id not in self._store:
            self._store[user_id] = []

        entry = {
            "embedding": query_embedding,
            "query": query_text,
            "response": response,
            "timestamp": time.time(),
        }

        self._store[user_id].append(entry)

        # Evict oldest entries if over limit
        if len(self._store[user_id]) > self.max_entries:
            self._store[user_id] = self._store[user_id][-self.max_entries:]

        print(f"[SemanticCache] [WRITE] Cached response for user '{user_id}' "
              f"(query='{query_text[:60]}...', entries={len(self._store[user_id])})")

    def invalidate(self, user_id: str):
        """
        Clear all cached entries for a specific user.
        Called after new documents are ingested so stale answers are not served.
        """
        if user_id in self._store:
            count = len(self._store[user_id])
            del self._store[user_id]
            print(f"[SemanticCache] [INVALIDATE] Invalidated {count} cached entries for user '{user_id}'")

    def stats(self) -> Dict[str, Any]:
        """Return cache statistics."""
        total = sum(len(entries) for entries in self._store.values())
        return {
            "total_entries": total,
            "users_cached": len(self._store),
        }


# Singleton instance
semantic_cache = SemanticCache()
