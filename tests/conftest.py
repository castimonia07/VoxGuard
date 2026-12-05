"""Shared pytest fixtures providing isolated database state per test."""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.database import session as db_session_mod
from src.database.seed import seed_all
from src.database.session import Base, reconfigure_engine, session_scope
from src.main import app
from src.policies.loader import policy_registry


@pytest.fixture(autouse=True)
def isolated_db(tmp_path: Path):
    db_file = tmp_path / "test_voxguard.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    os.environ["DATABASE_URL"] = db_url
    policy_registry.set_unavailable_for_test(False)
    policy_registry.clear_cache()
    new_engine = reconfigure_engine(db_url)
    Base.metadata.create_all(bind=new_engine)
    with session_scope() as db:
        seed_all(db)
    yield
    policy_registry.set_unavailable_for_test(False)
    policy_registry.clear_cache()
    db_session_mod.engine.dispose()


@pytest.fixture()
def db_session():
    with session_scope() as db:
        yield db


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c
