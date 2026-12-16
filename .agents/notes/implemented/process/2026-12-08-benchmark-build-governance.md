# Agent Note: benchmark 按需依赖与构建目录治理

Status: implemented

## Problem

默认 CLI/库构建虽然 `BUILD_BENCHMARKS=OFF`，`conanfile.py` 仍无条件引入 `nlohmann_json`；真正可选的 `benchmark` 又只在手工同步 Conan option 与 CMake cache 时才可用。两条配置通道分离导致两类失败：默认依赖图变重，以及 `-DBUILD_BENCHMARKS=ON` 后 toolchain 里没有 benchmark 包。

同时，仓库组织目录从 `open-genomics` 改为 `holtwood-genomics` 后，旧 `build/*/CMakeCache.txt` 仍记录旧绝对路径。直接跑 CTest 时全部测试以 `Not Run`/`Failed to change working directory` 失败，错误离根因很远；lint 的 compile_commands.json 也会引用不存在的旧路径。

## Decision

- `scripts/core/build` 新增显式 `--benchmarks`：同时驱动 Conan option `build_benchmarks` 与 CMake `BUILD_BENCHMARKS`，并把该选项纳入 Conan hash，避免同一构建目录在两种依赖图间复用旧 toolchain。
- `nlohmann_json` 与 `benchmark` 都只在 `build_benchmarks=True` 时进入 requirements；`test_benchmark` 也随之只在 `BUILD_BENCHMARKS=ON` 时注册。默认构建不为了可选测量设施携带 JSON 依赖。
- `conan.lock` 固定为**超集锁**：包含默认与 benchmark opt-in 两类依赖的 recipe revision；普通 install 不消费 inactive dependency，但 benchmark install 不需要重写锁。
- Conan recipe version 与 CMake project version/release tag 纳入 release workflow 同一门禁，消除 `4.1.0`/`4.2.0` 漂移。
- `validate_build_dir_current_tree` 在 test/lint 使用构建目录前比较 `CMAKE_HOME_DIRECTORY`、`CMAKE_CACHEFILE_DIR` 与当前规范化路径；发现仓库移动/改名后立即给出 `--clean` 或换目录的可行动错误。
- `compiler_benchmark.py` 改为调用同一 build 入口，默认排除探索性 `benchmark_concurrency`，输出到 `docs/performance/benchmark-reports/compiler/`。

## Alternatives considered

- **保留 nlohmann_json 为无条件依赖，换取 test_benchmark 永远运行** — 被否：它只服务内部 benchmark 结果存储；默认 CLI/库用户不应支付这份依赖面积。可选设施的测试应在该设施启用时运行。
- **要求开发者手工同时传 Conan option 与 CMake option** — 被否：这正是已观察到的失败模式；构建脚本应把两半配置收束成一个显式开关。
- **为 benchmark 单独维护第二份 lockfile** — 被否：多锁文件会增加矩阵与漂移面； Conan lock 记录 recipe revision 超集即可覆盖两种图。
- **自动删除所有过期 build 目录** — 被否：构建目录可能包含用户未归档产物；治理脚本只应失败快并给出修复命令，不替用户删除。
- **让 compiler_benchmark 继续事后 `cmake -DBUILD_BENCHMARKS=ON`** — 被否：这只改 CMake cache，不生成含 benchmark/nlohmann_json 的 Conan toolchain。

## Consequences

- 默认构建的 Conan CMakeDeps 不再声明 nlohmann_json/benchmark；`--benchmarks` 构建会声明二者并注册 `test_benchmark`。
- 默认测试总数从 14 变为 13 是契约变化而非覆盖率下降：benchmark 支撑库测试属于 opt-in 构建，开启后为 14/14。
- 统一锁文件包含 benchmark recipe revision；这不表示默认安装会拉取它。
- 过期构建目录不再表现为全量测试 Not Run，而是在执行前直接指出旧路径与当前路径。
- compiler benchmark 的构建目录约定与 `scripts/core/build` 对齐为 `build/<compiler>-release`；旧的 `build-<compiler>-release` 不再使用。

## Verification

```bash
./scripts/core/build -b build/governance-baseline --no-lto       # 默认构建通过；CMakeDeps 仅 cxxopts/ZLIB/fmt/TBB/GTest
./scripts/core/test --build-dir build/governance-baseline        # 13/13 通过
./scripts/core/build -b build/governance-bench --no-lto --benchmarks
./scripts/core/test --build-dir build/governance-bench           # 14/14 通过，含 test_benchmark
./scripts/core/build -b build/governance-bench --no-lto          # 同目录切 OFF：ctest -N 为 13
./scripts/core/build -b build/governance-bench --no-lto --benchmarks  # 同目录切回 ON：ctest -N 为 14
./scripts/core/test --build-dir build/clang-release --timeout 5  # 对 open-genomics 旧路径失败快并提示 --clean
python3 -m unittest tools.benchmark.scripts.test_compiler_benchmark tools.benchmark.scripts.test_run_benchmarks  # 8 tests OK
conan install ... -o 'fastqtools/*:build_benchmarks=False' --lockfile=conan.lock  # 干净输出目录 0 个 nlohmann/benchmark generator 文件
```
