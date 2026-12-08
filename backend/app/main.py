"""ModelPilot API — run with:  uvicorn app.main:app --reload  (from the backend folder)."""
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .db import fetch_one, pool
from .routers import benchmarks, catalog, reports, runs


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool.open(wait=False)
    yield
    pool.close()


app = FastAPI(title="ModelPilot API", version="1.0.0",
              description="AI Agent Benchmarking and Comparison System (CSC204 Database Systems)",
              lifespan=lifespan)

app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins),
                   allow_methods=["*"], allow_headers=["*"])

for r in (catalog.router, benchmarks.router, runs.router, reports.router):
    app.include_router(r)


# --- Map database errors to clear HTTP responses ---------------------------
DB_ERRORS = {
    psycopg.errors.UniqueViolation: (409, "Duplicate value"),
    psycopg.errors.ForeignKeyViolation: (409, "Related record missing or still in use"),
    psycopg.errors.CheckViolation: (400, "Rule violated"),
    psycopg.errors.NotNullViolation: (400, "Missing required value"),
    psycopg.errors.RaiseException: (400, "Rejected by database"),
    psycopg.errors.InvalidTextRepresentation: (400, "Invalid value"),
}


@app.exception_handler(psycopg.Error)
async def db_error(_: Request, exc: psycopg.Error):
    for cls, (code, label) in DB_ERRORS.items():
        if isinstance(exc, cls):
            detail = exc.diag.message_primary or str(exc)
            if exc.diag.constraint_name:
                detail += f" (constraint: {exc.diag.constraint_name})"
            return JSONResponse(status_code=code, content={"detail": f"{label}: {detail}"})
    if isinstance(exc, psycopg.OperationalError):
        return JSONResponse(status_code=503, content={"detail": "Database unavailable. Is PostgreSQL running?"})
    return JSONResponse(status_code=500, content={"detail": f"Database error: {exc.diag.message_primary or exc}"})


@app.get("/api/health")
def health():
    row = fetch_one("SELECT version() AS version, current_database() AS db, "
                    "(SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='modelpilot' "
                    " AND table_type='BASE TABLE') AS tables")
    return {"status": "ok", **row}
