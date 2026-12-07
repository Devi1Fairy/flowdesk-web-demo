from datetime import datetime, timezone
from pathlib import Path
import csv
import math
import os
import sqlite3

from flask import Flask, g, jsonify, request, send_from_directory

from flow_data import HOUR_US, MIB, PROTOCOLS, import_sample_csv, parse_csv, seed_csv

BASE = Path(__file__).resolve().parent
SCHEMA = """
CREATE TABLE IF NOT EXISTS flows (
    id INTEGER PRIMARY KEY,
    fingerprint TEXT NOT NULL UNIQUE,
    protocol TEXT NOT NULL, tcp_state TEXT NOT NULL,
    a_ip TEXT NOT NULL, a_port INTEGER NOT NULL,
    b_ip TEXT NOT NULL, b_port INTEGER NOT NULL,
    a_packets INTEGER NOT NULL, a_bytes INTEGER NOT NULL,
    b_packets INTEGER NOT NULL, b_bytes INTEGER NOT NULL,
    first_us INTEGER NOT NULL, last_us INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS flows_recent ON flows(last_us DESC, id DESC);
CREATE INDEX IF NOT EXISTS flows_protocol ON flows(protocol, last_us DESC, id DESC);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY, flow_id INTEGER NOT NULL UNIQUE REFERENCES flows(id),
    severity TEXT NOT NULL CHECK(severity IN ('warning', 'critical')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'acknowledged')),
    acknowledged_at TEXT, note TEXT
);
CREATE INDEX IF NOT EXISTS alerts_status ON alerts(status);
CREATE TABLE IF NOT EXISTS imports (
    id INTEGER PRIMARY KEY, filename TEXT NOT NULL, imported_at TEXT NOT NULL,
    inserted INTEGER NOT NULL, duplicates INTEGER NOT NULL, source TEXT NOT NULL
);
"""
FLOW_INSERT = """
INSERT INTO flows (
    fingerprint, protocol, tcp_state, a_ip, a_port, b_ip, b_port,
    a_packets, a_bytes, b_packets, b_bytes, first_us, last_us
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(fingerprint) DO NOTHING
"""
FLOW_PUBLIC = """
id, protocol, tcp_state, a_ip, a_port, b_ip, b_port,
a_packets, a_bytes, b_packets, b_bytes, first_us, last_us
"""


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def store_capture(db, rows, filename, source="upload"):
    inserted = 0
    for row in rows:
        cursor = db.execute(FLOW_INSERT, row)
        if not cursor.rowcount:
            continue
        inserted += 1
        wire_bytes = row[8] + row[10]
        if wire_bytes >= 5 * MIB:
            severity = "critical" if wire_bytes >= 10 * MIB else "warning"
            db.execute("INSERT INTO alerts (flow_id, severity) VALUES (?, ?)", (cursor.lastrowid, severity))
    result = {"inserted": inserted, "duplicates": len(rows) - inserted}
    db.execute(
        "INSERT INTO imports (filename, imported_at, inserted, duplicates, source) VALUES (?, ?, ?, ?, ?)",
        (filename, now_utc(), inserted, result["duplicates"], source),
    )
    return result


def create_app(db_path=None, seed=True):
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
    database = Path(db_path or os.getenv("FLOWDESK_DB", BASE / "instance" / "flowdesk.sqlite"))
    database.parent.mkdir(parents=True, exist_ok=True)

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(database, timeout=5)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys=ON")
        return g.db

    @app.teardown_appcontext
    def close_db(_exc):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    with app.app_context():
        conn = db()
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        if seed:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                if not conn.execute("SELECT 1 FROM imports LIMIT 1").fetchone():
                    data = parse_csv(seed_csv().encode())
                    store_capture(conn, data, "内置演示流量", source="sample")

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify(error="上传请求不能超过 5 MiB"), 413

    @app.get("/api/health")
    def health():
        db().execute("SELECT 1 FROM flows LIMIT 1")
        return jsonify(status="ok")

    @app.get("/api/overview")
    def overview():
        hours = request.args.get("hours", default=24, type=int)
        if hours not in (6, 12, 24):
            return jsonify(error="时间范围支持 6、12 或 24 小时"), 400
        conn = db()
        conn.execute("BEGIN")  # Share one read snapshot across the KPI and both charts.
        last = conn.execute("SELECT MAX(last_us) FROM flows").fetchone()[0]
        latest_hour = (last or 0) // HOUR_US
        start_hour = latest_hour - hours + 1
        start = start_hour * HOUR_US
        totals = conn.execute("""
            SELECT COUNT(*) AS flows, COALESCE(SUM(a_bytes+b_bytes), 0) AS bytes,
                   COUNT(DISTINCT a_ip) AS endpoints_a,
                   COUNT(CASE WHEN alerts.status = 'pending' THEN 1 END) AS pending
            FROM flows LEFT JOIN alerts ON alerts.flow_id = flows.id WHERE last_us >= ?
        """, (start,)).fetchone()
        grouped = conn.execute("""
            SELECT protocol, SUM(a_bytes+b_bytes) AS bytes, COUNT(*) AS flows
            FROM flows WHERE last_us >= ? GROUP BY protocol ORDER BY bytes DESC
        """, (start,)).fetchall()
        buckets = {
            row["bucket"]: row["bytes"]
            for row in conn.execute("""
                SELECT last_us / ? AS bucket, SUM(a_bytes+b_bytes) AS bytes
                FROM flows WHERE last_us >= ? GROUP BY bucket
            """, (HOUR_US, start))
        }
        return jsonify(
            metrics=dict(totals), latest_us=last,
            series=[{"hour_us": hour * HOUR_US, "bytes": buckets.get(hour, 0)}
                    for hour in range(start_hour, latest_hour + 1)] if last is not None else [],
            protocols=[dict(row) for row in grouped],
        )

    @app.get("/api/flows")
    def flows():
        protocol = request.args.get("protocol", "")
        query = request.args.get("q", "").strip()
        page = request.args.get("page", default=1, type=int)
        if protocol not in (*PROTOCOLS, "") or len(query) > 64 or page < 1:
            return jsonify(error="流量查询参数无效"), 400
        args = []
        clauses = []
        if protocol:
            clauses.append("protocol = ?")
            args.append(protocol)
        if query:
            clauses.append("(instr(a_ip, ?) > 0 OR instr(b_ip, ?) > 0)")
            args.extend((query, query))
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        conn = db()
        conn.execute("BEGIN")
        total = conn.execute(f"SELECT COUNT(*) FROM flows{where}", args).fetchone()[0]
        page_size = 8
        pages = max(1, math.ceil(total / page_size))
        page = min(page, pages)
        rows = conn.execute(
            f"SELECT {FLOW_PUBLIC} FROM flows{where} ORDER BY last_us DESC, id DESC LIMIT ? OFFSET ?",
            [*args, page_size, (page - 1) * page_size],
        ).fetchall()
        return jsonify(items=[dict(row) for row in rows], total=total, page=page, pages=pages)

    @app.get("/api/alerts")
    def alerts():
        status = request.args.get("status", "")
        if status not in ("", "pending", "acknowledged"):
            return jsonify(error="未知告警状态"), 400
        rows = db().execute("""
            SELECT alerts.id, severity, status, note, acknowledged_at,
                   a_ip, a_port, b_ip, b_port, protocol, last_us, a_bytes+b_bytes AS bytes
            FROM alerts JOIN flows ON flows.id = alerts.flow_id
            WHERE (? = '' OR status = ?) ORDER BY last_us DESC, alerts.id DESC LIMIT 100
        """, (status, status)).fetchall()
        return jsonify(items=[dict(row) for row in rows])

    @app.patch("/api/alerts/<int:alert_id>")
    def acknowledge(alert_id):
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or payload.get("status") != "acknowledged":
            return jsonify(error="请求缺少有效目标状态"), 400
        note = payload.get("note", "")
        if not isinstance(note, str) or len(note.strip()) > 120:
            return jsonify(error="处置备注最多 120 字"), 400
        conn = db()
        with conn:
            cursor = conn.execute("""
                UPDATE alerts SET status = 'acknowledged', note = ?, acknowledged_at = ?
                WHERE id = ? AND status = 'pending'
            """, (note.strip(), now_utc(), alert_id))
            if not cursor.rowcount:
                exists = conn.execute("SELECT 1 FROM alerts WHERE id = ?", (alert_id,)).fetchone()
                return (jsonify(error="告警已被确认"), 409) if exists else (jsonify(error="告警不存在"), 404)
        return jsonify(id=alert_id, status="acknowledged")

    @app.route("/api/imports", methods=["GET", "POST"])
    def imports():
        if request.method == "GET":
            rows = db().execute("SELECT * FROM imports ORDER BY id DESC LIMIT 25").fetchall()
            return jsonify(items=[dict(row) for row in rows])
        upload = request.files.get("file")
        if not upload or not upload.filename.lower().endswith(".csv"):
            return jsonify(error="请选择 .csv 文件"), 400
        filename = upload.filename.replace("\\", "/").split("/")[-1][:120]
        try:
            parsed = parse_csv(upload.stream.read())
        except UnicodeDecodeError:
            return jsonify(error="请使用 UTF-8 编码的 CSV"), 400
        except (ValueError, csv.Error) as exc:
            return jsonify(error=str(exc)), 400
        conn = db()
        with conn:
            result = store_capture(conn, parsed, filename)
        return jsonify(result), 201

    @app.get("/api/sample.csv")
    def sample():
        return app.response_class(
            import_sample_csv(), mimetype="text/csv",
            headers={"Content-Disposition": 'attachment; filename="flowdesk-sample.csv"'},
        )

    @app.get("/")
    def frontend():
        if not (BASE / "dist" / "index.html").is_file():
            return "请先运行 npm run build。", 503
        return send_from_directory(BASE / "dist", "index.html")

    @app.get("/assets/<path:asset>")
    def asset_file(asset):
        return send_from_directory(BASE / "dist" / "assets", asset)

    return app
