# Agent Note: Linux 是唯一受支持验证平台

Status: implemented

## Problem

在 macOS 上做本地验证时暴露了两类平台差异：

- `FastqWriterTest.GzipBlockParallelSurfacesWriteError` 依赖 Linux 的 `/dev/full` 注入 ENOSPC；macOS 没有 `/dev/full`，同一个测试会转成 `/dev/full.tmp-*` 的权限/创建失败，错误触发点时序不同。
- `scripts/core/doctor` 与部分脚本使用 Bash 4 之后的小写展开，并依赖与 macOS Bash 3.2 不同的空数组 `set -u` 行为；macOS 自带 `/bin/bash` 仍是 3.2，会出现 `bad substitution` 或 `unbound variable`。

如果把这两类问题都当作必须修复的缺陷，项目就需要长期维护 macOS 专有的错误注入方式、AppleClang/Conan 版本适配、Homebrew 与系统 Bash 3.2 兼容层，并增加持续的 macOS CI；否则所谓支持会迅速腐烂。FastQTools 的实际 CI、发布产物和性能验证都围绕 Linux x86-64/aarch64，macOS 不是项目要承诺的运行环境。

## Decision

FastQTools 的唯一受支持构建、测试、性能与发布验收平台是 Linux（当前为 x86-64 与 aarch64；见 [ARM64（aarch64）服务器构建支持](2026-10-26-arm64-server-support.md)）。macOS 不作为支持矩阵的一部分；macOS 上偶尔能构建或部分测试通过只是便利，不构成兼容承诺。

按这个口径：

- `/dev/full` 在 macOS 上不可移植不是缺陷。该测试继续作为 Linux 行为契约存在（见 [gzip 块级并行输出](../architecture/2026-11-06-gzip-block-parallel.md)），不为 macOS 增加 skip、替身设备或平台分支。
- `scripts/core/doctor` 与项目脚本在 macOS 系统 Bash 3.2 下的兼容问题不是缺陷。脚本以 Linux 环境常见的现代 Bash 为准，不维护 Bash 3.2 兼容层。
- 评审、合并和发布验证不以 macOS 结果作为否决依据。需要本地验证时，使用 Linux 容器、Linux 远程机或 CI runner。
- 既有 macOS 构建便利（如 `install-deps` 的 Homebrew 分支，历史背景见 [macOS 构建支持](../../../../issues/002-macos-build-support.md)）不按支持承诺维护；它能用时是附带的，坏了也不是本项目的验收失败。

## Alternatives considered

- **把 macOS 提升为完整支持平台** — 最强理由是开发者本地体验一致，也能更早暴露非可移植假设；但这要求持续维护 macOS CI、AppleClang/Conan 版本映射、Homebrew 工具链、Bash 3.2 兼容层以及 Linux 专有设备的替代测试。项目定位是 Linux 服务端/命令行工具，收益不抵长期成本。
- **把 macOS 定义为 best-effort，但修复当前两个失败点** — 修复 `/dev/full` 和 Bash 3.2 本身看起来不大；真正的成本在于一旦把 macOS 列为验收环境，后续每个 Linux 特权接口、路径语义和工具链差异都要持续适配。仅修两个点会制造“已支持”的错误信号。
- **删除已有 macOS 构建便利代码与文档表述** — 能最大限度避免误解；但本次决策只是明确不要求 macOS 跑通，并没有要求移除已经存在且可能偶尔有用的能力。保留现状，同时不把它当支持契约。

## Consequences

- **收益**：支持边界清晰；Linux 专有测试语义（如 `/dev/full`）可以继续直接使用；脚本不需要为 macOS Bash 3.2 增加兼容分支；评审者不会因 macOS 本地失败误阻塞 Linux 目标改动。
- **代价与已知上限**：macOS 用户可能无法顺利完成构建或测试，且这类失败不保证被修复。README 与入门文档中涉及 macOS “可构建”的表述只能按非承诺性便利理解；若后续文案让读者误以为 macOS 受支持，应同步收紧。重访信号是项目明确转向桌面开发体验、引入 macOS CI，或对 macOS 用户作出公开发布承诺。

## Verification

- `.github/workflows/ci.yml` 与 `.github/workflows/release.yml` 的构建、测试、发布 runner 均为 Ubuntu/Linux。
- `git grep -n macos .github/workflows` 无 macOS runner。
- `./scripts/core/notes verify` 通过。
