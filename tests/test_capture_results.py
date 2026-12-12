import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import call, patch

from adaptive_event_vo.provenance import sha256_file
from scripts import capture_extension_results as capture


class CaptureResultsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.protocol = self.root / "protocol.json"
        self.protocol.write_text("{}")
        self.results = self.root / "selected"
        self.budget, self.baseline = self.root / "new_runs", self.root / "old_runs"
        self.audit, self.baseline_audit = self.root / "new_audit", self.root / "old_audit"
        for benchmark, audit in ((self.budget, self.audit), (self.baseline, self.baseline_audit)):
            windows = benchmark / "clip" / "fixed_25ms" / "windows.csv"
            windows.parent.mkdir(parents=True)
            windows.write_text("start_s,end_s,pose_valid\n0,0.025,False\n")
            run = {"clip_id": "clip", "method": "fixed_25ms", "environment": {"implementation_sha256": "fixture"},
                   "dataset": {"sequence": "fixture"}, "total_processing_ms_median": 1}
            report = {"protocol_sha256": sha256_file(self.protocol), "runs": [run]}
            report_path = benchmark / "benchmark.json"
            report_path.write_text(json.dumps(report))
            (benchmark / "comparison.csv").write_text("fixture\n")
            diagnostic = {"clip_id": "clip", "method": "fixed_25ms", "source_windows_sha256": sha256_file(windows),
                          "primary_time_coverage": 0, "online_pose_availability_fraction": 0,
                          "longest_no_pose_interval_s": .025, "forecast_processing_mae_ms": None,
                          "measured_compute_budget_overrun_fraction": None}
            audit.mkdir()
            (audit / "audit.json").write_text(json.dumps({
                "source_report_sha256": sha256_file(report_path), "valid_accounting": True,
                "analysis_environment": {"implementation_sha256": "fixture"}, "runs": [diagnostic]}))
            (audit / "failures.csv").write_text("fixture\n")
        self.argv = ["--benchmark-dir", str(self.budget), "--audit-dir", str(self.audit),
                     "--baseline-benchmark-dir", str(self.baseline), "--baseline-audit-dir", str(self.baseline_audit),
                     "--protocol", str(self.protocol), "--results-dir", str(self.results)]
        for name, value in (("environment", {"implementation_sha256": "fixture"}),
                            ("load_protocol", {"test": [{"id": "clip"}], "methods": ["fixed_25ms"]})):
            mock = patch.object(capture, name, return_value=value)
            mock.start(); self.addCleanup(mock.stop)
        for name in ("plot_availability", "plot_budget_comparison"):
            mock = patch.object(capture, name)
            setattr(self, name, mock.start()); self.addCleanup(mock.stop)

    def test_custom_baseline_directory_is_used_for_its_figure(self):
        capture.main(self.argv)
        figures = self.results / "figures"
        self.assertEqual(self.plot_availability.call_args_list, [
            call(self.budget, figures / "budget_availability.png"),
            call(self.baseline, figures / "baseline_availability.png")])
        self.assertTrue((self.results / "tables/budget_benchmark.json").is_file())
        self.assertTrue((self.audit / "scorecard.csv").is_file())

    def test_wrong_baseline_report_is_rejected_before_writing(self):
        (self.baseline / "benchmark.json").write_text('{"runs": []}')
        with self.assertRaisesRegex(ValueError, "selected benchmark"):
            capture.main(self.argv)
        self.assertFalse(self.results.exists())
        self.plot_availability.assert_not_called()

    def test_modified_window_traces_are_rejected_for_either_study(self):
        for benchmark in (self.budget, self.baseline):
            with self.subTest(benchmark=benchmark.name):
                windows = benchmark / "clip/fixed_25ms/windows.csv"
                original = windows.read_text()
                windows.write_text(original.replace("False", "True"))
                with self.assertRaisesRegex(ValueError, "window trace changed"):
                    capture.main(self.argv)
                self.assertFalse(self.results.exists())
                self.plot_availability.assert_not_called()
                windows.write_text(original)

    def test_incomplete_audit_is_rejected_before_writing(self):
        path = self.baseline_audit / "audit.json"
        audit = json.loads(path.read_text()); audit["runs"] = []
        path.write_text(json.dumps(audit))
        with self.assertRaisesRegex(ValueError, "every benchmark run"):
            capture.main(self.argv)
        self.assertFalse(self.results.exists())
        self.plot_availability.assert_not_called()
