"""Oracle connection settings. Override with environment variables."""
import os

ORACLE_USER = os.getenv("ORACLE_USER", "ai_lifecycle")
ORACLE_PASSWORD = os.getenv("ORACLE_PASSWORD", "ai_lifecycle")
# Oracle 11g XE has no pluggable DB: the service name is simply XE.
ORACLE_DSN = os.getenv("ORACLE_DSN", "localhost:1521/XE")
# 11g needs python-oracledb THICK mode, which uses the client libraries shipped with XE.
ORACLE_THICK = os.getenv("ORACLE_THICK", "1") == "1"
ORACLE_CLIENT_DIR = os.getenv("ORACLE_CLIENT_DIR", r"C:\oraclexe\app\oracle\product\11.2.0\server\bin")
