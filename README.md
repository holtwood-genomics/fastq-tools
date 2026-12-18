# FastQTools

FastQTools 是一个 C++23 FASTQ 质控工具，提供 `stat` 统计和 `filter` 过滤修剪两个命令。核心路径使用零拷贝批处理和 oneTBB 并行流水线，目标是稳定、可复现地处理高通量 FASTQ。

## 功能

- `stat`：read 数、最大读长、碱基组成、GC 含量、Q20/Q30，支持文本和 JSON 输出
- `filter`：长度、质量、N 比例过滤，5'/3'/两端质量修剪，接头序列和 polyG/polyX 尾修剪
- 单趟扫描完成过滤和修剪；需要时可在同一趟输出统计报告
- 可通过 `ReadPredicateInterface`、`ReadMutatorInterface`、`IReader`、`IWriter` 扩展处理逻辑和 I/O

## 构建

需要 GCC 13+ 或 Clang 17+、CMake 3.28+、Conan 2.x。受支持平台是 Linux x86-64 和 ARM64；macOS 的 `./scripts/core/install-deps` 只是非承诺性便利，Windows 建议使用 WSL 或 Linux 容器。

```bash
git clone https://github.com/holtwood-genomics/fastq-tools.git
cd fastq-tools
./scripts/core/build
./build/clang-release/FastQTools --help
```

默认使用 `portable` CPU 基线，不添加 `-march`，以保证二进制兼容性。需要针对本机或 x86-64-v3 优化时：

```bash
./scripts/core/build --cpu-baseline native
./scripts/core/build --cpu-baseline x86-64-v3
```

项目不做运行时 SIMD dispatch；CPU 基线在编译时确定。ARM64 构建细节见 [docs/getting-started.md](docs/getting-started.md)。

## 使用

仓库不带示例输入，可以先生成一份：

```bash
python3 scripts/datagen/gen_fastq.py -o sample.fastq
gzip -kf sample.fastq
```

统计：

```bash
./build/clang-release/FastQTools stat \
  -i sample.fastq.gz \
  -o sample.stats.txt
```

过滤并修剪：

```bash
./build/clang-release/FastQTools filter \
  -i sample.fastq.gz \
  -o sample.filtered.fastq.gz \
  --min-quality 20 \
  --min-length 50 \
  --trim-quality 20 \
  --trim-mode both
```

`--threads` 默认是 `auto`：按输入文件的压缩后大小判断，小于 64 MiB 时使用单线程，否则最多 8 线程；stdin 最多 4 线程。需要跑满机器时请显式传 `--threads "$(nproc)"`。完整参数见 [CLI 参考](docs/cli-reference.md)。

## 架构

```text
Reader（串行保序） -> Worker Pool（并行过滤/修剪） -> Writer（串行保序）
```

- `FastqRecord` 用 `std::string_view` 指向批次缓冲区，避免逐 read 复制
- 中间处理阶段并行，读取和写出阶段保持顺序
- `maxLiveTokens` 限制在途批次；内存预算不足时直接报配置错误
- CLI 边界把 I/O、格式和配置错误映射为明确退出码

设计细节见 [架构文档](docs/architecture.md)，C++ API 见 [API 概览](docs/api.md)。

## 性能

性能数据按机器、输入和测量口径分别记录，不把不同日期的数字直接横向比较。gzip/zlib-ng、块级并行 gzip 输出和历史基线见：

- [性能测量说明](docs/performance/README.md)
- [性能总览](docs/benchmark.md)
- [历史 benchmark 报告](docs/performance/benchmark-reports/README.md)

## 和其他工具的关系

FastQTools 关注可嵌入、可复现的统计与过滤，不做自动 adapter 检测，也不生成 HTML 报告。需要这些能力时，fastp 或 fastqc 更合适。

## 测试与质量

本地常用命令：

```bash
./scripts/core/test
./scripts/core/lint check
```

CI 自动运行轻量检查；GCC/Clang 构建、sanitizer、覆盖率、E2E 和 fuzz 等重任务使用手动触发。具体口径见 `.github/workflows/ci.yml`。

## 文档

- [快速开始](docs/getting-started.md)
- [CLI 参考](docs/cli-reference.md)
- [API 概览](docs/api.md)
- [架构文档](docs/architecture.md)
- [变更记录](CHANGELOG.md)
- [贡献指南](CONTRIBUTING.md)

## 许可证

[MIT](LICENSE)。

## 相关项目

- [fq-compressor](https://github.com/holtwood-genomics/fq-compressor)：C++23 FASTQ 压缩归档
- [minibwa-rust](https://github.com/holtwood-genomics/minibwa-rust)：Rust 短读比对器
