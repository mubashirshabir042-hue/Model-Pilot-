"""SQL showcase reports, loaded from database/06_reports.sql (single source of truth)."""
import re
from functools import lru_cache

from fastapi import APIRouter, HTTPException

from ..config import settings
from ..db import connection

router = APIRouter(prefix="/api/reports", tags=["reports"])

HEADER = re.compile(r"^-- @report\s+(\w+)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*$", re.M)


@lru_cache
def load_reports() -> dict[str, dict]:
    text = (settings.sql_dir / "06_reports.sql").read_text(encoding="utf-8")
    matches = list(HEADER.finditer(text))
    reports = {}
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        sql = text[m.end():end].strip().rstrip(";")
        reports[m.group(1)] = {"key": m.group(1), "title": m.group(2), "concepts": m.group(3), "sql": sql}
    return reports


@router.get("")
def list_reports():
    return list(load_reports().values())


@router.get("/{key}")
def run_report(key: str):
    report = load_reports().get(key)
    if not report:
        raise HTTPException(404, "Report not found")
    with connection() as conn, conn.transaction():
        conn.execute("SET TRANSACTION READ ONLY")  # reports can never modify data
        cur = conn.execute(report["sql"])
        columns = [d.name for d in cur.description]
        rows = cur.fetchall()
    return {**report, "columns": columns, "rows": rows}
