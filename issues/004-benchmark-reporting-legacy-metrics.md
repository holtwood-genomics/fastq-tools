---
id: 004
title: benchmark 报告脚本仍使用 legacy real_time 口径
status: open
labels: [performance, refactor]
created: 2026-12-08
closed:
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

（关闭时填写）

## 处理

计划方向：把 wall/counter/unit 解析收敛到单一 Python helper；报告、回归检测与 badge
只接受 runner summary 或按同一 helper 从 raw iteration 重建，不再直接解释
`real_time`。同时评估 `scripts/dev/performance/benchmark run` 是否改为薄封装
`run_benchmarks.py`，或明确标为快速冒烟而非正式测量入口。

## 复盘

（关闭时填写）
