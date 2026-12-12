"""Select the follow-up experiment and audit without replacing the first study."""

import argparse
import csv
import json
from pathlib import Path
import shutil

from adaptive_event_vo.evaluation.benchmark import load_protocol
from adaptive_event_vo.provenance import environment, sha256_file
from adaptive_event_vo.visualization.diagnostics import plot_availability, plot_budget_comparison


def validate_audit_sources(audit, directory):
    report_path = directory / "benchmark.json"
    if audit["source_report_sha256"] != sha256_file(report_path):
        raise ValueError(f"audit does not validate the selected benchmark: {directory}")
    report = json.loads(report_path.read_text())
    expected = {(r["clip_id"], r["method"]) for r in report["runs"]}
    actual = {(r["clip_id"], r["method"]) for r in audit["runs"]}
    if actual != expected or len(audit["runs"]) != len(report["runs"]):
        raise ValueError(f"audit does not cover every benchmark run: {directory}")
    for run in audit["runs"]:
        windows = directory / run["clip_id"] / run["method"] / "windows.csv"
        if sha256_file(windows) != run["source_windows_sha256"]:
            raise ValueError(f"window trace changed after auditing: {windows}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark-dir", type=Path, default=Path("outputs/budget_study"))
    parser.add_argument("--audit-dir", type=Path, default=Path("outputs/budget_audit"))
    parser.add_argument("--baseline-audit-dir", type=Path, default=Path("outputs/baseline_audit"))
    parser.add_argument("--baseline-benchmark-dir", type=Path, default=Path("outputs/research_test"))
    parser.add_argument("--protocol", type=Path, default=Path("configs/budget_protocol.json"))
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    args = parser.parse_args(argv)
    report = json.loads((args.benchmark_dir / "benchmark.json").read_text())
    audit = json.loads((args.audit_dir / "audit.json").read_text())
    baseline = json.loads((args.baseline_audit_dir / "audit.json").read_text())
    protocol = load_protocol(args.protocol)
    expected = {(c["id"], m) for c in protocol["test"] for m in protocol["methods"]}
    if report["protocol_sha256"] != sha256_file(args.protocol) or {(r["clip_id"], r["method"]) for r in report["runs"]} != expected or len(report["runs"]) != len(expected):
        raise ValueError("follow-up comparison does not match its frozen protocol")
    fingerprint = environment()["implementation_sha256"]
    for item, directory in ((audit, args.benchmark_dir), (baseline, args.baseline_benchmark_dir)):
        if not item["valid_accounting"] or item["analysis_environment"]["implementation_sha256"] != fingerprint:
            raise ValueError("audit is invalid or stale")
        validate_audit_sources(item, directory)
    inputs, runs = {}, []
    for run in report["runs"]:
        if run["environment"]["implementation_sha256"] != fingerprint:
            raise ValueError("study contains a different implementation")
        if inputs.setdefault(run["clip_id"], run["dataset"]) != run["dataset"]:
            raise ValueError("source manifests differ between policies")
        runs.append({k: v for k, v in run.items() if k not in ("protocol", "environment", "dataset", "protocol_sha256")})
    compact = {"schema_version": 1, "split": "new temporal holdouts in previously used sequences", "protocol": protocol,
               "protocol_sha256": report["protocol_sha256"], "environment": report["runs"][0]["environment"],
               "input_provenance": inputs, "runs": runs, "groundtruth_used_for_scoring": True, "energy_measured": False}
    tables, figures = args.results_dir / "tables", args.results_dir / "figures"
    tables.mkdir(parents=True, exist_ok=True); figures.mkdir(parents=True, exist_ok=True)
    for name, item in (("budget_benchmark.json", compact), ("budget_audit.json", audit), ("baseline_audit.json", baseline)):
        (tables / name).write_text(json.dumps(item, indent=2, allow_nan=False) + "\n")
    for source, destination in ((args.benchmark_dir / "comparison.csv", tables / "budget_comparison.csv"),
                                (args.audit_dir / "failures.csv", tables / "budget_failures.csv"),
                                (args.baseline_audit_dir / "failures.csv", tables / "baseline_failures.csv")):
        shutil.copyfile(source, destination)
    plot_availability(args.benchmark_dir, figures / "budget_availability.png")
    plot_availability(args.baseline_benchmark_dir, figures / "baseline_availability.png")
    plot_budget_comparison(report, audit, figures / "budget_comparison.png")
    rows = []
    for run in runs:
        d = next(r for r in audit["runs"] if r["clip_id"] == run["clip_id"] and r["method"] == run["method"])
        rows.append({"sequence": inputs[run["clip_id"]]["sequence"], "method": run["method"],
                     "compute_s": run["total_processing_ms_median"] / 1000, "primary_coverage": d["primary_time_coverage"],
                     "output_availability": d["online_pose_availability_fraction"], "longest_gap_s": d["longest_no_pose_interval_s"],
                     "forecast_mae_ms": d["forecast_processing_mae_ms"], "budget_overrun_fraction": d["measured_compute_budget_overrun_fraction"]})
    with (args.audit_dir / "scorecard.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    print("Captured the follow-up study, original-study audit and availability figures.")


if __name__ == "__main__":
    main()
