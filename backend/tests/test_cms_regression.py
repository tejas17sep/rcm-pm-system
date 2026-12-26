from pathlib import Path

def test_audit_no_hardcoded_schema_or_sample_guard():
    audit_src = Path("app/api/audit.py").read_text(encoding="utf-8")
    assert "rcm_pm." not in audit_src
    assert "SAMPLE_DIR" not in audit_src

def test_ingest_has_bundle_loader():
    ingest_src = Path("app/services/ingest_cms.py").read_text(encoding="utf-8")
    assert "def _ingest_bundle_files" in ingest_src
    assert "bundle_*.json" in ingest_src
