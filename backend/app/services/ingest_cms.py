from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from app.config import settings
from app.db import get_conn
from app.services.cms_adapter import (
    parse_coverage,
    parse_eob_claim,
    parse_patient,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _resolve_cms_dir(sample_dir: Path | str | None) -> Path:
    raw = sample_dir or os.getenv("CMS_DATA_DIR") or settings.cms_data_dir
    path = Path(raw)
    return path if path.is_absolute() else (BACKEND_DIR / path).resolve()


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _log_error(
    cur: Any,
    file_name: str,
    resource_id: str | None,
    exc: Exception,
    payload: Any,
) -> None:
    cur.execute(
        """
        INSERT INTO raw_ingest_errors (source_system, file_name, resource_id, error_message, raw_payload)
        VALUES (%s, %s, %s, %s, %s::jsonb)
        """,
        ("cms_bb", file_name, resource_id, str(exc), json.dumps(payload)),
    )


def upsert_patient(cur: Any, patient: dict[str, Any]) -> str:
    cur.execute(
        """
        INSERT INTO patients (
            source_system, source_record_id, full_name, birth_date, deceased_date, data_quality_flags
        )
        VALUES (%s, %s, %s, %s, %s, %s::jsonb)
        ON CONFLICT (source_system, source_record_id) DO UPDATE SET
            full_name = EXCLUDED.full_name,
            birth_date = EXCLUDED.birth_date,
            deceased_date = EXCLUDED.deceased_date,
            data_quality_flags = EXCLUDED.data_quality_flags
        RETURNING id::text
        """,
        (
            patient["source_system"],
            patient["source_record_id"],
            patient["full_name"],
            patient["birth_date"],
            patient["deceased_date"],
            json.dumps(patient["data_quality_flags"]),
        ),
    )
    return cur.fetchone()[0]


def _upsert_coverage(cur: Any, row: dict[str, Any]) -> None:
    cur.execute(
        """
        INSERT INTO coverages (
            patient_id, source_system, source_record_id,
            part_type, status, start_date, contract_id, terminated
        )
        VALUES (%s::uuid, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (source_system, source_record_id) DO UPDATE SET
            part_type = EXCLUDED.part_type,
            status = EXCLUDED.status,
            start_date = EXCLUDED.start_date,
            contract_id = EXCLUDED.contract_id,
            terminated = EXCLUDED.terminated
        """,
        (
            row["patient_id"],
            row["source_system"],
            row["source_record_id"],
            row.get("part_type"),
            row.get("status"),
            row.get("start_date"),
            row.get("contract_id"),
            row.get("terminated", False),
        ),
    )


def _upsert_eob_claim(
    cur: Any,
    patient_id: str,
    claim: dict[str, Any],
    items: list[dict[str, Any]],
) -> int:
    cur.execute(
        """
        INSERT INTO claims (
            patient_id, source_system, source_record_id, claim_type,
            service_date, pharmacy_type, total_cost, plan_paid,
            patient_paid, data_quality_flags
        )
        VALUES (%s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
        ON CONFLICT (source_system, source_record_id) DO UPDATE SET
            service_date = EXCLUDED.service_date,
            pharmacy_type = EXCLUDED.pharmacy_type,
            total_cost = EXCLUDED.total_cost,
            plan_paid = EXCLUDED.plan_paid,
            patient_paid = EXCLUDED.patient_paid,
            data_quality_flags = EXCLUDED.data_quality_flags
        RETURNING id::text
        """,
        (
            patient_id,
            claim["source_system"],
            claim["source_record_id"],
            claim["claim_type"],
            claim["service_date"],
            claim["pharmacy_type"],
            claim["total_cost"],
            claim["plan_paid"],
            claim["patient_paid"],
            json.dumps(claim["data_quality_flags"]),
        ),
    )
    claim_id = cur.fetchone()[0]

    cur.execute("DELETE FROM claim_items WHERE claim_id = %s::uuid", (claim_id,))
    for item in items:
        cur.execute(
            """
            INSERT INTO claim_items (
                claim_id, ndc_code, rxnorm_code, medication_name, quantity, days_supply
            )
            VALUES (%s::uuid, %s, %s, %s, %s, %s)
            """,
            (
                claim_id,
                item["ndc_code"],
                item["rxnorm_code"],
                item["medication_name"],
                item["quantity"],
                item["days_supply"],
            ),
        )
    return len(items)


def _ingest_coverage_bundle(sample_dir: Path, patient_id: str | None) -> int:
    cov_path = sample_dir / "coverage_bundle_bbuser29999.json"
    if not cov_path.exists() or not patient_id:
        return 0

    data = _load_json(cov_path)
    entries = data.get("entry") or []
    loaded = 0

    for idx, entry in enumerate(entries):
        resource = (entry or {}).get("resource") or {}
        try:
            row = parse_coverage(resource, patient_id)
            with get_conn() as conn:
                with conn.cursor() as cur:
                    _upsert_coverage(cur, row)
                conn.commit()
            loaded += 1
        except Exception as exc:
            with get_conn() as err_conn:
                with err_conn.cursor() as err_cur:
                    _log_error(err_cur, cov_path.name, str(idx), exc, entry)
                err_conn.commit()

    return loaded


def _ingest_bundle_files(sample_dir: Path, bundle_files: list[Path]) -> dict[str, int]:
    counts = {"patients": 0, "coverages": 0, "claims": 0, "claim_items": 0, "errors": 0}

    with get_conn() as conn:
        for bundle_path in bundle_files:
            try:
                bundle = _load_json(bundle_path)
            except Exception as exc:
                conn.rollback()
                counts["errors"] += 1
                with conn.cursor() as err_cur:
                    _log_error(err_cur, bundle_path.name, bundle_path.stem, exc, {"file": bundle_path.name})
                conn.commit()
                continue

            resources = [
                entry.get("resource")
                for entry in (bundle.get("entry") or [])
                if isinstance(entry, dict) and isinstance(entry.get("resource"), dict)
            ]
            patients = [r for r in resources if r.get("resourceType") == "Patient"]
            coverages = [r for r in resources if r.get("resourceType") == "Coverage"]
            eobs = [r for r in resources if r.get("resourceType") == "ExplanationOfBenefit"]

            patient_id: str | None = None
            for raw_patient in patients:
                try:
                    with conn.cursor() as cur:
                        parsed = parse_patient(raw_patient)
                        patient_id = upsert_patient(cur, parsed)
                    conn.commit()
                    counts["patients"] += 1
                except Exception as exc:
                    conn.rollback()
                    counts["errors"] += 1
                    with conn.cursor() as err_cur:
                        _log_error(err_cur, bundle_path.name, raw_patient.get("id"), exc, raw_patient)
                    conn.commit()

            if not patient_id:
                continue

            for idx, raw_cov in enumerate(coverages):
                try:
                    with conn.cursor() as cur:
                        row = parse_coverage(raw_cov, patient_id)
                        _upsert_coverage(cur, row)
                    conn.commit()
                    counts["coverages"] += 1
                except Exception as exc:
                    conn.rollback()
                    counts["errors"] += 1
                    with conn.cursor() as err_cur:
                        _log_error(err_cur, bundle_path.name, raw_cov.get("id") or str(idx), exc, raw_cov)
                    conn.commit()

            for idx, raw_eob in enumerate(eobs):
                try:
                    with conn.cursor() as cur:
                        claim, items = parse_eob_claim(raw_eob)
                        counts["claim_items"] += _upsert_eob_claim(cur, patient_id, claim, items)
                    conn.commit()
                    counts["claims"] += 1
                except Exception as exc:
                    conn.rollback()
                    counts["errors"] += 1
                    with conn.cursor() as err_cur:
                        _log_error(err_cur, bundle_path.name, raw_eob.get("id") or str(idx), exc, raw_eob)
                    conn.commit()

    return counts


def ingest_cms_directory(sample_dir: Path | str | None = None) -> dict[str, int]:
    resolved_dir = _resolve_cms_dir(sample_dir)
    if not resolved_dir.exists():
        return {"patients": 0, "coverages": 0, "claims": 0, "claim_items": 0, "errors": 0}

    patient_file = resolved_dir / "patient_bbuser29999.json"
    eob_file = resolved_dir / "eob_bundle_bbuser29999.json"
    bundle_files = sorted(resolved_dir.glob("bundle_*.json"))

    if not patient_file.exists() and not eob_file.exists() and bundle_files:
        return _ingest_bundle_files(resolved_dir, bundle_files)

    counts = {"patients": 0, "coverages": 0, "claims": 0, "claim_items": 0, "errors": 0}
    patient_id: str | None = None

    with get_conn() as conn:
        if patient_file.exists():
            raw_patient = _load_json(patient_file)
            try:
                with conn.cursor() as cur:
                    parsed = parse_patient(raw_patient)
                    patient_id = upsert_patient(cur, parsed)
                conn.commit()
                counts["patients"] += 1
            except Exception as exc:
                conn.rollback()
                counts["errors"] += 1
                with conn.cursor() as err_cur:
                    _log_error(err_cur, patient_file.name, raw_patient.get("id"), exc, raw_patient)
                conn.commit()

        if eob_file.exists() and patient_id:
            raw_bundle = _load_json(eob_file)
            for entry in raw_bundle.get("entry") or []:
                resource = (entry or {}).get("resource") or {}
                res_id = resource.get("id")
                try:
                    with conn.cursor() as cur:
                        claim, items = parse_eob_claim(resource)
                        counts["claim_items"] += _upsert_eob_claim(cur, patient_id, claim, items)
                    conn.commit()
                    counts["claims"] += 1
                except Exception as exc:
                    conn.rollback()
                    counts["errors"] += 1
                    with conn.cursor() as err_cur:
                        _log_error(err_cur, eob_file.name, res_id, exc, resource)
                    conn.commit()

    counts["coverages"] = _ingest_coverage_bundle(resolved_dir, patient_id)
    return counts


if __name__ == "__main__":
    print(ingest_cms_directory(None))