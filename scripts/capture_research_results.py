"""Select measured research artifacts, rejecting stale or mixed implementations."""

import argparse
import json
from pathlib import Path
import shutil

from adaptive_event_vo.evaluation.benchmark import load_protocol
from adaptive_event_vo.provenance import environment, sha256_file


def compact(source: Path, protocol_path: Path, split: str) -> dict:
    report = json.loads((source / "benchmark.json").read_text())
    protocol = load_protocol(protocol_path)
    if report["split"] != split or report["protocol_sha256"] != sha256_file(protocol_path):
        raise ValueError("result protocol/split differs from the selected protocol")
    expected = {(c["id"], method) for c in protocol[split] for method in protocol["methods"]}
    if {(r["clip_id"], r["method"]) for r in report["runs"]} != expected or len(report["runs"]) != len(expected):
        raise ValueError("comparison is incomplete or has duplicate runs")
    fingerprint = environment()["implementation_sha256"]
    provenance, runs = {}, []
    for run in report["runs"]:
        if run["environment"]["implementation_sha256"] != fingerprint or run["protocol_sha256"] != report["protocol_sha256"]:
            raise ValueError("stale or mixed implementation fingerprints; rerun the experiment")
        previous = provenance.setdefault(run["clip_id"], run["dataset"])
        if previous != run["dataset"]:
            raise ValueError("policies used different source manifests")
        if run["events_dropped"] != 0:
            raise ValueError("unexpected dropped events")
        runs.append({k: v for k, v in run.items() if k not in ("protocol", "environment", "dataset", "protocol_sha256")})
    for clip in protocol[split]:
        if len({r["processed_events_per_repetition"] for r in runs if r["clip_id"] == clip["id"]}) != 1:
            raise ValueError("event workload differs between methods")
    return {"schema_version": 1, "split": split, "protocol_sha256": report["protocol_sha256"], "protocol": protocol,
            "environment": report["runs"][0]["environment"], "input_provenance": provenance, "runs": runs,
            "conclusion": "Exploratory study with fragmented tracking; no established adaptive whole-clip accuracy/computation improvement",
            "energy_measured": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", type=Path, default=Path("configs/research_protocol.json"))
    parser.add_argument("--test-dir", type=Path, default=Path("outputs/research_test"))
    parser.add_argument("--development-dir", type=Path, default=Path("outputs/development"))
    parser.add_argument("--validation-dir", type=Path, default=Path("outputs/research_validation"))
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    parser.add_argument("--update-readme", action="store_true", help="replace the measured-table marker in the repository README")
    args = parser.parse_args()
    test = compact(args.test_dir, args.protocol, "test")
    development = compact(args.development_dir, args.protocol, "development")
    validation = json.loads((args.validation_dir / "validation.json").read_text())
    if not validation["passed"] or validation["environment"]["implementation_sha256"] != environment()["implementation_sha256"]:
        raise ValueError("validation is stale or failed")
    tables, figures = args.results_dir / "tables", args.results_dir / "figures"
    tables.mkdir(parents=True, exist_ok=True); figures.mkdir(parents=True, exist_ok=True)
    for name, report in (("research_benchmark.json", test), ("controller_study.json", development), ("research_validation.json", validation)):
        (tables / name).write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    for src, dst in ((args.test_dir / "comparison.csv", tables / "research_comparison.csv"),
                     (args.development_dir / "comparison.csv", tables / "controller_comparison.csv"),
                     (args.test_dir / "accuracy_compute.png", figures / "accuracy_compute.png"),
                     (args.test_dir / "trajectories.png", figures / "research_trajectories.png"),
                     (args.development_dir / "window_policies.png", figures / "controller_study.png")):
        shutil.copyfile(src, dst)
    if args.update_readme:
        from adaptive_event_vo.visualization.research import LABELS
        readme_path = Path("README.md")
        readme = readme_path.read_text()
        start, end = "<!-- RESEARCH_RESULTS_START -->", "<!-- RESEARCH_RESULTS_END -->"
        if readme.count(start) != 1 or readme.count(end) != 1:
            raise ValueError("README needs exactly one measured-table marker pair")
        table = ["| Test sequence | Policy | Fragment ATE (m) | RPE m / deg | Primary coverage | Median compute (ms) | Events | Windows |",
                 "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        number = lambda x: "—" if x is None else f"{x:.3f}"
        for run in test["runs"]:
            if run["method"] in ("density_only", "motion_only"):
                continue
            metric = run["evaluation"]
            sequence = test["input_provenance"][run["clip_id"]]["sequence"]
            table.append(f"| {sequence} | {LABELS[run['method']]} | {number(metric.get('ate_rmse_m'))} | {number(metric.get('rpe_translation_rmse_m'))} / {number(metric.get('rpe_rotation_rmse_deg'))} | {metric['primary_time_coverage']:.1%} | {run['total_processing_ms_median']:.1f} | {run['processed_events_per_repetition']:,} | {run['representations']} |")
        before = readme.split(start)[0]
        after = readme.split(end)[1]
        readme_path.write_text(before + start + "\n\n" + "\n".join(table) + "\n\n" + end + after)
    print("Captured complete, equal-workload comparisons with matching code/protocol fingerprints.")


if __name__ == "__main__":
    main()
