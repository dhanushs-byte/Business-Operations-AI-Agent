import os, pytest
@pytest.fixture(autouse=True)
def test_database(tmp_path,monkeypatch):
    monkeypatch.setenv("DATABASE_URL",f"sqlite:///{tmp_path/'test.db'}")
    from app import config
    config.DATABASE_URL=f"sqlite:///{tmp_path/'test.db'}"
    from app.db import init_db
    init_db()
