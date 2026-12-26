from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Query, HTTPException
from fastapi.encoders import jsonable_encoder
from psycopg.rows import dict_row

from app.db import get_conn
from app.services.ingest_cms import ingest_cms_directory

router = APIRouter(prefix="/audit", tags=["audit"])


@router.post("/ingest/cms")
def trigger_cms_ingest():
    return ingest_cms_directory()


@router.get("/summary")
def audit_summary():
    with get_conn() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            counts = {
                tbl: cur.execute(f"SELECT count(*) AS cnt FROM {tbl}").fetchone()["cnt"]
                for tbl in ("patients", "coverages", "claims", "claim_items", "raw_ingest_errors")
            }
            recent_errors = cur.execute(
                """
                SELECT id::text, file_name, resource_id, error_message, created_at
                FROM raw_ingest_errors
                ORDER BY created_at DESC
                LIMIT 20
                """
            ).fetchall()
            mismatches = cur.execute(
                """
                SELECT source_record_id, total_cost, plan_paid, patient_paid, data_quality_flags
                FROM claims
                WHERE COALESCE(plan_paid, 0) + COALESCE(patient_paid, 0) <> COALESCE(total_cost, 0)
                   OR jsonb_array_length(COALESCE(data_quality_flags, '[]'::jsonb)) > 0
                ORDER BY source_record_id
                """
            ).fetchall()
    return jsonable_encoder(
        {
            "counts": counts,
            "recent_errors": recent_errors,
            "cost_mismatches": mismatches,
        }
    )


@router.get("/patients/{patient_id}/claims")
def patient_claims(patient_id: str):
    with get_conn() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            patient = cur.execute(
                "SELECT * FROM patients WHERE id::text = %s OR source_record_id = %s",
                (patient_id, patient_id),
            ).fetchone()
            if not patient:
                raise HTTPException(status_code=404, detail="patient not found")

            claims = cur.execute(
                """
                SELECT *
                FROM claims
                WHERE patient_id = %s
                ORDER BY service_date DESC NULLS LAST, source_record_id
                """,
                (patient["id"],),
            ).fetchall()

            claim_ids = [c["id"] for c in claims]
            items_by_claim: dict[str, list[dict]] = {}
            if claim_ids:
                items = cur.execute(
                    """
                    SELECT *
                    FROM claim_items
                    WHERE claim_id = ANY(%s)
                    """,
                    (claim_ids,),
                ).fetchall()
                for item in items:
                    items_by_claim.setdefault(str(item["claim_id"]), []).append(item)

            enriched_claims = [
                {**c, "items": items_by_claim.get(str(c["id"]), [])}
                for c in claims
            ]
    return jsonable_encoder({"patient": patient, "claims": enriched_claims})


def _normalize_coverage_part(source_record_id: Optional[str], part_type: Optional[str]) -> str:
    prefix = (source_record_id or "").lower()
    if prefix.startswith("part-a--"):
        return "Part A"
    if prefix.startswith("part-b--"):
        return "Part B"
    if prefix.startswith("part-c--"):
        return "Part C"
    if prefix.startswith("part-d--"):
        return "Part D"
    return part_type or "unknown"


@router.get("/coverages")
def audit_coverages(patient_id: Optional[str] = None):
    with get_conn() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            if patient_id:
                rows = cur.execute(
                    """
                    SELECT c.*
                    FROM coverages c
                    JOIN patients p ON p.id = c.patient_id
                    WHERE p.id::text = %s OR p.source_record_id = %s OR p.mbi = %s
                    ORDER BY c.source_record_id
                    """,
                    (patient_id, patient_id, patient_id),
                ).fetchall()
            else:
                rows = cur.execute(
                    "SELECT * FROM coverages ORDER BY source_record_id"
                ).fetchall()

    enriched = [
        {
            **r,
            "part_label": _normalize_coverage_part(r.get("source_record_id"), r.get("part_type")),
        }
        for r in rows
    ]
    return jsonable_encoder({"coverages": enriched})


@router.get("/patients")
def list_audit_patients(limit: int = Query(default=50, ge=1, le=200)):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    p.id::text,
                    p.source_system,
                    p.source_record_id,
                    p.full_name,
                    p.birth_date,
                    p.deceased_date,
                    p.data_quality_flags,
                    COUNT(DISTINCT c.id) AS claim_count,
                    COUNT(DISTINCT c.id) FILTER (
                        WHERE COALESCE(c.data_quality_flags, '[]'::jsonb) @> '["cost_sum_mismatch"]'::jsonb
                    ) AS mismatch_count
                FROM patients p
                LEFT JOIN claims c ON c.patient_id = p.id
                GROUP BY p.id, p.source_system, p.source_record_id, p.full_name, p.birth_date, p.deceased_date, p.data_quality_flags
                ORDER BY p.source_record_id
                LIMIT %s
                """,
                (limit,),
            )
            rows = cur.fetchall()

    patients = [
        {
            "id": r[0],
            "source_system": r[1],
            "source_record_id": r[2],
            "full_name": r[3],
            "birth_date": str(r[4]) if r[4] else None,
            "deceased_date": str(r[5]) if r[5] else None,
            "data_quality_flags": r[6] or [],
            "claim_count": r[7],
            "mismatch_count": r[8],
        }
        for r in rows
    ]
    return {"patients": patients}


@router.get("/claims/{claim_id}/items")
def claim_items(claim_id: str):
    with get_conn() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            claim = cur.execute(
                """
                SELECT id, source_record_id
                FROM claims
                WHERE id::text = %s OR source_record_id = %s
                """,
                (claim_id, claim_id),
            ).fetchone()
            if not claim:
                raise HTTPException(status_code=404, detail="claim not found")

            items = cur.execute(
                """
                SELECT *
                FROM claim_items
                WHERE claim_id = %s
                ORDER BY id
                """,
                (claim["id"],),
            ).fetchall()
    return jsonable_encoder(
        {
            "claim_id": str(claim["id"]),
            "source_record_id": claim["source_record_id"],
            "items": items,
        }
    )
