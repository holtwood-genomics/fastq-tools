#!/usr/bin/env python3
"""report_generator / regression_detector / badge_generator 统一测量口径单测。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.benchmark.scripts import (
    badge_generator,
    regression_detector,
    report_generator,
    run_benchmarks,
)


def _sample_raw_google_benchmark() -> dict:
    return {
        "context": {
            "date": "2026-12-27T00:00:00Z",
            "cpu_model": "Test CPU",
            "num_cpus": 8,
            "library_build_type": "release",
        },
        "benchmarks": [
            {
                "name": "benchmarkReaderGzip/iterations:1",
                "run_type": "iteration",
                "real_time": 999999.0,  # 故意注入被 WSL2 放大的噪声值，必须被忽略
                "cpu_time": 250.0,
                "time_unit": "ms",
                "wall_seconds": 0.5,
                "read_count": 1000.0,
                "input_bytes": 1048576.0,
                "counters": {"peak_memory_bytes": 4096.0},
            },
            {
                "name": "benchmarkReaderGzip/iterations:1",
                "run_type": "iteration",
                "real_time": 888888.0,
                "cpu_time": 350.0,
                "time_unit": "ms",
                "wall_seconds": 0.7,
                "read_count": 1000.0,
                "input_bytes": 1048576.0,
                "counters": {"peak_memory_bytes": 8192.0},
            },
            {
                "name": "benchmarkReaderGzip/iterations:1_mean",
                "run_type": "aggregate",
                "real_time": 944444.0,
                "cpu_time": 300.0,
                "time_unit": "ms",
                "wall_seconds": 0.6,
            },
        ],
    }


class UnifiedBenchmarkReportingTest(unittest.TestCase):
    def test_raw_google_benchmark_matches_runner_summary_and_ignores_real_time(self):
        raw = _sample_raw_google_benchmark()
        summary = run_benchmarks.summarize(raw, "benchmark_fastq_io", repetitions=2)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_path = root / "benchmark_fastq_io.json"
            summary_path = root / "benchmark_fastq_io.summary.json"
            raw_path.write_text(json.dumps(raw), encoding="utf-8")
            summary_path.write_text(json.dumps(summary), encoding="utf-8")

            generator = report_generator.ReportGenerator(root / "out")
            from_raw = generator.load_google_benchmark_json(raw_path)
            from_summary = generator.load_result(summary_path)

            self.assertEqual(len(from_raw.results), 1)
            self.assertEqual(len(from_summary.results), 1)

            r_raw = from_raw.results[0]
            r_sum = from_summary.results[0]
            self.assertEqual(r_raw.name, "benchmarkReaderGzip/iterations:1")
            self.assertEqual(r_raw.time_source, "steady_clock")
            self.assertEqual(r_raw.iterations, 2)
            # 0.6s median wall time -> 600ms = 6e8 ns（不受 real_time=999999 污染）
            self.assertAlmostEqual(r_raw.mean_time_ns, 6e8)
            self.assertAlmostEqual(r_raw.mean_time_ns, r_sum.mean_time_ns)
            self.assertAlmostEqual(r_raw.throughput_mbps, r_sum.throughput_mbps)
            self.assertAlmostEqual(
                r_raw.throughput_reads_per_sec, r_sum.throughput_reads_per_sec
            )
            self.assertEqual(r_raw.peak_memory_bytes, 8192)
            self.assertEqual(r_raw.cv_status, r_sum.cv_status)

            md = generator.generate_markdown_report(from_summary)
            self.assertIn("steady_clock", md)
            self.assertIn("Median Time (ms)", md)
            self.assertIn("MiB/s", md)

    def test_legacy_google_benchmark_converts_time_unit_and_falls_back_to_cpu_time(self):
        legacy = {
            "benchmarks": [
                {
                    "name": "benchmarkStat",
                    "run_type": "iteration",
                    "real_time": 500000.0,
                    "cpu_time": 500000.0,
                    "time_unit": "us",
                    "counters": {"reads_per_s": 2000.0, "mib_per_s": 12.0},
                }
            ]
        }

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "legacy.json"
            path.write_text(json.dumps(legacy), encoding="utf-8")

            generator = report_generator.ReportGenerator(root / "out")
            report = generator.load_google_benchmark_json(path)
            self.assertEqual(len(report.results), 1)
            result = report.results[0]
            self.assertEqual(result.time_source, "cpu_time")
            # 500,000 us = 0.5 s = 5e8 ns
            self.assertAlmostEqual(result.mean_time_ns, 5e8)
            self.assertAlmostEqual(result.throughput_mbps, 12.0)

    def test_regression_detector_flags_time_source_mismatch_and_high_cv(self):
        detector = regression_detector.RegressionDetector()
        base = report_generator.BenchmarkReport(
            metadata=report_generator.SystemMetadata(
                "", "base", "master", "cpu", 4, 0, "linux", "clang"
            ),
            results=[
                report_generator.BenchmarkResult(
                    name="benchmarkReader",
                    category="io",
                    iterations=5,
                    mean_time_ns=1e8,
                    std_dev_ns=0.0,
                    throughput_mbps=100.0,
                    time_source="cpu_time",
                    cv_percent=1.0,
                    cv_status="pass",
                )
            ],
        )
        curr = report_generator.BenchmarkReport(
            metadata=report_generator.SystemMetadata(
                "", "curr", "master", "cpu", 4, 0, "linux", "clang"
            ),
            results=[
                report_generator.BenchmarkResult(
                    name="benchmarkReader",
                    category="io",
                    iterations=5,
                    mean_time_ns=1.25e8,
                    std_dev_ns=0.0,
                    throughput_mbps=75.0,
                    time_source="steady_clock",
                    cv_percent=18.0,
                    cv_status="high-cv",
                )
            ],
        )

        reg = detector.compare_reports(base, curr)
        self.assertTrue(reg.has_critical)
        self.assertEqual(len(reg.warnings), 2)
        rendered = detector.format_report(reg)
        self.assertIn("time_source mismatch", rendered)
        self.assertIn("high CV", rendered)

    def test_badge_generator_uses_mib_per_s_label(self):
        md = badge_generator.generate_performance_badge(250.0)
        self.assertIn("250%20MiB%2Fs", md)


if __name__ == "__main__":
    unittest.main(verbosity=2)
