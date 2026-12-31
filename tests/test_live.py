from itertools import islice

from app.schemas import LIMITS
from live import live_samples
from scripts.simulate import SENSORS


def test_one_breach_every_35_seconds_rotating_all_sensors():
    breaches = []
    for tick, event in enumerate(islice(live_samples(), 210), start=1):
        metric = event["metric"]
        _, low, high = LIMITS[metric]
        if not low <= event["value"] <= high:
            breaches.append((tick, metric))
    assert [tick for tick, _ in breaches] == [35, 70, 105, 140, 175, 210]
    assert {metric for _, metric in breaches[:5]} == {sensor[0] for sensor in SENSORS}
    assert breaches[0][1] == breaches[5][1]
