"""Rebuild the Qdrant collection from PostgreSQL (the system of record). Usage: python -m scripts.reindex"""
import json

from app import db, deps
from app.services.ingest import reindex_all

if __name__ == "__main__":
    s = next(db.get_session())
    try:
        print(json.dumps({"indexed_chunks": reindex_all(s, deps.vector_store(), deps.embedder())}))
    finally:
        s.close()
