#!/usr/bin/env python3
"""compiler_benchmark.py 的纯函数单元测试：不触发编译器构建。"""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


BENCH_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BENCH_ROOT))
MODULE_PATH = BENCH_ROOT / "compiler_benchmark.py"
SPEC = importlib.util.spec_from_file_location("compiler_benchmark", MODULE_PATH)
compiler_benchmark = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
# dataclass 在 Python 3.12 会通过 sys.modules 反查模块命名空间。
sys.modules[SPEC.name] = compiler_benchmark
SPEC.loader.exec_module(compiler_benchmark)


class MeasurementContractTest(unittest.TestCase):
    def test_groups_iterations_and_uses_wall_seconds(self):
        data = {
            "benchmarks": [
                {
                    "name": "benchmarkReader/iterations:1",
                    "run_type": "iteration",
                    "wall_seconds": 0.5,
                    "read_count": 1000.0,
                    "input_bytes": 1000000.0,
                    "cpu_time": 0.25,
                    "time_unit": "s",
                },
                {
                    "name": "benchmarkReader/iterations:1",
                    "run_type": "iteration",
                    "wall_seconds": 0.7,
                    "read_count": 1000.0,
                    "input_bytes": 1000000.0,
                    "cpu_time": 0.35,
                    "time_unit": "s",
                },
                {
                    "name": "benchmarkReader/iterations:1_mean",
                    "run_type": "aggregate",
                    "real_time": 999.0,
                    "wall_seconds": 0.6,
                    "time_unit": "s",
                },
            ]
        }

        metrics = compiler_benchmark.extract_benchmark_metrics(data)

        self.assertEqual(len(metrics), 1)
        result = metrics[0]
        self.assertEqual(result["name"], "benchmarkReader/iterations:1")
        self.assertEqual(result["iterations"], 2)
        self.assertEqual(result["time_source"], "steady_clock")
        self.assertAlmostEqual(result["median_wall_seconds"], 0.6)
        self.assertAlmostEqual(result["mean_time_ms"], 600.0)
        self.assertAlmostEqual(result["throughput_reads_per_sec"], (2000.0 + 1000.0 / 0.7) / 2.0)
        self.assertAlmostEqual(result["throughput_mbps"], (2.0 + 1.0 / 0.7) / 2.0)

    def test_legacy_json_falls_back_to_cpu_time(self):
        data = {
            "benchmarks": [
                {
                    "name": "benchmarkReader",
                    "cpu_time": 1000.0,
                    "time_unit": "ms",
                    "counters": {"reads_per_s": 2000.0, "mib_per_s": 1.0},
                }
            ]
        }

        result = compiler_benchmark.extract_benchmark_metrics(data)[0]

        self.assertEqual(result["time_source"], "cpu_time")
        self.assertAlmostEqual(result["mean_time_ms"], 1000.0)
        self.assertAlmostEqual(result["throughput_reads_per_sec"], 2000.0)
        # 1 MiB/s = 1.048576 decimal MB/s。
        self.assertAlmostEqual(result["throughput_mbps"], 1.048576)


class LayoutTest(unittest.TestCase):
    def test_default_build_dir_matches_core_build_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(
                compiler_benchmark.get_default_build_dir(root, "clang", "Release"),
                root / "build" / "clang-release",
            )

    def test_exploratory_benchmark_excluded_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench_dir = Path(tmp) / "tools" / "benchmark"
            bench_dir.mkdir(parents=True)
            for name in ("benchmark_fastq_io", "benchmark_pipeline", "benchmark_concurrency"):
                path = bench_dir / name
                path.write_text("", encoding="utf-8")
                path.chmod(0o755)

            default_names = [p.name for p in compiler_benchmark.list_benchmark_executables(Path(tmp))]
            all_names = [
                p.name for p in compiler_benchmark.list_benchmark_executables(Path(tmp), True)
            ]

        self.assertNotIn("benchmark_concurrency", default_names)
        self.assertIn("benchmark_concurrency", all_names)


if __name__ == "__main__":
    unittest.main(verbosity=2)
