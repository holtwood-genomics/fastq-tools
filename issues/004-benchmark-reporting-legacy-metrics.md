---
id: 004
title: benchmark 报告脚本仍使用 legacy real_time 口径
status: closed
labels: [performance, refactor]
created: 2026-12-08
closed: 2026-12-27
---

## 现象

`run_benchmarks.py` 与刚修复的 `compiler_benchmark.py` 已统一使用 harness 记录的
`wall_seconds` + `read_count` + `input_bytes`，并按 iteration 取中位数/CV；但较旧的
报告链路仍直接消费 Google Benchmark 原始字段：

- `tools/benchmark/scripts/report_generator.py` 的 Google Benchmark 分支使用
  `real_time`，并写成 `real_time * 1e6  # ms to ns`，既继承 WSL2/调度噪声，也没有按
  `time_unit` 换算；
- `tools/benchmark/scripts/regression_detector.py`、`badge_generator.py` 继续消费
  上述 legacy 结构，无法识别 `wall_seconds`/`time_source`/CV 状态；
- `scripts/dev/performance/benchmark run` 直接执行 `benchmark_fastq_io`，绕过
  `run_benchmarks.py` 的重复测量、aggregates-only=false、median/CV 摘要契约。

结果是同一份 benchmark 数据在“正式 runner”和“报告/回归检测”两条链路上可能给出
不同结论，削弱性能治理证据链。

## 根因

`2026-11-05` 升级测量契约时只更新了正式 runner（`run_benchmarks.py`），后续又单独补齐了
`compiler_benchmark.py`，但早期搭建的 `report_generator.py`、`regression_detector.py`、
`badge_generator.py` 和开发包装脚本 `scripts/dev/performance/benchmark` 各自直接解析
Google Benchmark JSON，没有共享同一个摘要入口，导致 `real_time` 假设和固定单位换算残留在下游脚本里。

## 处理

- `report_generator.py` 复用 `run_benchmarks.summarize()` 作为唯一 Google Benchmark 解析入口，
  同时支持直接加载 `run_benchmarks.py` 产出的 `*.summary.json` 与 raw JSON；不再消费
  `real_time`，并把 `time_source`/`cv_percent`/`cv_status` 纳入 `BenchmarkResult` 与 Markdown 报告表。
- `regression_detector.py` 消费同一加载器，并在 `time_source` 不一致或当前测量为 `high-cv`
  时在报告与 CI 注解中显式给出测量质量告警。
- `badge_generator.py` 与 `scripts/dev/performance/benchmark` 优先消费 `*.summary.json`；
  `benchmark run` 改为薄封装 `run_benchmarks.py`，统一走 5 次重复与 `aggregates-only=false` 契约。
- 新增 `tools/benchmark/scripts/test_benchmark_reporting.py` 并纳入 CTest `benchmark_runner_test`。

## 复盘

测量契约变更时，不能只改 producer（runner），必须把所有 consumer（报告、回归、徽章、开发包装脚本）
收口到同一解析 helper 并配单元测试；否则旧口径会在少人触碰的下游脚本中静默漂移。
