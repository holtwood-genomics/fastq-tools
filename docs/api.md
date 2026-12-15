# API 概览

FastQTools 的公共 C++ API 以 `include/fqtools/fq.h` 为 Façade 入口，聚合所有对外头文件。

## 头文件结构

```cpp
#include <fqtools/fq.h>  // 一站式入口，聚合以下全部
```

| 模块 | 头文件 | 用途 |
|------|--------|------|
| error | `fqtools/error/error.h` | 异常基类与子类 |
| io | `fqtools/io/fastq_io.h` | `FastqRecord`/`FastqBatch` 核心数据结构 |
| io | `fqtools/io/fastq_reader.h` / `fastq_writer.h` | 读取器/写入器 |
| io | `fqtools/io/interfaces.h` | `IReader`/`IWriter` 抽象接口 |
| processing | `fqtools/processing/processing_options.h` | `ProcessingOptions`/`ProcessingProfile`/`OutputOptions` |
| processing | `fqtools/processing/interfaces.h` | `ReadPredicateInterface`/`ReadMutatorInterface` |
| processing | `fqtools/processing/predicates.h` / `mutators.h` | 内置谓词/修改器 |
| processing | `fqtools/processing/processing_pipeline_interface.h` | move-only `Pipeline` |
| statistics | `fqtools/statistics/interfaces.h` | `StatisticOptions`/move-only `Calculator` |
| statistics | `fqtools/statistics/statistics_result.h` | `FqStatisticResult`/位置分布常量 |
| statistics | `fqtools/statistics/statistics_writer.h` | 统计报告写入 |

## 核心数据结构

### FastqRecord — 零拷贝记录视图

```cpp
struct FastqRecord {
    std::string_view id;       // 序列 ID（不含 @ 前缀）
    std::string_view comment;  // ID 行注释
    std::string_view seq;      // 序列
    std::string_view qual;     // 质量值
    std::string_view plus;     // '+' 行原文
    // 生命周期绑定到所属 FastqBatch，不可逃逸
};
```

### FastqBatch — 批量容器

拥有连续内存，记录视图指向其内部偏移。`clear()` 复用内存不释放。批次为 move-only：拷贝会让记录视图继续指向源缓冲区；移动会转移缓冲存储，视图保持有效。按值保存或传递批次时使用 `std::move`。

### I/O adapter 契约

```cpp
class IReader {
public:
    virtual auto nextBatch(FastqBatch& batch, size_t maxRecords) -> bool = 0;
    auto nextBatch(FastqBatch& batch) -> bool;  // 非虚转发，默认不限条数
};

class IWriter {
public:
    virtual auto write(const FastqBatch& batch) -> std::uint64_t = 0;
    virtual void finish() = 0;
};
```

- Reader 每次调用前应清理并重新填充 `batch`，不得返回超过 `maxRecords` 的记录。
- `false` 只表示 EOF；格式或 I/O 错误应抛出项目异常，不能静默转换为 EOF。
- Writer 返回本批接受的未压缩 FASTQ 序列化字节数，用于吞吐和提交计量；它不表示已经 `fsync` 或完成发布。
- `finish()` 是显式完成协议：调用方必须在正常结束时调用一次，确认缓冲区刷写、压缩流关闭和输出完成。析构只负责兜底清理，不能替代错误报告。
- 默认 `FastqWriter` 在目标文件同目录创建临时文件，`finish()` 成功后原子 rename；写入、关闭或 rename 失败会删除临时文件并保留原目标。
- 自定义 adapter 不需要继承或识别 `FastqReader` / `FastqWriter` 具体类型。

## 统计工作流（受支持路径）

```cpp
#include <fqtools/fq.h>

fq::statistics::StatisticOptions options;
options.inputFastqPath = "sample.fastq.gz";
options.outputStatPath = "sample.stats.txt";
options.jsonOutputPath = "sample.stats.json";  // 可选；与 TSV 同一指标集
options.processing.batchSize = 50000;
options.processing.threadCount = 8;

fq::statistics::Calculator calculator(std::move(options));
calculator.run();
```

## 过滤工作流

```cpp
#include <fqtools/fq.h>

fq::processing::Pipeline pipeline;
pipeline.setInputPath("sample.fastq.gz");
pipeline.setOutputPath("sample.filtered.fastq.gz");

// 谓词：保留满足条件的读段
pipeline.addReadPredicate(std::make_unique<fq::processing::MinQualityPredicate>(20.0));

// 修改器：变换读段
pipeline.addReadMutator(std::make_unique<fq::processing::QualityTrimmer>(
    20.0, 1, fq::processing::QualityTrimmer::TrimMode::Both, 33));

fq::processing::ProcessingOptions opts;
opts.batchSize = 50000;
opts.threadCount = 8;
pipeline.setProcessingOptions(opts);

fq::processing::OutputOptions output;
output.gzipBlockBytes = 4 * 1024 * 1024;  // 可选；>0 启用多 member gzip 块级并行
pipeline.setOutputOptions(output);

auto stats = pipeline.run();
```

`ProcessingOptions` 只描述处理侧资源（batch、线程、内存预算）；FASTQ 输出侧配置由 `OutputOptions` 独立传入，默认 `gzipBlockBytes == 0` 保持串行单流。`stat` 没有 FASTQ 输出，因此 CLI 拒绝 `--gzip-block-mb`，`StatisticOptions` 也不包含输出配置。

需要一趟扫描同时拿 QC 时，在 `run()` 前调用 `enableReadStatistics()`，再用 `writeStatisticsOutputs()` 把保留 read 的报告写成 TSV/JSON（与 `stat` 同一指标集）。未启用时调用 `readStatistics()` 会抛 `std::logic_error`。

`enableReadStatistics` 的第四参数 `collectHeadKmers`（默认 `true`）控制是否统计头部 k-mer sketch：只有消费 `headKmerCounts`（如生成 signature 报告）时才需要开启，否则可显式传 `false` 省去逐读 sketch 开销。注意 `headKmerCounts` 是容量 64 的有界 Space-Saving **近似** sketch，不是精确计数，其结果随批分组（`batchSize` 与 Reader 实现版本）变化，只在同一版本同一配置下保证确定。

### `FqStatisticResult`

`Pipeline::readStatistics()` 返回 `const fq::statistics::FqStatisticResult&`，该类型由 `fqtools/statistics/statistics_result.h` 正式导出：

```cpp
const auto& qc = pipeline.readStatistics();
uint64_t reads = qc.readCount;
uint64_t bases = qc.totalBases;
const uint64_t* qualityAt0 = qc.qualityAt(0);  // kMaxQual 个质量槽位
const uint64_t* baseAt0 = qc.baseAt(0);        // kMaxBaseNum 个碱基槽位
```

- `readCount` / `totalBases` / `maxReadLength` / `duplicateSampledReads`：汇总指标。
- `posQualityDist` / `posBaseDist`：按位置扁平化分布，分别以 `kMaxQual` / `kMaxBaseNum` 为步长。
- `headKmerCounts` / `sampledSequenceHashes`：signature 与 duplicate 采样明细（前者为有界近似 sketch，见上文）。
- `ensureCapacity(length)`：确保容量覆盖前 `length` 个位置；长度超过 `uint32_t` 范围或扁平化数组容器上限时抛 `std::length_error`，不会截断 `maxReadLength`。
- `qualityAt()` / `baseAt()`：按位置取得对应槽位指针，调用方需保证位置小于 `maxReadLength`。
- `operator+=`：合并另一份结果，可用于批间或跨运行聚合：

```cpp
fq::statistics::FqStatisticResult aggregate;
aggregate += pipeline.readStatistics();
```

完整类型随 `<fqtools/fq.h>` 和 `fqtools/statistics/statistics_result.h` 一并可用，不再需要包含 `src/` 内部头。

## 依赖注入

`Pipeline::setReader` / `setWriter` 接受 `unique_ptr<IReader>` / `unique_ptr<IWriter>`，测试可注入 mock。接口定义在 `fqtools/io/interfaces.h`。

注入任一自定义 I/O adapter 时，`Automatic` runtime 会选择 Sequential backend，避免对调用方实现施加隐式线程安全要求。自定义 Reader 在一次 `run()` 中被消费；再次运行前必须调用 `setReader()` 注入新实例。自定义 Writer 会被转换为共享所有权，其 `write()` 返回值必须遵守上述计量契约。

> C++ adapter 兼容性提示：旧的单参数 `IReader::nextBatch` 和返回 `void` 的 `IWriter::write` 实现需要更新；CLI 参数和行为不受影响。

## v3 → v4 迁移要点

- `createProcessingPipeline()` 和 `createStatisticCalculator()` 已删除，分别改用 move-only 的 `fq::processing::Pipeline` 与 `fq::statistics::Calculator`。
- 统计命名空间从 `fq::statistic` 统一为 `fq::statistics`。
- config、旧 Logger、ErrorHandler、公共 ObjectPool/FastqBatchPool 和 Taskflow backend 不属于 v4 公共面；`<fqtools/fq.h>` 只聚合 error、I/O、processing、statistics。
- CMake 安装包只提供 `FastQTools::FastQTools` 消费目标；CLI 可执行文件和 cxxopts 保持私有依赖。
- `LowMemory` / `Default` / `HighThroughput` profile 的 `maxLiveTokens` 预算包含 batch buffer、record vector、reader remainder、writer/zlib buffer。预算不足最小运行集时抛 `ConfigurationError`。
- `ProcessingOptions::gzipBlockBytes` 已移除；gzip 输出配置迁移到 `OutputOptions::gzipBlockBytes` + `Pipeline::setOutputOptions()`。

## 错误处理

库内部抛 `fq::error::FastQException` 子类（`IOError`/`FormatError`/`ConfigurationError`）。调用方在边界捕获。
