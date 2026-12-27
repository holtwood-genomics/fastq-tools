# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

This root changelog is the maintained project history. Older granular work logs from the retired `changelog/` tree have been folded into the yearly and release summaries below.

---

## [Unreleased]

### Added
- `scripts/core/build --benchmarks`：单一开关同步 Conan `build_benchmarks`、CMake `BUILD_BENCHMARKS` 与依赖 hash，避免手工翻转 CMake cache 时 toolchain 缺少 benchmark/nlohmann_json。
- test/lint 在使用构建目录前校验 CMakeCache 的源码/构建路径，仓库目录移动或组织改名后失败快并提示 `--clean`，不再表现为全量测试 `Not Run`。
- Release 门禁同步校验 Conan recipe version、CMake project version 与 tag，阻止版本元数据漂移进入发布。
- `StatisticOptions::collectHeadKmers` 与 `Pipeline::enableReadStatistics()` 第四参数（均默认 `true` 保持兼容）：head k-mer sketch 只在有消费方时统计。CLI `stat` 仅在请求 `--signature-report` 时开启，`filter --stat/--stat-json` 恒关闭——此前该 sketch 占 stat kernel 成本约三分之一却没有任何输出消费。→ 详见 `.agents/notes/implemented/feature/2026-12-16-stat-head-kmer-feature-gate.md`
- `fq::error::IOError(filePath, detail)` 非 errno 构造重载，统一承载 zlib/gzip 压缩流错误；库调用方 `catch (const fq::error::IOError&)` 不再遗漏 gzip I/O 异常。
- `FqStatisticResult::kMaxSampledSequenceHashes`（默认 65536）：为 duplicate 采样哈希表施加固定容量上限，闭合统计结果最后一处无界容器。→ 详见 `.agents/notes/implemented/bug-fix/2026-12-27-deterministic-bounded-duplicate-sampling.md`

### Changed
- 默认 CLI/库依赖图不再包含 `nlohmann_json`；它与 Google Benchmark 只在 `BUILD_BENCHMARKS=ON` 的测量构建中启用，`test_benchmark` 同步改为 opt-in。`conan.lock` 改为覆盖默认 + benchmark 两张图的超集锁。
- 内部 `logging.h` 从公共 include 树移入 `src/`；公共 API 不变，fmt 不再因该内部头经 `fq_runtime` 全局传播。
- `compiler_benchmark.py` 复用正式 runner 的 wall-time/counter 测量口径，默认排除探索性 `benchmark_concurrency`，并改用 `build/<compiler>-release` 与 `docs/performance/benchmark-reports/compiler/`。
- 默认 `--batch-size` / `ProcessingOptions::batchSize` 从 10000 下调到 1000：Reader 批读取修复后小 batch 的 remainder 惩罚消失，更细的 token 显著改善并行 overlap（1M×150bp：heavy filter t4 median 0.117→0.061 s，stat t4 0.175→0.092 s），顺序路径对各档 batchSize 不敏感，峰值 RSS 约 48 MB→9 MB。→ 详见 `.agents/notes/implemented/bug-fix/2026-12-16-reader-batch-target-clipping.md`
- 统计主扫描在 seq/qual 等长（内置 reader 常态）时融合为单次遍历，并按逐位置段/纯全局段拆分消除内层分支；不等长记录保持原防御性分段语义，输出逐字节一致。→ 详见 `.agents/notes/implemented/simplification/2026-12-16-stat-fused-scan-loop.md`
- duplicate 采样改用跨工具链确定的 64 位哈希（FNV-1a 64 + SplitMix64 终混洗）替代实现定义的 `std::hash<std::string_view>`，确保 GCC/libstdc++ 与 Clang/libc++ 下同一输入的 `#DuplicateEstimate` 一致。
- `fq_processing` 的 `TBB::tbb` 依赖由 `PUBLIC` 收敛为 `PRIVATE`（仅直接测试/测量内部 `object_pool.h` 的目标显式私有链接）；`OneTbbExecutionBackend` 的批次池改为按需从 1 扩张至 `maxLiveTokens`，避免小文件启动预分配全部缓冲；移除未读字段 `allocationTelemetryEnabled`。
- `GzipBlockWriter` 每个压缩 worker 线程局部复用 `z_stream`（`deflateReset`）并使用 `ByteBuffer` 省略压缩输出清零；`QualityTrimmer` 的 5'/3' 单字节高质量快速路径提升到平台宏之前，使 x86 与 ARM 对称受益。
- benchmark 报告链路收口（关闭 `issues/004`）：`report_generator.py`、`regression_detector.py`、`badge_generator.py` 与 `scripts/dev/performance/benchmark` 统一复用 `run_benchmarks.py` 的 `wall_seconds`/median/CV 口径，并新增 `test_benchmark_reporting.py` 纳入 CTest。

### Fixed
- Conan recipe version 从 4.1.0 同步到 4.2.0；OpenSpec 生命周期、issues 索引与 ARM64 Conan profile 文档补齐已发布/现状事实。
- `FastqReader` 批读取目标改为精确裁剪：read 长度裁剪到 `targetBytes - currentSize`，且只有解析零进展时才强制多读一个 chunk。此前无条件的 `buffered + chunk` 下限加整块读取会让小 batch 的 remainder 搬运量放大约一个数量级，batch=1000 的 8 线程流水线反而比单线程慢一倍。
- `FastqWriterTest.WritesUncompressedStdoutDash` 在重定向 stdout 前先 `fflush`：此前 gtest 启动横幅的缓冲内容会在捕获阶段落入文件，单独运行该用例必败（整跑时被前序测试的 flush 恰好掩盖）。
- `FilterCommand` 改为在 `execute()` 内构造局部 `Pipeline`（与 `StatCommand` 对称），修复同一命令实例重复执行时残留上次 predicate/mutator 与统计开关的状态泄漏。
- `GzipBlockWriter` 的 worker/writer 在出错或析构触发 `stopRequested_` 时立即退出而不再继续压缩队列积压块，并保留首个异常不被并发错误覆盖；gzip/zlib 读/写/关闭失败统一抛 `fq::error::IOError`。
- `FastqReader` 在 `gzread` 返回 `0` 时同步检查 `gzerror`：修复截断 gzip 文件（如缺失 8 字节 CRC/ISIZE trailer 或 deflate 提前 EOF）在记录中途误报 `FormatError`、在记录边界甚至静默成功的问题，统一以 `fq::error::IOError` 拒绝。

## [4.2.0] - 2026-11-18

### Added
- GitHub Release 发布门禁：`v*` tag 先校验 tag 格式、CMake `project(... VERSION ...)` 与 CHANGELOG 同名非空版本段，再由 x86_64/aarch64 构建与测试门禁生成 draft Release；维护者核对产物后手动发布。workflow 拒绝修改已正式发布的 Release，避免重跑 tag 覆盖已有发布。→ 详见 `.agents/notes/implemented/process/2026-11-17-release-draft-gate.md`
- Benchmark harness：每个场景用 `std::chrono::steady_clock` 记录 wall time，并同时保留 CPU time；`run_benchmarks.py` 用 `wall_seconds`/`read_count`/`input_bytes` 独立计算吞吐，不再依赖可能被 WSL2 放大的 `real_time`。
- `benchmark_fastq_io` 增加 gzip 输入场景；`benchmark_concurrency` 增加 gzip 输出线程扩展变体，并新增 `benchmarks_concurrency` 构建目标（不进入默认套件）。`run_benchmarks.py` 默认排除该探索性可执行文件，显式 `--include-exploratory` 才纳入。
- `--gzip-block-mb` / `FastqWriterOptions::gzipBlockBytes`：opt-in 多 gzip member 块级并行写出（默认 0 = 串行单流，输出字节不变）。1M×150 bp 端到端 filter（1 MiB 块）4t 约 2.16 s、8t 约 1.39 s（串行约 7.8 s）；输出解压内容一致，但压缩字节与单流不同。
- `Pipeline::enableReadStatistics()`：过滤写出前对保留 read 做与 `stat` 同一套 QC 汇总，无需二次扫描。
- 公共统计结果类型：`FqStatisticResult` 从内部头导出到 `fqtools/statistics/statistics_result.h`，`Pipeline::readStatistics()` 的返回值可直接读取汇总指标与位置分布；`<fqtools/fq.h>` 同步聚合该头。
- `FqStatisticResult::ensureCapacity()` 对超出 `uint32_t` 或容器上限的读长抛 `std::length_error`，避免公共结果类型截断 `maxReadLength` 或扁平数组长度溢出；安装包消费测试覆盖公共 `operator+=`、`ensureCapacity()` 与位置访问器。
- `filter --stat` / `--stat-json`：一趟扫描同时写出 FASTQ 与 QC 报告。
- `scripts/core/doctor`：本地环境体检——工具链版本下限校验、与 ci.yml 锁定版本的差异提示、PATH 命令遮蔽检测（uv/pip wheel 覆盖系统 clang-format 之类的真实事故场景）与优化建议。预期版本集中在新增的 `scripts/core/toolchain.env`（与 ci.yml 对齐的单一事实来源）。
- `scripts/core/install-deps`：LLVM 工具链（clang/clang-format/clang-tidy）改从 apt.llvm.org 安装固定大版本并 `update-alternatives` 钉住裸命令，与 CI 同源；发行版 apt 源只有旧版 LLVM，会与 CI 的 clang-format 意见相反。钉住后校验解析结果，被发行版同名包/用户目录副本遮蔽时给出告警。
- aarch64/ARM64 服务器原生构建支持：新增 `profile-clang-arm64` / `profile-gcc-arm64`（Conan `arch=armv8`），`scripts/core/build` 按 `uname -m` 自动选择，并让 native build context 复用同一 profile、同步覆盖编译器版本（避免 Conan 向 GCC 注入 `-stdlib=libstdc++`）；CI 增加 `ubuntu-24.04-arm` 构建/测试 job，Release 的 x86_64/aarch64 两个 job 并行构建、全部成功后才由 `publish` job 一次性发布，且固定使用 Ubuntu 22.04 runner 以保持 glibc 2.35 基线。
- `scripts/ci/package-binary`：发布产物打包为 tar.gz，内置 oneTBB/hwloc/libc++ 等运行库并把 RPATH 改为 `$ORIGIN/lib`；此前只复制裸二进制会把构建机的 Conan 缓存绝对路径带进产物。
- `scripts/core/install-deps`：安装 CMake ≥3.28（Kitware 官方 x86_64/aarch64 归档，下载后按 `SHA-256.txt` 校验）与 Conan 2.x（按 pip user scripts 目录修正 PATH 并复核主版本）；root 环境下不再依赖 `sudo` 可执行文件，`--dry-run` 无 sudo 也可用；LLVM alternatives 改为优先级 200 + 显式 `--set`，并补上此前遗漏的 `clang++`（发行版 clang-18 与目标版本同为 priority 100 时，仅 `--install` 不会切换）。`.github/actions/setup-cpp` 同步该修复。

### Changed
- `FastqBatch::buffer()` 改用 `ByteBuffer`（`std::vector<char, NoInitAllocator<char>>`）：reader 每块 `resize()` 后立刻 `read()` 覆盖全部字节，`vector::resize` 的值初始化（对 char 即整块 memset）纯属浪费。实测零初始化成本约 8 ms/GiB（64 KiB 块）～30 ms/GiB（4 MiB 块），按当前解析吞吐折算 <1%，属热点路径上的免费收益。分配器只让默认构造路径变成空操作，带参构造仍是真实构造，`assign`/`insert`/`push_back` 语义不变；`FastqBatch::buffer()` 的返回类型因此由 `std::vector<char>&` 变为 `ByteBuffer&`（`data()`/`size()`/`resize()` 等用法不受影响）。reader 的 `remainder` 缓冲同步换成 `ByteBuffer`。新增 `NoInitAllocatorTest` 三个契约测试。
- 头部 k-mer 草图改为固定槽位 + 惰性最小堆：旧实现每遇到一个新 kmer 都要对 64 项 `std::map` 做 `min_element` 扫描并 erase/emplace 节点；现在命中/插入只需 O(log 64) 的整数比较，槽位字符串就地复用，仍保持 Space-Saving「替换计数最小者并继承计数 + 1」语义与 64 条上限。头部 k-mer 提取改用 `string_view::substr`，不再为每条 read 创建临时 `std::string`。
- `FastqBatch` 改为 move-only（删除拷贝、显式默认 `noexcept` 移动）：此前隐式拷贝会深拷贝 `buffer_` 却让 `records_` 视图继续指向源批次，源批次析构/复用后产生悬空读或串数据。按值保存/传递批次的代码需改用 `std::move`；仓库内仅集成测试的 initializer-list 构造受影响。
- 内部架构收口：`BatchOperationRunner` 统一 Sequential/oneTBB 两个后端的 `processBatch → write → afterCommit → merge` 顺序，`BatchOperationAdapter` concept 在编译期校验 Adapter 协议；`GzipBlockWriter` 从 `fastq_writer.cpp` 拆为独立内部模块，`FastqWriter` 的压缩模式解析/校验去重，统计报告复用 `io/file_target.h` 的特殊文件判定；`FastqReader` 的 FASTQ 解析抽为纯函数 `detail::parseFastqRecords`，写出侧记录编码抽为 `detail::fastq_serializer`，I/O 与解析/序列化边界均可直接单测。公共 API、CLI 参数与输出行为不变。
- 公共配置 API 拆分：删除 `ProcessingOptions::gzipBlockBytes`，新增 `OutputOptions` 与 `Pipeline::setOutputOptions()`。处理侧选项只负责 batch/线程/内存预算，FASTQ 输出侧选项负责 gzip 块级并行；`stat` 仍不接收 FASTQ 输出配置。迁移方式：把 `opts.gzipBlockBytes = N` 改为 `OutputOptions output; output.gzipBlockBytes = N; pipeline.setOutputOptions(output);`。`filter --gzip-block-mb` 与默认输出行为不变。
- 内部发布协议收口：`FastqWriter` 与统计报告共用 `src/io/atomic_file.h` 的 `O_EXCL` 临时文件、`fsync`、原子 rename、父目录同步与失败清理；统计报告不再单独维护临时文件命名和发布代码，写入失败不会覆盖已有目标。
- `QualityTrimmer` 在 ARM64（aarch64）上为 5'/3' 质量扫描增加 NEON 路径：长低质量尾部场景约快 6–7 倍，典型高质量 read 走单字节快速路径、无性能回退；阈值在构造时预计算，NaN/巨大阈值不再触发 `int` 转换 UB。x86 AVX2 路径与阈值语义不变。
- 启用 zlib-ng compat 后，相同输入/级别的 gzip 输出字节与系统 zlib 不同（本次 150,622,757 B vs 156,815,211 B），解压内容一致；依赖 gzip 产物 hash 的流水线需重新基线化。
- CLI `--threads` 默认值由 `1` 改为 `auto`：普通文件小于 64 MiB 时使用 1 线程，否则使用 `min(hardware_concurrency, 8)`；stdin 最多 4 线程。库 API `ProcessingOptions::threadCount` 仍默认 1。显式 `-t 1` 可恢复串行。
- `ReadMutatorInterface::process()` 返回 `bool`（记录是否被本调用修改），管道据此累计 `modifiedReads`，移除逐 read 全记录比较的热点补偿。自定义 mutator 需适配新签名。
- 移除无生产调用方的公共 API `FastqBatch::moveRemainderToStart()`（跨批残片由 reader 侧 remainder 处理）。
- 架构文档对齐 CI 实际触发策略（重任务手动触发、本地优先），并补充串行解析/串行压缩的已知限制；线程口径以 CLI `--threads auto` 为准。
- CI/release workflow 的所有 job 增加 `timeout-minutes`（10–60 分钟，按构建与测试矩阵分层），避免 runner 挂起或依赖下载卡死时长时间占用 Actions 额度；触发条件、矩阵与发布门禁不变。

### Fixed
- `FastqWriter("-", ...)` 显式请求 gzip 时抛 `ConfigurationError`：stdout 无法
  回退到临时文件，此前会静默写出未压缩数据。
- `FqStatisticResult` 的逐位置分布最多保留 16384 个位置：此前按 read 长度分配
  `长度 × (42 + 5) × 8` 字节，极小 gzip 输入里的超长 read 可放大到 GiB 级内存。
  超长 read 的碱基/质量总数改由新增的 `baseTotals` / `qualTotals` 完整累计，
  逐位置报告只覆盖前 16384 个位置（不再随 read 长度增长）。
- `ProcessingOptions::validate()` 增加 `threadCount <= 1024` 上限：此前超大 `--threads` 会让批次池按 `threadCount*2` 个完整批工作集预热，在受限地址空间下直接以 `std::bad_alloc` 退出（退出码 1），极端值还会触发 `size_t` 回绕；现在 CLI 以参数错误退出（退出码 2）。
- 修复 `.github/workflows/ci.yml` 的 job 级 `if` 非法使用 `matrix` 上下文导致的整体失效（所有 push 0 秒失败、0 个 job，包括 format gate）——改为 `resolve-matrix` job 用 Python 生成完整矩阵（含 build/test 命令等全部字段）+ `fromJSON` 注入，coverage 依赖同步调整。push/PR 仍只跑 format。
- `scripts/core/lint` 增加 clang-format 版本守卫：解析到非预期大版本时直接报错并指向 `doctor`，不再带着错误版本产出误导性格式结论。
- benchmark 系统元数据在 ARM/容器上失真：CPU 型号优先用固定 C locale 的 `lscpu`（再回退 device tree / DMI，不再记录成 `aarch64`），核数取 `sched_getaffinity` 与 `cpu.max` CFS 配额的较小值，内存按 `/proc/self/cgroup` 定位进程自身 cgroup 后读取限额（拒绝 `max` 与无限额哨兵）而非宿主 `sysinfo`；`DataCollector` 与 `tools/benchmark/compiler_benchmark.py` 同步。纯解析逻辑下沉到 `src/benchmark/data_collector_detail.h` 并新增表驱动单测。
- `scripts/core/toolchain.env` 的 GCC/Clang 下限（12/16）与 `CMakeLists.txt`（13/17）不一致，导致 `doctor` 对 GCC 12 给出假阳性；`doctor` 同时改为 gcc/clang 二选一，避免 Clang 21 + 发行版旧 GCC 的 ARM 机器被误判失败。
- Benchmark writer 场景在计时循环内调用 `FastqWriter::finish()`，不再漏掉 gzip close、`fsync` 和原子 rename 的生产发布成本。
- Benchmark summary 不再按名字混用 `real_time`/`cpu_time`；旧报告没有 `wall_seconds` 时回退到 `cpu_time`，并以 `time_source` 标记。v4 报告的 `median_time`/CV 与新测量不可直接比较。
- Conan 构建启用 `zlib-ng` 的 `zlib_compat` 与 `with_gzfileop`，使 `find_package(ZLIB)` 真正链接 zlib-ng 而非静默回退系统 zlib；同机 gzip-6 writer 约 2.6x（A/B 交替），gzip reader 固定同一流 A/B 约 1.44–1.47x（5 轮，两条流）。
- `filter --adapter-seq` 只识别锚定 3' 末端的 adapter（完整贴端或尾部悬出的部分重叠）：不再对 read 中部的偶然内部匹配做截断。旧实现做全文 `find`，短 adapter 或周期性序列命中时会把匹配位置之后的真实插入片段静默剪掉。
- QC 报告目标与 FASTQ 输入/输出或彼此别名时在参数阶段拒绝：`stat -i x -o x` 不再把输入文件覆盖成报告，`filter --stat <output>` 不再覆盖刚产出的 FASTQ。库层 `writeStatisticsOutputs` 同步兜底校验。

---

## [4.1.0] - 2026-08-18

`stat`/`filter` 接入层补齐：JSON、stdin/stdout、`--trim-length`，以及 Linux Release workflow 与 macOS `install-deps`。同时收入 v4 之后的审计修复、API 收口与 CPU baseline。

### Added
- `filter --trim-length`：从 3' 端截断到指定长度（保留 5' 前缀）。与 `--max-length`（丢弃超长 read）区分；处理顺序为 adapter → poly → quality → length → predicates。
- `stat --json <path>`：与 TSV 同一指标集的机器可读 JSON（手写序列化，不把 nlohmann_json 拉进 CLI）。
- `-i -` / `-o -`：未压缩 stdin/stdout。gzip 输入请先 `gzip -dc`；gzip 输出请再管道给 `gzip`。不允许 TSV 与 JSON 同时写 stdout。
- `scripts/core/install-deps` 支持 macOS Homebrew（cmake/ninja/llvm）。
- GitHub Release workflow：`v*` tag 构建 portable Linux x86_64 二进制并上传。
- CPU baseline：`portable` / `x86-64-v3` / `native`（默认 portable）。
- `--batch-capacity-mb`、有界 head-kmer 合并、大规模保序回归、PR sanitizer/fuzz/coverage 门禁、`conan.lock`。

### Fixed — 全量审计修复（正确性 / 测试 / 基建 / 文档）

五维审计（代码逐文件通读、测试覆盖对照、构建/CI/打包、文档一致性、产品完整度）后的集中修复。Debug / Release / ASan 三配置 12/12 通过。

**正确性（两处静默数据错误）**
- `FastqWriter` 析构不再发布输出：异常展开时截断内容不会被 rename 成目标文件（旧行为与 `IWriter`"析构只做兜底清理"契约相反）；发布只能经显式 `finish()`。
- `QualityTrimmer` SIMD（AVX2）与标量路径语义统一为 `ceil`：修复小数阈值（如 `--trim-quality 20.5`）在 Release（x86-64-v3）与 Debug/ARM 构建下输出不同；修复 Phred+64 极端阈值下 `set1_epi8` 符号回绕导致"完全不剪"。
- `FqStatisticWorker` 质量统计以 `min(seq, qual)` 限界：自定义 I/O 注入不等长记录不再堆越界读。
- `FastqReader::nextBatch(maxRecords=0)` 改为抛 `std::invalid_argument`（旧行为静默假 EOF 或死循环）。
- 统计报告与 signature sidecar 写后校验流状态、临时文件 + rename 原子发布：磁盘满等失败抛 `IOError`，不再返回 0 产出半截报告。
- `IReader::nextBatch` 虚函数默认参数改为非虚重载转发（默认参数按静态类型解析，属经典陷阱）。
- `gzread`/`gzwrite` 分块防止 >4GB 缓冲静默截断；zlib 非 `Z_ERRNO` 错误携带 zlib 描述（旧 `strerror` 渲染无意义文本）；空序列记录报 "Empty sequence" 而非误导性 "mismatch: 0 vs 0"。
- 临时文件创建改为持有 `O_EXCL` fd 并经 `gzdopen` 复用，消除 TOCTOU 窗口。

**性能**
- 谓词逐 read 原子计数改为分片计数器（`detail::ShardedCounter`，线程轮转分片、热路径零开销），消除并行模式下全部 TBB worker 在同一 cache line 的竞争。
- Reader 残片处理改为拷入 batch buffer 头部，保留对象池预分配容量（旧 `std::move(remainder)` 会丢弃池缓冲导致每批重新分配）。

**复审补丁（code review）**
- 删除 `FastqWriter::Impl::finishFailed` 死字段：析构改为只看 `!finished` 后该字段只写不读。
- `fq_statistic.cpp` `writeAtomically` 用 try/catch 统一清理 `.tmp`：`writeBody` 抛异常时不再遗留半截临时文件（原仅 `good()`/rename 失败路径有清理）。
- `architecture.md` 两处 fuzzer 表述同步为"CI 每 PR 跑 60s fuzz 冒烟"（原文误写"CI 集成待定"）。
- `conan.lock` 此前仅放行 `.gitignore` 却未 `git add`，现已暂存入库并经 `--lockfile` 集成进 build 流程（见下方复审第二轮）。

**复审第二轮（code review 后续修复）**
- `scripts/core/build` 集成 `--lockfile`/`--lockfile-out`：入库的 `conan.lock` 真正生效（此前只提交未消费，对可复现性零作用且会静默漂移）；lockfile 纳入 hash 变更检测（回写经实测字节稳定，无重装循环）；失配时以非零退出并提示 `conan lock create` 再生成。
- `scripts/core/build` toolchain 检查修复两处既有 bug：相对路径与 CMakeCache 绝对路径比较、`:FILEPATH=` 类型假设（实际条目为 `:UNINITIALIZED=`）——此前每次运行都误判"toolchain 变化"而清空整个构建目录重建。
- `fq_statistic.cpp` `writeAtomically` 临时文件改 pid+counter 唯一后缀（对齐 `FastqWriter`），消除固定 `.tmp` 在多进程写同一目标时的互相覆盖。
- CLI `--batch-capacity-mb` / `--memory-limit-gb` 超大值在字节换算前拒绝（此前 `size_t` 乘法回绕成无意义小值），补 3 个单元测试（TDD，RED→GREEN）。
- 补空序列拒绝（`Empty sequence`）回归测试，锚定 reader 契约。

### Added
- 大规模保序回归测试：10k 唯一 ID 记录、4 线程、小批次，读回输出逐条比对（旧保序测试仅 2 条记录，任何乱序回归都无法显现）。
- `--batch-capacity-mb` CLI 选项 / `ProcessingOptions::batchCapacityBytes`：覆盖档位批缓冲上限；ONT 超长 read 不再整轮失败且无旋钮可调。
- head kmer 全局合并有界化（top-4096 懒剪枝），防止超大输入下 map 无界膨胀。
- `IReader` / `ReadPredicateInterface` / `ReadMutatorInterface` 文档补充线程安全契约。
- CI：sanitizer（ASan/UBSan）移入 PR 门禁并加 ccache（TSan 保留仅主分支）；新增每 PR 60s fuzz smoke job；覆盖率强制阈值检查；全部 actions pin 到 SHA + 新增 dependabot。
- 提交 `conan.lock` 锁定依赖图；`scripts/core/build` 按 hash 检测 conanfile 变更触发重装。

### Changed
- 脚本修复：`scripts/core/test` 默认不再以 `--timeout 60` 覆盖测试自身 TIMEOUT 属性；`run-fuzzer` 的 `((x++))` 在 `set -e` 下自杀 bug；`lint` 不再把 clang-tidy 崩溃误判为通过，删除死的 `-j` 选项。
- 构建修复：AppleClang 不再被 `MATCHES "GNU|Clang"` 误匹配（macOS 链接必败）；`-O3`/march 仅 Release 启用；`verify_consumer.cmake` 对 GCC 用 `-flto=auto`。
- 文档修复：夸大表述（"长度分布"→最大读长、`stat -o` 实为必填）；architecture.md 同步已删除的 `FQ_THROW_*` 宏与日志级别；getting-started 补 Conan 安装与样本生成步骤；paired-end / JSON 输出 / 去重等立场写入"刻意不做"清单并落 issues 条目。
- 测试卫生：删除死测试、弱断言改为精确计数（并发计数 400/400）、`unit_tests` 聚合目标补 `test_cli`。

### Refactor: 收回框架定位，追求轻灵巧

定位从"并行流水线框架"收回为"FASTQ 质控工具 + 流水线参考实现"，删除为假设扩展预留的抽象与未用 API 表面。净减约 200 行（增 161 / 删 362）。

- **定位收回**：README / AGENTS / architecture / CMake DESCRIPTION 的"并行流水线框架"统一改为"FASTQ 质控工具"；删除"替换批类型接入其他格式""自定义后端"等不真实承诺。
- **CMake 依赖传播修正**：`fq_statistics` 的 `fq_processing` 改 PUBLIC、`fq_cli` 的 `cxxopts` 改 PUBLIC；`fq_error` 的 `fmt`、`fq_processing` 的 `fq_error` 改 PRIVATE；删除 `FastqTools` / `test_cli` 显式补链、benchmark `nlohmann_json` 冗余、可执行文件冗余 `cxx_std_23`；修正 `src/CMakeLists.txt` 注释矛盾。
- **死 API 清理**：删除 `logging` 的 `trace/debug/critical/init`、`LogOptions`、`Level::Trace/Critical`；`error` 的 `isRecoverable` 与 `FQ_THROW_*` 三宏；`CommandRegistry::getCommandNames`。保留 `message/severity`（测试在用）与 `ErrorCategory` 扩展枚举（公共契约）。
- **间接层削减**：删除 `FilterRuntimeAdapter` 与 3 个 `std::function`，`Pipeline::Impl` 直接实现 `ExecutionRuntime` Adapter 契约；`FastqStatisticCalculator` 合并入 `Calculator::Impl`，删除 `factory.cpp`。
- **杂项清理**：删除未用 include（`<iomanip>` / `<numeric>` / `<memory>` / `<vector>` / cxxopts 前向声明）；`main.cpp` / `filter_command.h` 的 `fq.h` 改精确头；`statistics_report.cpp` 三处重复格式化提 `fixedStream()` helper；`LengthTrimmer` 删除 `FixedLength` / `FromEnd` 冗余枚举，简化 `process`。
- **Sanitizer 配置**：`tsan.supp` 增加 tbbmalloc `BootStrapBlocks::allocate` 误报抑制；`add_fq_test` 在 TSan 下 timeout ×3。

ASan / TSan（clang-debug + clang-release）12/12 通过，packaging install 传播验证通过。

### Changed
- Consolidated the maintained repository history into this file and retired the legacy `changelog/` directory.
- Retired docs-site changelog publication in favor of GitHub Releases plus the root `CHANGELOG.md`.

### Architecture and runtime
- Continued the post-v3.1.0 architecture cleanup with injectable I/O abstractions, shared CLI/runtime configuration helpers, centralized statistics reporting, and clearer execution-runtime seams.
- Reduced shallow wrappers and false seams, tightened error-handling boundaries, and fixed follow-up CI workflow regressions plus a CLI test regression during the refactor cycle.

### Documentation and project presentation
- Rebuilt the documentation whitepaper surface with stronger information architecture, bilingual narrative pages, theme-aware diagrams, research and algorithms routing fixes, and responsive homepage/layout follow-ups.
- Cleaned publication rules so internal asset README files are not treated as user-facing documentation.

---

## [4.0.0] - 2026-07-17

FastQTools v4 is an intentional breaking release that narrows the public surface and makes runtime/resource contracts explicit.

### Breaking
- Replaced `createProcessingPipeline()` and `createStatisticCalculator()` with move-only PIMPL classes `fq::processing::Pipeline` and `fq::statistics::Calculator`.
- Renamed the statistics namespace from `fq::statistic` to `fq::statistics`.
- Added `IWriter::finish()`; `write()` only accepts data, while `finish()` reports flush, compression-close, and publication errors.
- Removed config, ErrorHandler, legacy Logger, public object pools, and the Taskflow backend. No v3 compatibility layer is provided.
- Consolidated the installed CMake consumer target to `FastQTools::FastQTools`; CLI-only dependencies remain private.

### Correctness and runtime
- Filter order is fixed to adapter trim → poly-G/poly-X trim → quality trim → predicates; all predicates use the final trimmed read.
- Default file output is staged in a same-directory temporary file and atomically renamed after a successful `finish()`; failed writes preserve the previous target.
- Memory profiles account for batch storage, record vectors, reader remainder, and writer/zlib buffers. Limits below one runtime working set raise `ConfigurationError`.
- Sequential and oneTBB paths share deterministic output/statistics contracts; CLI is the single exception/logging/exit-code boundary.

### Performance and verification
- Rebuilt production benchmarks around a fixed seed=42, 1M×150 bp dataset, real Reader/Writer/Pipeline/StatisticWorker code, and five repetitions with median/CV summaries.
- Writer measurements cover plain and gzip-1/6/9, each with single and batch APIs; unstable WSL2 clock data did not meet the evidence threshold for speculative Writer/statistics optimization.
- Manual CI runs format, static analysis, GCC/Clang, ASan, TSan, UBSan, and coverage jobs when dispatched from GitHub Actions.

---

## [3.2.0] - 2026-04-30

### Added
- Advanced preprocessing capabilities called out by the `v3.2.0` release tag, including quality trimming, poly-tail trimming, adapter trimming, and related CLI options such as `--adapter-seq`, `--trim-poly-g`, and `--trim-poly-x`.
- QC signature reporting called out by the `v3.2.0` release tag, including optional signature sidecar output, duplicate estimation, and head-kmer statistics.

### Changed
- Repository history at the `v3.2.0` tag shows accompanying cleanup around CI simplification plus documentation, GitHub Pages, and AI-governance reorganization.

---

## [3.1.0] - 2026-04-16

### Added
- First stable bilingual documentation release across the README, documentation site, and release materials.
- Production-ready FASTQ processing commands: `stat` for statistical analysis and `filter` for read filtering and quality trimming.
- High-performance processing foundations including TBB `parallel_pipeline`, zero-copy FASTQ record views, and libdeflate-backed compression support.
- Broader quality tooling with unit/integration/e2e tests, Google Benchmark, fuzzing support, sanitizers, Valgrind checks, Docker images, and DevContainer setup.

### Changed
- Standardized the project on C++23, modern CMake presets, and Conan 2.x dependency management.
- Completed the public API/interface split, unified logging and error handling, and tightened naming/documentation conventions across the codebase.
- Reworked the documentation structure, bilingual navigation, and release presentation for a stable public release.

### Fixed
- Resolved documentation workflow issues around i18n, static-site configuration, and release-note consistency.
- Addressed code quality findings affecting CLI logging consistency and public API annotations.

---

## 2026 Development Summary

- **Toolchain and quality**: unified GCC 15 / Clang 21 expectations, completed the C++23 migration, simplified selected dependency configuration (including header-only `fmt` usage), added benchmark and coverage improvements, and hardened build/test workflows.
- **Developer environment**: iterated on DevContainer and Docker support, remote/AI-assisted development integration, and local tooling guidance so contributors could build and validate the project more reliably.
- **Repository convergence**: cleaned repository structure, aligned baseline specifications with implementation reality, improved workflow reliability, and refined release/readme/docs presentation leading into and after v3.1.0.
- **Post-release maintenance**: May 2026 focused on architecture deepening and whitepaper/content refinement; the key outcomes of that work are reflected in the Unreleased section above.

---

## [3.0.0] - 2025-07-31

### Added
- Initial modular implementation of the core FASTQ processing functionality.
- Modern CMake-based build system and Conan-managed dependency setup.

### Changed
- Reverted from experimental C++20 modules to the traditional header/source layout used by the project today.
- Reorganized the codebase around clearer module boundaries for I/O, processing, statistics, and CLI concerns.

---

## 2025 Development Summary

- **Project bootstrap**: established the repository layout, build scripts, Docker/devcontainer setup, CI/CD foundations, and early documentation structure.
- **Core implementation**: built FASTQ I/O, processing pipelines, statistics analysis, and early high-performance refactors around the TBB-based architecture.
- **Quality and packaging**: expanded tests, multi-platform release automation, consumer/package verification, install fixes, and dependency cleanup.
- **Repository maturation**: completed major docs restructures, naming/style unification, public header relocation, script cleanup, and end-of-year configuration alignment that set up the 2026 stabilization work.

---

## [2.0.0] - 2024-07-29

### Added
- Initial public release of FastQTools.
- FASTQ statistical analysis, multi-threaded processing, compressed file support, and a command-line interface.
