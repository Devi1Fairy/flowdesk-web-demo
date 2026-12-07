"""Parse CSV produced by netflow-analyzer and generate reproducible demo data."""
import csv
import hashlib
import io
import ipaddress
import json
import random
from datetime import datetime, timezone

HEADER = (
    "protocol", "tcp_state", "endpoint_a_ip", "endpoint_a_port",
    "endpoint_b_ip", "endpoint_b_port", "a_to_b_packets",
    "a_to_b_captured_bytes", "a_to_b_wire_bytes", "b_to_a_packets",
    "b_to_a_captured_bytes", "b_to_a_wire_bytes", "first_seen_seconds",
    "first_seen_microseconds", "last_seen_seconds", "last_seen_microseconds",
)
PROTOCOL_NUMBERS = {"6": "TCP", "17": "UDP", "1": "ICMP"}
PROTOCOLS = tuple(PROTOCOL_NUMBERS.values())
NUMBER_BY_PROTOCOL = {name: number for number, name in PROTOCOL_NUMBERS.items()}
MIB = 1024 * 1024
HOUR_US = 3_600_000_000
ANCHOR = int(datetime(2026, 12, 7, 4, tzinfo=timezone.utc).timestamp())


def bounded_number(value, field, limit):
    if not value.isascii() or not value.isdecimal() or len(value) > 16:
        raise ValueError(f"{field} 必须是非负整数")
    number = int(value)
    if number > limit:
        raise ValueError(f"{field} 超出允许范围")
    return number


def parse_row(row):
    raw_protocol = row["protocol"].strip().upper()
    protocol = PROTOCOL_NUMBERS.get(raw_protocol, raw_protocol)
    if protocol not in PROTOCOLS:
        raise ValueError("协议必须为 TCP/6、UDP/17 或 ICMP/1")
    state = row["tcp_state"].strip()
    if not state or len(state) > 32:
        raise ValueError("tcp_state 长度无效")
    addresses = tuple(str(ipaddress.IPv4Address(row[f"endpoint_{end}_ip"].strip())) for end in ("a", "b"))
    ports = tuple(bounded_number(row[f"endpoint_{end}_port"], f"端点 {end.upper()} 端口", 65_535) for end in ("a", "b"))
    directions = []
    for prefix in ("a_to_b", "b_to_a"):
        packets = bounded_number(row[f"{prefix}_packets"], f"{prefix} 包数", 1_000_000_000)
        captured = bounded_number(row[f"{prefix}_captured_bytes"], f"{prefix} 捕获字节数", 10**12)
        wire = bounded_number(row[f"{prefix}_wire_bytes"], f"{prefix} 线上字节数", 10**12)
        if captured > wire:
            raise ValueError(f"{prefix} 捕获字节数不能超过线上字节数")
        directions.extend((packets, wire))
    times = []
    for prefix in ("first_seen", "last_seen"):
        seconds = bounded_number(row[f"{prefix}_seconds"], f"{prefix} 秒", 4_102_444_799)
        microseconds = bounded_number(row[f"{prefix}_microseconds"], f"{prefix} 微秒", 999_999)
        times.append(seconds * 1_000_000 + microseconds)
    if times[0] > times[1]:
        raise ValueError("开始时间不能晚于结束时间")
    values = (protocol, state, addresses[0], ports[0], addresses[1], ports[1], *directions, *times)
    fingerprint = hashlib.sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()
    return (fingerprint, *values)


def parse_csv(data):
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    if reader.fieldnames is None or not set(HEADER).issubset(reader.fieldnames):
        raise ValueError("CSV 表头与 netflow-analyzer 的流记录格式不匹配")
    if len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError("CSV 表头包含重复字段")
    parsed = []
    for row in reader:
        if len(parsed) >= 20_000:
            raise ValueError("单次最多导入 20,000 条流记录")
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"第 {reader.line_num} 行字段数量与表头不一致")
        try:
            parsed.append(parse_row(row))
        except ValueError as exc:
            raise ValueError(f"第 {reader.line_num} 行：{exc}") from exc
    if not parsed:
        raise ValueError("CSV 没有流记录")
    return parsed


def synthetic_row(protocol, index, end, byte_count, duration, a_host=None):
    sent = byte_count * 67 // 100
    received = byte_count - sent
    dport = {"TCP": 443, "UDP": 53, "ICMP": 0}[protocol]
    sport = 0 if protocol == "ICMP" else 49_152 + index
    a_host = a_host if a_host is not None else index % 200 + 1
    return (
        NUMBER_BY_PROTOCOL[protocol], "closed" if protocol == "TCP" else "not-applicable",
        f"192.0.2.{a_host}", sport, f"198.51.100.{index % 40 + 10}", dport,
        max(1, sent // 900), sent, sent, max(1, received // 900), received, received,
        end - duration, index % 1_000_000, end, index % 1_000_000,
    )


def to_csv(rows):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(HEADER)
    writer.writerows(rows)
    return output.getvalue()


def seed_csv():
    rng = random.Random(407)
    rows = []
    counts = [4, 3, 5, 6, 4, 6, 9, 5, 8, 11, 8, 7, 4, 7, 10, 8, 12, 9, 7, 12, 6, 8, 6, 5]
    spikes = {62: 6 * MIB, 127: 11 * MIB, 161: 7 * MIB, 168: 13 * MIB}
    for hour, count in enumerate(counts):
        for _ in range(count):
            idx = len(rows)
            protocol = rng.choices(PROTOCOLS, weights=(7, 3, 1))[0]
            if idx >= 150:
                protocol = PROTOCOLS[idx % len(PROTOCOLS)]
            if idx in spikes:
                protocol = "TCP"
            raw_bytes = spikes.get(idx, rng.randint(13_000, 2_300_000 if protocol == "TCP" else 620_000))
            end = ANCHOR - (23 - hour) * 3600 + rng.randrange(1500)
            host = 10 + (idx * 7 + idx // 12) % 27
            rows.append(synthetic_row(protocol, idx, end, raw_bytes, rng.randint(1, 18), host))
    return to_csv(rows)


def import_sample_csv():
    rows = [
        synthetic_row("TCP", 250, ANCHOR + 2520, 12 * MIB, 17),
        synthetic_row("UDP", 251, ANCHOR + 2590, 700_000, 2),
        synthetic_row("ICMP", 252, ANCHOR + 2650, 4800, 1),
    ]
    return to_csv(rows)
