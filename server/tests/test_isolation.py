"""One person's documents must never reach another person, by any route."""
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.models.document import Document
from app.main import app
from app.services.vector_store import vector_store_service

client = TestClient(app)
API = "/api/v1"


def _join(name):
    user = client.post(f"{API}/users", json={"name": name, "password": "pass-1234"}).json()
    token = client.post(f"{API}/auth/login", json={"name": name, "password": "pass-1234"}).json()["token"]
    return user["id"], {"Authorization": f"Bearer {token}"}


def test_nobody_reaches_another_users_documents():
    bhavna, bhavna_auth = _join("Bhavna")
    arjun, arjun_auth = _join("Arjun")
    with SessionLocal() as db:
        db.add(Document(id="secret", user_id=bhavna, title="Secret", source_type="PDF", source_url_path="", sha256_hash="x", ingestion_status="COMPLETED"))
        db.commit()
    vector_store_service.add_chunks("secret", [{"id": "c1", "content": "The vault code is 4411", "chunk_index": 0, "metadata_json": {}}], user_id=bhavna)

    assert [d["id"] for d in client.get(f"{API}/documents", headers=bhavna_auth).json()] == ["secret"]
    assert client.get(f"{API}/documents", headers=arjun_auth).json() == []
    assert client.get(f"{API}/documents/secret/status", headers=arjun_auth).status_code == 403
    assert client.delete(f"{API}/documents/secret", headers=arjun_auth).status_code == 403
    assert client.get(f"{API}/documents/secret/tldr", headers=arjun_auth).status_code == 403
    assert client.get(f"{API}/users/{bhavna}/chats", headers=arjun_auth).status_code == 403
    assert client.post(f"{API}/chat/query", headers=arjun_auth, json={"query": "vault code", "user_id": bhavna}).status_code == 403
    assert client.get(f"{API}/documents").status_code == 401

    assert vector_store_service.search("vault code", user_id=bhavna)
    assert vector_store_service.search("vault code", user_id=arjun) == []
    # A request's own filters must not widen the search to someone else
    assert vector_store_service.search("vault code", user_id=arjun, filters={"user_id": bhavna}) == []
