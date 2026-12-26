from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_claim_items_not_found():
    res = client.get("/audit/claims/nonexistent-claim-id/items")
    assert res.status_code == 404

def test_claim_items_existing_or_404():
    res = client.get("/audit/claims/pde--1065188274/items")
    assert res.status_code in (200, 404)
    if res.status_code == 200:
        body = res.json()
        assert body["source_record_id"] == "pde--1065188274"
        assert isinstance(body["items"], list)
