import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.services import ingest_cms


def _sample_bundle(patient_id: str = "synth-patient-0001") -> dict:
    return {
        "resourceType": "Bundle",
        "type": "collection",
        "entry": [
            {
                "resource": {
                    "resourceType": "Patient",
                    "id": patient_id,
                    "gender": "female",
                    "birthDate": "1955-04-12",
                }
            }
        ],
    }


def test_ingest_bundle_files_idempotent_and_logs_malformed(tmp_path: Path):
    good_bundle = tmp_path / "bundle_0001.json"
    bad_bundle = tmp_path / "bundle_0002.json"
    good_bundle.write_text(json.dumps(_sample_bundle()), encoding="utf-8")
    bad_bundle.write_text("{not-valid-json", encoding="utf-8")

    bundle_files = sorted(tmp_path.glob("bundle_*.json"))
    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_cur = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur

    with (
        patch.object(ingest_cms, "get_conn", return_value=mock_conn),
        patch.object(ingest_cms, "upsert_patient", return_value="pat-uuid-1") as mock_upsert,
        patch.object(ingest_cms, "_log_error") as mock_log_error,
    ):
        first = ingest_cms._ingest_bundle_files(tmp_path, bundle_files)
        second = ingest_cms._ingest_bundle_files(tmp_path, bundle_files)

    assert first["patients"] == 1
    assert second["patients"] == 1
    assert mock_upsert.call_count == 2
    assert mock_log_error.call_count == 2
