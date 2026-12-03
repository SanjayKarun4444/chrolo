"""Compare minimizers on synthetic traces with and without irrelevant dependency fan-out."""

from __future__ import annotations

import json
from statistics import median

from chrolo.benchmark import _measure
from chrolo.core import Event


def events_for(size: int, fan_out: bool) -> list[Event]:
    return [
        Event("setup", "setup", {}),
        Event("noise-root", "log", {}),
        *[
            Event(f"noise-{index}", "log", {}, ("noise-root",) if fan_out else ())
            for index in range(size - 3)
        ],
        Event("trigger", "trigger", {}, ("setup",)),
    ]


def failure_signature(events: list[Event]) -> tuple[str, ...]:
    return tuple(event.kind for event in events if event.kind != "log")


def main() -> None:
    rows = []
    for size in (32, 128, 512, 2048):
        for fan_out in (False, True):
            events = events_for(size, fan_out)
            runs = [
                _measure(events, failure_signature, lambda signature: signature == ("setup", "trigger"),
                         repeat=10)
                for _ in range(9)
            ]
            row = {**runs[0], "noise_has_shared_dependency": fan_out}
            for field in ("minimize_elapsed_ms", "ddmin_elapsed_ms"):
                row[field] = median(run[field] for run in runs)
            rows.append(row)
    print(json.dumps({"synthetic_only": True, "minimization_trials_per_case": 9, "cases": rows}, indent=2))


if __name__ == "__main__":
    main()
