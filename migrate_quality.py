"""Add water/soil tables to Oracle 11g XE without resetting existing data."""
from pathlib import Path
import oracledb
import db


def statements(sql):
    """Parse the migration's CREATE TABLE/SEQUENCE and single-line TRIGGER statements."""
    pending = []
    for line in sql.splitlines():
        line = line.strip()
        if not line or line.startswith("--") or line == "/":
            continue
        pending.append(line)
        if line.endswith(";"):
            stmt = "\n".join(pending).strip()
            pending = []
            # PL/SQL triggers need their final semicolon; ordinary SQL does not.
            if not stmt.upper().startswith("CREATE OR REPLACE TRIGGER"):
                stmt = stmt[:-1]
            yield stmt
    if pending:
        raise ValueError("Unterminated SQL statement: " + " ".join(pending)[:120])


def backfill(cur):
    """Rows created before projects existed are moved into one default project per type (no data is lost)."""
    for kind, label in (("water", "Water Quality - Default Project"), ("soil", "Soil Quality - Default Project")):
        cur.execute("SELECT COUNT(*) FROM quality_datasets WHERE kind=:k AND project_id IS NULL", {"k": kind})
        if not cur.fetchone()[0]:
            continue
        cur.execute("SELECT MIN(project_id) FROM quality_projects WHERE kind=:k", {"k": kind})
        pid = cur.fetchone()[0]
        if pid is None:
            out = cur.var(oracledb.NUMBER)
            cur.execute("INSERT INTO quality_projects(kind,project_name,description) VALUES (:k,:n,:d) RETURNING project_id INTO :new_id",
                        {"k": kind, "n": label, "d": "Created by migration for datasets that existed before projects.", "new_id": out})
            pid = int(out.getvalue()[0])
        cur.execute("UPDATE quality_datasets SET project_id=:p WHERE kind=:k AND project_id IS NULL", {"p": pid, "k": kind})
        cur.execute("UPDATE quality_recommendations SET project_id=:p WHERE kind=:k AND project_id IS NULL", {"p": pid, "k": kind})
        print(f"Backfilled existing {kind} data into project #{pid}")


def main():
    path = Path(__file__).resolve().parent / "sql" / "quality_migration.sql"
    with db.get_pool().acquire() as conn:
        with conn.cursor() as cur:
            for stmt in statements(path.read_text(encoding="utf-8")):
                label = " ".join(stmt.split()[:4])
                try:
                    cur.execute(stmt)
                    print("OK:", label)
                except oracledb.DatabaseError as exc:
                    if any(c in str(exc) for c in ("ORA-00955", "ORA-01430")):
                        print("EXISTS:", label)
                    else:
                        print("FAILED:", label)
                        raise
            cur.execute("SELECT name, text FROM user_errors WHERE name LIKE 'TRG_QUALITY%'")
            errors = cur.fetchall()
            if errors:
                raise RuntimeError("Trigger compilation errors: " + str(errors))
            backfill(cur)
        conn.commit()
    print("Water/soil schema ready. Existing air data unchanged.")


if __name__ == "__main__":
    main()
