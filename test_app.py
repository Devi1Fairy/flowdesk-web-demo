import csv
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app import create_app
from flow_data import HEADER, HOUR_US, MIB, import_sample_csv


class FlowDeskTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "test.sqlite"
        self.client = create_app(self.db, seed=False).test_client()

    def upload(self, content):
        return self.client.post("/api/imports", data={
            "file": (io.BytesIO(content.encode()), "test.csv"),
        })

    def test_original_analyzer_export_format(self):
        # Expected CSV row from netflow-analyzer/tests/unit/test_flow_export.c.
        row = "6,established,10.0.0.1,12345,10.0.0.2,443,3,180,200,2,120,140,100,123456,105,654321"
        response = self.upload(",".join(HEADER) + "\n" + row + "\n")
        self.assertEqual(response.status_code, 201)
        flow = self.client.get("/api/flows?protocol=TCP").json["items"][0]
        self.assertEqual((flow["a_bytes"], flow["b_bytes"]), (200, 140))
        self.assertEqual(flow["last_us"], 105_654_321)

    def test_repeat_upload(self):
        first = self.upload(import_sample_csv())
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.json, {"inserted": 3, "duplicates": 0})
        self.assertEqual(self.upload(import_sample_csv()).json, {"inserted": 0, "duplicates": 3})
        self.assertEqual(self.client.get("/api/flows").json["total"], 3)
        self.assertEqual(len(self.client.get("/api/alerts").json["items"]), 1)

    def test_invalid_row_leaves_no_records(self):
        rows = list(csv.reader(io.StringIO(import_sample_csv())))
        rows[2][3] = "65536"
        output = io.StringIO()
        csv.writer(output).writerows(rows)
        response = self.upload(output.getvalue())
        self.assertEqual(response.status_code, 400)
        self.assertIn("第 3 行", response.json["error"])
        self.assertEqual(self.client.get("/api/flows").json["total"], 0)
        self.assertEqual(self.client.get("/api/imports").json["items"], [])

    def test_overview_uses_wire_bytes(self):
        self.upload(import_sample_csv())
        data = self.client.get("/api/overview?hours=6").json
        totals = data["metrics"]
        self.assertEqual(totals, {
            "flows": 3, "bytes": 12 * MIB + 700_000 + 4800, "endpoints_a": 3, "pending": 1,
        })
        series = data["series"]
        self.assertEqual(len(series), 6)
        self.assertEqual(series[-1]["hour_us"] - series[-2]["hour_us"], HOUR_US)
        self.assertEqual(series[-1]["bytes"], totals["bytes"])
        self.assertEqual(sum(row["bytes"] for row in data["protocols"]), totals["bytes"])

    def test_ip_and_protocol_filter(self):
        self.upload(import_sample_csv())
        page = self.client.get("/api/flows?protocol=TCP&q=192.0.2.51").json
        self.assertEqual(page["total"], 1)
        self.assertEqual(page["items"][0]["protocol"], "TCP")
        self.assertEqual(self.client.get("/api/flows?protocol=UDP&q=192.0.2.51").json["total"], 0)

    def test_pagination(self):
        seeded = create_app(self.db).test_client()
        first = seeded.get("/api/flows?page=1").json
        second = seeded.get("/api/flows?page=2").json
        self.assertEqual(second["page"], 2)
        self.assertGreater(first["pages"], 2)
        self.assertTrue(set(row["id"] for row in first["items"]).isdisjoint(row["id"] for row in second["items"]))

    def test_acknowledgement_persists(self):
        self.upload(import_sample_csv())
        row = self.client.get("/api/alerts").json["items"][0]
        path = "/api/alerts/" + str(row["id"])
        payload = {"status": "acknowledged", "note": "计划内传输"}
        self.assertEqual(self.client.patch(path, json=payload).status_code, 200)
        self.assertEqual(self.client.patch(path, json=payload).status_code, 409)
        restarted = create_app(self.db, seed=False).test_client()
        self.assertEqual(restarted.get("/api/alerts?status=pending").json["items"], [])
        saved = restarted.get("/api/alerts?status=acknowledged").json["items"][0]
        self.assertEqual(saved["note"], payload["note"])
        self.assertTrue(saved["acknowledged_at"])
        self.assertEqual(restarted.get("/api/overview").json["metrics"]["pending"], 0)

    def test_invalid_state_and_missing_alert_return_errors(self):
        self.assertEqual(self.client.patch("/api/alerts/50", json={"status": "pending"}).status_code, 400)
        self.assertEqual(self.client.patch("/api/alerts/50", json={"status": "acknowledged"}).status_code, 404)
