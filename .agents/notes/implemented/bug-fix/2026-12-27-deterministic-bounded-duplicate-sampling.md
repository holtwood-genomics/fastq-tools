# Agent Note: duplicate 采样改用跨平台确定性哈希并施加内存上限

Status: implemented

## Problem

`FqStatisticWorker` 此前直接用 `std::hash<std::string_view>{}(read.seq)` 做 `% duplicateEstimateSampleModulo_` 采样，并把命中的哈希无上限写入 `FqStatisticResult::sampledSequenceHashes`（`std::map<uint64_t, uint64_t>`）。这带来两处缺口：

- **跨工具链不可复现**：`std::hash<std::string_view>` 的算法由标准库实现决定（libstdc++ 与 libc++ 不同），同一份 FASTQ 在 GCC 与 Clang(+libc++) 构建下会抽中不同子集，产出不同的 `#DuplicateEstimate`。
- **最后一处无界容器**：逐位置分布已封顶在 `kMaxPositionStats = 16384`（见 [逐位置统计的固定内存上界](2026-11-08-bounded-position-stats.md)），`headKmerCounts` 已在全局合并时封顶在 4096；唯独 `sampledSequenceHashes` 无上限，在高多样性大文件或 `--duplicate-sample-modulo 1` 下内存随唯一 read 数线性增长，且串行 `operator+=` 承担 `O(N log N)` 红黑树插入，容易绕过 `--memory-limit-gb` 约束。

## Decision

- 在 `src/statistics/fq_statistic_worker.cpp` 中使用自包含的确定性 64 位哈希 `hashSequenceDeterministic()`：按 `unsigned char` 逐字节执行 FNV-1a 64，再用 SplitMix64 终混洗改善低比特雪崩分布（避免 FNV-1a 在 2 的幂次模数如 1024 下的低位偏置），确保不同编译器、标准库与 CPU 架构（x86-64 / ARM64）得到完全一致的哈希与采样结果。
- 在公共结果类型 `FqStatisticResult` 上定义 `static constexpr size_t kMaxSampledSequenceHashes = 65536`：
  - `FqStatisticWorker::calculateStats()` 与 `FqStatisticResult::operator+=()` 在哈希表达到上限后停止插入新 key；
  - 已在表内的 key 仍正常累计计数并统计 `duplicateSampledReads`，确保高频重复 read 不因封顶失效。

## Alternatives considered

- **继续使用 `std::hash<std::string_view>`，只在文档注明不保证跨工具链一致** — 零改动，但与项目“确定、可复现地处理 FASTQ”的定位矛盾，也无法在 GCC/Clang 双编译器回归中做逐字段比对。
- **引入外部 xxHash 依赖** — 速度更快且分布成熟，但为单一非热点采样计算增加新三方依赖与 Conan 锁文件维护面，违背项目依赖瘦身原则；FNV-1a + SplitMix64 不足 20 行且零依赖。
- **把 `sampledSequenceHashes` 改为固定大小布隆过滤器或 HyperLogLog** — 内存更小，但会破坏已导出的 `FqStatisticResult::sampledSequenceHashes` 公共字段结构与精确计数测试，属于公共 API 破坏性变更，不在 v4 维护窗口内引入。

## Consequences

- **收益**：同一 FASTQ 在 GCC/libstdc++ 与 Clang/libc++ 下产生逐字节一致的 `#DuplicateEstimate`；`sampledSequenceHashes` 最坏内存受控在约 3–4 MiB，与位置统计及 head k-mer 草图共同构成完整的有界内存统计模型；在默认 `modulo = 1024` 下，65536 槽位仍可覆盖约 6700 万条唯一 read 而不触顶。
- **代价与已知上限**：与旧版基于 `std::hash` 的历史输出相比，同一非 `modulo=1` 输入的 `#DuplicateEstimate` 采样集合会变化（属近似估计算法切换）；在极低模数（如 `--duplicate-sample-modulo 1`）且唯一 read 远超 65536 的输入上，超出上限后新出现的唯一序列不再入表，重复估计会偏向已采样前缀。

## Verification

- 单元测试 `FqStatisticWorkerTest.DuplicateHashIsDeterministicAcrossToolchains` 锚定 `"ACGT"` 的 64 位确定性哈希值 `0x9348eb0381318bfeULL`。
- 单元测试 `FqStatisticResultTest.CapsSampledSequenceHashesAcrossMerge` 验证合并达到 `kMaxSampledSequenceHashes` 后不再增长且已存在 key 仍正常累加重复。
- Debug / Release / ASan 全量测试套件全部通过。
