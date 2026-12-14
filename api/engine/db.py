"""Database connections. A small thread-safe pool, so several users can ask at once."""
from contextlib import contextmanager
import threading

import psycopg2
import psycopg2.extras
from psycopg2.pool import ThreadedConnectionPool

from . import config

_pool = None
_lock = threading.Lock()


def _get_pool() -> ThreadedConnectionPool:
    global _pool
    if _pool is None:
        with _lock:
            if _pool is None:
                _pool = ThreadedConnectionPool(1, 20, config.DATABASE_URL)
    return _pool


@contextmanager
def connect():
    """with connect() as conn: ...  Commits on success, rolls back on error."""
    pool = _get_pool()
    conn = pool.getconn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        pool.putconn(conn)


def dict_cursor(conn):
    return conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)


def to_vector(values) -> str:
    """pgvector accepts a '[1,2,3]' string, so no extra Python package is needed."""
    return "[" + ",".join(f"{float(v):.6f}" for v in values) + "]"
