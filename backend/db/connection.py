"""Database connection helpers for StockCast."""

from __future__ import annotations

import os
from urllib.parse import quote

import psycopg
from dotenv import load_dotenv

load_dotenv()


def connection_url() -> str:
    """Build a libpq connection URL from environment variables.

    Expected env vars (see .env):
      POSTGRES_USER (default: postgres)
      POSTGRES_PASSWORD
      POSTGRES_DB (default: stocks)
      POSTGRES_HOST (default: 127.0.0.1)
      POSTGRES_PORT (default: 5432)
    """
    user = quote(os.environ.get("POSTGRES_USER", "postgres"), safe="")
    password = quote(os.environ.get("POSTGRES_PASSWORD", ""), safe="")
    dbname = quote(os.environ.get("POSTGRES_DB", "stocks"), safe="")
    host = quote(os.environ.get("POSTGRES_HOST", "127.0.0.1"), safe="")
    port = quote(os.environ.get("POSTGRES_PORT", "5432"), safe="")
    return f"postgresql://{user}:{password}@{host}:{port}/{dbname}"


def connect() -> psycopg.Connection:
    """Open a connection using the project's environment variables."""
    return psycopg.connect(connection_url())
