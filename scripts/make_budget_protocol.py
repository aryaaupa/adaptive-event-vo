"""Freeze a development-calibrated policy before running new time intervals."""

import argparse
import copy
import json
from pathlib import Path

from adaptive_event_vo.evaluation.benchmark import load_protocol
from adaptive_event_vo.provenance import sha256_file


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=Path("configs/research_protocol.json"))
    parser.add_argument("--fit", type=Path, default=Path("results/tables/cost_model_fit.json"))
    parser.add_argument("--output", type=Path, default=Path("configs/budget_protocol.json"))
    args = parser.parse_args()
    if args.output.resolve() == args.base.resolve():
        raise ValueError("keep the original protocol unchanged")
    original = load_protocol(args.base)
    fit = json.loads(args.fit.read_text())
    if fit["uses_ground_truth"] or fit["uses_test_traces"] or fit["source_protocol_sha256"] != sha256_file(args.base):
        raise ValueError("cost calibration must use the original development protocol")
    protocol = copy.deepcopy(original)
    protocol["protocol_version"] = 2
    protocol["description"] = "Prospective 15–19 s time intervals in previously used sequences; development-only cost calibration"
    protocol["methods"] = ["fixed_10ms", "fixed_25ms", "fixed_50ms", "fixed_count", "adaptive", "budgeted_cadence", "budgeted"]
    for clip in protocol["test"]:
        clip.update(id=clip["sequence"] + "_future", start_s=15, duration_s=4)
    protocol["budget"] = {"maximum_representation_hz": 40., "target_compute_fraction": .5, "model": fit["model"],
                          "fit_report_sha256": sha256_file(args.fit), "development_report_sha256": fit["source_report_sha256"]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(protocol, indent=2, allow_nan=False) + "\n")
    load_protocol(args.output)
    print(f"Frozen {args.output}: {sha256_file(args.output)}")


if __name__ == "__main__":
    main()
