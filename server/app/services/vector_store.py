import os
import random
from typing import List, Dict, Any, Optional
import chromadb
from chromadb.api.types import EmbeddingFunction, Documents, Embeddings
from google import genai
from app.core.config import settings


from app.core.ai_client import ai_client

class GeminiEmbeddingFunction(EmbeddingFunction):
    def __init__(self, api_key: str):
        pass

    def __call__(self, input: Documents) -> Embeddings:
        return ai_client.embed_contents(input)


class DummyEmbeddingFunction(EmbeddingFunction):
    def __call__(self, input: Documents) -> Embeddings:
        return [[random.random() for _ in range(768)] for _ in input]


class VectorStoreService:
    def __init__(self):
        os.makedirs(settings.CHROMA_DB_PATH, exist_ok=True)
        self.chroma_client = chromadb.PersistentClient(
            path=settings.CHROMA_DB_PATH
        )

        if ai_client.has_any_provider():
            self.embedding_fn = GeminiEmbeddingFunction(settings.GEMINI_API_KEY)
        else:
            self.embedding_fn = DummyEmbeddingFunction()
            print("WARNING: No GEMINI_API_KEY or OPENROUTER_API_KEY set. Using Dummy Embedding Function.")

        # v2 collection — includes user_id in metadata for per-user filtering
        self.collection = self.chroma_client.get_or_create_collection(
            name="document_chunks_v2",
            embedding_function=self.embedding_fn,
            metadata={"hnsw:space": "cosine"}
        )

    def add_chunks(self, document_id: str, chunks: List[Dict[str, Any]], user_id: Optional[str] = None):
        """
        Ingests document chunks into ChromaDB.
        Stores user_id in metadata so per-user filtering works at query time.
        """
        if not chunks:
            return

        ids = [chunk["id"] for chunk in chunks]
        texts = [chunk["content"] for chunk in chunks]
        metadatas = []

        for chunk in chunks:
            raw_meta = chunk["metadata_json"] or {}
            meta = {
                "document_id": document_id,
                "chunk_index": chunk["chunk_index"],
                "source_type": chunk.get("source_type", "UNKNOWN"),
                "title": chunk.get("title", "UNTITLED"),
                "user_id": user_id or "anonymous"
            }
            if "page_number" in raw_meta and raw_meta["page_number"] is not None:
                meta["page_number"] = int(raw_meta["page_number"])
            if "timestamp" in raw_meta and raw_meta["timestamp"] is not None:
                meta["timestamp"] = str(raw_meta["timestamp"])
            metadatas.append(meta)

        # Batch insert to avoid ChromaDB/SQLite limit of 5461 parameters per statement
        batch_size = 2000
        for i in range(0, len(chunks), batch_size):
            batch_ids = ids[i:i + batch_size]
            batch_texts = texts[i:i + batch_size]
            batch_metadatas = metadatas[i:i + batch_size]
            
            self.collection.add(
                ids=batch_ids,
                documents=batch_texts,
                metadatas=batch_metadatas
            )

    def search(self, query: str, limit: int = 5, filters: Optional[Dict[str, Any]] = None, user_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Queries ChromaDB for semantic nearest neighbors.
        When user_id is provided, restricts results to that user's documents only.
        """
        where_clauses = {}

        # Always scope to user when provided
        if user_id:
            where_clauses["user_id"] = user_id

        # Merge any additional caller-supplied filters
        if filters:
            for k, v in filters.items():
                where_clauses[k] = v

        where = None
        if len(where_clauses) == 1:
            k, v = list(where_clauses.items())[0]
            where = {k: v}
        elif len(where_clauses) > 1:
            where = {"$and": [{k: v} for k, v in where_clauses.items()]}

        results = self.collection.query(
            query_texts=[query],
            n_results=limit,
            where=where
        )

        output = []
        if results["ids"] and results["ids"][0]:
            ids = results["ids"][0]
            docs = results["documents"][0]
            metas = results["metadatas"][0]
            distances = results["distances"][0]

            for i in range(len(ids)):
                similarity = 1.0 - distances[i]
                output.append({
                    "id": ids[i],
                    "document_id": metas[i].get("document_id"),
                    "document_title": metas[i].get("title", "Unknown"),
                    "source_type": metas[i].get("source_type", "Unknown"),
                    "content": docs[i],
                    "metadata": metas[i],
                    "score": float(similarity)
                })
        return output

    def delete_document(self, document_id: str):
        """Removes all chunks associated with a specific document."""
        self.collection.delete(where={"document_id": document_id})


vector_store_service = VectorStoreService()
