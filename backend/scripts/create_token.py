"""Issue a bearer token for a user (production mode). Prints the token once; only its SHA-256 is stored.

Usage: python -m scripts.create_token alex.employee@lakeshore.example
"""
import sys

from sqlalchemy import select

from app import db
from app.models import User
from app.security import hash_token, new_token

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python -m scripts.create_token <email>")
    s = next(db.get_session())
    try:
        user = s.scalar(select(User).where(User.email == sys.argv[1].lower()))
        if user is None:
            sys.exit("unknown user")
        token = new_token()
        user.api_token_hash = hash_token(token)
        s.commit()
        print(token)
    finally:
        s.close()
