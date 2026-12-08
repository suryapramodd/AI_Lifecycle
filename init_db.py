"""Create (or reset) the Oracle schema.   python init_db.py [--reset]"""
import re
import sys
from pathlib import Path

import oracledb

import db

DROPS = (
    ["TABLE " + t for t in ("audit_log", "recommendations", "monitoring_logs", "deployments",
                            "model_versions", "experiments", "ml_models", "env_measurements",
                            "dataset_versions", "datasets", "ai_projects")]
    + ["SEQUENCE seq_" + t for t in ("audit_log","recommendations","monitoring_logs","deployments","model_versions","experiments","ml_models","env_measurements","dataset_versions","datasets","ai_projects")]
    + ["VIEW v_model_registry", "FUNCTION fn_pollution_level", "PROCEDURE sp_create_dataset_version",
       "PROCEDURE sp_refresh_row_count", "PROCEDURE sp_deploy_model", "PROCEDURE sp_retire_model"]
)
PLSQL = re.compile(r"(?is)\s*(CREATE\s+(OR\s+REPLACE\s+)?(PROCEDURE|FUNCTION|TRIGGER)|BEGIN|DECLARE)")


def statements(text):
    text = "\n".join(l for l in text.splitlines() if not l.strip().startswith("--"))
    for block in re.split(r"^\s*/\s*$", text, flags=re.M):
        block = block.strip()
        if not block:
            continue
        yield block if PLSQL.match(block) else block.rstrip(";")


def main():
    with db.get_pool().acquire() as conn:
        cur = conn.cursor()
        if "--reset" in sys.argv:
            for d in DROPS:
                try:
                    cur.execute(f"DROP {d}" + (" CASCADE CONSTRAINTS PURGE" if d.startswith("TABLE") else ""))
                    print("dropped", d)
                except oracledb.DatabaseError:
                    pass
        for stmt in statements(Path("sql/schema.sql").read_text()):
            try:
                cur.execute(stmt)
                print("OK  :", " ".join(stmt.split()[:5]))
            except oracledb.DatabaseError as e:
                if "ORA-00955" in str(e):
                    print("SKIP:", " ".join(stmt.split()[:5]), "(already exists)")
                else:
                    print("FAIL:", " ".join(stmt.split()[:5]), "->", e)
                    sys.exit(1)
        cur.execute("SELECT name, type, text FROM user_errors ORDER BY name, sequence")
        errs = cur.fetchall()
        for name, typ, text in errs:
            print(f"PL/SQL compile error in {typ} {name}: {text}")
        print("Schema ready." if not errs else "Schema created WITH compile errors.")


if __name__ == "__main__":
    main()
