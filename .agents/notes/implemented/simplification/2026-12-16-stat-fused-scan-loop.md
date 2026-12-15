# Agent Note: 统计扫描融合为单次遍历

Status: implemented

## Problem

`FqStatisticWorker::calculateStats` 对每条 read 分别扫描两遍：一遍查表更新
碱基计数、一遍 clamp 更新质量计数，且逐位置分支 `i < trackedLen` 内嵌在
两个循环里。seq/qual 在内置 reader 下恒等长，两遍扫描是纯粹的循环开销
与缓存遍历浪费。分解测量（1M×150bp）：碱基+质量+逐位置扫描合计约 265 ms，
占 worker 总成本（约 420 ms）的大头。

## Decision

- seq/qual 等长时走融合快路径：单次遍历同时更新碱基与质量计数。
- 循环拆成 `[0, trackedLen)`（全局+逐位置四计数）与 `[trackedLen, len)`
  （仅全局两计数）两段，消除内层 `i < trackedLen` 分支。
- seq/qual 不等长（自定义 IReader/IStatistic 注入的防御性场景）保持原有
  分段独立限界扫描，语义逐位不变。

## Alternatives considered

- **SIMD 化直方图**——暂缓：逐位置计数是 read-modify-write 依赖更新，
  不是简单归约，向量化的正确性/收益未经 native profile 验证；portable
  release 不加 `-march`，需运行时分发才有意义，复杂度远超收益证据。
- **batch 内计数改用 uint32 再 widen**——已测否：同数据上 u32/u64 微基准
  无差异（约 895 vs 891 ms，噪声内），直方图数组本就在 L1/L2 常驻，
  位宽不是瓶颈。
- **全局总量改由逐位置数组事后归约**——被否：超过 16384 bp 的 read 只有
  全局计数（见 bounded-position-stats），事后归约会丢尾部；且全局数组
  更新在融合循环里几乎免费。

## Consequences

- 融合扫描微基准约 230 ms vs 原分段 265 ms（约 13%）；端到端与 Reader
  修复、feature-gate 共同作用，不再单独归因。
- 行为不变：stat TSV/JSON、filter --stat 与 baseline 逐字节一致。
- 不等长记录的正确性由原路径保底，两条路径都有单测覆盖。

## Verification

- stat TSV/JSON 与 baseline 二进制逐字节一致。
- `./scripts/core/test -b build/clang-release --type all`：14/14。
