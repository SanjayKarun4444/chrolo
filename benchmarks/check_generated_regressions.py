"""Benchmark the generic CLI's generated test against broken and fixed runners."""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import runpy
import tempfile
from unittest.mock import patch

from chrolo import cli


def check_case(case: dict, work: Path) -> dict:
    scenario = work / "input.json"
    reduced = work / "reduced.json"
    generated = work / "test_regression.py"
    scenario.write_text(json.dumps(case), encoding="utf-8")
    option = "--run" if "runner" in case else "--trajectory-step"
    target = case.get("runner") if option == "--run" else case["step"]
    fixed = case.get("fixed_runner") if option == "--run" else case.get("fixed_step")
    argv = [
        "chrolo", "minimize", str(scenario), option, target, "--oracle", case["oracle"],
        "--output", str(reduced), "--test", str(generated),
    ]
    result = {"id": case["id"], "generated": False, "expected_failure": False,
              "fixed_control": None}
    stage = "generation"
    try:
        # Each case gets a fresh directory so stale outputs cannot count as success.
        with patch("sys.argv", argv), redirect_stdout(io.StringIO()):
            cli.main()
        result["generated"] = generated.is_file() and reduced.is_file()
        stage = "broken_replay"
        test = runpy.run_path(str(generated))["test_original_failure_does_not_recur"]
        try:
            test()
        except AssertionError as exc:
            if str(exc) != "Original failure recurred":
                raise
            result["expected_failure"] = True
        if fixed is not None and result["expected_failure"]:
            stage = "fixed_control"
            # Override only the test's runner binding. The fixed runner can still
            # call the original implementation internally.
            if "fixed_initial_state" in case:
                fixture = json.loads(reduced.read_text(encoding="utf-8"))
                fixture["initial_state"] = case["fixed_initial_state"]
                reduced.write_text(json.dumps(fixture), encoding="utf-8")
            fixed_runner = cli.resolve(fixed)
            def resolve_for_control(name: str):
                return fixed_runner if name == target else cli.resolve(name)

            with patch.dict(test.__globals__, {"resolve": resolve_for_control}):
                test()
            result["fixed_control"] = True
    except (Exception, SystemExit) as exc:
        result["error"] = {"stage": stage, "type": type(exc).__name__}
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    cases = dataset["cases"]
    if dataset["format"] != "chrolo.benchmark.dataset.v1" or not cases:
        parser.error("Expected a nonempty Chrolo benchmark dataset")
    if args.output.resolve() == args.dataset.resolve():
        parser.error("Output must differ from the input dataset")
    results = []
    for case in cases:
        with tempfile.TemporaryDirectory() as folder:
            results.append(check_case(case, Path(folder)))
    summary = {
        "cases": len(cases),
        "generated": sum(row["generated"] for row in results),
        "expected_failure": sum(row["expected_failure"] for row in results),
        "fixed_control_eligible": sum("fixed_step" in case or "fixed_runner" in case for case in cases),
        "fixed_control_passed": sum(row["fixed_control"] is True for row in results),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"summary": summary, "cases": results}, indent=2) + "\n",
                           encoding="utf-8")
    if (summary["expected_failure"] != len(cases)
            or summary["fixed_control_passed"] != summary["fixed_control_eligible"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
