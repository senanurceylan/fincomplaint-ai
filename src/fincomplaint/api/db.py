"""Veritabanı bağlantısı ve kullanıcı/token yardımcıları."""
from __future__ import annotations

import hashlib
import secrets

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .models import ROLES, Base, User


def make_session_factory(url: str) -> sessionmaker:
    kw = {}
    if url.startswith("sqlite"):
        kw = {"connect_args": {"check_same_thread": False}, "poolclass": StaticPool}
    engine = create_engine(url, future=True, pool_pre_ping=True, **kw)
    return sessionmaker(engine, expire_on_commit=False)


def init_db(factory: sessionmaker) -> None:
    Base.metadata.create_all(factory.kw["bind"])


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_user(session: Session, username: str, role: str) -> tuple[User, str]:
    """Yeni kullanıcı ve tek seferlik gösterilen erişim tokenı. Veritabanında yalnızca SHA256 özeti tutulur."""
    if role not in ROLES:
        raise ValueError(f"geçersiz rol: {role}")
    if session.scalar(select(User).where(User.username == username)):
        raise ValueError(f"kullanıcı zaten var: {username}")
    token = secrets.token_urlsafe(32)
    user = User(username=username, role=role, token_hash=hash_token(token), active=True)
    session.add(user)
    session.flush()
    return user, token
