"""Export the demo database as a read-only fixture for GitHub Pages."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from app import create_app


def export_preview(output):
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as temporary:
        client = create_app(Path(temporary) / "preview.sqlite").test_client()
        first = client.get("/api/flows").get_json()
        flows = list(first["items"])
        for page in range(2, first["pages"] + 1):
            flows.extend(client.get(f"/api/flows?page={page}").get_json()["items"])
        batches = client.get("/api/imports").get_json()
        for batch in batches["items"]:
            batch["imported_at"] = None  # The built-in sample has no user import timestamp.
        snapshot = {
            "flows": flows,
            "overview": {
                str(hours): client.get(f"/api/overview?hours={hours}").get_json()
                for hours in (6, 12, 24)
            },
            "alerts": client.get("/api/alerts").get_json(),
            "imports": batches,
        }
        (output / "preview.json").write_text(
            json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        (output / "sample.csv").write_bytes(client.get("/api/sample.csv").data)
        (output / ".nojekyll").write_text("", encoding="utf-8")


if __name__ == "__main__":
    export_preview(Path(__file__).resolve().parent / ".pages-data")
