# Agent Note: head k-mer 统计按需启用

Status: implemented

## Problem

`FqStatisticWorker` 对每条 read 无条件执行容量 64 的 head k-mer
Space-Saving sketch（哈希查找 + 惰性堆维护 + 字符串拷贝），但
`headKmerCounts` 只被 signature sidecar 报告消费。普通 `stat`（未加
`--signature-report`）与 `filter --stat/--stat-json`（根本没有 signature
输出通道）都在为没有消费者的指标付费。1M×150bp 随机数据分解测量：完整
worker 约 420 ms 中 sketch 单项约 150 ms，与逐位置扫描（约 265 ms）同量级。

## Decision

- `StatisticOptions` 新增 `collectHeadKmers`（默认 true，保持库行为兼容）；
  `Pipeline::enableReadStatistics` 新增同名第四参数（默认 true）。
- `FqStatisticWorker` 构造函数接收该开关，关闭时跳过逐读 sketch。
- CLI 接线：`stat` 仅在请求 `--signature-report` 时开启；`filter` 恒关闭
  （无 signature 输出通道）。

## Alternatives considered

- **用 `signatureKmerSize == 0` 兼任开关**——被否：该参数现有语义是 clamp 到
  1（有回归测试锁定），零值复用会让"防呆"与"禁用"两层含义纠缠。
- **库默认也改为 false**——被否：`Pipeline::readStatistics().headKmerCounts`
  是公共结果字段，库调用方可能直接消费；默认关闭会破坏既有行为。CLI 是
  确定的无消费方场景，在 CLI 层 opt-out 即可。
- **保留计算但改为更快实现（2-bit 编码键/开放寻址）**——暂缓：零开销的
  开关先于任何微优化；若未来 signature 路径自身成为热点再评估。

## Consequences

- `stat`（无 signature）端到端 median：t1 0.489→0.302 s、t4 0.175→0.092 s
  （与同批 Reader 修复、扫描融合共同作用；单独临时补丁实验 t1 0.489→0.367 s）。
- 请求 `--signature-report` 时输出与修复前不逐字节一致，原因是同批 Reader
  修复改变了批分组而非本开关；开关开启时 sketch 语义完全不变。
- 库默认行为不变；只有显式传 `collectHeadKmers=false` 的调用方得到空的
  `headKmerCounts`。

## Verification

- stat TSV/JSON、filter --stat 与 baseline 二进制逐字节一致。
- signature 输出同版本内确定性验证通过（两次运行逐字节一致）。
- `./scripts/core/test -b build/clang-release --type all`：14/14。
