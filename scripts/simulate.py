import argparse
from datetime import UTC, datetime, timedelta
from math import sin
from random import Random
from time import sleep
from uuid import uuid4

import requests

SENSORS = [
    ("temperature", "°C", "TT-101", "Digester-01", 36, 3),
    ("pressure", "bar", "PT-202", "Compressor-02", 2, 0.65),
    ("gas_flow", "m³/h", "FT-301", "Gas-Holder-01", 154, 31),
    ("ph", "pH", "PH-102", "Digester-01", 7.2, 0.45),
    ("voltage", "V", "VT-401", "Generator-01", 231, 12),
]


def samples(count, interval=0, *, spikes=True, rotate_every=None):
    rng = Random(43)
    end = datetime.now(UTC)
    for i in range(count):
        offset = i // rotate_every if rotate_every else 0
        k = (i + offset) % len(SENSORS)
        metric, unit, sensor, equipment, base, width = SENSORS[k]
        t = i // 5
        factor = (
            0.65 * sin(t * 0.19 + k)
            + 0.29 * sin(t * 0.53 + k)
            + rng.uniform(-0.18, 0.18)
        )
        if spikes and i % 53 == 0:
            factor = 1.75 if i % 2 else -1.9
        stamp = (
            datetime.now(UTC)
            if interval
            else end - timedelta(minutes=(count - 1 - i) * 3)
        )
        yield {
            "event_id": uuid4().hex,
            "sensor_id": sensor,
            "equipment_id": equipment,
            "metric": metric,
            "value": round(base + width * factor, 2),
            "unit": unit,
            "timestamp": stamp.isoformat(),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=960)
    parser.add_argument("--interval", type=float, default=0)
    args = parser.parse_args()
    with requests.Session() as client:
        for event in samples(args.count, args.interval):
            client.post(
                "http://127.0.0.1:5000/api/v1/readings", json=event, timeout=5
            ).raise_for_status()
            if args.interval:
                sleep(args.interval)
    print(f"Sent {args.count} readings")
