"""Oracle access layer (python-oracledb, thin mode - no Oracle client needed)."""
from contextlib import contextmanager
from datetime import datetime

import oracledb

import config

oracledb.defaults.fetch_lobs = False  # CLOB -> str, BLOB -> bytes
_pool = None
_thick = False


def get_pool():
    global _pool, _thick
    if config.ORACLE_THICK and not _thick:
        import os
        lib = config.ORACLE_CLIENT_DIR if os.path.isdir(config.ORACLE_CLIENT_DIR) else None
        oracledb.init_oracle_client(lib_dir=lib)
        _thick = True
    if _pool is None:
        _pool = oracledb.create_pool(user=config.ORACLE_USER, password=config.ORACLE_PASSWORD,
                                     dsn=config.ORACLE_DSN, min=1, max=5, increment=1)
    return _pool


def _clean(v):
    return v.isoformat(sep=" ", timespec="seconds") if isinstance(v, datetime) else v


def _rows(cur):
    cols = [c[0].lower() for c in cur.description]
    return [{c: _clean(v) for c, v in zip(cols, r)} for r in cur.fetchall()]


def query(sql, params=None):
    with get_pool().acquire() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or {})
            return _rows(cur)


@contextmanager
def transaction():
    """Yields a cursor; commits on success, rolls back on any error."""
    conn = get_pool().acquire()
    try:
        cur = conn.cursor()
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def insert_returning(cur, sql, params):
    """sql must end with: RETURNING <id_col> INTO :new_id"""
    out = cur.var(oracledb.NUMBER)
    cur.execute(sql, dict(params, new_id=out))
    return int(out.getvalue()[0])


def insert(sql, params):
    with transaction() as cur:
        return insert_returning(cur, sql, params)


def execute(sql, params=None):
    with transaction() as cur:
        cur.execute(sql, params or {})
        return cur.rowcount


def server_info():
    with get_pool().acquire() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT SYS_CONTEXT('USERENV','SESSION_USER'), "
                        "SYS_CONTEXT('USERENV','SERVICE_NAME') FROM dual")
            user, service = cur.fetchone()
        return {"connected": True, "oracle_version": conn.version, "user": user,
                "service": service, "dsn": config.ORACLE_DSN, "driver": "python-oracledb " + oracledb.__version__}
