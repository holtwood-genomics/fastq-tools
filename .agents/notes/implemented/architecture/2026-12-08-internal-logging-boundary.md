# Agent Note: logging.h 内部边界归位

Status: implemented

## Problem

`include/fqtools/logging.h` 的头注释自称“内部头：不安装、不被 `fq.h` 聚合”，但它物理上位于公共 include 树，造成边界信号自相矛盾。为了让它能被下游编译，`fq_runtime` 还以 INTERFACE 形式传播 `fmt::fmt`；这使 fmt 看起来像公共 ABI/ API 依赖，尽管当前公共头文件没有任何 fmt 类型或内联 fmt 调用。

该布局没有实际导出收益：`CMakeLists.txt` 的安装规则只安装 `fq.h` 与 error/io/processing/statistics 子目录，从未安装根部的 `logging.h`。它只是一个被误放在公共命名空间里的内部实现细节。

## Decision

- 将 `logging.h` 移到 `src/logging.h`，所有项目内部包含点改为 `"logging.h"`；需要跨子目录包含的目标显式添加私有 `src/` include path。
- 移除 `fq_runtime` 上为“公共 logging.h”服务的 `fmt::fmt` INTERFACE 传播。fmt 仍由实际使用它的内部静态库以 PRIVATE/局部方式链接；`fq_cli`、`FastQTools` 与直接包含 logging 的 `test_cli` 显式声明自己的 fmt 编译期依赖。
- 公共安装面、导出 target、命名空间和 CLI 行为不变；`cmake/FastQToolsConfig.cmake.in` 的 `find_dependency(fmt)` 暂保留，因为当前导出的是静态库，私有链接依赖在 CMake 静态库导出模型中仍可能需要可解析目标。是否进一步收窄导出依赖另行评估，不与本次边界归位捆绑。

## Alternatives considered

- **保留文件位置，只改注释承认它是公共头** — 被否：公共 API 会多出一个没有真实外部消费者的日志面，违反“公共 API 精简”和“实现细节不外泄”的定位。
- **把 logging 抽成公共 fmt-free 接口** — 被否：项目没有外部定制日志 sink 的真实需求；为假设扩展新增抽象会把轻量设计做重。
- **继续让 fq_runtime 传播 fmt** — 被否：这会把内部实现依赖误表达成公共使用要求，并掩盖具体目标的依赖关系。
- **从 package config 删除 fmt dependency** — 暂缓：静态库导出仍可能在 `INTERFACE_LINK_LIBRARIES` 中引用 fmt target；需要先审计安装后的 targets 文件与下游消费，不宜在同一变更里混入。

## Consequences

- `include/fqtools/` 只承载真实公共 API；内部日志实现与公共 include 树解耦。
- fmt 不再是“因为 logging.h 可能在下游出现”而传播的全局依赖；依赖关系按实际使用点声明。
- 已安装 SDK 的用户不受影响，因为旧安装包本来就没有安装 `logging.h`；直接从源码树包含该内部头的非受支持用法会失效，这是有意的边界收紧。
- 公共 API 仍未使用 fmt；后续若要让导出的静态库彻底隐藏 fmt，需要评估共享库/对象库封装或 fmt 私有化链接模型。

## Verification

```bash
./scripts/core/build -b build/governance-baseline --no-lto
./scripts/core/test --build-dir build/governance-baseline  # packaging_test 覆盖安装与下游消费
./scripts/core/build -b build/governance-bench --no-lto --benchmarks
./scripts/core/test --build-dir build/governance-bench
rg -n 'fmt/|fmt::' include/fqtools  # 无匹配
```
