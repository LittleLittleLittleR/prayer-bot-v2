"""Shared by all tests: a throwaway Postgres server and a client for the API."""

import pgserver
import psycopg
import pytest
from fastapi.testclient import TestClient

from database import open_db
from main import app

TOKEN = "123456:made-up-token-for-tests"


@pytest.fixture(scope="session")
def database_url(tmp_path_factory):
    """Start a throwaway Postgres server, so tests never touch a real database."""
    server = pgserver.get_server(tmp_path_factory.mktemp("postgres"))
    yield server.get_uri()
    server.cleanup()


@pytest.fixture
def client(database_url, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("DATABASE_URL", database_url)
    with TestClient(app) as test_client:
        with open_db() as db:
            db.execute("TRUNCATE users, requests, prayer_groups CASCADE")
        yield test_client


@pytest.fixture
def empty_database_url(database_url):
    """The address of a second database that has no tables yet."""
    with psycopg.connect(database_url, autocommit=True) as db:
        db.execute("DROP DATABASE IF EXISTS second")
        db.execute("CREATE DATABASE second")
    return psycopg.conninfo.make_conninfo(database_url, dbname="second")
