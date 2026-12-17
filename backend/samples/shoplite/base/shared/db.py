"""Minimal database helpers shared by ShopLite services (stand-in for a real driver)."""
import os

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://localhost/shoplite")


def query_one(sql: str, *params) -> dict | None:
    """Run a query and return the first row as a dict (wired to psycopg in production)."""
    raise NotImplementedError("connect a real database driver")


def execute(sql: str, *params) -> None:
    raise NotImplementedError("connect a real database driver")
