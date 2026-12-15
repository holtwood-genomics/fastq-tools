# Agent Note: Reader 批读取目标裁剪与默认 batchSize 下调

Status: implemented

## Problem

`FastqReader::nextBatch` 的读取目标存在两个叠加缺陷：

1. 目标字节数无条件下限为 `buffered + readChunk`——即使 remainder 已足够凑满
   一批也强制多读一整块；
2. 每次 `read` 按完整 `readChunkBytes`（默认 1 MiB）读取，不裁剪到目标字节数。

超读的字节在解析后被 memcpy 进 reader 侧 remainder，下一批开始又整体拷回
batch buffer。batchSize 越小越严重：连续缓冲模拟显示 batch=1000 时 remainder
搬运量可达输入量的约 10 倍。实测 CPU-heavy 流水线上 batch=1000 的 8 线程
耗时 121.8 ms，反而比单线程 60 ms 慢一倍——小 batch 本该增加并行粒度，
实际上被 memcpy 放大惩罚到不可用，于是默认 batchSize 被迫停在 10000，
并行流水线的 overlap 粒度又因此受限。

## Decision

- 正常路径的读取目标就是 `maxRecords × estimatedRecordBytes`（动态学习的
  平均记录字节数）：已缓冲字节不少于目标时不再读，直接解析剩余数据。
- 只有上一轮解析零进展（估算过小、记录不完整）时才强制 `buffered + chunk`，
  保住原有的防死循环语义。
- 每次 read 的长度裁剪到 `min(chunk, targetBytes - currentSize, maxBuf - currentSize)`，
  不再整块越过目标。
- 默认 `batchSize` 从 10000 下调到 1000（CLI、`ProcessingOptions`、文档同步）。
  依据同批测量：修复后小 batch 的 memcpy 惩罚消失，并行流水线用更细的
  token 获得更好的 overlap。

## Alternatives considered

- **remainder 不拷出、留在 batch buffer 内 memmove 到头部**——被否：已解析
  记录的 `string_view` 指向缓冲前半部分，memmove 会覆盖仍在使用的字节；
  remainder 必须离开 batch 是零拷贝模型的强制约束，只能靠减少 remainder
  体量来降成本。
- **目标加安全 margin（如 +2%）减少 partial batch**——暂否：partial batch
  只影响批数不影响正确性，且等长 read 场景估算很快收敛；margin 会重新引入
  稳定的 remainder 搬运。实测 exact target 已无性能问题。
- **保留 batchSize=10000，仅靠修复提速**——被否：测量显示并行场景 1000
  明显更优（见 Verification），顺序场景对 batchSize 不敏感，没有理由保留
  大默认。

## Consequences

- CPU-heavy harness（100k reads）batch=1000：顺序 60.0→37.4 ms，8 线程
  121.8→10.2 ms（实验补丁对比，非逐字节同条件复测，仅作量级证据）。
- 端到端（1M×150bp，median）：heavy filter t4 0.117→0.061 s，stat t4
  0.175→0.092 s（含同批统计优化）；noop filter 的并行回退消失
  （t1 0.071 / t2 0.051 s，原 t8 比 t1 慢 60%）。
- 峰值 RSS（t4，同机 `/usr/bin/time`）：约 48 MB→9 MB，小 batch 使每 token
  工作集同步缩水。
- 批边界在字节层面的分布改变：head k-mer 是容量 64 的有界 Space-Saving
  sketch，其近似结果本来就随 `--batch-size` 分组变化，因此 signature 输出
  与修复前不逐字节一致；同一版本内完全确定。精确统计（逐位置分布、
  碱基/质量/Q20/Q30、duplicate 采样）与 filter 输出均逐字节一致。
- 部分批次可能少于 `maxRecords` 条记录（估算偏差导致目标欠载），这是既有
  语义允许的；batch 成员数从来都不是契约。

## Verification

- roundtrip：batch=1/999/1000/10000/50000 顺序、batch=1000 八线程并行、gzip
  输出解压后均与 canonical 输入逐字节一致。
- stat TSV/JSON、filter FASTQ 输出、filter --stat 与修复前二进制逐字节一致
  （baseline 为同源码 stash 构建）。
- batch 扫描（heavy filter /dev/null t4）：bs1000 0.061 s vs bs10000 0.098 s；
  顺序 t1 各档 0.202–0.206 s 无退化。
- `./scripts/core/test -b build/clang-release --type all`：14/14。
