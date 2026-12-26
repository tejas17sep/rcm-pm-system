import unittest
from fastapi.testclient import TestClient
from app.main import app
from app.api.audit import _normalize_coverage_part


class AuditApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_health_and_routes(self):
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        paths = {r.path for r in app.routes if hasattr(r, "path")}
        for expected in [
            "/audit/summary",
            "/audit/coverages",
            "/audit/patients/{patient_id}/claims",
            "/audit/ingest/cms",
        ]:
            self.assertIn(expected, paths)

    def test_coverage_part_normalization(self):
        self.assertEqual(_normalize_coverage_part("part-a--20140000010000", "SUBSIDIZ"), "Part A")
        self.assertEqual(_normalize_coverage_part("part-b--20140000010000", "SUBSIDIZ"), "Part B")
        self.assertEqual(_normalize_coverage_part("part-c--20140000010000", "SUBSIDIZ"), "Part C")
        self.assertEqual(_normalize_coverage_part("part-d--20140000010000", "SUBSIDIZ"), "Part D")
        self.assertEqual(_normalize_coverage_part("other--1", "MEDICAL"), "MEDICAL")


if __name__ == "__main__":
    unittest.main()
