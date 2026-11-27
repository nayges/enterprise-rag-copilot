"""Reproducible demo seed: roles, users and the synthetic document set (sample-data/manifest.json).

Usage (from backend/):  python -m scripts.seed [--reset]
--reset drops all application tables' rows and rebuilds the Qdrant collection first.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from sqlalchemy import select, text

from app import db, deps
from app.config import get_settings
from app.migrate import upgrade
from app.models import Role, User
from app.services.ingest import ingest

TABLES = ["feedback", "citations", "messages", "conversations", "idempotency_records", "evaluation_runs", "acl",
          "chunks", "documents", "users", "roles"]


def seed(reset: bool = False, sample_dir: str | None = None) -> dict:
    settings = get_settings()
    upgrade(settings.database_url)
    base = Path(sample_dir or settings.sample_data_dir)
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    store = deps.vector_store()
    session = next(db.get_session())
    try:
        if reset:
            session.execute(text("UPDATE documents SET superseded_by_id = NULL"))
            for t in TABLES:
                session.execute(text(f"DELETE FROM {t}"))
            session.commit()
            store.recreate()
        store.ensure_collection()
        roles = {}
        for r in manifest["roles"]:
            role = session.scalar(select(Role).where(Role.name == r["name"]))
            if role is None:
                role = Role(name=r["name"], description=r["description"], is_admin=r["is_admin"])
                session.add(role)
            roles[r["name"]] = role
        session.flush()
        admin_id = None
        for u in manifest["users"]:
            user = session.scalar(select(User).where(User.email == u["email"]))
            if user is None:
                user = User(email=u["email"], display_name=u["display_name"], role_id=roles[u["role"]].id)
                session.add(user)
                session.flush()
            if u["role"] == "admin":
                admin_id = user.id
        session.commit()
        created = 0
        for d in manifest["documents"]:
            res = ingest(session, store, deps.embedder(), filename=d["file"], data=(base / "documents" / d["file"]).read_bytes(),
                         title=d["title"], family_key=d["family_key"], role_names=d["roles"],
                         classification=d["classification"], effective_date=d.get("effective_date"), uploaded_by_id=admin_id)
            created += int(res.created)
        return {"roles": len(roles), "users": len(manifest["users"]), "documents_created": created}
    finally:
        session.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    args = ap.parse_args()
    print(json.dumps(seed(reset=args.reset)))
