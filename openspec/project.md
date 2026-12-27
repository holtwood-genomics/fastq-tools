# fastq-tools - Project Context

## Identity

- **Canonical repository**: `holtwood-genomics/fastq-tools`
- **Lifecycle**: stable (v4.2.0 published through the controlled tag/draft/manual release gate)
- **Category**: tool
- **Maintainer**: @holtwood
- **Supported platforms**: Linux x86_64/aarch64 native (唯一受支持验证平台；macOS 便利脚本不作兼容承诺；Windows 经 WSL/Linux 容器)
- **Release channel**: GitHub Releases (tag-triggered draft + manual publish; v4.2.0 published)
- **Security contact**: organization `SECURITY.md`; private vulnerability reporting enabled
- **Last reviewed**: 2026-12-27
- **Language**: C++23 (CMake + Conan + Ninja)

## Core contracts

| Capability | Path | Description |
|---|---|---|
| `build-portability` | `openspec/specs/build-portability/` | CPU baseline profiles, portable/v3/native selection |

## Validation commands

```bash
./scripts/core/lint check
./scripts/core/build --dev
./scripts/core/test
```

## Archived changes

Completed, merged, and moved under `openspec/changes/archive/`:

| Date | Change | Capability |
|---|---|---|
| 2026-08-19 | `define-cpu-build-profiles` | `build-portability` |
| 2026-10-26 | `add-arm64-build-support` | `build-portability` |

## Authority rules

- `src/` is the implementation source of truth.
- Models must not commit, push, create PRs, or publish without explicit authorization.
- Default build is `portable` (no `-march`); v3/native require explicit opt-in.
