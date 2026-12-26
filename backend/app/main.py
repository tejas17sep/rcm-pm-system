from app.api.audit import router as audit_router
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.db import get_conn

app = FastAPI(title="RCM PM System")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000", "http://127.0.0.1:3000", "null"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database()")
            db_name = cur.fetchone()[0]
    return {"status": "ok", "database": db_name}

app.include_router(audit_router)
